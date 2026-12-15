"""Job 相关 Schema。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from app.schemas.common import ORMModel

JobStatusLiteral = Literal["pending", "running", "success", "failed", "cancelled"]
JobTypeLiteral = Literal[
    "node_run", "node_run_downstream", "expand_script", "expand_prompts"
]


class JobRead(ORMModel):
    """Job 状态详情（前端轮询用）。"""

    id: str
    project_id: str
    node_id: str | None = None
    job_type: str
    status: str
    progress: float
    error_message: str | None = None
    payload: dict[str, Any] = {}
    result: dict[str, Any] = {}
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class JobCreateResponse(JobRead):
    """创建 Job 的响应（附带轮询地址）。"""

    poll_url: str = ""


class NodeRunRequest(ORMModel):
    """单节点运行入参。"""

    wait: bool = False


class RunDownstreamRequest(ORMModel):
    """局部重算入参。"""

    include_self: bool = True
    wait: bool = False


class ExpandScriptRequest(ORMModel):
    """脚本一键展开入参。"""

    create_video: bool = True
    create_audio: bool = True
    title_prefix: str = "镜头"


class ExpandPromptsRequest(ORMModel):
    """提示词一键展开入参（v1.1-2）。"""

    register_assets: bool = False


class NodeRunResult(ORMModel):
    """同步执行（wait=true）时直接返回的执行结果。"""

    node_id: str
    status: str
    progress: float
    result: dict[str, Any] = {}
    error_message: str | None = None
