"""画布 Service 与 API 测试：节点/连线 CRUD、类型与环校验、标脏、级联、打组。"""

from __future__ import annotations

from app.config import settings
from fastapi.testclient import TestClient

PROJECTS = f"{settings.api_v1_prefix}/projects"


def make_project(client: TestClient, name: str = "画布项目") -> str:
    return client.post(PROJECTS, json={"name": name}).json()["id"]


def canvas(client: TestClient, project_id: str) -> str:
    return f"{PROJECTS}/{project_id}"


def snapshot(client: TestClient, project_id: str) -> dict:
    """取整张画布快照。"""
    return client.get(f"{PROJECTS}/{project_id}/canvas").json()


def nodes_map(client: TestClient, project_id: str) -> dict[str, dict]:
    """按 id 索引的节点表，便于断言状态。"""
    return {node["id"]: node for node in snapshot(client, project_id)["nodes"]}


def add_node(client: TestClient, project_id: str, node_type: str, **kwargs) -> dict:
    payload = {"node_type": node_type, **kwargs}
    response = client.post(f"{PROJECTS}/{project_id}/nodes", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def add_edge(
    client: TestClient,
    project_id: str,
    source: str,
    source_handle: str,
    target: str,
    target_handle: str,
):
    return client.post(
        f"{PROJECTS}/{project_id}/edges",
        json={
            "source_node_id": source,
            "source_handle": source_handle,
            "target_node_id": target,
            "target_handle": target_handle,
        },
    )


# ================================================================ 快照


class TestCanvasSnapshot:
    def test_empty_canvas(self, client: TestClient) -> None:
        project_id = make_project(client)
        body = snapshot(client, project_id)
        assert body["project_id"] == project_id
        assert body["nodes"] == []
        assert body["edges"] == []
        assert body["viewport"]["zoom"] == 1.0

    def test_snapshot_includes_nodes_and_edges(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text", title="剧情")
        image = add_node(client, project_id, "image")
        add_edge(client, project_id, text["id"], "text_out", image["id"], "prompt_in")

        body = snapshot(client, project_id)
        assert len(body["nodes"]) == 2
        assert len(body["edges"]) == 1
        assert body["edges"][0]["data_type"] == "text"

    def test_snapshot_nodes_carry_takes_field(self, client: TestClient) -> None:
        project_id = make_project(client)
        add_node(client, project_id, "text")
        body = snapshot(client, project_id)
        assert body["nodes"][0]["takes"] == []

    def test_snapshot_unknown_project_404(self, client: TestClient) -> None:
        assert client.get(f"{PROJECTS}/ghost/canvas").status_code == 404


class TestViewportEndpoint:
    def test_save_viewport(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.put(
            f"{PROJECTS}/{project_id}/viewport", json={"x": 100, "y": -50, "zoom": 2}
        )
        assert response.status_code == 200
        assert response.json()["viewport"] == {"x": 100.0, "y": -50.0, "zoom": 2.0}

    def test_viewport_persisted_in_snapshot(self, client: TestClient) -> None:
        project_id = make_project(client)
        client.put(f"{PROJECTS}/{project_id}/viewport", json={"x": 7, "y": 8, "zoom": 0.5})
        assert snapshot(client, project_id)["viewport"] == {"x": 7.0, "y": 8.0, "zoom": 0.5}


# ================================================================ 节点


class TestNodeCrud:
    def test_create_all_five_types(self, client: TestClient) -> None:
        project_id = make_project(client)
        for node_type in ("text", "image", "video", "audio", "script"):
            node = add_node(client, project_id, node_type)
            assert node["node_type"] == node_type
            assert node["status"] == "idle"
            assert node["width"] > 0

    def test_create_group_node(self, client: TestClient) -> None:
        project_id = make_project(client)
        assert add_node(client, project_id, "group")["node_type"] == "group"

    def test_create_with_position_and_config(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(
            client,
            project_id,
            "text",
            position_x=120.5,
            position_y=-40,
            config={"prompt": "一个悬疑开场"},
        )
        assert node["position_x"] == 120.5
        assert node["position_y"] == -40.0
        assert node["config"] == {"prompt": "一个悬疑开场"}

    def test_invalid_node_type_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.post(f"{PROJECTS}/{project_id}/nodes", json={"node_type": "hologram"})
        assert response.status_code == 422

    def test_create_under_group(self, client: TestClient) -> None:
        project_id = make_project(client)
        group = add_node(client, project_id, "group")
        child = add_node(client, project_id, "text", parent_group_id=group["id"])
        assert child["parent_group_id"] == group["id"]

    def test_parent_must_be_group(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes",
            json={"node_type": "image", "parent_group_id": text["id"]},
        )
        assert response.status_code == 422

    def test_update_title_and_config(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text")
        response = client.patch(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}",
            json={"title": "改名", "config": {"prompt": "新提示词"}},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["title"] == "改名"
        assert body["config"] == {"prompt": "新提示词"}

    def test_update_missing_node_404(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.patch(f"{PROJECTS}/{project_id}/nodes/ghost", json={"title": "x"})
        assert response.status_code == 404

    def test_move_nodes_batch(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text", position_x=0, position_y=0)
        b = add_node(client, project_id, "image", position_x=10, position_y=10)
        response = client.put(
            f"{PROJECTS}/{project_id}/nodes/move",
            json={
                "positions": [
                    {"id": a["id"], "position_x": 300, "position_y": 400},
                    {"id": b["id"], "position_x": -100, "position_y": 50.5},
                ]
            },
        )
        assert response.status_code == 200
        moved = {node["id"]: node for node in response.json()}
        assert moved[a["id"]]["position_x"] == 300
        assert moved[b["id"]]["position_y"] == 50.5

    def test_move_missing_node_404(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.put(
            f"{PROJECTS}/{project_id}/nodes/move",
            json={"positions": [{"id": "ghost", "position_x": 1, "position_y": 2}]},
        )
        assert response.status_code == 404

    def test_delete_node(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text")
        assert client.delete(f"{PROJECTS}/{project_id}/nodes/{node['id']}").status_code == 200
        assert snapshot(client, project_id)["nodes"] == []

    def test_batch_delete_nodes(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "image")
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/batch-delete",
            json={"node_ids": [a["id"], b["id"]]},
        )
        assert response.status_code == 200
        assert snapshot(client, project_id)["nodes"] == []

    def test_duplicate_node(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text", position_x=10, position_y=20, title="原文")
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}/duplicate",
            json={"offset_x": 100, "offset_y": 50},
        )
        assert response.status_code == 201
        clone = response.json()
        assert clone["id"] != node["id"]
        assert clone["position_x"] == 110
        assert clone["position_y"] == 70.0
        assert "副本" in clone["title"]

    def test_duplicate_copies_incoming_edges(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        image = add_node(client, project_id, "image")
        add_edge(client, project_id, text["id"], "text_out", image["id"], "prompt_in")

        clone = client.post(
            f"{PROJECTS}/{project_id}/nodes/{image['id']}/duplicate", json={}
        ).json()
        edges = snapshot(client, project_id)["edges"]
        assert any(
            edge["source_node_id"] == text["id"] and edge["target_node_id"] == clone["id"]
            for edge in edges
        )

    def test_duplicate_into_target_creates_edge(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        video = add_node(client, project_id, "video")
        clone = client.post(
            f"{PROJECTS}/{project_id}/nodes/{text['id']}/duplicate",
            json={"target_node_id": video["id"], "target_handle": "prompt_in"},
        ).json()
        edges = snapshot(client, project_id)["edges"]
        assert any(
            edge["source_node_id"] == clone["id"] and edge["target_node_id"] == video["id"]
            for edge in edges
        )


# ================================================================ 连线校验
