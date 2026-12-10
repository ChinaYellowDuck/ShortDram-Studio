"""AI 导演副驾 API。

双入口设计：
- 人类：前端右侧「AI 导演」Tab 输入自然语言 → 本接口；
- Agent/Skill：外部 Agent 可直接 `GET /copilot/skills` 发现 Skill 目录，
  再按同样的 schema 调用画布操作。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.schemas.copilot import (
    CopilotChatRequest,
    CopilotChatResponse,
    CopilotPlan,
    CopilotSkillSchema,
    CopilotSkillsResponse,
)
from app.services.copilot_service import CopilotService
from app.services.copilot_skills import SKILL_SCHEMAS, CopilotSkillService

router = APIRouter(prefix="/projects/{project_id}/copilot", tags=["copilot"])


@router.get("/skills", response_model=CopilotSkillsResponse, summary="AI 导演可用 Skill 目录")
def list_skills(project_id: str) -> CopilotSkillsResponse:  # noqa: ARG001  —— 路径保留项目维度
    return CopilotSkillsResponse(
        skills=[
            CopilotSkillSchema(
                name=schema["name"],
                description=schema["description"],
                parameters=schema.get("parameters", {}),
            )
            for schema in SKILL_SCHEMAS.values()
        ]
    )


@router.get("/board", summary="读取画布结构快照（inspect_board）")
def inspect_board(project_id: str, db: Session = Depends(get_session)) -> dict:
    return CopilotSkillService(db).inspect_board(project_id)


@router.post("/chat", response_model=CopilotChatResponse, summary="AI 导演：自然语言 → 画布操作")
def chat(
    project_id: str,
    payload: CopilotChatRequest,
    db: Session = Depends(get_session),
) -> CopilotChatResponse:
    """规划并执行画布操作；`dry_run=true` 时仅返回计划。"""
    service = CopilotService(db)
    result = service.chat(project_id, payload.instruction, dry_run=payload.dry_run)

    plan = result.get("plan")
    return CopilotChatResponse(
        summary=result.get("summary", ""),
        executed=result.get("executed", []),
        errors=result.get("errors", []),
        node_count=result.get("node_count", 0),
        edge_count=result.get("edge_count", 0),
        created_node_ids=result.get("created_node_ids", []),
        plan=CopilotPlan.model_validate(plan) if plan else None,
        dry_run=bool(result.get("dry_run", False)),
    )


__all__ = ["router"]
