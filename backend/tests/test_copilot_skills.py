"""Copilot Skill 集测试：目录、inspect_board、批量建点/连线、run_nodes、资产实例化。"""

from __future__ import annotations

import pytest
from app.engine import dag
from app.services.copilot_skills import (
    ALL_SKILLS,
    SKILL_BATCH_CREATE_NODES,
    SKILL_CONNECT_NODES,
    SKILL_INSPECT_BOARD,
    SKILL_INSTANTIATE_ASSET,
    SKILL_RUN_NODES,
    SKILL_SCHEMAS,
    CopilotSkillService,
)
from app.services.project_service import ProjectService


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="Copilot Skill 测试").id


@pytest.fixture
def skills(db_session) -> CopilotSkillService:  # noqa: ANN001
    return CopilotSkillService(db_session)


class TestSkillCatalog:
    def test_all_five_skills_registered(self) -> None:
        """v1.1 起新增 instantiate_asset，共 5 个标准 Skill。"""
        assert set(ALL_SKILLS) == {
            SKILL_INSPECT_BOARD,
            SKILL_BATCH_CREATE_NODES,
            SKILL_CONNECT_NODES,
            SKILL_RUN_NODES,
            SKILL_INSTANTIATE_ASSET,
        }

    def test_instantiate_asset_schema(self) -> None:
        schema = SKILL_SCHEMAS[SKILL_INSTANTIATE_ASSET]
        assert schema["name"] == SKILL_INSTANTIATE_ASSET
        assert "asset_id" in schema["parameters"]["properties"]
        assert schema["parameters"]["required"] == ["asset_id"]

    def test_schemas_have_descriptions_and_params(self) -> None:
        for name, schema in SKILL_SCHEMAS.items():
            assert schema["name"] == name
            assert schema["description"]
            assert "parameters" in schema

    def test_create_nodes_schema_enumerates_node_types(self) -> None:
        schema = SKILL_SCHEMAS[SKILL_BATCH_CREATE_NODES]
        item = schema["parameters"]["properties"]["nodes"]["items"]
        assert set(item["properties"]["node_type"]["enum"]) == set(dag.NODE_TYPES)


class TestInspectBoard:
    def test_empty_board(self, skills: CopilotSkillService, project_id: str) -> None:
        board = skills.inspect_board(project_id)
        assert board["node_count"] == 0
        assert board["edge_count"] == 0
        assert board["nodes"] == []
        assert "video" in board["executable_node_types"]

    def test_includes_ports_per_node(self, skills: CopilotSkillService, project_id: str) -> None:
        skills.batch_create_nodes(project_id, [{"node_type": "video", "title": "镜头"}])
        board = skills.inspect_board(project_id)
        node = board["nodes"][0]
        assert set(node["inputs"]) == {"prompt_in", "first_frame", "last_frame", "ref_images"}
        assert node["outputs"] == ["video_out"]

    def test_includes_edges(self, skills: CopilotSkillService, project_id: str) -> None:
        created = skills.batch_create_nodes(
            project_id,
            [{"node_type": "text", "config": {"text": "x"}}, {"node_type": "image"}],
        )
        ids = created["node_ids"]
        skills.connect_nodes(
            project_id,
            [
                {
                    "source_node_id": ids[0],
                    "source_handle": "text_out",
                    "target_node_id": ids[1],
                    "target_handle": "prompt_in",
                }
            ],
        )
        board = skills.inspect_board(project_id)
        assert board["edge_count"] == 1
        assert board["edges"][0]["data_type"] == "text"


class TestBatchCreateNodes:
    def test_creates_all_nodes(self, skills: CopilotSkillService, project_id: str) -> None:
        result = skills.batch_create_nodes(
            project_id,
            [
                {"node_type": "text", "title": "故事"},
                {"node_type": "image", "title": "角色"},
                {"node_type": "video", "title": "镜头"},
            ],
        )
        assert result["created_count"] == 3
        assert len(result["node_ids"]) == 3
        assert result["errors"] == []

    def test_partial_failure_does_not_abort(
        self, skills: CopilotSkillService, project_id: str
    ) -> None:
        result = skills.batch_create_nodes(
            project_id,
            [
                {"node_type": "text", "title": "合法"},
                {"node_type": "hologram", "title": "非法类型"},
                {"node_type": "audio", "title": "合法2"},
            ],
        )
        assert result["created_count"] == 2
        assert len(result["errors"]) == 1
        assert result["errors"][0]["index"] == 1

    def test_preserves_order(self, skills: CopilotSkillService, project_id: str) -> None:
        result = skills.batch_create_nodes(
            project_id,
            [{"node_type": "text", "title": f"n{i}"} for i in range(4)],
        )
        assert [item["index"] for item in result["created"]] == [0, 1, 2, 3]

    def test_positions_are_applied(self, skills: CopilotSkillService, project_id: str) -> None:
        result = skills.batch_create_nodes(
            project_id,
            [{"node_type": "text", "position_x": 321, "position_y": 654}],
        )
        board = skills.inspect_board(project_id)
        node = next(n for n in board["nodes"] if n["id"] == result["node_ids"][0])
        assert node["position"]["x"] == 321
        assert node["position"]["y"] == 654


class TestConnectNodes:
    def test_valid_connection(self, skills: CopilotSkillService, project_id: str) -> None:
        ids = skills.batch_create_nodes(
            project_id, [{"node_type": "text"}, {"node_type": "image"}]
        )["node_ids"]
        result = skills.connect_nodes(
            project_id,
            [
                {
                    "source_node_id": ids[0],
                    "source_handle": "text_out",
                    "target_node_id": ids[1],
                    "target_handle": "prompt_in",
                }
            ],
        )
        assert result["created_count"] == 1
        assert result["errors"] == []

    def test_type_mismatch_recorded_not_raised(
        self, skills: CopilotSkillService, project_id: str
    ) -> None:
        ids = skills.batch_create_nodes(
            project_id, [{"node_type": "image"}, {"node_type": "audio"}]
        )["node_ids"]
        result = skills.connect_nodes(
            project_id,
            [
                {
                    "source_node_id": ids[0],
                    "source_handle": "image_out",
                    "target_node_id": ids[1],
                    "target_handle": "text_in",
                }
            ],
        )
        assert result["created_count"] == 0
        assert result["errors"]
        assert "不兼容" in result["errors"][0]["error"]

    def test_cycle_recorded(self, skills: CopilotSkillService, project_id: str) -> None:
        ids = skills.batch_create_nodes(
            project_id, [{"node_type": "text"}, {"node_type": "text"}]
        )["node_ids"]
        skills.connect_nodes(
            project_id,
            [
                {
                    "source_node_id": ids[0],
                    "source_handle": "text_out",
                    "target_node_id": ids[1],
                    "target_handle": "text_in",
                }
            ],
        )
        result = skills.connect_nodes(
            project_id,
            [
                {
                    "source_node_id": ids[1],
                    "source_handle": "text_out",
                    "target_node_id": ids[0],
                    "target_handle": "text_in",
                }
            ],
        )
        assert result["created_count"] == 0
        assert "成环" in result["errors"][0]["error"]


class TestRunNodes:
    def test_launchable_nodes_only(self, skills: CopilotSkillService, project_id: str) -> None:
        ids = skills.batch_create_nodes(
            project_id,
            [{"node_type": "text"}, {"node_type": "group"}],
        )["node_ids"]
        result = skills.run_nodes(project_id, ids)
        assert result["launched_count"] == 1
        assert result["launched"][0]["node_type"] == "text"
        assert len(result["errors"]) == 1

    def test_unknown_node_recorded(self, skills: CopilotSkillService, project_id: str) -> None:
        result = skills.run_nodes(project_id, ["ghost"])
        assert result["launched_count"] == 0
        assert result["errors"]
