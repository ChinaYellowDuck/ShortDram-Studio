"""项目 API 路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.schemas.common import MessageResponse, PageMeta, PageResponse
from app.schemas.project import ProjectCreate, ProjectListItem, ProjectRead, ProjectUpdate, Viewport
from app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


def _to_list_item(service: ProjectService, project) -> ProjectListItem:  # noqa: ANN001
    item = ProjectListItem.model_validate(project)
    stats = service.stats_for(project.id)
    return item.model_copy(update=stats)


@router.get("", response_model=PageResponse[ProjectListItem], summary="项目列表")
def list_projects(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_session),
) -> PageResponse[ProjectListItem]:
    service = ProjectService(db)
    projects, total = service.list_projects(limit=limit, offset=offset)
    return PageResponse[ProjectListItem](
        items=[_to_list_item(service, p) for p in projects],
        meta=PageMeta(total=total, limit=limit, offset=offset),
    )


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    summary="新建项目",
)
def create_project(payload: ProjectCreate, db: Session = Depends(get_session)) -> ProjectRead:
    service = ProjectService(db)
    project = service.create_project(
        name=payload.name,
        description=payload.description,
        cover_url=payload.cover_url,
        viewport=payload.viewport.model_dump() if payload.viewport else None,
    )
    return ProjectRead.model_validate(project)


@router.get("/{project_id}", response_model=ProjectRead, summary="项目详情")
def get_project(project_id: str, db: Session = Depends(get_session)) -> ProjectRead:
    return ProjectRead.model_validate(ProjectService(db).get_project(project_id))


@router.patch("/{project_id}", response_model=ProjectRead, summary="更新项目")
def update_project(
    project_id: str, payload: ProjectUpdate, db: Session = Depends(get_session)
) -> ProjectRead:
    service = ProjectService(db)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "viewport" in changes and isinstance(changes["viewport"], dict):
        changes["viewport"] = Viewport.model_validate(changes["viewport"]).model_dump()
    project = service.update_project(project_id, changes)
    return ProjectRead.model_validate(project)


@router.put("/{project_id}/viewport", response_model=ProjectRead, summary="保存画布视口")
def update_viewport(
    project_id: str, payload: Viewport, db: Session = Depends(get_session)
) -> ProjectRead:
    project = ProjectService(db).update_viewport(project_id, payload.model_dump())
    return ProjectRead.model_validate(project)


@router.delete("/{project_id}", response_model=MessageResponse, summary="删除项目")
def delete_project(project_id: str, db: Session = Depends(get_session)) -> MessageResponse:
    ProjectService(db).delete_project(project_id)
    return MessageResponse(message="项目已删除")


@router.head("/{project_id}", include_in_schema=False)
def project_exists(project_id: str, db: Session = Depends(get_session)) -> Response:
    ProjectService(db).get_project(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
