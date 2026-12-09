"""Unit of Work：统一事务边界。

用法：

    with unit_of_work(db) as uow:
        project = uow.project.create(...)
        uow.node.create(...)
    # 退出时统一 commit；异常自动 rollback

子方法内部只 `flush()`，事务提交由 `unit_of_work` 顶层控制，
避免多步写入出现「半提交」。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from loguru import logger
from sqlalchemy.orm import Session

from app.services.exceptions import DomainError


class UnitOfWork:
    """持有 Session 的事务上下文，`commit()`/`rollback()` 由上下文管理器调度。"""

    def __init__(self, db: Session) -> None:
        self.db = db
        self._committed = False

    # ---- 生命周期 ----
    def flush(self) -> None:
        """把当前变更刷入事务（不提交），便于拿到自增/默认值。"""
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()
        self._committed = True

    def rollback(self) -> None:
        self.db.rollback()

    @property
    def committed(self) -> bool:
        return self._committed

    def __enter__(self) -> UnitOfWork:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:  # noqa: ANN001
        if exc_type is None:
            self.commit()
            return False
        self.rollback()
        if isinstance(exc, DomainError):
            logger.info("UnitOfWork 回滚（领域异常）：{}", exc.message)
        else:
            logger.exception("UnitOfWork 回滚（未预期异常）：{}", exc)
        return False


@contextmanager
def unit_of_work(db: Session) -> Iterator[UnitOfWork]:
    """事务上下文管理器。"""
    uow = UnitOfWork(db)
    with uow:
        yield uow


__all__ = ["UnitOfWork", "unit_of_work"]
