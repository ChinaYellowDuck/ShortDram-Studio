"""画布展开编排（v1.1-2）：提示词展开 + 分镜自动引用连线。

从 `node_run_service.py` 抽出以控制单文件 ≤400 行，并提供：
- `expand_prompts`：把 TextNode 的 `config.extracted_items` 铺成 ImageNode，
  可选同步创建资产库草稿（`register_assets=True`）；
- `auto_link_reference_images`：按分镜 `characters` / `scene` 自动匹配画布上
  已有的同名人物 / 场景 ImageNode，连到分镜首帧的 `ref_images`。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import CanvasEdge, CanvasNode
from app.services.asset_service import AssetService
from app.services.canvas_service import CanvasService
from app.services.exceptions import ValidationError
from app.services.unit_of_work import unit_of_work

#: 提示词展开的网格布局
PROMPT_GRID = {
    "column_gap": 360,
    "row_gap": 420,
    "columns": 3,
    "first_row_offset": 120,
}

#: 可用于自动匹配的资产类型（人物 / 场景 / 道具定妆图）
REFERENCE_ASSET_TYPES = {"character", "scene", "prop"}


class CanvasExpandService:
    """节点展开相关的画布编排。"""

    def __init__(self, db: Session, canvas: CanvasService) -> None:
        self.db = db
        self.canvas = canvas
        self.assets = AssetService(db)

    # ---------------------------------------------------------------- 提示词展开
    def expand_prompts(
        self,
        project_id: str,
        node_id: str,
        *,
        register_assets: bool = False,
    ) -> dict[str, Any]:
        """把文本节点的 `extracted_items` 铺成一组 ImageNode（含可选资产草稿）。"""
        source = self.canvas.get_node(project_id, node_id)
        if source.node_type != "text":
            raise ValidationError("只有文本节点支持一键展开提示词")

        config = source.config or {}
        items = config.get("extracted_items")
        if not isinstance(items, list) or not items:
            raise ValidationError(
                "该节点尚无结构化提示词条目："
                "请先以「人物提示词 / 资产提示词」模式运行，再执行一键展开"
            )

        base_x = source.position_x + (source.width or 280) + 120
        base_y = source.position_y
        created_images: list[CanvasNode] = []
        created_edges: list[CanvasEdge] = []
        created_assets: list[str] = []

        for index, item in enumerate(items):
            data = item if isinstance(item, dict) else {}
            name = str(data.get("name") or f"提示词{index + 1}").strip()
            asset_type = str(data.get("asset_type") or "character").strip()
            prompt = str(data.get("prompt") or data.get("visual_anchor") or name).strip()
            visual_anchor = str(data.get("visual_anchor") or "").strip()
            description = str(data.get("description") or "").strip()

            col = index % PROMPT_GRID["columns"]
            row = index // PROMPT_GRID["columns"]
            image_config: dict[str, Any] = {
                "prompt": prompt,
                "visual_anchor": visual_anchor,
                "asset_type": asset_type,
                "aspect_ratio": "9:16",
                "source_text_node_id": source.id,
            }
            if description:
                image_config["description"] = description
            if isinstance(data.get("tags"), list):
                image_config["tags"] = data["tags"]

            if register_assets:
                asset = self.assets.create_asset(
                    {
                        "project_id": project_id,
                        "asset_type": asset_type
                        if asset_type in {"character", "scene", "prop", "audio"}
                        else "character",
                        "name": name,
                        "description": description or None,
                        "visual_anchor": visual_anchor or None,
                        "extra": {
                            "source_node_id": source.id,
                            "generated_by": "expand_prompts",
                        },
                    }
                )
                created_assets.append(asset.id)
                image_config["asset_id"] = asset.id

            image_node = self.canvas.create_node(
                project_id,
                {
                    "node_type": "image",
                    "title": name,
                    "position_x": base_x + col * PROMPT_GRID["column_gap"],
                    "position_y": base_y + row * PROMPT_GRID["row_gap"],
                    "config": image_config,
                },
            )
            created_images.append(image_node)
            edge = self._safe_connect(
                project_id, source.id, "text_out", image_node.id, "prompt_in"
            )
            if edge is not None:
                created_edges.append(edge)

        with unit_of_work(self.db):
            pass

        return {
            "source_node_id": source.id,
            "item_count": len(items),
            "image_node_ids": [node.id for node in created_images],
            "created_asset_ids": created_assets,
            "registered_assets": len(created_assets),
            "edge_total": len(created_edges),
        }

    # ---------------------------------------------------------------- 参考图自动匹配
    def find_reference_nodes(
        self, project_id: str, *, names: list[str], exclude_ids: set[str]
    ) -> list[CanvasNode]:
        """按名称在画布上找可作参考图的人物 / 场景 ImageNode。"""
        wanted = [name.strip() for name in names if name and name.strip()]
        if not wanted:
            return []
        nodes = self.canvas.get_snapshot(project_id)["nodes"]
        matched: list[CanvasNode] = []
        seen: set[str] = set()
        for node in nodes:
            if node.id in exclude_ids or node.id in seen:
                continue
            if node.node_type != "image":
                continue
            config = node.config or {}
            node_type = str(config.get("asset_type") or "")
            title = node.title or ""
            # 命中条件：显式资产类型 + 标题含名，或标题本身包含角色/场景名
            for name in wanted:
                if name and name in title and (
                    node_type in REFERENCE_ASSET_TYPES or node_type == ""
                ):
                    matched.append(node)
                    seen.add(node.id)
                    break
        return matched

    def auto_link_reference_images(
        self,
        project_id: str,
        *,
        scene_image_id: str,
        shot: dict[str, Any],
        already_linked: set[str] | None = None,
    ) -> list[CanvasEdge]:
        """把命中分镜 characters / scene 的画布 ImageNode 连到分镜首帧 ref_images。"""
        names: list[str] = []
        raw_chars = shot.get("characters")
        if isinstance(raw_chars, list):
            names.extend(str(name) for name in raw_chars if str(name).strip())
        scene = str(shot.get("scene") or "").strip()
        if scene:
            names.append(scene)

        excluded = {scene_image_id}
        if already_linked:
            excluded.update(already_linked)
        candidates = self.find_reference_nodes(
            project_id, names=names, exclude_ids=excluded
        )
        edges: list[CanvasEdge] = []
        for node in candidates:
            edge = self._safe_connect(
                project_id, node.id, "image_out", scene_image_id, "ref_images"
            )
            if edge is not None:
                edges.append(edge)
        return edges

    # ---------------------------------------------------------------- 内部
    def _safe_connect(
        self,
        project_id: str,
        source_id: str,
        source_handle: str,
        target_id: str,
        target_handle: str,
    ) -> CanvasEdge | None:
        """建边失败时返回 None（展开过程不应因个别衔接失败整体失败）。"""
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


__all__ = ["CanvasExpandService", "PROMPT_GRID", "REFERENCE_ASSET_TYPES"]
