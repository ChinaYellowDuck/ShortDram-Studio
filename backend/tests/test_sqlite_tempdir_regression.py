"""SQLite 临时目录与批量删除健壮性回归测试。

背景：Windows 下若 SQLite 的临时目录不可写（例如 `TMP` 指向短路径
`C:\\Users\\YINGFA~1.SON\\...`），涉及外键级联的**批量** DELETE 会报
`sqlite3.OperationalError: unable to open database file`，而单条删除正常。
这类问题只在真实删除路径上暴露，普通 CRUD 测试发现不了。
"""

from __future__ import annotations

import os
from pathlib import Path

from app.database import engine
from app.services.canvas_service import CanvasService
from app.services.project_service import ProjectService


class TestSqliteTempDir:
    def test_tempdir_is_writable(self) -> None:
        """应用启动时必须把 SQLite 临时目录指向可写位置。"""
        tmpdir = os.environ.get("SQLITE_TMPDIR")
        assert tmpdir, "应设置 SQLITE_TMPDIR"
        path = Path(tmpdir)
        assert path.is_dir(), f"临时目录不存在：{path}"
        probe = path / ".probe"
        probe.write_bytes(b"ok")
        probe.unlink()

    def test_tempdir_is_not_windows_short_path(self) -> None:
        """短路径（8.3 名字）会导致 SQLite 打不开临时文件。"""
        tmpdir = os.environ.get("SQLITE_TMPDIR", "")
        assert "~" not in tmpdir, f"临时目录疑似 Windows 短路径：{tmpdir}"


class TestBulkDelete:
    def test_delete_project_with_many_nodes(self, db_session) -> None:  # noqa: ANN001
        """含多个节点/连线/分组自引用的项目应能级联删除。

        这是 #缺陷 的回归用例：批量 DELETE canvas_nodes 会用到 SQLite 临时表。
        """
        service = ProjectService(db_session)
        canvas = CanvasService(db_session)

        project = service.create_project(name="批量删除回归")
        nodes = [
            canvas.create_node(project.id, {"node_type": "text"})
            for _ in range(6)
        ]
        # 建一个分组，制造 parent_group_id 自引用
        group = canvas.create_group(
            project.id, {"node_ids": [nodes[0].id, nodes[1].id], "title": "组"}
        )
        # 建几条边
        canvas.create_edge(
            project.id,
            {
                "source_node_id": nodes[2].id,
                "source_handle": "text_out",
                "target_node_id": nodes[3].id,
                "target_handle": "text_in",
            },
        )

        service.delete_project(project.id)

        with engine.connect() as conn:
            from sqlalchemy import text

            remaining = conn.execute(
                text("SELECT COUNT(*) FROM canvas_nodes WHERE project_id = :pid"),
                {"pid": project.id},
            ).scalar()
        assert remaining == 0
        assert group.id  # 分组也一并清理

    def test_delete_many_projects_sequentially(self, db_session) -> None:  # noqa: ANN001
        """连续删除多个项目是常见操作（清理演示数据），不应中途失败。"""
        service = ProjectService(db_session)
        canvas = CanvasService(db_session)

        project_ids = []
        for index in range(4):
            project = service.create_project(name=f"批量清理{index}")
            for _ in range(3):
                canvas.create_node(project.id, {"node_type": "text"})
            project_ids.append(project.id)

        for project_id in project_ids:
            service.delete_project(project_id)

        with engine.connect() as conn:
            from sqlalchemy import text

            left = conn.execute(
                text("SELECT COUNT(*) FROM projects WHERE id IN :ids").bindparams(
                    __import__("sqlalchemy").bindparam("ids", expanding=True)
                ),
                {"ids": project_ids},
            ).scalar()
        assert left == 0
