"""资产库 Service（含文件上传落盘与资产落库）。"""

from __future__ import annotations

from typing import Any, BinaryIO

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Asset, Project
from app.services.exceptions import NotFoundError, ValidationError
from app.services.storage_service import StorageService, get_storage_service, sanitize_filename
from app.services.unit_of_work import unit_of_work

VALID_ASSET_TYPES: tuple[str, ...] = ("character", "scene", "prop", "audio")


class AssetService:
    """资产 CRUD 与上传。"""

    def __init__(self, db: Session, storage: StorageService | None = None) -> None:
        self.db = db
        self.storage = storage or get_storage_service()

    # ---- 查询 ----
    def list_assets(
        self,
        *,
        project_id: str | None = None,
        asset_type: str | None = None,
        keyword: str | None = None,
        include_global: bool = True,
        limit: int = 200,
        offset: int = 0,
    ) -> tuple[list[Asset], int]:
        filters = []
        if project_id is not None:
            if include_global:
                filters.append(or_(Asset.project_id == project_id, Asset.project_id.is_(None)))
            else:
                filters.append(Asset.project_id == project_id)
        if asset_type is not None:
            self._validate_asset_type(asset_type)
            filters.append(Asset.asset_type == asset_type)
        if keyword:
            like = f"%{keyword.strip()}%"
            filters.append(
                or_(
                    Asset.name.ilike(like),
                    Asset.description.ilike(like),
                    Asset.visual_anchor.ilike(like),
                )
            )

        count_stmt = select(func.count()).select_from(Asset)
        stmt = select(Asset)
        for condition in filters:
            count_stmt = count_stmt.where(condition)
            stmt = stmt.where(condition)

        total = int(self.db.scalar(count_stmt) or 0)
        stmt = stmt.order_by(Asset.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), total

    def get_asset(self, asset_id: str) -> Asset:
        asset = self.db.get(Asset, asset_id)
        if asset is None:
            raise NotFoundError(f"资产不存在：{asset_id}")
        return asset

    # ---- 写入 ----
    def create_asset(self, payload: dict[str, Any]) -> Asset:
        project_id = payload.get("project_id")
        if project_id is not None:
            self._ensure_project(project_id)
        asset_type = payload.get("asset_type")
        self._validate_asset_type(asset_type)

        with unit_of_work(self.db):
            asset = Asset(
                project_id=project_id,
                asset_type=asset_type,
                name=str(payload.get("name") or "").strip(),
                description=payload.get("description"),
                visual_anchor=payload.get("visual_anchor"),
                file_url=payload.get("file_url"),
                thumbnail_url=payload.get("thumbnail_url"),
                extra=dict(payload.get("extra") or {}),
            )
            self.db.add(asset)
            self.db.flush()
        self.db.refresh(asset)
        return asset

    def update_asset(self, asset_id: str, changes: dict[str, Any]) -> Asset:
        asset = self.get_asset(asset_id)
        if "asset_type" in changes and changes["asset_type"] is not None:
            self._validate_asset_type(changes["asset_type"])
        if "project_id" in changes and changes["project_id"] is not None:
            self._ensure_project(changes["project_id"])

        with unit_of_work(self.db):
            for field, value in changes.items():
                if value is None and field in {"name"}:
                    continue
                if field in {"name"}:
                    value = str(value).strip()
                setattr(asset, field, value)
            self.db.flush()
        self.db.refresh(asset)
        return asset

    def delete_asset(self, asset_id: str, *, delete_file: bool = False) -> None:
        asset = self.get_asset(asset_id)
        file_url = asset.file_url
        with unit_of_work(self.db):
            self.db.delete(asset)
            self.db.flush()
        if delete_file and file_url:
            self.storage.delete(file_url)

    # ---- 上传 ----
    def upload_bytes(
        self,
        content: bytes,
        filename: str,
        *,
        content_type: str | None = None,
        project_id: str | None = None,
        asset_type: str | None = None,
        name: str | None = None,
        description: str | None = None,
        visual_anchor: str | None = None,
    ) -> dict[str, Any]:
        """保存上传文件；若指定 `asset_type` 则同时创建资产记录。"""
        if project_id is not None:
            self._ensure_project(project_id)
        safe_name = sanitize_filename(filename)
        category = f"projects/{project_id}" if project_id else "global"
        relative, url = self.storage.save_bytes(content, safe_name, category=category)

        asset_payload: dict[str, Any] | None = None
        if asset_type is not None:
            self._validate_asset_type(asset_type)
            asset = self.create_asset(
                {
                    "project_id": project_id,
                    "asset_type": asset_type,
                    "name": name or safe_name,
                    "description": description,
                    "visual_anchor": visual_anchor,
                    "file_url": url,
                    "extra": {"original_filename": safe_name, "size": len(content)},
                }
            )
            asset_payload = {"asset_id": asset.id, "asset": asset}

        return {
            "file_url": url,
            "relative_path": relative,
            "filename": safe_name,
            "content_type": content_type,
            "size": len(content),
            "asset": asset_payload["asset"] if asset_payload else None,
        }

    def upload_stream(
        self,
        stream: BinaryIO,
        filename: str,
        *,
        content_type: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """流式保存上传文件（不自动建资产）。"""
        if project_id is not None:
            self._ensure_project(project_id)
        safe_name = sanitize_filename(filename)
        category = f"projects/{project_id}" if project_id else "global"
        relative, url = self.storage.save_stream(stream, safe_name, category=category)
        size = (self.storage.root / relative).stat().st_size if self.storage.exists(relative) else 0
        return {
            "file_url": url,
            "relative_path": relative,
            "filename": safe_name,
            "content_type": content_type,
            "size": size,
        }

    # ---- 内部 ----
    def _ensure_project(self, project_id: str) -> None:
        if self.db.get(Project, project_id) is None:
            raise NotFoundError(f"项目不存在：{project_id}")

    @staticmethod
    def _validate_asset_type(asset_type: str | None) -> None:
        if asset_type not in VALID_ASSET_TYPES:
            raise ValidationError(
                f"不支持的资产类型：{asset_type}",
                details={"allowed": list(VALID_ASSET_TYPES)},
            )


__all__ = ["VALID_ASSET_TYPES", "AssetService"]
