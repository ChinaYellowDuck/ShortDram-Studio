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


class TestEdgeValidation:
    def test_valid_text_to_image_prompt(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        image = add_node(client, project_id, "image")
        response = add_edge(client, project_id, text["id"], "text_out", image["id"], "prompt_in")
        assert response.status_code == 201
        assert response.json()["data_type"] == "text"

    def test_rejects_type_mismatch(self, client: TestClient) -> None:
        project_id = make_project(client)
        image = add_node(client, project_id, "image")
        audio = add_node(client, project_id, "audio")
        response = add_edge(client, project_id, image["id"], "image_out", audio["id"], "text_in")
        assert response.status_code == 422
        assert "不兼容" in response.json()["message"]

    def test_rejects_self_loop(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        response = add_edge(client, project_id, text["id"], "text_out", text["id"], "text_in")
        assert response.status_code == 422

    def test_rejects_duplicate_edge(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        image = add_node(client, project_id, "image")
        add_edge(client, project_id, text["id"], "text_out", image["id"], "prompt_in")
        again = add_edge(client, project_id, text["id"], "text_out", image["id"], "prompt_in")
        assert again.status_code == 409

    def test_rejects_single_input_occupancy(self, client: TestClient) -> None:
        project_id = make_project(client)
        t1 = add_node(client, project_id, "text")
        t2 = add_node(client, project_id, "text")
        image = add_node(client, project_id, "image")
        add_edge(client, project_id, t1["id"], "text_out", image["id"], "prompt_in")
        second = add_edge(client, project_id, t2["id"], "text_out", image["id"], "prompt_in")
        assert second.status_code == 409

    def test_ref_images_accepts_multiple_edges(self, client: TestClient) -> None:
        project_id = make_project(client)
        i1 = add_node(client, project_id, "image")
        i2 = add_node(client, project_id, "image")
        target = add_node(client, project_id, "image")
        first = add_edge(client, project_id, i1["id"], "image_out", target["id"], "ref_images")
        second = add_edge(client, project_id, i2["id"], "image_out", target["id"], "ref_images")
        assert first.status_code == 201
        assert second.status_code == 201

    def test_rejects_cycle(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "text")
        c = add_node(client, project_id, "text")
        add_edge(client, project_id, a["id"], "text_out", b["id"], "text_in")
        add_edge(client, project_id, b["id"], "text_out", c["id"], "text_in")
        closing = add_edge(client, project_id, c["id"], "text_out", a["id"], "text_in")
        assert closing.status_code == 409
        assert "成环" in closing.json()["message"]

    def test_group_cannot_be_connected(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        group = add_node(client, project_id, "group")
        response = add_edge(client, project_id, text["id"], "text_out", group["id"], "text_in")
        assert response.status_code == 422

    def test_edge_unknown_node_404(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        response = add_edge(client, project_id, text["id"], "text_out", "ghost", "text_in")
        assert response.status_code == 404

    def test_delete_edge(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        image = add_node(client, project_id, "image")
        edge = add_edge(
            client, project_id, text["id"], "text_out", image["id"], "prompt_in"
        ).json()
        assert client.delete(f"{PROJECTS}/{project_id}/edges/{edge['id']}").status_code == 200
        assert snapshot(client, project_id)["edges"] == []

    def test_delete_missing_edge_404(self, client: TestClient) -> None:
        project_id = make_project(client)
        assert client.delete(f"{PROJECTS}/{project_id}/edges/ghost").status_code == 404


# ================================================================ 标脏传播


class TestStalePropagation:
    def test_upstream_config_change_marks_downstream_stale(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        image = add_node(client, project_id, "image")
        add_edge(client, project_id, text["id"], "text_out", image["id"], "prompt_in")

        client.patch(f"{PROJECTS}/{project_id}/nodes/{text['id']}", json={"config": {"p": "新"}})
        nodes = nodes_map(client, project_id)
        assert nodes[image["id"]]["status"] == "stale"

    def test_stale_propagates_transitively(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "text")
        c = add_node(client, project_id, "text")
        add_edge(client, project_id, a["id"], "text_out", b["id"], "text_in")
        add_edge(client, project_id, b["id"], "text_out", c["id"], "text_in")

        client.patch(f"{PROJECTS}/{project_id}/nodes/{a['id']}", json={"config": {"x": 1}})
        nodes = nodes_map(client, project_id)
        assert nodes[b["id"]]["status"] == "stale"
        assert nodes[c["id"]]["status"] == "stale"

    def test_move_does_not_mark_stale(self, client: TestClient) -> None:
        """移动节点是纯展示变化，不得把已是 success 的节点打回 stale。"""
        project_id = make_project(client)
        text = add_node(client, project_id, "text")
        image = add_node(client, project_id, "image")
        add_edge(client, project_id, text["id"], "text_out", image["id"], "prompt_in")
        client.patch(f"{PROJECTS}/{project_id}/nodes/{image['id']}", json={"status": "success"})

        client.put(
            f"{PROJECTS}/{project_id}/nodes/move",
            json={"positions": [{"id": text["id"], "position_x": 5, "position_y": 5}]},
        )
        assert nodes_map(client, project_id)[image["id"]]["status"] == "success"

    def test_upstream_delete_marks_downstream_stale(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "text")
        add_edge(client, project_id, a["id"], "text_out", b["id"], "text_in")

        client.delete(f"{PROJECTS}/{project_id}/nodes/{a['id']}")
        assert snapshot(client, project_id)["nodes"][0]["status"] == "stale"

    def test_new_edge_marks_target_stale(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "text")
        add_edge(client, project_id, a["id"], "text_out", b["id"], "text_in")
        assert nodes_map(client, project_id)[b["id"]]["status"] == "stale"

    def test_running_node_not_overwritten(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "text")
        add_edge(client, project_id, a["id"], "text_out", b["id"], "text_in")
        client.patch(f"{PROJECTS}/{project_id}/nodes/{b['id']}", json={"status": "running"})

        client.patch(f"{PROJECTS}/{project_id}/nodes/{a['id']}", json={"config": {"q": 2}})
        assert nodes_map(client, project_id)[b["id"]]["status"] == "running"


# ================================================================ 级联删除


class TestCascadeDelete:
    def test_delete_node_removes_edges(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "text")
        c = add_node(client, project_id, "text")
        add_edge(client, project_id, a["id"], "text_out", b["id"], "text_in")
        add_edge(client, project_id, b["id"], "text_out", c["id"], "text_in")

        client.delete(f"{PROJECTS}/{project_id}/nodes/{b['id']}")
        body = snapshot(client, project_id)
        assert body["edges"] == []
        assert len(body["nodes"]) == 2

    def test_delete_project_cascades_canvas(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "text")
        add_edge(client, project_id, a["id"], "text_out", b["id"], "text_in")

        client.delete(f"{PROJECTS}/{project_id}")
        assert client.get(f"{PROJECTS}/{project_id}/canvas").status_code == 404


# ================================================================ 打组 / 解组


class TestGroupAndUngroup:
    def test_group_wraps_nodes_and_bounds_them(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text", position_x=0, position_y=0, width=200, height=100)
        b = add_node(
            client, project_id, "image", position_x=300, position_y=200, width=200, height=100
        )

        response = client.post(
            f"{PROJECTS}/{project_id}/groups",
            json={"node_ids": [a["id"], b["id"]], "title": "开场组", "padding": 40},
        )
        assert response.status_code == 201
        group = response.json()
        assert group["node_type"] == "group"
        assert group["title"] == "开场组"
        assert group["position_x"] == -40
        assert group["position_y"] == -40

        nodes = nodes_map(client, project_id)
        assert nodes[a["id"]]["parent_group_id"] == group["id"]
        assert nodes[b["id"]]["parent_group_id"] == group["id"]

    def test_group_rejects_unknown_node(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        response = client.post(
            f"{PROJECTS}/{project_id}/groups", json={"node_ids": [a["id"], "ghost"]}
        )
        assert response.status_code == 404

    def test_cannot_group_inside_group(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "text")
        group = client.post(
            f"{PROJECTS}/{project_id}/groups", json={"node_ids": [a["id"], b["id"]]}
        ).json()
        response = client.post(
            f"{PROJECTS}/{project_id}/groups", json={"node_ids": [group["id"], b["id"]]}
        )
        assert response.status_code == 422

    def test_ungroup_removes_container_by_default(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        b = add_node(client, project_id, "image")
        group = client.post(
            f"{PROJECTS}/{project_id}/groups", json={"node_ids": [a["id"], b["id"]]}
        ).json()

        response = client.post(f"{PROJECTS}/{project_id}/groups/{group['id']}/ungroup", json={})
        assert response.status_code == 200
        nodes = snapshot(client, project_id)["nodes"]
        ids = {node["id"] for node in nodes}
        assert group["id"] not in ids
        assert {a["id"], b["id"]} <= ids
        assert all(node["parent_group_id"] is None for node in nodes)

    def test_ungroup_keeps_container_when_requested(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        group = client.post(f"{PROJECTS}/{project_id}/groups", json={"node_ids": [a["id"]]}).json()

        client.post(
            f"{PROJECTS}/{project_id}/groups/{group['id']}/ungroup",
            json={"keep_group_node": True},
        )
        nodes = nodes_map(client, project_id)
        assert group["id"] in nodes
        assert "已解组" in nodes[group["id"]]["title"]
        assert nodes[a["id"]]["parent_group_id"] is None

    def test_ungroup_non_group_node_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        a = add_node(client, project_id, "text")
        response = client.post(f"{PROJECTS}/{project_id}/groups/{a['id']}/ungroup", json={})
        assert response.status_code == 422
