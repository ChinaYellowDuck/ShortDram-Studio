"""节点执行编排服务：单节点运行、局部下游重算、脚本一键展开画布。

职责：
- 组装 Job 与执行器（同步直跑 / 后台线程两种模式）；
- 局部重算：按拓扑序执行所有下游节点；
- 脚本展开：把分镜列表铺成 Image + Video + Audio 节点并自动连线。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.engine import dag
from app.engine.executor import (
    CancelCheck,
    NodeExecutor,
    ProgressReport,
    get_executor,
    supported_node_types,
)
from app.models import CanvasEdge, CanvasNode
from app.services.canvas_expand_service import CanvasExpandService
from app.services.canvas_graph_service import EdgeService
from app.services.canvas_service import CanvasService
from app.services.exceptions import ValidationError
from app.services.unit_of_work import unit_of_work

#: 展开分镜时创建的节点尺寸与间距
SHOT_LAYOUT = {
    "column_gap": 320,
    "row_gap": 120,
    "image_offset_y": 0,
    "video_offset_y": 420,
    "audio_offset_y": 800,
}


class NodeRunService:
    """节点执行编排。"""

    def __init__(self, db: Session, canvas: CanvasService | None = None) -> None:
        self.db = db
        self.canvas = canvas or CanvasService(db)
        self.edges = EdgeService(db)
        self._expand = CanvasExpandService(db, self.canvas)

    # ================================================================ 单节点
    def run_node(
        self,
        project_id: str,
        node_id: str,
        *,
        report: ProgressReport | None = None,
        is_cancelled: CancelCheck | None = None,
    ) -> dict[str, Any]:
        """执行单个节点，生成新 Take 并返回结果摘要。"""
        node = self.canvas.get_node(project_id, node_id)
        executor = self._executor_for(node)

        kwargs: dict[str, Any] = {}
        if report is not None:
            kwargs["report"] = report
        if is_cancelled is not None:
            kwargs["is_cancelled"] = is_cancelled

        return executor.run(node, **kwargs)

    def _executor_for(self, node: CanvasNode) -> NodeExecutor:
        executor = get_executor(node.node_type, self.db)
        if executor is None:
            raise ValidationError(
                f"{node.node_type} 类型节点不支持执行",
                details={
                    "node_type": node.node_type,
                    "supported": list(supported_node_types()),
                },
            )
        if node.node_type == "group":
            raise ValidationError("分组容器不支持执行，请运行组内节点")
        return executor

    @staticmethod
    def supported_types() -> tuple[str, ...]:
        """当前支持执行的节点类型（供 Copilot / 前端提示）。"""
        return tuple(supported_node_types())

    # ================================================================ 局部重算
    def run_downstream(
        self,
        project_id: str,
        node_id: str,
        *,
        include_self: bool = True,
        report: ProgressReport | None = None,
        is_cancelled: CancelCheck | None = None,
    ) -> dict[str, Any]:
        """从当前节点开始，按拓扑序局部重算整条下游子树。"""
        root = self.canvas.get_node(project_id, node_id)

        specs = self.edges.edge_specs(project_id)
        all_nodes = self.canvas.get_snapshot(project_id)["nodes"]
        id_to_type = {node.id: node.node_type for node in all_nodes}

        subtree = dag.descendants(node_id, specs)
        if include_self:
            subtree.add(node_id)

        # 只保留可执行类型（跳过 group 等容器）
        executable = {
            target for target in subtree if id_to_type.get(target) in supported_node_types()
        }
        if not executable:
            raise ValidationError("当前节点没有可执行的下游节点")

        order = dag.topological_sort(list(executable), specs)

        executed: list[dict[str, Any]] = []
        failed: list[dict[str, Any]] = []
        total = len(order)

        for index, target_id in enumerate(order):
            if is_cancelled is not None and is_cancelled():
                break

            node = self.db.get(CanvasNode, target_id)
            if node is None:
                continue

            if report is not None:
                base = (index / total) * 100 if total else 0
                report(base, f"执行第 {index + 1}/{total} 个节点：{node.title}")

            try:
                result = self.run_node(
                    project_id, target_id, report=report, is_cancelled=is_cancelled
                )
                executed.append({"node_id": target_id, "title": node.title, "result": result})
            except Exception as exc:  # noqa: BLE001  —— 单个节点失败不阻断后续
                failed.append(
                    {
                        "node_id": target_id,
                        "title": node.title,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
                node.status = "error"
                node.error_message = str(exc)[:500]
                self.db.flush()

        with unit_of_work(self.db):
            pass  # 统一提交

        if report is not None:
            report(100, "局部重算完成")

        return {
            "root_node_id": root.id,
            "order": order,
            "executed": executed,
            "failed": failed,
            "total": total,
        }

    # ================================================================ 脚本展开
    def expand_prompts(
        self,
        project_id: str,
        node_id: str,
        *,
        register_assets: bool = False,
    ) -> dict[str, Any]:
        """把文本节点的结构化提示词条目铺成一组 ImageNode（v1.1-2）。

        `register_assets=True` 时同步创建资产库草稿并回写 `config.asset_id`。
        """
        return self._expand.expand_prompts(
            project_id, node_id, register_assets=register_assets
        )

    def expand_script(
        self,
        project_id: str,
        node_id: str,
        *,
        create_video: bool = True,
        create_audio: bool = True,
        title_prefix: str = "镜头",
    ) -> dict[str, Any]:
        """把脚本节点的分镜一键铺成下游 Image / Video / Audio 节点并自动连线。

        布局：每个镜头一列，共 3 行（图片 / 视频 / 音频），列间距 320px。
        """
        script_node = self.canvas.get_node(project_id, node_id)
        if script_node.node_type != "script":
            raise ValidationError("只有脚本节点支持一键展开分镜")

        shots = (script_node.config or {}).get("shots")
        if not isinstance(shots, list) or not shots:
            raise ValidationError(
                "脚本节点尚无分镜数据：请先运行该节点生成结构化分镜，再执行一键展开"
            )

        base_x = script_node.position_x + (script_node.width or 340) + 120
        base_y = script_node.position_y

        created_images: list[CanvasNode] = []
        created_videos: list[CanvasNode] = []
        created_audios: list[CanvasNode] = []
        created_edges: list[CanvasEdge] = []

        for index, shot in enumerate(shots):
            shot_data = shot if isinstance(shot, dict) else {}
            shot_no = shot_data.get("shot_no") or index + 1
            visual = str(shot_data.get("visual") or "")
            dialogue = str(shot_data.get("dialogue") or "")
            size = str(shot_data.get("size") or "")
            movement = str(shot_data.get("movement") or "")
            duration_ms = int(shot_data.get("duration_ms") or 3000)

            column_x = base_x + index * SHOT_LAYOUT["column_gap"]
            label = f"{title_prefix}{shot_no}"

            image_node = self.canvas.create_node(
                project_id,
                {
                    "node_type": "image",
                    "title": f"{label}·首帧",
                    "position_x": column_x,
                    "position_y": base_y + SHOT_LAYOUT["image_offset_y"],
                    "config": {
                        "prompt": f"{size} {movement}：{visual}",
                        "aspect_ratio": "9:16",
                        "shot_no": shot_no,
                    },
                },
            )
            created_images.append(image_node)

            # 脚本节点 -> 图片节点：分镜文本注入 prompt_in
            created_edges.append(
                self._safe_connect(
                    project_id, script_node.id, "shots_out", image_node.id, "prompt_in"
                )
            )

            # v1.1-2：按 shot.characters / shot.scene 自动匹配画布已有定妆/场景图，
            # 拉线至本分镜首帧的 ref_images，保证角色跨镜头一致。
            ref_edges = self._expand.auto_link_reference_images(
                project_id,
                scene_image_id=image_node.id,
                shot=shot_data,
                already_linked=set(),
            )
            created_edges.extend(ref_edges)

            if create_video:
                video_node = self.canvas.create_node(
                    project_id,
                    {
                        "node_type": "video",
                        "title": f"{label}·视频",
                        "position_x": column_x,
                        "position_y": base_y + SHOT_LAYOUT["video_offset_y"],
                        "config": {
                            "prompt": f"{size} {movement}：{visual}",
                            "aspect_ratio": "9:16",
                            "duration": max(1, round(duration_ms / 1000)),
                            "shot_no": shot_no,
                        },
                    },
                )
                created_videos.append(video_node)
                # 脚本 -> 视频 prompt_in；首帧图 -> 视频 first_frame
                created_edges.append(
                    self._safe_connect(
                        project_id, script_node.id, "shots_out", video_node.id, "prompt_in"
                    )
                )
                created_edges.append(
                    self._safe_connect(
                        project_id, image_node.id, "image_out", video_node.id, "first_frame"
                    )
                )

            if create_audio and dialogue:
                audio_node = self.canvas.create_node(
                    project_id,
                    {
                        "node_type": "audio",
                        "title": f"{label}·配音",
                        "position_x": column_x,
                        "position_y": base_y + SHOT_LAYOUT["audio_offset_y"],
                        "config": {
                            "text": dialogue,
                            "voice": "default",
                            "emotion": "平静",
                            "shot_no": shot_no,
                        },
                    },
                )
                created_audios.append(audio_node)
                # 脚本 -> 配音 text_in：让音频节点成为脚本的下游节点，
                # 从而被「局部重算下游」覆盖（否则孤立节点永远不会被执行）。
                created_edges.append(
                    self._safe_connect(
                        project_id, script_node.id, "shots_out", audio_node.id, "text_in"
                    )
                )

        created_edges = [edge for edge in created_edges if edge is not None]

        with unit_of_work(self.db):
            pass

        return {
            "script_node_id": script_node.id,
            "shot_count": len(shots),
            "image_node_ids": [node.id for node in created_images],
            "video_node_ids": [node.id for node in created_videos],
            "audio_node_ids": [node.id for node in created_audios],
            "edge_total": len(created_edges),
        }

    # ================================================================ 内部
    @staticmethod
    def _has_handle(node: CanvasNode, handle: str) -> bool:
        return handle in dag.ports_of(node.node_type).inputs

    def _safe_connect(
        self,
        project_id: str,
        source_id: str,
        source_handle: str,
        target_id: str,
        target_handle: str,
    ) -> CanvasEdge | None:
        """建边失败时返回 None（展开过程不应因个别衔接失败而整体失败）。"""
        try:
            return self.canvas.create_edge(
                project_id,
                {
                    "source_node_id": source_id,
                    "source_handle": source_handle,
                    "target_node_id": target_id,
                    "target_handle": target_handle,
                },
            )
        except Exception:  # noqa: BLE001  —— 类型不匹配等场景跳过该连线
            return None


__all__ = ["NodeRunService", "SHOT_LAYOUT"]
