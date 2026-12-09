"""工作流模板（workflow_templates）：打组或整张画布的可复用快照。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class WorkflowTemplate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """可复用工作流模板。"""

    __tablename__ = "workflow_templates"
    __table_args__ = (Index("ix_workflow_templates_category", "category"),)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # character / storyboard / custom ...
    category: Mapped[str] = mapped_column(String(40), default="custom", nullable=False)
    # {"nodes": [...], "edges": [...]}
    graph_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    cover_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    is_builtin: Mapped[bool] = mapped_column(default=False, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<WorkflowTemplate id={self.id} name={self.name!r}>"
