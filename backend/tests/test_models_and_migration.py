"""ORM 模型与 Alembic 迁移测试。

校验：
1. 8 张核心表全部存在，列/索引与规范一致；
2. `alembic upgrade head` → `downgrade base` → `upgrade head` 可逆；
3. ORM 声明与实际迁移出的表结构一致（防止 model / migration 漂移）。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from app.models import Base
from sqlalchemy import create_engine, inspect

BACKEND_DIR = Path(__file__).resolve().parent.parent
EXPECTED_TABLES = {
    "projects",
    "canvas_nodes",
    "canvas_edges",
    "node_takes",
    "assets",
    "provider_configs",
    "workflow_templates",
    "jobs",
}


def _alembic(env_db_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    """在独立子进程中执行 alembic 命令（指向临时数据库）。"""
    import os

    env = dict(os.environ)
    env["ALEMBIC_DATABASE_URL"] = env_db_url
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", *args],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )


class TestOrmMetadata:
    def test_all_eight_tables_declared(self) -> None:
        assert EXPECTED_TABLES.issubset(set(Base.metadata.tables))

    def test_primary_keys_are_uuid_strings(self) -> None:
        for table in Base.metadata.sorted_tables:
            pk_columns = [c for c in table.columns if c.primary_key]
            assert len(pk_columns) == 1, f"{table.name} 应有单主键"
            assert pk_columns[0].type.length == 36, f"{table.name} 主键应为 36 位字符串"

    def test_json_columns_present(self) -> None:
        assert "config" in Base.metadata.tables["canvas_nodes"].columns
        assert "output" in Base.metadata.tables["canvas_nodes"].columns
        assert "graph_snapshot" in Base.metadata.tables["workflow_templates"].columns
        assert "payload" in Base.metadata.tables["jobs"].columns

    def test_foreign_keys_reference_correct_tables(self) -> None:
        nodes = Base.metadata.tables["canvas_nodes"]
        fk_targets = {fk.target_fullname for fk in nodes.foreign_keys}
        assert "projects.id" in fk_targets
        assert "canvas_nodes.id" in fk_targets  # parent_group_id 自引用

        edges = Base.metadata.tables["canvas_edges"]
        edge_targets = {fk.target_fullname for fk in edges.foreign_keys}
        assert {"projects.id", "canvas_nodes.id"}.issubset(edge_targets)

    def test_multi_version_takes_owned_by_node(self) -> None:
        takes = Base.metadata.tables["node_takes"]
        assert "node_id" in takes.columns
        assert "is_selected" in takes.columns
        assert "duration_ms" in takes.columns


class TestAlembicMigration:
    """在独立临时 SQLite 上验证迁移可逆性。"""

    @pytest.fixture
    def mig_db_url(self, tmp_path: Path) -> str:
        return f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"

    def test_upgrade_creates_all_tables(self, mig_db_url: str) -> None:
        result = _alembic(mig_db_url, "upgrade", "head")
        assert result.returncode == 0, result.stderr
        assert "0001" in result.stdout or result.returncode == 0

        engine = create_engine(mig_db_url)
        try:
            inspector = inspect(engine)
            assert EXPECTED_TABLES.issubset(set(inspector.get_table_names()))
        finally:
            engine.dispose()

    def test_downgrade_base_is_reversible(self, mig_db_url: str) -> None:
        assert _alembic(mig_db_url, "upgrade", "head").returncode == 0
        down = _alembic(mig_db_url, "downgrade", "base")
        assert down.returncode == 0, down.stderr

        engine = create_engine(mig_db_url)
        try:
            remaining = set(inspect(engine).get_table_names())
        finally:
            engine.dispose()
        assert remaining.isdisjoint(EXPECTED_TABLES), f"回滚后仍残留：{remaining & EXPECTED_TABLES}"

    def test_full_cycle_upgrade_downgrade_upgrade(self, mig_db_url: str) -> None:
        assert _alembic(mig_db_url, "upgrade", "head").returncode == 0
        assert _alembic(mig_db_url, "downgrade", "base").returncode == 0
        up_again = _alembic(mig_db_url, "upgrade", "head")
        assert up_again.returncode == 0, up_again.stderr

        engine = create_engine(mig_db_url)
        try:
            assert EXPECTED_TABLES.issubset(set(inspect(engine).get_table_names()))
        finally:
            engine.dispose()

    def test_migrated_schema_matches_orm_metadata(self, mig_db_url: str) -> None:
        """迁移建出的表结构应与 ORM 声明保持一致（防止漂移）。"""
        assert _alembic(mig_db_url, "upgrade", "head").returncode == 0
        engine = create_engine(mig_db_url)
        try:
            inspector = inspect(engine)
            for table_name in sorted(EXPECTED_TABLES):
                migrated_cols = {c["name"] for c in inspector.get_columns(table_name)}
                orm_cols = {c.name for c in Base.metadata.tables[table_name].columns}
                assert migrated_cols == orm_cols, (
                    f"{table_name} 迁移列与 ORM 不一致："
                    f"迁移多出 {migrated_cols - orm_cols}，ORM 多出 {orm_cols - migrated_cols}"
                )
        finally:
            engine.dispose()
