"""项目（projects）：画布创作的基本单位。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:  # pragma: no cover
    from app.models.asset import Asset
    from app.models.canvas import CanvasEdge, CanvasNode
    from app.models.job import Job


class Project(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """项目元数据。"""

    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 画布视口：{"x": 0, "y": 0, "zoom": 1}
    viewport: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    # 项目级配置（预留：默认模型、风格预设等）
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    nodes: Mapped[list[CanvasNode]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    edges: Mapped[list[CanvasEdge]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    assets: Mapped[list[Asset]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    jobs: Mapped[list[Job]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Project id={self.id} name={self.name!r}>"
