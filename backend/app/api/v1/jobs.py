"""Job 查询与取消 API。

轮询方式：前端拿到 `job_id` 后按固定间隔 `GET /api/v1/jobs/{job_id}`，
读取 `status` 与 `progress`；`cancelled` 后不再重试。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.config import settings
from app.engine.runner import get_runner
from app.schemas.common import MessageResponse, PageMeta, PageResponse
from app.schemas.job import JobRead
from app.services.job_service import TERMINAL_STATUSES, JobService

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _poll_url(job_id: str) -> str:
    return f"{settings.api_v1_prefix}/jobs/{job_id}"


@router.get("", response_model=PageResponse[JobRead], summary="任务列表")
def list_jobs(
    project_id: str | None = Query(default=None),
    node_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_session),
) -> PageResponse[JobRead]:
    jobs, total = JobService(db).list_jobs(
        project_id=project_id,
        node_id=node_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    return PageResponse[JobRead](
        items=[JobRead.model_validate(job) for job in jobs],
        meta=PageMeta(total=total, limit=limit, offset=offset),
    )


@router.get("/{job_id}", response_model=JobRead, summary="查询任务状态（轮询）")
def get_job(job_id: str, db: Session = Depends(get_session)) -> JobRead:
    return JobRead.model_validate(JobService(db).get_job(job_id))


@router.post("/{job_id}/cancel", response_model=JobRead, summary="取消任务")
def cancel_job(job_id: str, db: Session = Depends(get_session)) -> JobRead:
    """标记取消；后台线程在下一步前检查该标记并提前结束。"""
    job = JobService(db).request_cancel(job_id)
    get_runner().cancel(job_id)  # 若尚未开始执行，直接取消 Future
    return JobRead.model_validate(job)


@router.delete("/{job_id}", response_model=MessageResponse, summary="删除已结束的任务记录")
def delete_job(job_id: str, db: Session = Depends(get_session)) -> MessageResponse:
    service = JobService(db)
    job = service.get_job(job_id)
    if job.status not in TERMINAL_STATUSES:
        # 运行中的任务不允许直接删除，避免状态错乱
        service.request_cancel(job_id)
    service.db.delete(job)
    service.db.commit()
    return MessageResponse(message="任务记录已删除")


__all__ = ["router"]
