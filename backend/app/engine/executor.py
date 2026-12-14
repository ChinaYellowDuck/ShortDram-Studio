"""节点执行器基类与注册表。

四个具体执行器（Text / Image / Audio / Script）分别位于
`app.engine.executors.*`，此处保留：
- `NodeExecutor` 基类（图输入聚合、Take 写入、状态回写）；
- `EXECUTOR_CLASSES` 注册表与 `get_executor()` 工厂。

约定：
- Executor 不提交事务，由调用方（Job handler）统一提交；
- 取消检查通过 `is_cancelled` 回调注入，长耗时步骤之间调用。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CanvasEdge, CanvasNode, NodeTake
from app.providers.registry import ProviderRegistry

#: 取消检查回调
CancelCheck = Callable[[], bool]
ProgressReport = Callable[[float, str], None]


def _noop_report(progress: float, stage: str = "") -> None:  # noqa: ARG001
    """默认进度回调（同步直跑时无需上报）。"""


def _never_cancelled() -> bool:
    return False


class NodeExecutor:
    """执行器基类：提供图输入聚合与产物写入能力。"""

    node_type: str = "base"
    media_type: str = "text"

    def __init__(self, db: Session, registry: ProviderRegistry | None = None) -> None:
        self.db = db
        self.registry = registry or ProviderRegistry(db)

    # ---------------------------------------------------------------- 图查询
    def _incoming(self, node: CanvasNode) -> list[CanvasEdge]:
        return list(
            self.db.scalars(
                select(CanvasEdge)
                .where(
                    CanvasEdge.project_id == node.project_id,
                    CanvasEdge.target_node_id == node.id,
                )
                .order_by(CanvasEdge.created_at.asc())
            ).all()
        )

    def _node(self, node_id: str) -> CanvasNode | None:
        return self.db.get(CanvasNode, node_id)

    def upstream_text(self, node: CanvasNode) -> str:
        """聚合全部文本类入边（按连线顺序拼接）。"""
        parts: list[str] = []
        for edge in self._incoming(node):
            if edge.data_type not in {"text", "script"}:
                continue
            source = self._node(edge.source_node_id)
            if source is None:
                continue
            text = self._node_text(source, edge.source_handle)
            if text:
                parts.append(text)
        return "\n".join(parts)

    def upstream_media_urls(self, node: CanvasNode, data_type: str) -> list[str]:
        """收集指定类型的上游媒体 URL（如多张参考图 / 首尾帧）。"""
        urls: list[str] = []
        for edge in self._incoming(node):
            if edge.data_type != data_type:
                continue
            source = self._node(edge.source_node_id)
            if source is None:
                continue
            url = self._selected_take_url(source)
            if url:
                urls.append(url)
        return urls

    def upstream_visual_anchors(self, node: CanvasNode, data_type: str = "image") -> list[str]:
        """收集上游节点的视觉锚点（v1.1：跨镜头角色/场景一致性）。

        只取「确实提供该类媒体」的上游节点的 `config.visual_anchor`，
        并按出现顺序去重，避免同一角色被多条边重复注入。
        """
        anchors: list[str] = []
        seen: set[str] = set()
        for edge in self._incoming(node):
            if edge.data_type != data_type:
                continue
            source = self._node(edge.source_node_id)
            if source is None:
                continue
            anchor = str((source.config or {}).get("visual_anchor") or "").strip()
            if anchor and anchor not in seen:
                seen.add(anchor)
                anchors.append(anchor)
        return anchors

    def apply_visual_anchors(self, prompt: str, anchors: list[str]) -> str:
        """把视觉锚点以【视觉锚点】区块附加到提示词末尾（已存在则不重复）。"""
        if not anchors:
            return prompt
        anchor_block = "；".join(anchors)
        if anchor_block in prompt:
            return prompt
        suffix = f"【视觉锚点】{anchor_block}"
        return f"{prompt}\n\n{suffix}" if prompt else suffix

    def _node_text(self, node: CanvasNode, handle: str) -> str:
        """取上游节点要向下游传递的文本（优先采用选中 Take）。"""
        config = node.config or {}
        if node.node_type == "script" or handle in {"shots_out"}:
            script_text = self._script_text(node)
            if script_text:
                return script_text

        take_text = self._selected_take_text(node)
        if take_text:
            return take_text

        for key in ("text", "story", "prompt"):
            value = config.get(key)
            if value:
                return str(value)
        return ""

    def _script_text(self, node: CanvasNode) -> str:
        """把脚本节点的分镜列表压成可注入下游的文本。"""
        config = node.config or {}
        shots = config.get("shots")
        if not isinstance(shots, list) or not shots:
            return self._selected_take_text(node)
        lines: list[str] = []
        for shot in shots:
            if not isinstance(shot, dict):
                continue
            visual = shot.get("visual") or ""
            size = shot.get("size") or ""
            movement = shot.get("movement") or ""
            lines.append(f"镜头{shot.get('shot_no', '')} {size} {movement}：{visual}".strip())
        return "\n".join(lines)

    def _selected_take(self, node: CanvasNode) -> NodeTake | None:
        takes = list(
            self.db.scalars(
                select(NodeTake)
                .where(NodeTake.node_id == node.id)
                .order_by(NodeTake.created_at.asc())
            ).all()
        )
        if not takes:
            return None
        if node.selected_take_id:
            for take in takes:
                if take.id == node.selected_take_id:
                    return take
        return takes[-1]

    def _selected_take_text(self, node: CanvasNode) -> str:
        take = self._selected_take(node)
        return (take.content_text or "") if take else ""

    def _selected_take_url(self, node: CanvasNode) -> str | None:
        take = self._selected_take(node)
        return take.file_url if take else None

    # ---------------------------------------------------------------- Take 写入
    def add_take(
        self,
        node: CanvasNode,
        *,
        media_type: str,
        content_text: str | None = None,
        file_url: str | None = None,
        thumbnail_url: str | None = None,
        duration_ms: int | None = None,
        meta: dict[str, Any] | None = None,
        make_selected: bool = True,
    ) -> NodeTake:
        """写入新 Take，并可自动设为选中版本。"""
        if make_selected:
            # 取消旧的选中标记，保证「同一节点仅一个选中」
            for existing in self.db.scalars(
                select(NodeTake).where(NodeTake.node_id == node.id, NodeTake.is_selected.is_(True))
            ).all():
                existing.is_selected = False

        take = NodeTake(
            node_id=node.id,
            media_type=media_type,
            content_text=content_text,
            file_url=file_url,
            thumbnail_url=thumbnail_url,
            duration_ms=duration_ms,
            meta=dict(meta or {}),
            is_selected=make_selected,
        )
        self.db.add(take)
        self.db.flush()

        if make_selected:
            node.selected_take_id = take.id
        return take

    def finalize_node(self, node: CanvasNode, output: dict[str, Any]) -> None:
        """把执行结果写回节点状态。"""
        node.output = dict(output)
        node.status = "success"
        node.error_message = None
        self.db.flush()

    # ---------------------------------------------------------------- 执行入口
    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        raise NotImplementedError("子类必须实现 run()")


# ================================================================ 注册表

# 延迟导入避免循环依赖（子模块需要导入本文件的基类）
from app.engine.executors.audio_executor import AudioExecutor  # noqa: E402
from app.engine.executors.image_executor import ImageExecutor  # noqa: E402
from app.engine.executors.script_executor import ScriptExecutor  # noqa: E402
from app.engine.executors.text_executor import TextExecutor  # noqa: E402
from app.engine.executors.video_executor import VideoExecutor  # noqa: E402

EXECUTOR_CLASSES: dict[str, type[NodeExecutor]] = {
    TextExecutor.node_type: TextExecutor,
    ImageExecutor.node_type: ImageExecutor,
    AudioExecutor.node_type: AudioExecutor,
    ScriptExecutor.node_type: ScriptExecutor,
    VideoExecutor.node_type: VideoExecutor,
}


def get_executor(
    node_type: str, db: Session, registry: ProviderRegistry | None = None
) -> NodeExecutor | None:
    """按节点类型返回执行器；group 为容器，不参与执行。"""
    executor_cls = EXECUTOR_CLASSES.get(node_type)
    if executor_cls is None:
        return None
    return executor_cls(db, registry)


def supported_node_types() -> Sequence[str]:
    return tuple(EXECUTOR_CLASSES)


__all__ = [
    "AudioExecutor",
    "CancelCheck",
    "EXECUTOR_CLASSES",
    "ImageExecutor",
    "NodeExecutor",
    "ProgressReport",
    "ScriptExecutor",
    "TextExecutor",
    "VideoExecutor",
    "get_executor",
    "supported_node_types",
]
