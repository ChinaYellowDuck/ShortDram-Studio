"""项目管理 Service。

仅负责业务规则与持久化编排，不依赖 FastAPI。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Asset, CanvasEdge, CanvasNode, Project
from app.services.exceptions import NotFoundError, ValidationError
from app.services.unit_of_work import unit_of_work

DEFAULT_VIEWPORT: dict[str, Any] = {"x": 0.0, "y": 0.0, "zoom": 1.0}


class ProjectService:
    """项目 CRUD 与视口持久化。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- 查询 ----
    def list_projects(self, *, limit: int = 100, offset: int = 0) -> tuple[list[Project], int]:
        """分页返回项目列表（按最近更新倒序）。"""
        total = self.db.scalar(select(func.count()).select_from(Project)) or 0
        stmt = (
            select(Project)
            .order_by(Project.sort_order.asc(), Project.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), total

    def get_project(self, project_id: str) -> Project:
        """按 ID 取项目，不存在抛 NotFoundError。"""
        project = self.db.get(Project, project_id)
        if project is None:
            raise NotFoundError(f"项目不存在：{project_id}")
        return project

    def stats_for(self, project_id: str) -> dict[str, int]:
        """统计项目内节点/连线/资产数量。"""
        node_count = (
            self.db.scalar(
                select(func.count())
                .select_from(CanvasNode)
                .where(CanvasNode.project_id == project_id)
            )
            or 0
        )
        edge_count = (
            self.db.scalar(
                select(func.count())
                .select_from(CanvasEdge)
                .where(CanvasEdge.project_id == project_id)
            )
            or 0
        )
        asset_count = (
            self.db.scalar(
                select(func.count()).select_from(Asset).where(Asset.project_id == project_id)
            )
            or 0
        )
        return {
            "node_count": int(node_count),
            "edge_count": int(edge_count),
            "asset_count": int(asset_count),
        }

    # ---- 写入 ----
    def create_project(
        self,
        *,
        name: str,
        description: str | None = None,
        cover_url: str | None = None,
        viewport: dict[str, Any] | None = None,
    ) -> Project:
        """新建项目（名称必填）。"""
        if not name or not name.strip():
            raise ValidationError("项目名称不能为空")
        with unit_of_work(self.db):
            project = Project(
                name=name.strip(),
                description=description,
                cover_url=cover_url,
                viewport=dict(viewport or DEFAULT_VIEWPORT),
                settings={},
            )
            self.db.add(project)
            self.db.flush()
        self.db.refresh(project)
        return project

    def update_project(self, project_id: str, changes: dict[str, Any]) -> Project:
        """局部更新项目字段。"""
        project = self.get_project(project_id)
        payload = {k: v for k, v in changes.items() if v is not None}
        if "name" in payload:
            name = str(payload["name"]).strip()
            if not name:
                raise ValidationError("项目名称不能为空")
            payload["name"] = name
        with unit_of_work(self.db):
            for field, value in payload.items():
                setattr(project, field, value)
            self.db.flush()
        self.db.refresh(project)
        return project

    def update_viewport(self, project_id: str, viewport: dict[str, Any]) -> Project:
        """保存画布视口。"""
        project = self.get_project(project_id)
        with unit_of_work(self.db):
            project.viewport = dict(viewport)
            self.db.flush()
        self.db.refresh(project)
        return project

    def rename_project(self, project_id: str, name: str) -> Project:
        """重命名项目。"""
        return self.update_project(project_id, {"name": name})

    def delete_project(self, project_id: str) -> None:
        """删除项目（级联删除节点/连线/资产/任务）。"""
        project = self.get_project(project_id)
        with unit_of_work(self.db):
            self.db.delete(project)
            self.db.flush()


__all__ = ["DEFAULT_VIEWPORT", "ProjectService"]
