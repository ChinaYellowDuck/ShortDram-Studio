"""UnitOfWork 事务边界与 DomainError 测试。"""

from __future__ import annotations

import pytest
from app.models import Project
from app.services.exceptions import (
    ConflictError,
    DomainError,
    NotFoundError,
    UpstreamError,
    ValidationError,
)
from app.services.unit_of_work import UnitOfWork, unit_of_work
from sqlalchemy import select


class TestUnitOfWorkCommit:
    def test_commit_on_success(self, db_session) -> None:  # noqa: ANN001
        with unit_of_work(db_session) as uow:
            db_session.add(Project(name="提交项目", viewport={}, settings={}))
            uow.flush()
            project_id = uow.db.scalars(select(Project)).one().id
        assert db_session.get(Project, project_id) is not None
        assert uow.committed is True

    def test_rollback_on_exception(self, db_session) -> None:  # noqa: ANN001
        with pytest.raises(RuntimeError), unit_of_work(db_session):
            db_session.add(Project(name="回滚项目", viewport={}, settings={}))
            db_session.flush()
            raise RuntimeError("boom")
        assert db_session.scalars(select(Project)).all() == []

    def test_rollback_on_domain_error(self, db_session) -> None:  # noqa: ANN001
        with pytest.raises(ValidationError), unit_of_work(db_session):
            db_session.add(Project(name="领域异常项目", viewport={}, settings={}))
            db_session.flush()
            raise ValidationError("非法参数")
        assert db_session.scalars(select(Project)).all() == []

    def test_context_returns_uow(self, db_session) -> None:  # noqa: ANN001
        with unit_of_work(db_session) as uow:
            assert isinstance(uow, UnitOfWork)
            assert uow.db is db_session
            assert uow.committed is False

    def test_explicit_rollback(self, db_session) -> None:  # noqa: ANN001
        uow = UnitOfWork(db_session)
        db_session.add(Project(name="手动回滚", viewport={}, settings={}))
        db_session.flush()
        uow.rollback()
        assert db_session.scalars(select(Project)).all() == []


class TestDomainErrorHierarchy:
    @pytest.mark.parametrize(
        ("error_cls", "status", "code"),
        [
            (NotFoundError, 404, "not_found"),
            (ValidationError, 422, "validation_error"),
            (ConflictError, 409, "conflict"),
            (UpstreamError, 502, "upstream_error"),
        ],
    )
    def test_status_and_code(self, error_cls, status: int, code: str) -> None:  # noqa: ANN001
        error = error_cls("出错了")
        assert isinstance(error, DomainError)
        assert error.http_status == status
        assert error.code == code
        assert error.to_dict()["message"] == "出错了"

    def test_details_included(self) -> None:
        error = ValidationError("坏参数", details={"field": "name"})
        assert error.to_dict()["details"] == {"field": "name"}

    def test_custom_code_override(self) -> None:
        error = DomainError("x", code="custom_code")
        assert error.to_dict()["code"] == "custom_code"

    def test_str_is_message(self) -> None:
        assert str(NotFoundError("资源不存在")) == "资源不存在"
