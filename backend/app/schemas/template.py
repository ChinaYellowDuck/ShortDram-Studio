"""工作流模板 Schema。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel

TemplateCategory = Literal["character", "storyboard", "custom"]

SaveSourceLiteral = Literal["group", "canvas", "nodes"]


class TemplateNodeSpec(BaseModel):
    """模板内的节点（相对坐标，应用时按偏移重新定位）。"""

    node_type: str
    title: str = ""
    position_x: float = 0.0
    position_y: float = 0.0
    config: dict[str, Any] = Field(default_factory=dict)


class TemplateEdgeSpec(BaseModel):
    """模板内的连线（用模板内索引引用节点，避免 ID 依赖）。"""

    source_index: int = Field(ge=0)
    source_handle: str
    target_index: int = Field(ge=0)
    target_handle: str


class TemplateCreateRequest(BaseModel):
    """从画布保存模板。"""

    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    category: TemplateCategory = "custom"
    source: SaveSourceLiteral = Field(
        default="group", description="group=保存该分组内节点；canvas=整张画布；nodes=指定节点"
    )
    group_id: str | None = Field(default=None, description="source=group 时必填")
    node_ids: list[str] = Field(default_factory=list, description="source=nodes 时必填")
    include_edges: bool = True

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("模板名称不能为空")
        return cleaned


class TemplateRead(ORMModel):
    """模板详情。"""

    id: str
    name: str
    description: str | None = None
    category: str
    graph_snapshot: dict[str, Any] = Field(default_factory=dict)
    cover_url: str | None = None
    is_builtin: bool
    created_at: datetime
    updated_at: datetime


class TemplateSummary(ORMModel):
    """模板列表项（不含完整图快照，减少传输体积）。"""

    id: str
    name: str
    description: str | None = None
    category: str
    cover_url: str | None = None
    is_builtin: bool
    node_count: int = 0
    edge_count: int = 0
    created_at: datetime


class TemplateApplyRequest(BaseModel):
    """把模板应用到画布。"""

    offset_x: float = Field(default=0.0)
    offset_y: float = Field(default=0.0)


class TemplateApplyResponse(BaseModel):
    """应用结果。"""

    template_id: str
    template_name: str
    node_count: int = 0
    edge_count: int = 0
    created_node_ids: list[str] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)


class TemplateInstantiateRequest(TemplateApplyRequest):
    """从模板新建项目。"""

    project_name: str = Field(default="", max_length=200)


class TemplateInstantiateResponse(BaseModel):
    """新建项目结果。"""

    project_id: str
    project_name: str
    node_count: int = 0
    edge_count: int = 0
