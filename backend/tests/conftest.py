"""pytest 全局配置与共享 fixture。

**重要**：本文件在导入任何 `app.*` 模块之前先设置环境变量，
确保测试使用独立的临时 SQLite 数据库与临时上传目录，
不会触碰本地开发数据库（backend/.env 中的配置）。
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

_TMP_ROOT = Path(tempfile.mkdtemp(prefix="shortdram_tests_"))
_TMP_DB = (_TMP_ROOT / "test.db").as_posix()
_TMP_UPLOADS = (_TMP_ROOT / "uploads").as_posix()

os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"
os.environ["UPLOAD_DIR"] = _TMP_UPLOADS
os.environ["SECRET_KEY"] = "unit-test-secret-key-do-not-use-in-prod"
os.environ["APP_ENV"] = "test"
os.environ["LOG_LEVEL"] = "WARNING"

import pytest  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.engine.runner import InlineJobRunner, set_runner  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.models import Base  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def inline_job_runner() -> Iterator[None]:
    """测试默认同步执行 Job，避免后台线程与测试会话争抢 SQLite 写锁。

    `tests/test_job_service.py` 中验证线程池行为的用例会自行创建 `JobRunner`。
    """
    runner = InlineJobRunner()
    set_runner(runner)
    yield
    set_runner(None)
    runner.shutdown()


@pytest.fixture(scope="session", autouse=True)
def prepared_database() -> Iterator[None]:
    """会话级：建表 / 结束后清库并删除临时目录。"""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def db_session() -> Iterator[Session]:
    """每个测试独立的数据库会话（测试结束回滚未提交变更）。"""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture(autouse=True)
def clean_database(prepared_database: None) -> Iterator[None]:  # noqa: ARG001
    """每个测试开始前清空全部表，保证测试间互不干扰。"""
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def client() -> Iterator[TestClient]:
    """FastAPI 测试客户端。"""
    with TestClient(fastapi_app) as test_client:
        yield test_client


@pytest.fixture
def tmp_uploads() -> Path:
    """临时上传目录。"""
    path = _TMP_ROOT / "uploads_fixture"
    path.mkdir(parents=True, exist_ok=True)
    return path
