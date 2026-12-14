"""数据库引擎与会话管理（SQLAlchemy 2.x 同步 Session）。"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from loguru import logger
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


def _prepare_sqlite_temp_dir() -> None:
    """把 SQLite 的临时文件目录指向一个**保证可写**的本地路径。

    背景（Windows 踩坑记录）：
    SQLite 在执行「批量 DELETE / UPDATE 且涉及外键级联」时，会把受影响的
    行先写进临时表（temp store）。若 `TMP`/`TEMP` 指向不可写目录或 Windows
    短路径（如 `C:\\Users\\YINGFA~1.SON\\...`），SQLite 会报
    `sqlite3.OperationalError: unable to open database file`——而单条删除
    不需要临时表，所以表现为「有的删得掉、有的删不掉」。

    这里显式创建一个工作区内的临时目录并设为 SQLite 的临时存储位置，
    避免依赖宿主环境变量的正确性。
    """
    candidates = [
        Path(tempfile.gettempdir()) / "shortdram-sqlite",
        Path(__file__).resolve().parent.parent / ".sqlite-tmp",
    ]
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write-probe"
            probe.write_bytes(b"ok")
            probe.unlink()
            os.environ["SQLITE_TMPDIR"] = str(candidate)
            os.environ["TMP"] = str(candidate)
            os.environ["TEMP"] = str(candidate)
            tempfile.tempdir = str(candidate)
            logger.debug("SQLite 临时目录：{}", candidate)
            return
        except OSError:
            continue
    logger.warning("未能设置可写的 SQLite 临时目录，若出现写入异常请检查 TMP 权限")


def _create_engine() -> Engine:
    """按配置创建 Engine，SQLite 场景下补充必要连接参数。"""
    url = settings.database_url
    if settings.is_sqlite:
        _prepare_sqlite_temp_dir()
        # SQLite 需要 check_same_thread=False 才能配合 FastAPI 线程池
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):  # noqa: ANN001
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            # WAL 让「读不阻塞写」，busy_timeout 让并发写等待而非立刻报
            # "database is locked"（后台 Job 线程与请求会话会并发写库）
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=15000")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

        return engine

    return create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=20, future=True)


engine: Engine = _create_engine()

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：请求级数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """非请求上下文（后台任务/脚本）使用的会话作用域。"""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db() -> None:
    """按模型元数据建表（开发/测试快捷方式，正式环境用 Alembic 迁移）。"""
    from app.models import Base  # noqa: PLC0415  —— 延迟导入避免循环依赖

    Base.metadata.create_all(bind=engine)
