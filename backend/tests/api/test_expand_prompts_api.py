"""画布展开 API 测试（v1.1-2）：expand-prompts 与 expand-script 自动参考图连线。"""

from __future__ import annotations

import pytest
from app.config import settings
from fastapi.testclient import TestClient

API = settings.api_v1_prefix
PROJECTS = f"{API}/projects"


def make_project(client: TestClient, name: str = "展开测试") -> str:
    return client.post(PROJECTS, json={"name": name}).json()["id"]


def add_node(client: TestClient, project_id: str, node_type: str, **kwargs) -> dict:
    response = client.post(
        f"{PROJECTS}/{project_id}/nodes", json={"node_type": node_type, **kwargs}
    )
    assert response.status_code == 201, response.text
    return response.json()


def run_text(client: TestClient, project_id: str, node: dict) -> dict:
    response = client.post(
        f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True}
    )
    assert response.status_code in (200, 202), response.text
    return response.json()


def snapshot(client: TestClient, project_id: str) -> dict:
    return client.get(f"{PROJECTS}/{project_id}/canvas").json()


def nodes_by_title(client: TestClient, project_id: str) -> dict[str, dict]:
    return {node["title"]: node for node in snapshot(client, project_id)["nodes"]}


def expand_prompts(client: TestClient, project_id: str, node_id: str, **body) -> dict:
    return client.post(
        f"{PROJECTS}/{project_id}/canvas/nodes/{node_id}/expand-prompts", json=body
    )


class TestExpandPromptsApi:
    def _extracted_node(self, client: TestClient, project_id: str, action: str) -> dict:
        node = add_node(
            client,
            project_id,
            "text",
            title="人物提示词",
            config={"text": "林夏推开天台的门。顾言：你终于来了。深夜天台。", "action": action},
        )
        run_text(client, project_id, node)
        return node

    def test_expand_characters_creates_image_nodes(self, client: TestClient) -> None:
        project_id = make_project(client)
        source = self._extracted_node(client, project_id, "extract_characters")

        response = expand_prompts(client, project_id, source["id"])
        assert response.status_code == 202, response.text
        job = response.json()
        assert job["status"] == "success", job
        result = job["result"]
        assert result["item_count"] >= 1
        assert len(result["image_node_ids"]) == result["item_count"]
        assert result["registered_assets"] == 0

        canvas = snapshot(client, project_id)
        created = [n for n in canvas["nodes"] if n["id"] in result["image_node_ids"]]
        assert all(n["node_type"] == "image" for n in created)
        assert all(n["config"]["prompt"] for n in created)
        assert all(n["config"]["asset_type"] == "character" for n in created)
        assert all(n["config"]["visual_anchor"] for n in created)

        # 连线：源节点 text_out -> 各 image prompt_in
        edges = canvas["edges"]
        for image_id in result["image_node_ids"]:
            assert any(
                e["source_node_id"] == source["id"]
                and e["target_node_id"] == image_id
                and e["target_handle"] == "prompt_in"
                for e in edges
            )

    def test_expand_assets_creates_scene_and_prop_nodes(self, client: TestClient) -> None:
        project_id = make_project(client)
        source = self._extracted_node(client, project_id, "extract_assets")

        job = expand_prompts(client, project_id, source["id"]).json()
        assert job["status"] == "success"
        result = job["result"]
        assert result["item_count"] >= 1

        canvas = snapshot(client, project_id)
        created = [n for n in canvas["nodes"] if n["id"] in result["image_node_ids"]]
        types = {n["config"]["asset_type"] for n in created}
        assert types <= {"scene", "prop"}
        assert types, "应至少生成一个资产节点"

    def test_register_assets_creates_drafts(self, client: TestClient) -> None:
        project_id = make_project(client)
        source = self._extracted_node(client, project_id, "extract_characters")

        job = expand_prompts(client, project_id, source["id"], register_assets=True).json()
        assert job["status"] == "success"
        result = job["result"]
        assert result["registered_assets"] == result["item_count"]
        assert len(result["created_asset_ids"]) == result["item_count"]

        assets = client.get(f"{API}/assets", params={"project_id": project_id}).json()
        asset_ids = {item["id"] for item in assets["items"]}
        assert set(result["created_asset_ids"]) <= asset_ids
        for item in assets["items"]:
            if item["id"] in result["created_asset_ids"]:
                assert item["visual_anchor"]

        # ImageNode 回写 asset_id
        canvas = snapshot(client, project_id)
        for node_id in result["image_node_ids"]:
            node = next(n for n in canvas["nodes"] if n["id"] == node_id)
            assert node["config"]["asset_id"] in asset_ids

    def test_expand_without_items_is_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(
            client, project_id, "text", config={"text": "只是普通文本", "action": "expand"}
        )
        response = expand_prompts(client, project_id, node["id"])
        assert response.status_code == 422
        assert "结构化提示词条目" in response.json()["message"]

    def test_expand_on_image_node_is_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "image", config={"prompt": "x"})
        response = expand_prompts(client, project_id, node["id"])
        assert response.status_code == 422
        assert "文本节点" in response.json()["message"]

    def test_expand_missing_node_404(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = expand_prompts(client, project_id, "ghost")
        assert response.status_code == 404

    def test_expand_is_idempotent_for_repeat_calls(self, client: TestClient) -> None:
        """重复展开会再生成一批节点（不覆盖旧节点），便于用户多次尝试。"""
        project_id = make_project(client)
        source = self._extracted_node(client, project_id, "extract_characters")
        first = expand_prompts(client, project_id, source["id"]).json()["result"]
        second = expand_prompts(client, project_id, source["id"]).json()["result"]
        assert set(first["image_node_ids"]).isdisjoint(set(second["image_node_ids"]))


class TestExpandScriptAutoReference:
    def _script_with_shots(self, client: TestClient, project_id: str) -> dict:
        node = add_node(
            client,
            project_id,
            "script",
            title="分镜",
            config={
                "shot_count": 2,
                "style": "悬疑反转短剧",
                "text": "林夏推开天台的门。顾言：你终于来了。",
            },
        )
        run_text(client, project_id, node)
        return node

    def _make_character_image(self, client: TestClient, project_id: str, name: str) -> dict:
        return add_node(
            client,
            project_id,
            "image",
            title=name,
            config={
                "prompt": f"{name} 定妆照",
                "visual_anchor": f"{name} 锚点",
                "asset_type": "character",
            },
        )

    def test_auto_links_matching_character_ref_images(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = self._script_with_shots(client, project_id)
        char_node = self._make_character_image(client, project_id, "林夏")

        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        )
        assert response.status_code == 202
        result = response.json()["result"]
        assert result["shot_count"] == 2

        canvas = snapshot(client, project_id)
        image_ids = set(result["image_node_ids"])
        ref_edges = [
            e
            for e in canvas["edges"]
            if e["source_node_id"] == char_node["id"]
            and e["target_node_id"] in image_ids
            and e["target_handle"] == "ref_images"
        ]
        assert len(ref_edges) == 2, "两个分镜首帧都应自动连上林夏的定妆图"

    def test_auto_links_scene_node(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = self._script_with_shots(client, project_id)
        scene_node = add_node(
            client,
            project_id,
            "image",
            title="深夜天台",
            config={"prompt": "天台场景", "visual_anchor": "天台锚点", "asset_type": "scene"},
        )

        result = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        ).json()["result"]

        canvas = snapshot(client, project_id)
        image_ids = set(result["image_node_ids"])
        scene_edges = [
            e
            for e in canvas["edges"]
            if e["source_node_id"] == scene_node["id"]
            and e["target_node_id"] in image_ids
            and e["target_handle"] == "ref_images"
        ]
        assert len(scene_edges) >= 1

    def test_no_match_creates_no_ref_edge(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = self._script_with_shots(client, project_id)
        unrelated = add_node(
            client,
            project_id,
            "image",
            title="无关画面",
            config={"prompt": "无关", "asset_type": "prop"},
        )
        result = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        ).json()["result"]

        canvas = snapshot(client, project_id)
        image_ids = set(result["image_node_ids"])
        assert not [
            e
            for e in canvas["edges"]
            if e["source_node_id"] == unrelated["id"] and e["target_node_id"] in image_ids
        ]

    def test_script_without_shots_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = add_node(client, project_id, "script", config={"shot_count": 2})
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        )
        assert response.status_code == 422
        assert "分镜数据" in response.json()["message"]


class TestFullNovelPipelineApi:
    """端到端：原文 → 剧本 → 人物/资产提示词 → expand-prompts → 分镜展开自动引用。"""

    def test_novel_pipeline_end_to_end(self, client: TestClient) -> None:
        project_id = make_project(client, "小说全链路")

        novel = add_node(
            client,
            project_id,
            "text",
            title="小说原文",
            config={
                "text": "林夏推开天台的门。顾言站在栏杆边。深夜天台，银色怀表。",
                "action": "passthrough",
            },
        )
        run_text(client, project_id, novel)

        script_text = add_node(
            client,
            project_id,
            "text",
            title="剧本改编",
            config={"action": "novel_to_script", "style": "悬疑反转短剧"},
        )
        client.post(
            f"{PROJECTS}/{project_id}/edges",
            json={
                "source_node_id": novel["id"],
                "source_handle": "text_out",
                "target_node_id": script_text["id"],
                "target_handle": "text_in",
            },
        )
        run_text(client, project_id, script_text)

        # 人物提示词 + expand-prompts（同时创建资产草稿）
        chars = add_node(
            client, project_id, "text", title="人物提示词", config={"action": "extract_characters"}
        )
        client.post(
            f"{PROJECTS}/{project_id}/edges",
            json={
                "source_node_id": script_text["id"],
                "source_handle": "text_out",
                "target_node_id": chars["id"],
                "target_handle": "text_in",
            },
        )
        run_text(client, project_id, chars)
        expanded = expand_prompts(client, project_id, chars["id"], register_assets=True).json()
        assert expanded["status"] == "success"
        assert expanded["result"]["item_count"] >= 1

        # 分镜脚本 + expand-script：应自动匹配到刚展开的人物定妆图
        script = add_node(
            client,
            project_id,
            "script",
            title="分镜脚本",
            config={"shot_count": 2, "style": "悬疑反转短剧"},
        )
        client.post(
            f"{PROJECTS}/{project_id}/edges",
            json={
                "source_node_id": script_text["id"],
                "source_handle": "text_out",
                "target_node_id": script["id"],
                "target_handle": "text_in",
            },
        )
        run_text(client, project_id, script)
        expanded_script = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        ).json()
        assert expanded_script["status"] == "success"
        shot_image_ids = set(expanded_script["result"]["image_node_ids"])

        canvas = snapshot(client, project_id)
        char_image_ids = set(expanded["result"]["image_node_ids"])
        auto_ref_edges = [
            e
            for e in canvas["edges"]
            if e["source_node_id"] in char_image_ids
            and e["target_node_id"] in shot_image_ids
            and e["target_handle"] == "ref_images"
        ]
        assert auto_ref_edges, "分镜首帧应自动引用人物定妆图"

        assets = client.get(f"{API}/assets", params={"project_id": project_id}).json()
        assert assets["meta"]["total"] >= expanded["result"]["registered_assets"]


@pytest.mark.parametrize("action", ["extract_characters", "extract_assets"])
def test_extract_actions_emit_expandable_config(client: TestClient, action: str) -> None:
    project_id = make_project(client)
    node = add_node(
        client,
        project_id,
        "text",
        config={"text": "林夏推开天台的门。顾言：你终于来了。深夜天台。", "action": action},
    )
    run_text(client, project_id, node)
    canvas = snapshot(client, project_id)
    stored = next(n for n in canvas["nodes"] if n["id"] == node["id"])
    assert stored["config"]["extracted_items"]
    expected_kind = "character" if "characters" in action else "asset"
    assert stored["config"]["extracted_kind"] == expected_kind
