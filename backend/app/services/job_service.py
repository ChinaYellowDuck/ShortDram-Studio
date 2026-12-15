"""Job Service：异步任务的创建、进度更新、状态查询与取消。

事务边界：所有写操作走 `unit_of_work`，后台线程通过独立的 Session
（`session_scope`）更新进度，避免与请求会话纠缠。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Job
from app.services.exceptions import ConflictError, NotFoundError, ValidationError
from app.services.unit_of_work import unit_of_work

#: Job 类型
JOB_NODE_RUN = "node_run"
JOB_NODE_RUN_DOWNSTREAM = "node_run_downstream"
JOB_EXPAND_SCRIPT = "expand_script"
JOB_EXPAND_PROMPTS = "expand_prompts"
JOB_EXPORT = "export"

#: Job 状态
STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"
TERMINAL_STATUSES: frozenset[str] = frozenset(
    {STATUS_SUCCESS, STATUS_FAILED, STATUS_CANCELLED}
)

VALID_JOB_TYPES: tuple[str, ...] = (
    JOB_NODE_RUN,
    JOB_NODE_RUN_DOWNSTREAM,
    JOB_EXPAND_SCRIPT,
    JOB_EXPAND_PROMPTS,
    JOB_EXPORT,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class JobService:
    """Job 生命周期管理。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ---------------------------------------------------------------- 查询
    def get_job(self, job_id: str) -> Job:
        job = self.db.get(Job, job_id)
        if job is None:
            raise NotFoundError(f"任务不存在：{job_id}")
        return job

    def get_job_in_project(self, project_id: str, job_id: str) -> Job:
        job = self.get_job(job_id)
        if job.project_id != project_id:
            raise NotFoundError(f"任务不属于该项目：{job_id}")
        return job

    def list_jobs(
        self,
        *,
        project_id: str | None = None,
        node_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Job], int]:
        conditions = []
        if project_id is not None:
            conditions.append(Job.project_id == project_id)
        if node_id is not None:
            conditions.append(Job.node_id == node_id)
        if status is not None:
            conditions.append(Job.status == status)

        count_stmt = select(func.count()).select_from(Job)
        stmt = select(Job)
        for condition in conditions:
            count_stmt = count_stmt.where(condition)
            stmt = stmt.where(condition)

        total = int(self.db.scalar(count_stmt) or 0)
        stmt = stmt.order_by(Job.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), total

    # ---------------------------------------------------------------- 创建
    def create_job(
        self,
        *,
        project_id: str,
        job_type: str,
        node_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> Job:
        if job_type not in VALID_JOB_TYPES:
            raise ValidationError(
                f"不支持的任务类型：{job_type}", details={"allowed": list(VALID_JOB_TYPES)}
            )
        with unit_of_work(self.db):
            job = Job(
                project_id=project_id,
                node_id=node_id,
                job_type=job_type,
                status=STATUS_PENDING,
                progress=0.0,
                payload=dict(payload or {}),
                result={},
            )
            self.db.add(job)
            self.db.flush()
        self.db.refresh(job)
        return job

    # ---------------------------------------------------------------- 状态流转
    def mark_running(self, job_id: str) -> Job:
        """把任务置为运行中；已终结（含已取消）的任务不会被覆盖。"""
        job = self.get_job(job_id)
        if job.status in TERMINAL_STATUSES:
            # 已被取消或结束：保持原状态，交由调用方判断是否继续执行
            return job
        with unit_of_work(self.db):
            job.status = STATUS_RUNNING
            job.progress = max(job.progress, 0.05)
            job.started_at = _utcnow()
            job.error_message = None
            self.db.flush()
        self.db.refresh(job)
        return job

    def update_progress(self, job_id: str, progress: float, message: str | None = None) -> Job:
        """更新进度（0-100），可选写入阶段性说明。"""
        job = self.get_job(job_id)
        clamped = max(0.0, min(float(progress), 100.0))
        with unit_of_work(self.db):
            job.progress = clamped
            if message:
                result = dict(job.result or {})
                result["stage"] = message
                job.result = result
            self.db.flush()
        return job

    def mark_success(self, job_id: str, result: dict[str, Any] | None = None) -> Job:
        job = self.get_job(job_id)
        with unit_of_work(self.db):
            job.status = STATUS_SUCCESS
            job.progress = 100.0
            job.result = dict(result or {})
            job.finished_at = _utcnow()
            job.error_message = None
            self.db.flush()
        self.db.refresh(job)
        return job

    def mark_failed(self, job_id: str, error_message: str) -> Job:
        job = self.get_job(job_id)
        with unit_of_work(self.db):
            job.status = STATUS_FAILED
            job.error_message = error_message[:2000]
            job.finished_at = _utcnow()
            self.db.flush()
        self.db.refresh(job)
        return job

    def mark_cancelled(self, job_id: str, reason: str = "用户取消") -> Job:
        job = self.get_job(job_id)
        with unit_of_work(self.db):
            job.status = STATUS_CANCELLED
            job.error_message = reason
            job.finished_at = _utcnow()
            self.db.flush()
        self.db.refresh(job)
        return job

    def request_cancel(self, job_id: str) -> Job:
        """标记取消意图；已终结的任务不可取消。"""
        job = self.get_job(job_id)
        if job.status in TERMINAL_STATUSES:
            raise ConflictError(
                f"任务已结束（{job.status}），无法取消", details={"status": job.status}
            )
        with unit_of_work(self.db):
            job.status = STATUS_CANCELLED
            job.error_message = "用户取消"
            job.finished_at = _utcnow()
            self.db.flush()
        self.db.refresh(job)
        return job

    # ---------------------------------------------------------------- 工具
    def is_cancelled(self, job_id: str) -> bool:
        """供后台线程轮询取消状态。"""
        job = self.db.get(Job, job_id)
        return job is not None and job.status == STATUS_CANCELLED

    def active_job_for_node(self, node_id: str) -> Job | None:
        """该节点是否已有运行中的任务（用于防重复提交）。"""
        return self.db.scalar(
            select(Job)
            .where(
                Job.node_id == node_id,
                Job.status.in_([STATUS_PENDING, STATUS_RUNNING]),
            )
            .order_by(Job.created_at.desc())
            .limit(1)
        )


__all__ = [
    "JOB_EXPAND_PROMPTS",
    "JOB_EXPAND_SCRIPT",
    "JOB_EXPORT",
    "JOB_NODE_RUN",
    "JOB_NODE_RUN_DOWNSTREAM",
    "STATUS_CANCELLED",
    "STATUS_FAILED",
    "STATUS_PENDING",
    "STATUS_RUNNING",
    "STATUS_SUCCESS",
    "TERMINAL_STATUSES",
    "JobService",
]
