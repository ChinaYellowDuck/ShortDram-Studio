"""画布 Schema：节点 / 连线 / 快照 / 操作入参。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel

NodeTypeLiteral = Literal["text", "image", "video", "audio", "script", "group"]
NodeStatusLiteral = Literal["idle", "running", "success", "error", "stale"]
MediaTypeLiteral = Literal["text", "image", "video", "audio", "script"]
DataTypeLiteral = Literal["text", "image", "video", "audio", "script"]


# ------------------------------------------------------------------ Takes


class NodeTakeRead(ORMModel):
    """节点生成产物（多版抽卡）。"""

    id: str
    node_id: str
    media_type: str
    content_text: str | None = None
    file_url: str | None = None
    thumbnail_url: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int | None = None
    is_selected: bool
    created_at: datetime


# ------------------------------------------------------------------ Node


class CanvasNodeCreate(BaseModel):
    """新建节点。"""

    node_type: NodeTypeLiteral
    title: str = Field(default="", max_length=200)
    position_x: float = 0.0
    position_y: float = 0.0
    width: float | None = None
    height: float | None = None
    parent_group_id: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    z_index: int = 0


class CreateNodeFromAssetRequest(BaseModel):
    """从资产库实例化画布节点（v1.1-1）。

    节点会以 `status="success"` + 初始选中 Take 的形式创建，
    下游执行器无需二次运行即可读取其参考图 / 音频。
    """

    asset_id: str = Field(min_length=1, description="资产 ID")
    position_x: float = 0.0
    position_y: float = 0.0
    title: str | None = Field(default=None, max_length=200, description="默认取资产名称")


class CanvasNodeUpdate(BaseModel):
    """局部更新节点（仅传需要的字段）。"""

    title: str | None = Field(default=None, max_length=200)
    node_type: NodeTypeLiteral | None = None
    position_x: float | None = None
    position_y: float | None = None
    width: float | None = None
    height: float | None = None
    parent_group_id: str | None = None
    config: dict[str, Any] | None = None
    output: dict[str, Any] | None = None
    status: NodeStatusLiteral | None = None
    error_message: str | None = None
    selected_take_id: str | None = None
    z_index: int | None = None
    locked: bool | None = None
    collapsed: bool | None = None


class CanvasNodeRead(ORMModel):
    """节点详情（含多版 Takes）。"""

    id: str
    project_id: str
    node_type: str
    title: str
    position_x: float
    position_y: float
    width: float | None = None
    height: float | None = None
    parent_group_id: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    status: str
    error_message: str | None = None
    selected_take_id: str | None = None
    z_index: int = 0
    locked: bool = False
    collapsed: bool = False
    created_at: datetime
    updated_at: datetime
    takes: list[NodeTakeRead] = Field(default_factory=list)


# ------------------------------------------------------------------ Edge


class CanvasEdgeCreate(BaseModel):
    """新建连线。"""

    source_node_id: str = Field(min_length=1)
    source_handle: str = Field(default="text_out", min_length=1, max_length=64)
    target_node_id: str = Field(min_length=1)
    target_handle: str = Field(default="text_in", min_length=1, max_length=64)


class CanvasEdgeRead(ORMModel):
    """连线详情。"""

    id: str
    project_id: str
    source_node_id: str
    source_handle: str
    target_node_id: str
    target_handle: str
    data_type: str
    created_at: datetime
    updated_at: datetime


# ------------------------------------------------------------------ 快照


class CanvasSnapshot(BaseModel):
    """整张画布（项目 + 节点 + 连线）。"""

    project_id: str
    project_name: str
    viewport: dict[str, Any] = Field(default_factory=dict)
    nodes: list[CanvasNodeRead] = Field(default_factory=list)
    edges: list[CanvasEdgeRead] = Field(default_factory=list)


# ------------------------------------------------------------------ 批量操作


class NodePosition(BaseModel):
    """单个节点的坐标。"""

    id: str
    position_x: float
    position_y: float


class NodesMoveRequest(BaseModel):
    """批量移动节点。"""

    positions: list[NodePosition] = Field(min_length=1)


class NodeBatchDeleteRequest(BaseModel):
    """批量删除节点。"""

    node_ids: list[str] = Field(min_length=1)


class NodeCopyRequest(BaseModel):
    """复制节点分支（裂变抽卡）。

    不指定 `target_edge` 时，新节点与副本复制原节点的全部入边。
    """

    offset_x: float = Field(default=48.0)
    offset_y: float = Field(default=48.0)
    target_node_id: str | None = Field(
        default=None, description="把副本作为该节点指定端口的入边来源"
    )
    target_handle: str | None = Field(
        default=None, description="目标端口；不传则按端口类型自动选择"
    )

    @model_validator(mode="after")
    def _check_paired(self) -> NodeCopyRequest:
        if (self.target_node_id is None) != (self.target_handle is None):
            raise ValueError("target_node_id 与 target_handle 必须同时提供或同时省略")
        return self


class GroupCreateRequest(BaseModel):
    """打组：用 group 容器节点包裹子集。"""

    node_ids: list[str] = Field(min_length=1)
    title: str = Field(default="新建分组", max_length=200)
    padding: float = Field(default=48.0, ge=0, le=400)


class GroupUngroupRequest(BaseModel):
    """解组：默认把 group 容器节点一并删除，子节点回到顶层。"""

    keep_group_node: bool = False
