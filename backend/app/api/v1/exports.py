"""成片导出 API：候选素材、MP4 导出、剪映草稿导出。

两种执行模式（与 M3/M4 一致）：
- 默认异步：创建 `export` 类 Job，投递线程池，立即返回 job_id，前端轮询；
- `wait=true`：同步直跑并直接返回导出结果（便于脚本化与测试）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.v1.node_run import _guard_duplicate, _job_response  # noqa: PLC2701
from app.config import settings
from app.engine.runner import get_runner
from app.schemas.export import (
    ExportCandidatesResponse,
    ExportJianyingRequest,
    ExportJianyingResult,
    ExportMp4Request,
    ExportMp4Result,
)
from app.services.export_orchestrator import ExportOrchestrator
from app.services.job_service import JOB_EXPORT, JobService

router = APIRouter(prefix="/projects/{project_id}/exports", tags=["exports"])


# ---------------------------------------------------------------- 候选素材


@router.get(
    "/candidates",
    response_model=ExportCandidatesResponse,
    summary="列出画布中可导出的视频/音频素材",
)
def list_candidates(
    project_id: str, db: Session = Depends(get_session)
) -> ExportCandidatesResponse:
    return ExportCandidatesResponse(
        **ExportOrchestrator(db).collect_candidates(project_id)
    )


# ---------------------------------------------------------------- MP4


@router.post(
    "/mp4",
    response_model=None,
    status_code=status.HTTP_202_ACCEPTED,
    summary="导出成片 MP4（异步 Job）",
)
def export_mp4(
    project_id: str,
    payload: ExportMp4Request,
    wait: bool = Query(default=False, description="true 时同步执行并直接返回结果"),
    db: Session = Depends(get_session),
) -> Any:
    orchestrator = ExportOrchestrator(db)
    kwargs = {
        "video_node_ids": payload.video_node_ids,
        "audio_node_ids": payload.audio_node_ids,
        "aspect_ratio": payload.aspect_ratio,
        "burn_subtitles": payload.burn_subtitles,
        "subtitles": (
            [item.model_dump() for item in payload.subtitles]
            if payload.subtitles
            else None
        ),
        "filename": payload.filename,
    }

    if wait:
        result = orchestrator.build_mp4(project_id, **kwargs)
        db.commit()
        job = JobService(db).create_job(
            project_id=project_id, job_type=JOB_EXPORT, payload={"format": "mp4"}
        )
        JobService(db).mark_success(job.id, result)
        return ExportMp4Result(**result)

    _guard_duplicate(db, payload.video_node_ids[0])
    job = JobService(db).create_job(
        project_id=project_id,
        job_type=JOB_EXPORT,
        node_id=payload.video_node_ids[0],
        payload={"format": "mp4", "video_node_ids": payload.video_node_ids},
    )
    db.commit()
    job_id = job.id

    def handler(
        job_id: str, job_payload: dict[str, Any], report: Any, is_cancelled: Any, session: Any
    ) -> dict[str, Any]:
        report(10, "准备工作目录")
        service = ExportOrchestrator(session)
        report(30, "拼接与编码视频")
        result = service.build_mp4(project_id, **kwargs)
        report(95, "写入下载文件")
        return result

    get_runner().submit(job_id, handler)
    db.expire_all()
    return _job_response(JobService(db).get_job(job_id))


@router.post(
    "/mp4/sync",
    response_model=ExportMp4Result,
    summary="同步导出成片 MP4（脚本/调试用）",
)
def export_mp4_sync(
    project_id: str, payload: ExportMp4Request, db: Session = Depends(get_session)
) -> ExportMp4Result:
    result = ExportOrchestrator(db).build_mp4(
        project_id,
        video_node_ids=payload.video_node_ids,
        audio_node_ids=payload.audio_node_ids,
        aspect_ratio=payload.aspect_ratio,
        burn_subtitles=payload.burn_subtitles,
        subtitles=(
            [item.model_dump() for item in payload.subtitles]
            if payload.subtitles
            else None
        ),
        filename=payload.filename,
    )
    db.commit()
    return ExportMp4Result(**result)


# ---------------------------------------------------------------- 剪映草稿


@router.post(
    "/jianying",
    response_model=ExportJianyingResult,
    status_code=status.HTTP_201_CREATED,
    summary="导出剪映草稿 ZIP",
)
def export_jianying(
    project_id: str, payload: ExportJianyingRequest, db: Session = Depends(get_session)
) -> ExportJianyingResult:
    result = ExportOrchestrator(db).build_draft(
        project_id,
        video_node_ids=payload.video_node_ids,
        audio_node_ids=payload.audio_node_ids,
        aspect_ratio=payload.aspect_ratio,
        draft_name=payload.draft_name,
        burn_subtitles=payload.burn_subtitles,
        filename=payload.filename,
    )
    db.commit()
    return ExportJianyingResult(**result)


@router.get("/download-url", summary="拼接媒体下载绝对地址（供前端展示）")
def download_url(project_id: str, path: str = Query(...)) -> dict[str, str]:  # noqa: ARG001
    """把 `/media/...` 相对地址转为可点击的完整 URL。"""
    if not path.startswith(settings.media_url_prefix):
        path = f"{settings.media_url_prefix}/{path.lstrip('/')}"
    return {"url": path}


__all__ = ["router"]
