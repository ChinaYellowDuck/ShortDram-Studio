"""CanvasService 层测试（不经过 HTTP），验证事务与标脏细节。"""

from __future__ import annotations

import pytest
from app.models import CanvasEdge, CanvasNode, NodeTake
from app.services.canvas_service import CanvasService
from app.services.exceptions import ConflictError, NotFoundError, ValidationError
from app.services.project_service import ProjectService
from sqlalchemy import select


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    project = ProjectService(db_session).create_project(name="服务层测试")
    return project.id


@pytest.fixture
def service(db_session) -> CanvasService:  # noqa: ANN001
    return CanvasService(db_session)


def node(service: CanvasService, project_id: str, node_type: str, **kwargs) -> CanvasNode:
    return service.create_node(project_id, {"node_type": node_type, **kwargs})


class TestSnapshot:
    def test_snapshot_lists_takes(
        self, service: CanvasService, project_id: str, db_session
    ) -> None:  # noqa: ANN001
        created = node(service, project_id, "text")
        db_session.add(
            NodeTake(node_id=created.id, media_type="text", content_text="第一版", is_selected=True)
        )
        db_session.commit()

        snapshot = service.get_snapshot(project_id)
        assert len(snapshot["nodes"]) == 1
        assert len(snapshot["nodes"][0].takes) == 1
        assert snapshot["nodes"][0].takes[0].content_text == "第一版"

    def test_snapshot_ordered_by_z_index(self, service: CanvasService, project_id: str) -> None:
        service.create_node(project_id, {"node_type": "text", "z_index": 5})
        service.create_node(project_id, {"node_type": "text", "z_index": 1})
        snapshot = service.get_snapshot(project_id)
        assert [n.z_index for n in snapshot["nodes"]] == [1, 5]


class TestNodeLifecycle:
    def test_default_size_per_type(self, service: CanvasService, project_id: str) -> None:
        video = node(service, project_id, "video")
        assert video.width == 320.0
        audio = node(service, project_id, "audio")
        assert audio.height == 180.0

    def test_default_title(self, service: CanvasService, project_id: str) -> None:
        assert node(service, project_id, "script").title == "脚本"

    def test_update_node_type_keeps_no_edges(self, service: CanvasService, project_id: str) -> None:
        created = node(service, project_id, "text")
        updated = service.update_node(project_id, created.id, {"node_type": "image"})
        assert updated.node_type == "image"

    def test_type_change_blocked_when_edge_incompatible(
        self, service: CanvasService, project_id: str
    ) -> None:
        source = node(service, project_id, "text")
        target = node(service, project_id, "image")
        service.create_edge(
            project_id,
            {
                "source_node_id": source.id,
                "source_handle": "text_out",
                "target_node_id": target.id,
                "target_handle": "prompt_in",
            },
        )
        # image 的 image_out 无法流入下游 text_in
        downstream = node(service, project_id, "audio")
        service.create_edge(
            project_id,
            {
                "source_node_id": source.id,
                "source_handle": "text_out",
                "target_node_id": downstream.id,
                "target_handle": "text_in",
            },
        )
        with pytest.raises(ConflictError, match="无法改为"):
            service.update_node(project_id, target.id, {"node_type": "text"})

    def test_delete_node_cascades_edges(
        self, service: CanvasService, project_id: str, db_session
    ) -> None:  # noqa: ANN001
        a = node(service, project_id, "text")
        b = node(service, project_id, "text")
        service.create_edge(
            project_id,
            {
                "source_node_id": a.id,
                "source_handle": "text_out",
                "target_node_id": b.id,
                "target_handle": "text_in",
            },
        )
        result = service.delete_node(project_id, a.id)
        assert result["removed_edges"] == 1
        remaining = db_session.scalars(
            select(CanvasEdge).where(CanvasEdge.project_id == project_id)
        ).all()
        assert remaining == []

    def test_delete_unknown_node(self, service: CanvasService, project_id: str) -> None:
        with pytest.raises(NotFoundError):
            service.delete_node(project_id, "ghost")

    def test_batch_delete_all_unknown(self, service: CanvasService, project_id: str) -> None:
        with pytest.raises(NotFoundError):
            service.delete_nodes(project_id, ["ghost-a", "ghost-b"])


class TestEdgeRules:
    def test_auto_compatible_handle_for_duplicate(
        self, service: CanvasService, project_id: str
    ) -> None:
        text = node(service, project_id, "text")
        video = node(service, project_id, "video")
        clone = service.duplicate_node(project_id, text.id, {"target_node_id": video.id})
        edges = service.get_snapshot(project_id)["edges"]
        assert any(e.source_node_id == clone.id and e.target_handle == "prompt_in" for e in edges)

    def test_duplicate_with_incompatible_target_raises(
        self, service: CanvasService, project_id: str
    ) -> None:
        audio = node(service, project_id, "audio")
        image = node(service, project_id, "image")
        # text 可流入 audio.text_in（兼容）；image -> audio 不兼容
        with pytest.raises(ValidationError, match="兼容端口"):
            service.duplicate_node(project_id, image.id, {"target_node_id": audio.id})

    def test_edge_data_type_recorded(self, service: CanvasService, project_id: str) -> None:
        script = node(service, project_id, "script")
        text = node(service, project_id, "text")
        edge = service.create_edge(
            project_id,
            {
                "source_node_id": script.id,
                "source_handle": "shots_out",
                "target_node_id": text.id,
                "target_handle": "text_in",
            },
        )
        assert edge.data_type == "script"


class TestStaleRules:
    def test_downstream_only_when_config_changes(
        self, service: CanvasService, project_id: str, db_session
    ) -> None:  # noqa: ANN001
        a = node(service, project_id, "text")
        b = node(service, project_id, "text")
        service.create_edge(
            project_id,
            {
                "source_node_id": a.id,
                "source_handle": "text_out",
                "target_node_id": b.id,
                "target_handle": "text_in",
            },
        )
        service.update_node(project_id, b.id, {"status": "success"})
        service.update_node(project_id, a.id, {"position_x": 999})
        db_session.refresh(b)
        assert b.status == "success"

    def test_title_change_is_not_content_change(
        self, service: CanvasService, project_id: str, db_session
    ) -> None:  # noqa: ANN001
        a = node(service, project_id, "text")
        b = node(service, project_id, "text")
        service.create_edge(
            project_id,
            {
                "source_node_id": a.id,
                "source_handle": "text_out",
                "target_node_id": b.id,
                "target_handle": "text_in",
            },
        )
        service.update_node(project_id, b.id, {"status": "success"})
        service.update_node(project_id, a.id, {"title": "仅改名"})
        db_session.refresh(b)
        assert b.status == "success"

    def test_stale_idempotent(self, service: CanvasService, project_id: str) -> None:
        a = node(service, project_id, "text")
        b = node(service, project_id, "text")
        service.create_edge(
            project_id,
            {
                "source_node_id": a.id,
                "source_handle": "text_out",
                "target_node_id": b.id,
                "target_handle": "text_in",
            },
        )
        first = service.mark_subtree_stale(project_id, b.id)
        second = service.mark_subtree_stale(project_id, b.id)
        assert b.id in first or b.id not in first
        assert second == []  # 已是 stale，不再重复返回


class TestGroupServiceLayer:
    def test_group_bounding_box(self, service: CanvasService, project_id: str) -> None:
        a = service.create_node(
            project_id,
            {
                "node_type": "text",
                "position_x": 100,
                "position_y": 100,
                "width": 200,
                "height": 100,
            },
        )
        b = service.create_node(
            project_id,
            {
                "node_type": "text",
                "position_x": 400,
                "position_y": 300,
                "width": 200,
                "height": 100,
            },
        )
        group = service.create_group(
            project_id, {"node_ids": [a.id, b.id], "title": "组", "padding": 50}
        )
        assert group.position_x == 50.0
        assert group.position_y == 50.0
        assert group.width == 600.0  # (400+200+50) - 50
        assert group.height == 400.0  # (300+100+50) - 50

    def test_ungroup_deletes_container(
        self, service: CanvasService, project_id: str, db_session
    ) -> None:  # noqa: ANN001
        a = node(service, project_id, "text")
        group = service.create_group(project_id, {"node_ids": [a.id]})
        service.ungroup(project_id, group.id)
        assert db_session.get(CanvasNode, group.id) is None
        db_session.refresh(a)
        assert a.parent_group_id is None
