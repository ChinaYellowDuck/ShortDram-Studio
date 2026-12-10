"""工作流模板 API。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.schemas.common import MessageResponse
from app.schemas.template import (
    TemplateApplyRequest,
    TemplateApplyResponse,
    TemplateCreateRequest,
    TemplateInstantiateRequest,
    TemplateInstantiateResponse,
    TemplateRead,
    TemplateSummary,
)
from app.services.workflow_template_service import WorkflowTemplateService

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=list[TemplateSummary], summary="模板列表")
def list_templates(
    category: str | None = Query(default=None, description="character/storyboard/custom"),
    keyword: str | None = Query(default=None),
    db: Session = Depends(get_session),
) -> list[TemplateSummary]:
    service = WorkflowTemplateService(db)
    templates = service.list_templates(category=category, keyword=keyword)
    items: list[TemplateSummary] = []
    for template in templates:
        node_count, edge_count = service.snapshot_counts(template)
        summary = TemplateSummary.model_validate(template)
        items.append(
            summary.model_copy(update={"node_count": node_count, "edge_count": edge_count})
        )
    return items


@router.get("/{template_id}", response_model=TemplateRead, summary="模板详情（含图快照）")
def get_template(template_id: str, db: Session = Depends(get_session)) -> TemplateRead:
    service = WorkflowTemplateService(db)
    service.ensure_builtin_templates()
    return TemplateRead.model_validate(service.get_template(template_id))


@router.post(
    "/from-project/{project_id}",
    response_model=TemplateRead,
    status_code=status.HTTP_201_CREATED,
    summary="从画布/分组保存为模板",
)
def save_template(
    project_id: str, payload: TemplateCreateRequest, db: Session = Depends(get_session)
) -> TemplateRead:
    template = WorkflowTemplateService(db).save_from_canvas(
        project_id,
        name=payload.name,
        description=payload.description,
        category=payload.category,
        source=payload.source,
        group_id=payload.group_id,
        node_ids=payload.node_ids,
        include_edges=payload.include_edges,
    )
    return TemplateRead.model_validate(template)


@router.post(
    "/{template_id}/apply/{project_id}",
    response_model=TemplateApplyResponse,
    summary="把模板应用到当前画布",
)
def apply_template(
    template_id: str,
    project_id: str,
    payload: TemplateApplyRequest | None = None,
    db: Session = Depends(get_session),
) -> TemplateApplyResponse:
    options = payload or TemplateApplyRequest()
    result = WorkflowTemplateService(db).apply_to_canvas(
        project_id, template_id, offset_x=options.offset_x, offset_y=options.offset_y
    )
    return TemplateApplyResponse(**result)


@router.post(
    "/{template_id}/instantiate",
    response_model=TemplateInstantiateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="用模板新建项目",
)
def instantiate_template(
    template_id: str,
    payload: TemplateInstantiateRequest | None = None,
    db: Session = Depends(get_session),
) -> TemplateInstantiateResponse:
    options = payload or TemplateInstantiateRequest()
    result = WorkflowTemplateService(db).instantiate_new_project(
        template_id,
        project_name=options.project_name,
        offset_x=options.offset_x,
        offset_y=options.offset_y,
    )
    return TemplateInstantiateResponse(**result)


@router.delete("/{template_id}", response_model=MessageResponse, summary="删除模板")
def delete_template(template_id: str, db: Session = Depends(get_session)) -> MessageResponse:
    WorkflowTemplateService(db).delete_template(template_id)
    return MessageResponse(message="模板已删除")


__all__ = ["router"]
