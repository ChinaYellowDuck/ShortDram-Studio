"""节点执行 API：run / run-downstream / expand-script。

两种执行模式：
- `wait=false`（默认）：创建 Job → 投递线程池 → 立刻返回 job_id，前端轮询进度；
- `wait=true`：同步直跑（便于测试与脚本化场景），直接返回执行结果。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.config import settings
from app.engine.runner import get_runner
from app.schemas.job import (
    ExpandPromptsRequest,
    ExpandScriptRequest,
    JobCreateResponse,
    JobRead,
    NodeRunRequest,
    RunDownstreamRequest,
)
from app.services.exceptions import ConflictError
from app.services.job_service import (
    JOB_EXPAND_PROMPTS,
    JOB_EXPAND_SCRIPT,
    JOB_NODE_RUN,
    JOB_NODE_RUN_DOWNSTREAM,
    JobService,
)
from app.services.node_run_service import NodeRunService

router = APIRouter(prefix="/projects/{project_id}", tags=["node-run"])


def _poll_url(job_id: str) -> str:
    return f"{settings.api_v1_prefix}/jobs/{job_id}"


def _job_response(job) -> JobCreateResponse:  # noqa: ANN001
    payload = JobRead.model_validate(job).model_dump()
    payload["poll_url"] = _poll_url(job.id)
    return JobCreateResponse(**payload)


def _guard_duplicate(db: Session, node_id: str) -> None:
    """同一节点已有运行中的任务时拒绝重复提交。"""
    active = JobService(db).active_job_for_node(node_id)
    if active is not None:
        raise ConflictError(
            "该节点已有运行中的任务，请等待完成或先取消",
            details={"job_id": active.id, "status": active.status},
        )


# ---------------------------------------------------------------- 单节点运行


@router.post(
    "/nodes/{node_id}/run",
    response_model=JobCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="运行单个节点（异步任务）",
)
def run_node(
    project_id: str,
    node_id: str,
    payload: NodeRunRequest | None = None,
    db: Session = Depends(get_session),
) -> JobCreateResponse:
    options = payload or NodeRunRequest()
    service = NodeRunService(db)

    # 校验节点存在且类型可执行（提前失败，避免创建无效 Job）
    node = service.canvas.get_node(project_id, node_id)
    service._executor_for(node)  # noqa: SLF001  —— 复用同一校验口径

    if options.wait:
        result = service.run_node(project_id, node_id)
        db.commit()
        job = JobService(db).create_job(
            project_id=project_id,
            job_type=JOB_NODE_RUN,
            node_id=node_id,
            payload={"wait": True},
        )
        job = JobService(db).mark_success(job.id, result)
        return _job_response(job)

    _guard_duplicate(db, node_id)
    job = JobService(db).create_job(
        project_id=project_id,
        job_type=JOB_NODE_RUN,
        node_id=node_id,
        payload={"node_id": node_id},
    )
    # 关键：先把 Job 落库并释放请求会话的事务，再投递后台任务。
    # 否则后台线程（或测试中的 inline runner）会与未提交的请求事务争抢
    # SQLite 写锁，触发 "database is locked"。
    db.commit()
    job_id = job.id

    def handler(  # noqa: ANN202
        job_id: str,
        job_payload: dict[str, Any],
        report: Any,
        is_cancelled: Any,
        session: Any,
    ) -> dict[str, Any]:
        # 复用 runner 提供的工作会话：避免同线程内多 Session 争抢写锁
        run_service = NodeRunService(session)
        return run_service.run_node(
            project_id,
            job_payload["node_id"],
            report=report,
            is_cancelled=is_cancelled,
        )

    get_runner().submit(job_id, handler)
    # 后台任务可能已在此刻改写了 Job（inline 模式尤其如此），重新读取最新状态
    db.expire_all()
    return _job_response(JobService(db).get_job(job_id))


# ---------------------------------------------------------------- 局部重算


@router.post(
    "/nodes/{node_id}/run-downstream",
    response_model=JobCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="从该节点按拓扑序局部重算下游",
)
def run_downstream(
    project_id: str,
    node_id: str,
    payload: RunDownstreamRequest | None = None,
    db: Session = Depends(get_session),
) -> JobCreateResponse:
    options = payload or RunDownstreamRequest()
    service = NodeRunService(db)
    service.canvas.get_node(project_id, node_id)

    if options.wait:
        result = service.run_downstream(
            project_id, node_id, include_self=options.include_self
        )
        db.commit()
        job = JobService(db).create_job(
            project_id=project_id,
            job_type=JOB_NODE_RUN_DOWNSTREAM,
            node_id=node_id,
            payload={"include_self": options.include_self},
        )
        job = JobService(db).mark_success(job.id, result)
        return _job_response(job)

    job = JobService(db).create_job(
        project_id=project_id,
        job_type=JOB_NODE_RUN_DOWNSTREAM,
        node_id=node_id,
        payload={"node_id": node_id, "include_self": options.include_self},
    )
    # 同 run：先提交事务释放锁，再投递后台任务
    db.commit()
    job_id = job.id

    def handler(  # noqa: ANN202
        job_id: str,
        job_payload: dict[str, Any],
        report: Any,
        is_cancelled: Any,
        session: Any,
    ) -> dict[str, Any]:
        run_service = NodeRunService(session)
        return run_service.run_downstream(
            project_id,
            job_payload["node_id"],
            include_self=bool(job_payload.get("include_self", True)),
            report=report,
            is_cancelled=is_cancelled,
        )

    get_runner().submit(job_id, handler)
    db.expire_all()
    return _job_response(JobService(db).get_job(job_id))


# ---------------------------------------------------------------- 脚本展开


@router.post(
    "/nodes/{node_id}/expand-script",
    response_model=JobCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="把脚本节点的分镜一键铺成下游 Image + Video + Audio 节点",
)
def expand_script(
    project_id: str,
    node_id: str,
    payload: ExpandScriptRequest | None = None,
    db: Session = Depends(get_session),
) -> JobCreateResponse:
    options = payload or ExpandScriptRequest()
    service = NodeRunService(db)

    result = service.expand_script(
        project_id,
        node_id,
        create_video=options.create_video,
        create_audio=options.create_audio,
        title_prefix=options.title_prefix,
    )
    db.commit()

    job = JobService(db).create_job(
        project_id=project_id,
        job_type=JOB_EXPAND_SCRIPT,
        node_id=node_id,
        payload={
            "create_video": options.create_video,
            "create_audio": options.create_audio,
        },
    )
    job = JobService(db).mark_success(job.id, result)
    return _job_response(job)


# ---------------------------------------------------------------- 提示词展开


@router.post(
    "/canvas/nodes/{node_id}/expand-prompts",
    response_model=JobCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="把文本节点提炼的人物/资产提示词一键铺成 Image 节点（v1.1-2）",
)
def expand_prompts(
    project_id: str,
    node_id: str,
    payload: ExpandPromptsRequest | None = None,
    db: Session = Depends(get_session),
) -> JobCreateResponse:
    """把 `config.extracted_items` 铺成 ImageNode；可选同步创建资产库草稿。"""
    options = payload or ExpandPromptsRequest()
    service = NodeRunService(db)

    result = service.expand_prompts(
        project_id,
        node_id,
        register_assets=options.register_assets,
    )
    db.commit()

    job = JobService(db).create_job(
        project_id=project_id,
        job_type=JOB_EXPAND_PROMPTS,
        node_id=node_id,
        payload={"register_assets": options.register_assets},
    )
    job = JobService(db).mark_success(job.id, result)
    return _job_response(job)


__all__ = ["router"]
