"""Copilot 与模板 API 测试。"""

from __future__ import annotations

from app.config import settings
from fastapi.testclient import TestClient

API = settings.api_v1_prefix
PROJECTS = f"{API}/projects"


def make_project(client: TestClient, name: str = "API 项目") -> str:
    return client.post(PROJECTS, json={"name": name}).json()["id"]


def add_node(client: TestClient, project_id: str, node_type: str, **kwargs) -> dict:
    response = client.post(
        f"{PROJECTS}/{project_id}/nodes", json={"node_type": node_type, **kwargs}
    )
    assert response.status_code == 201, response.text
    return response.json()


def snapshot(client: TestClient, project_id: str) -> dict:
    return client.get(f"{PROJECTS}/{project_id}/canvas").json()


# ================================================================ Copilot API


class TestCopilotApi:
    def test_skills_catalog(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.get(f"{PROJECTS}/{project_id}/copilot/skills")
        assert response.status_code == 200
        names = {skill["name"] for skill in response.json()["skills"]}
        # v1.1 起为 5 个标准 Skill（新增 instantiate_asset）
        assert names == {
            "inspect_board",
            "batch_create_nodes",
            "connect_nodes",
            "run_nodes",
            "instantiate_asset",
        }

    def test_skills_have_parameters(self, client: TestClient) -> None:
        project_id = make_project(client)
        skills = client.get(f"{PROJECTS}/{project_id}/copilot/skills").json()["skills"]
        create = next(s for s in skills if s["name"] == "batch_create_nodes")
        assert create["parameters"]["properties"]["nodes"]["type"] == "array"

    def test_inspect_board_endpoint(self, client: TestClient) -> None:
        project_id = make_project(client)
        add_node(client, project_id, "text", config={"text": "x"})
        board = client.get(f"{PROJECTS}/{project_id}/copilot/board").json()
        assert board["node_count"] == 1
        assert board["nodes"][0]["node_type"] == "text"

    def test_chat_creates_nodes_and_edges(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.post(
            f"{PROJECTS}/{project_id}/copilot/chat",
            json={"instruction": "帮我做一个 3 镜头的悬疑反转短剧开场"},
        )
        assert response.status_code == 200, response.text
        body = response.json()

        assert body["errors"] == []
        assert body["node_count"] >= 6
        assert body["created_node_ids"]
        assert body["plan"]["summary"]

        # 画布上确实落地了
        canvas = snapshot(client, project_id)
        assert len(canvas["nodes"]) == body["node_count"]
        assert len(canvas["edges"]) == body["edge_count"]

    def test_chat_creates_valid_connections(self, client: TestClient) -> None:
        project_id = make_project(client)
        client.post(
            f"{PROJECTS}/{project_id}/copilot/chat",
            json={"instruction": "做一个 2 镜头的短剧开场"},
        )
        canvas = snapshot(client, project_id)
        node_ids = {n["id"] for n in canvas["nodes"]}
        for edge in canvas["edges"]:
            assert edge["source_node_id"] in node_ids
            assert edge["target_node_id"] in node_ids
            assert edge["data_type"]

    def test_chat_dry_run(self, client: TestClient) -> None:
        project_id = make_project(client)
        body = client.post(
            f"{PROJECTS}/{project_id}/copilot/chat",
            json={"instruction": "做一个 2 镜头短剧", "dry_run": True},
        ).json()
        assert body["dry_run"] is True
        assert body["plan"]["skills"]
        assert snapshot(client, project_id)["nodes"] == []

    def test_chat_empty_instruction_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.post(
            f"{PROJECTS}/{project_id}/copilot/chat", json={"instruction": ""}
        )
        assert response.status_code == 422

    def test_chat_audio_request(self, client: TestClient) -> None:
        project_id = make_project(client)
        client.post(
            f"{PROJECTS}/{project_id}/copilot/chat",
            json={"instruction": "做一个 2 镜头的开场，带配音"},
        )
        canvas = snapshot(client, project_id)
        types = [n["node_type"] for n in canvas["nodes"]]
        assert types.count("audio") == 2

    def test_chat_unknown_project_404(self, client: TestClient) -> None:
        response = client.post(
            f"{PROJECTS}/ghost/copilot/chat", json={"instruction": "做一个短剧"}
        )
        assert response.status_code == 404


# ================================================================ 模板 API


class TestTemplateApi:
    def test_list_includes_builtins(self, client: TestClient) -> None:
        response = client.get(f"{API}/templates")
        assert response.status_code == 200
        items = response.json()
        names = {item["name"] for item in items}
        assert "角色三视图定妆流" in names
        assert "四镜头短剧分镜生视频流" in names

    def test_list_has_counts(self, client: TestClient) -> None:
        items = client.get(f"{API}/templates").json()
        storyboard = next(i for i in items if i["name"] == "四镜头短剧分镜生视频流")
        assert storyboard["node_count"] == 10
        assert storyboard["edge_count"] == 9
        assert storyboard["is_builtin"] is True

    def test_list_filter_category(self, client: TestClient) -> None:
        items = client.get(f"{API}/templates", params={"category": "character"}).json()
        assert all(item["category"] == "character" for item in items)

    def test_get_detail_has_snapshot(self, client: TestClient) -> None:
        items = client.get(f"{API}/templates").json()
        first = items[0]
        detail = client.get(f"{API}/templates/{first['id']}").json()
        assert "nodes" in detail["graph_snapshot"]
        assert "edges" in detail["graph_snapshot"]

    def test_get_unknown_404(self, client: TestClient) -> None:
        assert client.get(f"{API}/templates/ghost").status_code == 404

    def test_save_from_canvas(self, client: TestClient) -> None:
        project_id = make_project(client)
        add_node(client, project_id, "text", config={"text": "开场"})
        add_node(client, project_id, "image")

        response = client.post(
            f"{API}/templates/from-project/{project_id}",
            json={"name": "我的流程", "source": "canvas"},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["name"] == "我的流程"
        assert len(body["graph_snapshot"]["nodes"]) == 2

    def test_save_from_group(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text", config={"text": "x"})
        b = add_node(client, project_id, "image")
        group = client.post(
            f"{PROJECTS}/{project_id}/groups", json={"node_ids": [a["id"], b["id"]]}
        ).json()

        response = client.post(
            f"{API}/templates/from-project/{project_id}",
            json={"name": "组模板", "source": "group", "group_id": group["id"]},
        )
        assert response.status_code == 201
        assert len(response.json()["graph_snapshot"]["nodes"]) == 2

    def test_save_with_empty_name_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        add_node(client, project_id, "text")
        response = client.post(
            f"{API}/templates/from-project/{project_id}",
            json={"name": "   ", "source": "canvas"},
        )
        assert response.status_code == 422

    def test_apply_to_canvas(self, client: TestClient) -> None:
        project_id = make_project(client)
        items = client.get(f"{API}/templates").json()
        template = next(i for i in items if i["name"] == "角色三视图定妆流")

        response = client.post(f"{API}/templates/{template['id']}/apply/{project_id}", json={})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["node_count"] == 4
        assert body["edge_count"] == 4
        assert body["errors"] == []

        canvas = snapshot(client, project_id)
        assert len(canvas["nodes"]) == 4
        assert len(canvas["edges"]) == 4

    def test_apply_with_offset(self, client: TestClient) -> None:
        project_id = make_project(client)
        items = client.get(f"{API}/templates").json()
        template = next(i for i in items if i["name"] == "角色三视图定妆流")
        client.post(
            f"{API}/templates/{template['id']}/apply/{project_id}",
            json={"offset_x": 800, "offset_y": 300},
        )
        canvas = snapshot(client, project_id)
        assert min(n["position_x"] for n in canvas["nodes"]) == 800

    def test_instantiate_creates_project(self, client: TestClient) -> None:
        items = client.get(f"{API}/templates").json()
        template = next(i for i in items if i["name"] == "四镜头短剧分镜生视频流")

        response = client.post(
            f"{API}/templates/{template['id']}/instantiate",
            json={"project_name": "模板新项目"},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["project_name"] == "模板新项目"
        assert body["node_count"] == 10

        # 新项目出现在项目列表且画布有内容
        projects = client.get(PROJECTS).json()["items"]
        assert any(p["id"] == body["project_id"] for p in projects)
        canvas = snapshot(client, body["project_id"])
        assert len(canvas["nodes"]) == 10

    def test_delete_custom_template(self, client: TestClient) -> None:
        project_id = make_project(client)
        add_node(client, project_id, "text", config={"text": "x"})
        created = client.post(
            f"{API}/templates/from-project/{project_id}",
            json={"name": "待删除", "source": "canvas"},
        ).json()

        assert client.delete(f"{API}/templates/{created['id']}").status_code == 200
        assert client.get(f"{API}/templates/{created['id']}").status_code == 404

    def test_cannot_delete_builtin(self, client: TestClient) -> None:
        items = client.get(f"{API}/templates").json()
        builtin = next(i for i in items if i["is_builtin"])
        response = client.delete(f"{API}/templates/{builtin['id']}")
        assert response.status_code == 422
        assert "内置" in response.json()["message"]

    def test_end_to_end_template_roundtrip(self, client: TestClient) -> None:
        """保存模板 → 新建项目 → 应用模板 → 校验图结构。"""
        project_id = make_project(client, "源项目")
        text = add_node(client, project_id, "text", config={"text": "故事"})
        image = add_node(client, project_id, "image")
        client.post(
            f"{PROJECTS}/{project_id}/edges",
            json={
                "source_node_id": text["id"],
                "source_handle": "text_out",
                "target_node_id": image["id"],
                "target_handle": "prompt_in",
            },
        )

        template = client.post(
            f"{API}/templates/from-project/{project_id}",
            json={"name": "往返流程", "source": "canvas"},
        ).json()

        new_project = client.post(PROJECTS, json={"name": "目标项目"}).json()
        applied = client.post(
            f"{API}/templates/{template['id']}/apply/{new_project['id']}", json={}
        ).json()

        assert applied["node_count"] == 2
        assert applied["edge_count"] == 1

        canvas = snapshot(client, new_project["id"])
        assert len(canvas["nodes"]) == 2
        assert canvas["edges"][0]["data_type"] == "text"


# ================================================================ OpenAPI 契约


class TestM4OpenApiContract:
    EXPECTED = {
        "/api/v1/projects/{project_id}/copilot/skills",
        "/api/v1/projects/{project_id}/copilot/board",
        "/api/v1/projects/{project_id}/copilot/chat",
        "/api/v1/templates",
        "/api/v1/templates/{template_id}",
        "/api/v1/templates/from-project/{project_id}",
        "/api/v1/templates/{template_id}/apply/{project_id}",
        "/api/v1/templates/{template_id}/instantiate",
    }

    def test_all_m4_paths_registered(self, client: TestClient) -> None:
        paths = set(client.get("/api/openapi.json").json()["paths"])
        missing = self.EXPECTED - paths
        assert not missing, f"缺少路由：{sorted(missing)}"

    def test_no_duplicate_operation_ids(self, client: TestClient) -> None:
        """OpenAPI 中不应有重复 Operation ID。"""
        schema = client.get("/api/openapi.json").json()
        operation_ids: list[str] = []
        for methods in schema["paths"].values():
            for operation in methods.values():
                if isinstance(operation, dict) and operation.get("operationId"):
                    operation_ids.append(operation["operationId"])
        duplicates = {oid for oid in operation_ids if operation_ids.count(oid) > 1}
        assert not duplicates, f"重复的 operationId：{duplicates}"
