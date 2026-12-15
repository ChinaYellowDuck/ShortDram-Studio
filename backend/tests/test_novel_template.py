"""第 3 套内置模板「小说改编短剧全流程」测试（v1.1-2）。"""

from __future__ import annotations

import pytest
from app.services.workflow_template_service import WorkflowTemplateService


@pytest.fixture
def service(db_session) -> WorkflowTemplateService:  # noqa: ANN001
    return WorkflowTemplateService(db_session)


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    from app.services.project_service import ProjectService

    return ProjectService(db_session).create_project(name="小说模板测试").id


class TestNovelPipelineTemplate:
    def test_template_counts(self, service: WorkflowTemplateService) -> None:
        """5 节点 4 连线。"""
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "小说改编短剧全流程")
        nodes, edges = service.snapshot_counts(template)
        assert nodes == 5
        assert edges == 4

    def test_node_modes(self, service: WorkflowTemplateService) -> None:
        """模板内 TextNode 的 action 模式应覆盖原文/剧本/人物/资产，外加分镜脚本。"""
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "小说改编短剧全流程")
        snapshot = template.graph_snapshot
        actions = [
            (node.get("config") or {}).get("action")
            for node in snapshot["nodes"]
            if node["node_type"] == "text"
        ]
        assert actions == [
            "passthrough",
            "novel_to_script",
            "extract_characters",
            "extract_assets",
        ]
        script_nodes = [n for n in snapshot["nodes"] if n["node_type"] == "script"]
        assert len(script_nodes) == 1
        assert script_nodes[0]["config"]["shot_count"] == 4

    def test_apply_creates_graph(
        self, service: WorkflowTemplateService, project_id: str
    ) -> None:
        """套用模板应能真实创建 5 节点 4 连线。"""
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "小说改编短剧全流程")
        result = service.apply_to_canvas(project_id, template.id)
        assert result["node_count"] == 5
        assert result["edge_count"] == 4
        assert result["errors"] == []

    def test_all_text_nodes_connected_from_script_node(self, project_id: str, service) -> None:  # noqa: ANN001
        """人物提示词 / 资产提示词 / 分镜脚本都应连到「剧本改编」下游。"""
        service.ensure_builtin_templates()
        template = next(t for t in service.list_templates() if t.name == "小说改编短剧全流程")
        service.apply_to_canvas(project_id, template.id)

        from app.services.canvas_service import CanvasService

        snapshot = CanvasService(service.db).get_snapshot(project_id)
        by_title = {node.title: node for node in snapshot["nodes"]}
        source = by_title["剧本改编"]
        targets = {"人物提示词", "资产提示词", "分镜脚本"}
        connected = {
            next(n.title for n in snapshot["nodes"] if n.id == edge.target_node_id)
            for edge in snapshot["edges"]
            if edge.source_node_id == source.id
        }
        assert targets <= connected
