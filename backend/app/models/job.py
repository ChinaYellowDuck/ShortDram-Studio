"""异步任务（jobs）：生图/生视频/TTS/导出等后台作业状态。"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:  # pragma: no cover
    from app.models.project import Project


class Job(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """后台异步任务。"""

    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_project_status", "project_id", "status"),
        Index("ix_jobs_node", "node_id"),
    )

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    node_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("canvas_nodes.id", ondelete="SET NULL"), nullable=True
    )
    # node_run / node_run_downstream / expand_script / export_mp4 ...
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # pending / running / success / failed / cancelled
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="jobs")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Job id={self.id} type={self.job_type} status={self.status}>"
