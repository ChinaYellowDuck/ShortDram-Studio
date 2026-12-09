"""schemas 包：Pydantic v2 请求/响应模型（按领域拆分）。"""

from app.schemas.common import (
    ErrorResponse,
    HealthResponse,
    MessageResponse,
    ORMModel,
    PageMeta,
    PageResponse,
)

__all__ = [
    "ErrorResponse",
    "HealthResponse",
    "MessageResponse",
    "ORMModel",
    "PageMeta",
    "PageResponse",
]
