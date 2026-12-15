"""工作流模板测试：保存/应用/内置模板/新建项目/删除保护。"""

from __future__ import annotations

import pytest
from app.engine import dag
from app.services.canvas_service import CanvasService
from app.services.exceptions import NotFoundError, ValidationError
from app.services.project_service import ProjectService
from app.services.workflow_template_service import (
    BUILTIN_NAMES,
    BUILTIN_TEMPLATE_SPECS,
    WorkflowTemplateService,
)


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="模板测试").id


@pytest.fixture
def service(db_session) -> WorkflowTemplateService:  # noqa: ANN001
    return WorkflowTemplateService(db_session)


@pytest.fixture
def canvas(db_session) -> CanvasService:  # noqa: ANN001
    return CanvasService(db_session)


def build_sample_graph(canvas: CanvasService, project_id: str) -> dict[str, str]:
    """建一个 文本 → 图片 → 视频 的小图。"""
    text = canvas.create_node(
        project_id, {"node_type": "text", "title": "故事", "config": {"text": "开场"}}
    )
    image = canvas.create_node(project_id, {"node_type": "image", "title": "角色"})
    video = canvas.create_node(project_id, {"node_type": "video", "title": "镜头"})
    canvas.create_edge(
        project_id,
        {
            "source_node_id": text.id,
            "source_handle": "text_out",
            "target_node_id": image.id,
            "target_handle": "prompt_in",
        },
    )
    canvas.create_edge(
        project_id,
        {
            "source_node_id": image.id,
            "source_handle": "image_out",
            "target_node_id": video.id,
            "target_handle": "first_frame",
        },
    )
    return {"text": text.id, "image": image.id, "video": video.id}


# ================================================================ 内置模板


class TestBuiltinTemplates:
    def test_creates_three_builtin(self, service: WorkflowTemplateService) -> None:
        created = service.ensure_builtin_templates()
        assert created == len(BUILTIN_NAMES) == 3
        names = {t.name for t in service.list_templates()}
        assert set(BUILTIN_NAMES) <= names
        assert "小说改编短剧全流程" in names

    def test_is_idempotent(self, service: WorkflowTemplateService) -> None:
        service.ensure_builtin_templates()
        again = service.ensure_builtin_templates()
        assert again == 0
        builtin_count = len([t for t in service.list_templates() if t.is_builtin])
        assert builtin_count == 3

    def test_builtin_snapshots_are_valid(self) -> None:
        """内置模板的连线索引必须合法、端口兼容、且无环。"""
        for spec in BUILTIN_TEMPLATE_SPECS:
            snapshot = spec["graph_snapshot"]
            nodes = snapshot["nodes"]
            edges = snapshot["edges"]

            node_types = {str(i): n["node_type"] for i, n in enumerate(nodes)}
            assert len(nodes) > 0

            specs = [
                dag.EdgeSpec(str(e["source_index"]), e["source_handle"],
                             str(e["target_index"]), e["target_handle"])
                for e in edges
            ]
            # 逐条校验端口类型（用累进方式，模拟真实建边顺序）
            existing: list[dag.EdgeSpec] = []
            for edge in specs:
                dag.validate_connection(node_types, edge, existing)
                existing.append(edge)

            dag.assert_acyclic(list(node_types), specs)

    def test_builtin_cannot_be_deleted(self, service: WorkflowTemplateService) -> None:
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.is_builtin)
        with pytest.raises(ValidationError, match="内置模板不可删除"):
            service.delete_template(template.id)

    def test_character_template_counts(self, service: WorkflowTemplateService) -> None:
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "角色三视图定妆流")
        nodes, edges = service.snapshot_counts(template)
        assert nodes == 4
        assert edges == 4

    def test_storyboard_template_counts(self, service: WorkflowTemplateService) -> None:
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "四镜头短剧分镜生视频流")
        nodes, edges = service.snapshot_counts(template)
        assert nodes == 10  # 文本 + 脚本 + 4×(图片+视频)
        assert edges == 9



# ================================================================ 保存模板


class TestSaveTemplate:
    def test_save_whole_canvas(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        build_sample_graph(canvas, project_id)
        template = service.save_from_canvas(
            project_id, name="我的流程", source="canvas", category="custom"
        )
        nodes, edges = service.snapshot_counts(template)
        assert nodes == 3
        assert edges == 2

    def test_save_selected_nodes(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        ids = build_sample_graph(canvas, project_id)
        template = service.save_from_canvas(
            project_id,
            name="子集",
            source="nodes",
            node_ids=[ids["text"], ids["image"]],
        )
        nodes, edges = service.snapshot_counts(template)
        assert nodes == 2
        assert edges == 1  # 只有 text->image 在子集内

    def test_save_group(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        ids = build_sample_graph(canvas, project_id)
        group = canvas.create_group(
            project_id, {"node_ids": [ids["text"], ids["image"]], "title": "组"}
        )
        template = service.save_from_canvas(
            project_id, name="分组模板", source="group", group_id=group.id
        )
        nodes, _ = service.snapshot_counts(template)
        assert nodes == 2

    def test_save_empty_group_rejected(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        group = canvas.create_node(project_id, {"node_type": "group"})
        with pytest.raises(ValidationError, match="没有节点"):
            service.save_from_canvas(project_id, name="空组", source="group", group_id=group.id)

    def test_save_empty_canvas_rejected(
        self,
        service: WorkflowTemplateService,
        project_id,
    ) -> None:  # noqa: ANN001
        with pytest.raises(ValidationError, match="画布为空"):
            service.save_from_canvas(project_id, name="空画布", source="canvas")

    def test_group_id_required(
        self,
        service: WorkflowTemplateService,
        project_id,
    ) -> None:  # noqa: ANN001
        with pytest.raises(ValidationError, match="group_id"):
            service.save_from_canvas(project_id, name="x", source="group")

    def test_node_ids_required(
        self,
        service: WorkflowTemplateService,
        project_id,
    ) -> None:  # noqa: ANN001
        with pytest.raises(ValidationError, match="node_ids"):
            service.save_from_canvas(project_id, name="x", source="nodes")

    def test_coordinates_normalized_to_origin(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        canvas.create_node(project_id, {"node_type": "text", "position_x": 500, "position_y": 700})
        canvas.create_node(project_id, {"node_type": "image", "position_x": 900, "position_y": 700})
        template = service.save_from_canvas(project_id, name="归一化", source="canvas")
        positions = [(n["position_x"], n["position_y"]) for n in template.graph_snapshot["nodes"]]
        assert min(x for x, _ in positions) == 0
        assert min(y for _, y in positions) == 0

    def test_edges_use_indices_not_ids(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        ids = build_sample_graph(canvas, project_id)
        template = service.save_from_canvas(project_id, name="索引化", source="canvas")
        for edge in template.graph_snapshot["edges"]:
            assert isinstance(edge["source_index"], int)
            assert isinstance(edge["target_index"], int)
            assert edge["source_index"] < len(template.graph_snapshot["nodes"])
        # 原始 ID 不应出现在快照里
        raw = str(template.graph_snapshot)
        for node_id in ids.values():
            assert node_id not in raw

    def test_delete_custom_template(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        build_sample_graph(canvas, project_id)
        template = service.save_from_canvas(project_id, name="可删", source="canvas")
        service.delete_template(template.id)
        with pytest.raises(NotFoundError):
            service.get_template(template.id)

    def test_list_filter_by_category(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        build_sample_graph(canvas, project_id)
        service.save_from_canvas(project_id, name="角色", source="canvas", category="character")
        service.save_from_canvas(project_id, name="自定义", source="canvas", category="custom")
        rows = service.list_templates(category="character")
        assert all(t.category == "character" for t in rows)
        assert any(t.name == "角色" for t in rows)


# ================================================================ 应用模板


class TestApplyTemplate:
    def test_apply_builtin_to_empty_canvas(
        self,
        service: WorkflowTemplateService,
        project_id,
        db_session,
    ) -> None:  # noqa: ANN001
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "角色三视图定妆流")
        result = service.apply_to_canvas(project_id, template.id)

        assert result["node_count"] == 4
        assert result["edge_count"] == 4
        assert result["errors"] == []

    def test_applied_graph_is_valid_dag(
        self,
        service: WorkflowTemplateService,
        project_id,
        db_session,
    ) -> None:  # noqa: ANN001
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "四镜头短剧分镜生视频流")
        result = service.apply_to_canvas(project_id, template.id)
        assert result["errors"] == []

        canvas = CanvasService(db_session)
        snapshot = canvas.get_snapshot(project_id)
        node_ids = [n.id for n in snapshot["nodes"]]
        specs = [
            dag.EdgeSpec(e.source_node_id, e.source_handle, e.target_node_id, e.target_handle)
            for e in snapshot["edges"]
        ]
        assert set(dag.topological_sort(node_ids, specs)) == set(node_ids)

    def test_apply_offsets_existing_content(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        canvas.create_node(
            project_id,
            {"node_type": "text", "position_x": 0, "position_y": 0, "width": 300},
        )
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "角色三视图定妆流")
        service.apply_to_canvas(project_id, template.id)

        snapshot = canvas.get_snapshot(project_id)
        assert len(snapshot["nodes"]) == 5
        # 新节点应在已有内容右侧，不重叠
        new_nodes = [n for n in snapshot["nodes"] if n.title != "文本"]
        assert all(n.position_x >= 300 for n in new_nodes)

    def test_explicit_offset_honored(
        self,
        service: WorkflowTemplateService,
        project_id,
        db_session,
    ) -> None:  # noqa: ANN001
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "角色三视图定妆流")
        service.apply_to_canvas(project_id, template.id, offset_x=1000, offset_y=500)

        snapshot = CanvasService(db_session).get_snapshot(project_id)
        assert min(n.position_x for n in snapshot["nodes"]) == 1000
        assert min(n.position_y for n in snapshot["nodes"]) == 500

    def test_apply_custom_template_roundtrip(
        self,
        service: WorkflowTemplateService,
        canvas,
        project_id,
    ) -> None:  # noqa: ANN001
        build_sample_graph(canvas, project_id)
        template = service.save_from_canvas(project_id, name="往返", source="canvas")

        new_project = ProjectService(canvas.db).create_project(name="目标画布")
        result = service.apply_to_canvas(new_project.id, template.id)
        assert result["node_count"] == 3
        assert result["edge_count"] == 2
        assert result["errors"] == []

    def test_unknown_template_404(
        self,
        service: WorkflowTemplateService,
        project_id,
    ) -> None:  # noqa: ANN001
        with pytest.raises(NotFoundError):
            service.apply_to_canvas(project_id, "ghost")


# ================================================================ 新建项目


class TestInstantiateTemplate:
    def test_creates_project_with_nodes(
        self,
        service: WorkflowTemplateService,
        db_session,
    ) -> None:  # noqa: ANN001
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "四镜头短剧分镜生视频流")
        result = service.instantiate_new_project(template.id, project_name="新短剧项目")

        assert result["project_name"] == "新短剧项目"
        assert result["node_count"] == 10
        assert result["edge_count"] == 9

        snapshot = CanvasService(db_session).get_snapshot(result["project_id"])
        assert len(snapshot["nodes"]) == 10

    def test_defaults_to_template_name(self, service: WorkflowTemplateService) -> None:
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "角色三视图定妆流")
        result = service.instantiate_new_project(template.id)
        assert result["project_name"] == "角色三视图定妆流"

    def test_new_project_is_listed(
        self,
        service: WorkflowTemplateService,
        db_session,
    ) -> None:  # noqa: ANN001
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "角色三视图定妆流")
        result = service.instantiate_new_project(template.id, project_name="列表可见")
        projects, _ = ProjectService(db_session).list_projects()
        assert any(p.id == result["project_id"] for p in projects)
