"""资产库（assets）：跨节点/项目复用的角色、场景、道具与音频素材。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:  # pragma: no cover
    from app.models.project import Project


class Asset(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """可复用资产。`project_id` 为空表示全局资产。"""

    __tablename__ = "assets"
    __table_args__ = (
        Index("ix_assets_project_type", "project_id", "asset_type"),
        Index("ix_assets_type", "asset_type"),
    )

    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # character / scene / prop / audio
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 视觉锚点描述：保证跨镜头角色一致性
    visual_anchor: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # 原始文件名、大小、mime 等
    extra: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    project: Mapped[Project | None] = relationship(back_populates="assets")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Asset id={self.id} type={self.asset_type} name={self.name!r}>"
