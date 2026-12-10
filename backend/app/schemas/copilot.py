"""Copilot（AI 导演）Schema。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CopilotChatRequest(BaseModel):
    """自然语言指令。"""

    instruction: str = Field(min_length=1, max_length=4000, description="用户自然语言指令")
    dry_run: bool = Field(default=False, description="只生成计划，不落地到画布")


class CopilotSkillCall(BaseModel):
    """计划中的一步 Skill 调用。"""

    skill: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class CopilotPlan(BaseModel):
    """执行计划。"""

    summary: str = ""
    skills: list[CopilotSkillCall] = Field(default_factory=list)


class CopilotChatResponse(BaseModel):
    """执行结果。"""

    summary: str = ""
    executed: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    node_count: int = 0
    edge_count: int = 0
    created_node_ids: list[str] = Field(default_factory=list)
    plan: CopilotPlan | None = None
    dry_run: bool = False


class CopilotSkillSchema(BaseModel):
    """Skill 元数据（供前端展示与外部 Agent 发现）。"""

    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class CopilotSkillsResponse(BaseModel):
    """Skill 目录。"""

    skills: list[CopilotSkillSchema] = Field(default_factory=list)
