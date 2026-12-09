"""画布节点（canvas_nodes）与连线（canvas_edges）。

五大基础节点：text / image / video / audio / script，另外还有容器节点 group。
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow

if TYPE_CHECKING:  # pragma: no cover
    from app.models.project import Project


class CanvasNode(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """画布上的一个节点。"""

    __tablename__ = "canvas_nodes"
    __table_args__ = (
        Index("ix_canvas_nodes_project_type", "project_id", "node_type"),
        Index("ix_canvas_nodes_parent_group", "parent_group_id"),
    )

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    node_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    position_x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    position_y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    width: Mapped[float | None] = mapped_column(Float, nullable=True)
    height: Mapped[float | None] = mapped_column(Float, nullable=True)
    # group 节点的子节点指向该字段；非 group 节点为 NULL
    parent_group_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("canvas_nodes.id", ondelete="SET NULL"), nullable=True
    )
    # 节点参数（prompt / model / aspect_ratio / duration 等）
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    # 最近一次执行产物摘要（文本/文件 url 等）
    output: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    # idle | running | success | error | stale
    status: Mapped[str] = mapped_column(String(20), default="idle", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_take_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    z_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked: Mapped[bool] = mapped_column(default=False, nullable=False)
    collapsed: Mapped[bool] = mapped_column(default=False, nullable=False)

    project: Mapped[Project] = relationship(back_populates="nodes")
    takes: Mapped[list[NodeTake]] = relationship(
        back_populates="node",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="NodeTake.created_at",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CanvasNode id={self.id} type={self.node_type} title={self.title!r}>"


class CanvasEdge(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """两个节点之间的一条类型化连线。"""

    __tablename__ = "canvas_edges"
    __table_args__ = (
        Index("ix_canvas_edges_source", "source_node_id"),
        Index("ix_canvas_edges_target", "target_node_id"),
    )

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_node_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("canvas_nodes.id", ondelete="CASCADE"), nullable=False
    )
    source_handle: Mapped[str] = mapped_column(String(64), default="out", nullable=False)
    target_node_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("canvas_nodes.id", ondelete="CASCADE"), nullable=False
    )
    target_handle: Mapped[str] = mapped_column(String(64), default="in", nullable=False)
    # 端口数据类型：text / image / video / audio / script
    data_type: Mapped[str] = mapped_column(String(20), default="text", nullable=False)

    project: Mapped[Project] = relationship(back_populates="edges")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<CanvasEdge {self.source_node_id}.{self.source_handle} -> "
            f"{self.target_node_id}.{self.target_handle} ({self.data_type})>"
        )


class NodeTake(Base, UUIDPrimaryKeyMixin):
    """节点的一次生成产物（多版抽卡）。"""

    __tablename__ = "node_takes"
    __table_args__ = (Index("ix_node_takes_node_created", "node_id", "created_at"),)

    node_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("canvas_nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # text / image / video / audio / script
    media_type: Mapped[str] = mapped_column(String(20), nullable=False)
    content_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_selected: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    node: Mapped[CanvasNode] = relationship(back_populates="takes")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<NodeTake id={self.id} node={self.node_id} media={self.media_type}>"
