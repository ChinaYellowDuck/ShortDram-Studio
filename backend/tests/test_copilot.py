"""Copilot 服务与 Skill 测试（Mock 离线规划 + 占位符解析 + 批量容错）。"""

from __future__ import annotations

import json

import pytest
from app.engine import dag
from app.services.copilot_service import (
    CopilotService,
    MockPlanner,
    parse_plan,
)
from app.services.copilot_skills import (
    ALL_SKILLS,
    SKILL_BATCH_CREATE_NODES,
    SKILL_CONNECT_NODES,
    SKILL_INSPECT_BOARD,
    SKILL_RUN_NODES,
    SKILL_SCHEMAS,
    CopilotSkillService,
)
from app.services.exceptions import ValidationError
from app.services.project_service import ProjectService


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="Copilot 测试").id


@pytest.fixture
def skills(db_session) -> CopilotSkillService:  # noqa: ANN001
    return CopilotSkillService(db_session)


@pytest.fixture
def copilot(db_session) -> CopilotService:  # noqa: ANN001
    return CopilotService(db_session)


# ================================================================ Skill 目录


class TestSkillCatalog:
    def test_all_four_skills_registered(self) -> None:
        assert set(ALL_SKILLS) == {
            SKILL_INSPECT_BOARD,
            SKILL_BATCH_CREATE_NODES,
            SKILL_CONNECT_NODES,
            SKILL_RUN_NODES,
        }

    def test_schemas_have_descriptions_and_params(self) -> None:
        for name, schema in SKILL_SCHEMAS.items():
            assert schema["name"] == name
            assert schema["description"]
            assert "parameters" in schema

    def test_create_nodes_schema_enumerates_node_types(self) -> None:
        schema = SKILL_SCHEMAS[SKILL_BATCH_CREATE_NODES]
        item = schema["parameters"]["properties"]["nodes"]["items"]
        assert set(item["properties"]["node_type"]["enum"]) == set(dag.NODE_TYPES)


# ================================================================ inspect_board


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


# ================================================================ batch_create_nodes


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


# ================================================================ connect_nodes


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


# ================================================================ run_nodes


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


# ================================================================ 计划解析


class TestParsePlan:
    def test_plain_json(self) -> None:
        plan = parse_plan(
            json.dumps(
                {"summary": "s", "skills": [{"skill": "inspect_board", "arguments": {}}]}
            )
        )
        assert plan["summary"] == "s"
        assert len(plan["skills"]) == 1

    def test_fenced_json(self) -> None:
        raw = '```json\n{"skills": [{"skill": "inspect_board"}]}\n```'
        assert parse_plan(raw)["skills"][0]["skill"] == "inspect_board"

    def test_prose_wrapped(self) -> None:
        raw = '好的，计划如下：{"skills": [{"skill": "inspect_board"}]} 希望有帮助'
        assert parse_plan(raw)["skills"]

    def test_missing_skills_raises(self) -> None:
        with pytest.raises(ValidationError, match="没有可执行"):
            parse_plan('{"summary": "空的"}')

    def test_unparseable_raises(self) -> None:
        with pytest.raises(ValidationError, match="可解析的计划"):
            parse_plan("完全不是 JSON")

    def test_bad_skill_entries_dropped(self) -> None:
        plan = parse_plan(
            '{"skills": [{"skill": "inspect_board"}, "not-an-object", {"no_skill": 1}]}'
        )
        assert len(plan["skills"]) == 1


# ================================================================ Mock 规划器


class TestMockPlanner:
    def test_parses_shot_count(self) -> None:
        plan = MockPlanner().plan("做一个 3 镜头的短剧", {})
        nodes = plan["skills"][0]["arguments"]["nodes"]
        videos = [n for n in nodes if n["node_type"] == "video"]
        assert len(videos) == 3

    def test_chinese_numeral_shot_count(self) -> None:
        plan = MockPlanner().plan("帮我做四个镜头的开场", {})
        nodes = plan["skills"][0]["arguments"]["nodes"]
        assert len([n for n in nodes if n["node_type"] == "video"]) == 4

    def test_default_shot_count(self) -> None:
        plan = MockPlanner().plan("做一个短剧开场", {})
        nodes = plan["skills"][0]["arguments"]["nodes"]
        assert len([n for n in nodes if n["node_type"] == "video"]) == 4

    def test_style_detection(self) -> None:
        plan = MockPlanner().plan("做一个甜宠短剧", {})
        script = next(
            n for n in plan["skills"][0]["arguments"]["nodes"] if n["node_type"] == "script"
        )
        assert "甜宠" in script["config"]["style"]

    def test_audio_requested_adds_audio_nodes(self) -> None:
        plan = MockPlanner().plan("做一个 2 镜头的开场，带配音", {})
        nodes = plan["skills"][0]["arguments"]["nodes"]
        assert len([n for n in nodes if n["node_type"] == "audio"]) == 2

    def test_plan_has_create_and_connect_skills(self) -> None:
        plan = MockPlanner().plan("做一个短剧开场", {})
        names = [s["skill"] for s in plan["skills"]]
        assert SKILL_BATCH_CREATE_NODES in names
        assert SKILL_CONNECT_NODES in names

    def test_placeholders_reference_created_indices(self) -> None:
        plan = MockPlanner().plan("做一个短剧开场", {})
        edges = next(
            s for s in plan["skills"] if s["skill"] == SKILL_CONNECT_NODES
        )["arguments"]["edges"]
        assert all(edge["source_node_id"].startswith("$") for edge in edges)


# ================================================================ 端到端 chat


class TestCopilotChat:
    def test_mock_mode_creates_valid_dag(self, copilot: CopilotService, project_id: str) -> None:
        result = copilot.chat(
            project_id, "帮我做一个 3 镜头的悬疑反转短剧开场，先建角色图再连分镜和视频"
        )

        assert result["errors"] == []
        # 文本 + 角色参考图 + 脚本 + 3 个镜头视频 = 6
        assert result["node_count"] == 6
        assert result["edge_count"] >= 5
        assert result["created_node_ids"]

    def test_created_graph_passes_dag_validation(
        self, copilot: CopilotService, project_id: str, db_session
    ) -> None:  # noqa: ANN001
        copilot.chat(project_id, "做一个 2 镜头的短剧")
        board = CopilotSkillService(db_session).inspect_board(project_id)

        node_ids = [n["id"] for n in board["nodes"]]
        specs = [
            dag.EdgeSpec(
                e["source_node_id"], e["source_handle"], e["target_node_id"], e["target_handle"]
            )
            for e in board["edges"]
        ]
        ordered = dag.topological_sort(node_ids, specs)
        assert set(ordered) == set(node_ids)

    def test_no_duplicate_single_input_edges(
        self, copilot: CopilotService, project_id: str, db_session
    ) -> None:  # noqa: ANN001
        copilot.chat(project_id, "做一个 3 镜头的短剧")
        board = CopilotSkillService(db_session).inspect_board(project_id)
        seen: set[tuple[str, str]] = set()
        for edge in board["edges"]:
            if edge["target_handle"] == "ref_images":
                continue
            key = (edge["target_node_id"], edge["target_handle"])
            assert key not in seen, f"输入端口重复连线：{key}"
            seen.add(key)

    def test_dry_run_does_not_create(self, copilot: CopilotService, project_id: str) -> None:
        result = copilot.chat(project_id, "做一个 2 镜头短剧", dry_run=True)
        assert result["dry_run"] is True
        assert "plan" in result
        board = CopilotService(copilot.db).skills.inspect_board(project_id)
        assert board["node_count"] == 0

    def test_empty_instruction_rejected(self, copilot: CopilotService, project_id: str) -> None:
        with pytest.raises(ValidationError, match="指令不能为空"):
            copilot.chat(project_id, "   ")

    def test_placeholder_resolution_maps_to_real_ids(
        self, copilot: CopilotService, project_id: str, db_session
    ) -> None:  # noqa: ANN001
        copilot.chat(project_id, "做一个 1 镜头短剧")
        board = CopilotSkillService(db_session).inspect_board(project_id)
        real_ids = {n["id"] for n in board["nodes"]}
        # 所有连线端点都必须是真实节点 ID（占位符已被替换）
        for edge in board["edges"]:
            assert edge["source_node_id"] in real_ids
            assert edge["target_node_id"] in real_ids

    def test_copilot_runs_on_non_empty_board(
        self, copilot: CopilotService, project_id: str
    ) -> None:
        """已有画布上继续追加节点不应报错。"""
        copilot.chat(project_id, "做一个 2 镜头短剧")
        second = copilot.chat(project_id, "再做一个 2 镜头短剧")
        assert second["errors"] == []
        assert second["node_count"] > 5
