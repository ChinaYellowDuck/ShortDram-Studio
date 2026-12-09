"""领域异常体系。

Service/Engine 层只抛 `DomainError` 子类，绝不直接 `raise HTTPException`；
由 `app/main.py` 的全局处理器统一转换为 HTTP 响应。
"""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """领域异常基类。"""

    http_status: int = 400
    code: str = "domain_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.details: dict[str, Any] = details or {}

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            payload["details"] = self.details
        return payload

    def __str__(self) -> str:
        return self.message


class NotFoundError(DomainError):
    """资源不存在。"""

    http_status = 404
    code = "not_found"


class ValidationError(DomainError):
    """入参或业务规则校验失败。"""

    http_status = 422
    code = "validation_error"


class ConflictError(DomainError):
    """资源冲突（重名、状态非法等）。"""

    http_status = 409
    code = "conflict"


class UpstreamError(DomainError):
    """上游供应商调用失败。"""

    http_status = 502
    code = "upstream_error"


__all__ = [
    "ConflictError",
    "DomainError",
    "NotFoundError",
    "UpstreamError",
    "ValidationError",
]
