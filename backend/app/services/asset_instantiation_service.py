"""资产实例化为画布节点（v1.1-1 核心闭环）。

放在独立模块的原因：`canvas_service.py` 已接近 400 行规范上限，
而「资产 → 画布节点」是一套自包含的业务规则，单独成文件更清晰。

关键约定（来自 `docs/v1.1-asset-library-spec.md` §2.1）：
- 节点创建后**立即** `status="success"` 并带一个选中的初始 `NodeTake`，
  这样下游 ImageExecutor / VideoExecutor / ExportService 无需二次运行即可读取；
- `audio` 资产 → `audio` 节点；`character/scene/prop` → `image` 节点；
- 只允许「本项目资产」或「全局资产（project_id 为空）」实例化。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Asset, CanvasNode, NodeTake, Project
from app.services.exceptions import NotFoundError, ValidationError
from app.services.unit_of_work import unit_of_work

#: 资产类型 -> 画布节点类型
ASSET_NODE_TYPE_MAP: dict[str, str] = {
    "audio": "audio",
    "character": "image",
    "scene": "image",
    "prop": "image",
}

#: 节点默认尺寸（与 canvas_service.DEFAULT_NODE_SIZE 对齐，但本模块自持以解耦）
NODE_SIZES: dict[str, tuple[float, float]] = {
    "image": (300.0, 320.0),
    "audio": (280.0, 180.0),
}


@dataclass(slots=True)
class AssetInstanceResult:
    """实例化结果（同时给出节点与它所采用的 Take）。"""

    node: CanvasNode
    take: NodeTake | None


class AssetInstantiationService:
    """把资产落成画布节点。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ---------------------------------------------------------------- 查询校验
    def _ensure_project(self, project_id: str) -> Project:
        project = self.db.get(Project, project_id)
        if project is None:
            raise NotFoundError(f"项目不存在：{project_id}")
        return project

    def _load_asset(self, project_id: str, asset_id: str) -> Asset:
        """取资产并校验作用域：本项目资产或全局资产可用。"""
        asset = self.db.get(Asset, asset_id)
        if asset is None:
            raise NotFoundError(f"资产不存在：{asset_id}")
        if asset.project_id is not None and asset.project_id != project_id:
            raise ValidationError(
                "该资产属于其它项目，请先在资产库中改为全局复用",
                details={"asset_id": asset_id, "asset_project_id": asset.project_id},
            )
        return asset

    # ---------------------------------------------------------------- 创建节点
    def create_from_asset(
        self,
        project_id: str,
        asset_id: str,
        *,
        position_x: float = 0.0,
        position_y: float = 0.0,
        title: str | None = None,
    ) -> AssetInstanceResult:
        """原子创建「已就绪」的画布节点（含初始选中 Take）。"""
        self._ensure_project(project_id)
        asset = self._load_asset(project_id, asset_id)

        node_type = ASSET_NODE_TYPE_MAP.get(asset.asset_type)
        if node_type is None:
            raise ValidationError(
                f"不支持的资产类型：{asset.asset_type}",
                details={"allowed": list(ASSET_NODE_TYPE_MAP)},
            )

        width, height = NODE_SIZES[node_type]
        # 提示词优先用视觉锚点，保证同角色跨镜头一致性
        prompt = asset.visual_anchor or asset.description or ""
        config: dict[str, Any] = {
            "asset_id": asset.id,
            "asset_type": asset.asset_type,
            "visual_anchor": asset.visual_anchor,
            "prompt": prompt,
        }

        with unit_of_work(self.db):
            node = CanvasNode(
                project_id=project_id,
                node_type=node_type,
                title=title or asset.name,
                position_x=float(position_x),
                position_y=float(position_y),
                width=width,
                height=height,
                config=config,
                output={},
                status="success",
            )
            self.db.add(node)
            self.db.flush()

            take: NodeTake | None = None
            media_url = asset.file_url
            media_thumb = asset.thumbnail_url

            # 纯文字资产（无文件）也要开箱可见：按锚点/名称生成一张占位图，
            # 否则「放入画布」后节点是空白，用户会以为功能坏了。
            if not media_url and node_type == "image":
                media_url = self._generate_placeholder(node, prompt)

            if media_url:
                take = NodeTake(
                    node_id=node.id,
                    media_type=node_type,
                    file_url=media_url,
                    thumbnail_url=media_thumb,
                    meta={
                        "source": "asset",
                        "asset_id": asset.id,
                        "asset_type": asset.asset_type,
                        "visual_anchor": asset.visual_anchor,
                        "generated_placeholder": not bool(asset.file_url),
                    },
                    is_selected=True,
                )
                self.db.add(take)
                self.db.flush()
                node.selected_take_id = take.id

                output_key = "audio_url" if node_type == "audio" else "image_url"
                node.output = {
                    output_key: media_url,
                    "take_id": take.id,
                    "asset_id": asset.id,
                }
            else:
                # 音频类无文件资产：标记成功但等待后续 TTS 生成
                node.output = {"asset_id": asset.id, "pending_generation": True}

            self.db.flush()

        self.db.refresh(node)
        if take is not None:
            self.db.refresh(take)
        return AssetInstanceResult(node=node, take=take)

    # ---------------------------------------------------------------- 占位图
    @staticmethod
    def _generate_placeholder(node: CanvasNode, prompt: str) -> str | None:
        """为无文件的图片类资产生成占位图并落盘，返回 `/media/...` URL。

        生成失败时返回 None（节点仍创建成功，只是没有缩略图），
        不让存储问题阻断资产入画布这一核心动作。
        """
        try:
            from app.providers.media import make_png_bytes  # noqa: PLC0415
            from app.services.storage_service import (  # noqa: PLC0415
                get_storage_service,
            )

            storage = get_storage_service()
            width = int(node.width or 300)
            height = int(node.height or 320)
            data = make_png_bytes(
                width, height, seed_text=prompt or node.title or "asset"
            )
            _, url = storage.save_bytes(
                data,
                f"asset_{node.id[:8]}.png",
                category=f"assets/placeholders/{node.project_id}",
            )
            return url
        except Exception:  # noqa: BLE001  —— 占位图失败不应阻断实例化
            from app.utils.logger import logger  # noqa: PLC0415

            logger.warning("资产占位图生成失败，节点将无缩略图：{}", node.title)
            return None

    # ---------------------------------------------------------------- 资产摘要
    def asset_summary(self, project_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        """给出可用于 Copilot 规划的资产摘要（本项目 + 全局）。"""
        rows = self.db.scalars(
            select(Asset)
            .where(or_(Asset.project_id == project_id, Asset.project_id.is_(None)))
            .order_by(Asset.created_at.desc())
            .limit(max(1, limit))
        ).all()

        return [
            {
                "id": asset.id,
                "asset_type": asset.asset_type,
                "name": asset.name,
                "visual_anchor": asset.visual_anchor,
                "file_url": asset.file_url,
                "scope": "global" if asset.project_id is None else "project",
            }
            for asset in rows
        ]


def asset_node_type(asset_type: str) -> str | None:
    """对外暴露映射查询（供 API 校验与前端提示）。"""
    return ASSET_NODE_TYPE_MAP.get(asset_type)


__all__ = [
    "ASSET_NODE_TYPE_MAP",
    "AssetInstanceResult",
    "AssetInstantiationService",
    "NODE_SIZES",
    "asset_node_type",
]
