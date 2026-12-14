"""画布 API 路由：快照、视口、节点、连线、打组。

约定：同步 DB 一律使用普通 `def`（FastAPI 自动放入线程池），
不阻塞 asyncio 事件循环。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.schemas.canvas import (
    CanvasEdgeCreate,
    CanvasEdgeRead,
    CanvasNodeCreate,
    CanvasNodeRead,
    CanvasNodeUpdate,
    CanvasSnapshot,
    CreateNodeFromAssetRequest,
    GroupCreateRequest,
    GroupUngroupRequest,
    NodeBatchDeleteRequest,
    NodeCopyRequest,
    NodesMoveRequest,
)
from app.schemas.common import MessageResponse
from app.schemas.project import ProjectRead, Viewport
from app.services.asset_instantiation_service import AssetInstantiationService
from app.services.canvas_service import CanvasService
from app.services.project_service import ProjectService

router = APIRouter(prefix="/projects/{project_id}", tags=["canvas"])


def _node_read(node) -> CanvasNodeRead:  # noqa: ANN001
    return CanvasNodeRead.model_validate(node)


# ------------------------------------------------------------------ 快照 / 视口


@router.get("/canvas", response_model=CanvasSnapshot, summary="读取整张画布（节点+连线+Takes）")
def get_canvas(project_id: str, db: Session = Depends(get_session)) -> CanvasSnapshot:
    return CanvasSnapshot.model_validate(CanvasService(db).get_snapshot(project_id))


@router.put("/viewport", response_model=ProjectRead, summary="保存画布视口")
def update_viewport(
    project_id: str, payload: Viewport, db: Session = Depends(get_session)
) -> ProjectRead:
    project = ProjectService(db).update_viewport(project_id, payload.model_dump())
    return ProjectRead.model_validate(project)


# ------------------------------------------------------------------ 节点


@router.post(
    "/nodes",
    response_model=CanvasNodeRead,
    status_code=status.HTTP_201_CREATED,
    summary="新建节点",
)
def create_node(
    project_id: str, payload: CanvasNodeCreate, db: Session = Depends(get_session)
) -> CanvasNodeRead:
    node = CanvasService(db).create_node(project_id, payload.model_dump())
    return _node_read(node)


@router.post(
    "/canvas/nodes/from-asset",
    response_model=CanvasNodeRead,
    status_code=status.HTTP_201_CREATED,
    summary="从资产库实例化画布节点（已就绪，含初始 Take）",
)
def create_node_from_asset(
    project_id: str,
    payload: CreateNodeFromAssetRequest,
    db: Session = Depends(get_session),
) -> CanvasNodeRead:
    """把资产直接落成 success 状态的画布节点。

    节点自带选中的初始 Take，下游执行器与导出无需二次运行即可读取；
    仅允许本项目资产或全局资产。
    """
    result = AssetInstantiationService(db).create_from_asset(
        project_id,
        payload.asset_id,
        position_x=payload.position_x,
        position_y=payload.position_y,
        title=payload.title,
    )
    return _node_read(result.node)


@router.patch("/nodes/{node_id}", response_model=CanvasNodeRead, summary="更新节点")
def update_node(
    project_id: str,
    node_id: str,
    payload: CanvasNodeUpdate,
    db: Session = Depends(get_session),
) -> CanvasNodeRead:
    changes = payload.model_dump(exclude_unset=True)
    node = CanvasService(db).update_node(project_id, node_id, changes)
    return _node_read(node)


@router.put("/nodes/move", response_model=list[CanvasNodeRead], summary="批量移动节点")
def move_nodes(
    project_id: str, payload: NodesMoveRequest, db: Session = Depends(get_session)
) -> list[CanvasNodeRead]:
    positions = [p.model_dump() for p in payload.positions]
    nodes = CanvasService(db).move_nodes(project_id, positions)
    return [_node_read(node) for node in nodes]


@router.post(
    "/nodes/{node_id}/duplicate",
    response_model=CanvasNodeRead,
    status_code=status.HTTP_201_CREATED,
    summary="复制节点分支（裂变抽卡）",
)
def duplicate_node(
    project_id: str,
    node_id: str,
    payload: NodeCopyRequest | None = None,
    db: Session = Depends(get_session),
) -> CanvasNodeRead:
    options = payload.model_dump() if payload is not None else {"offset_x": 48.0, "offset_y": 48.0}
    clone = CanvasService(db).duplicate_node(project_id, node_id, options)
    return _node_read(clone)


@router.delete("/nodes/{node_id}", response_model=MessageResponse, summary="删除节点（级联清边）")
def delete_node(
    project_id: str, node_id: str, db: Session = Depends(get_session)
) -> MessageResponse:
    result = CanvasService(db).delete_node(project_id, node_id)
    return MessageResponse(
        message=f"节点已删除，级联清理 {result['removed_edges']} 条连线"
    )


@router.post("/nodes/batch-delete", response_model=MessageResponse, summary="批量删除节点")
def batch_delete_nodes(
    project_id: str, payload: NodeBatchDeleteRequest, db: Session = Depends(get_session)
) -> MessageResponse:
    result = CanvasService(db).delete_nodes(project_id, payload.node_ids)
    return MessageResponse(
        message=(
            f"已删除 {result['removed_nodes']} 个节点，"
            f"级联清理 {result['removed_edges']} 条连线"
        )
    )


# ------------------------------------------------------------------ 连线


@router.post(
    "/edges",
    response_model=CanvasEdgeRead,
    status_code=status.HTTP_201_CREATED,
    summary="新建连线（类型校验 + 环检测）",
)
def create_edge(
    project_id: str, payload: CanvasEdgeCreate, db: Session = Depends(get_session)
) -> CanvasEdgeRead:
    edge = CanvasService(db).create_edge(project_id, payload.model_dump())
    return CanvasEdgeRead.model_validate(edge)


@router.delete("/edges/{edge_id}", response_model=MessageResponse, summary="删除连线")
def delete_edge(
    project_id: str, edge_id: str, db: Session = Depends(get_session)
) -> MessageResponse:
    CanvasService(db).delete_edge(project_id, edge_id)
    return MessageResponse(message="连线已删除")


# ------------------------------------------------------------------ 打组


@router.post(
    "/groups",
    response_model=CanvasNodeRead,
    status_code=status.HTTP_201_CREATED,
    summary="打组（group 容器包裹子集）",
)
def create_group(
    project_id: str, payload: GroupCreateRequest, db: Session = Depends(get_session)
) -> CanvasNodeRead:
    group = CanvasService(db).create_group(project_id, payload.model_dump())
    return _node_read(group)


@router.post("/groups/{group_id}/ungroup", response_model=MessageResponse, summary="解组")
def ungroup(
    project_id: str,
    group_id: str,
    payload: GroupUngroupRequest | None = None,
    db: Session = Depends(get_session),
) -> MessageResponse:
    keep = payload.keep_group_node if payload is not None else False
    CanvasService(db).ungroup(project_id, group_id, keep_group_node=keep)
    return MessageResponse(message="已解组")
