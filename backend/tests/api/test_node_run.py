"""节点执行 API 测试：run / run-downstream / expand-script 与 Job 轮询。"""

from __future__ import annotations

import time

from app.config import settings
from fastapi.testclient import TestClient

PROJECTS = f"{settings.api_v1_prefix}/projects"
JOBS = f"{settings.api_v1_prefix}/jobs"


def make_project(client: TestClient, name: str = "执行项目") -> str:
    return client.post(PROJECTS, json={"name": name}).json()["id"]


def add_node(client: TestClient, project_id: str, node_type: str, **kwargs) -> dict:
    response = client.post(
        f"{PROJECTS}/{project_id}/nodes", json={"node_type": node_type, **kwargs}
    )
    assert response.status_code == 201, response.text
    return response.json()


def connect(client: TestClient, project_id: str, src: dict, sh: str, tgt: dict, th: str) -> dict:
    response = client.post(
        f"{PROJECTS}/{project_id}/edges",
        json={
            "source_node_id": src["id"],
            "source_handle": sh,
            "target_node_id": tgt["id"],
            "target_handle": th,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def wait_job(client: TestClient, job_id: str, timeout: float = 30.0) -> dict:
    """轮询直到任务终结。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"{JOBS}/{job_id}").json()
        if job["status"] in {"success", "failed", "cancelled"}:
            return job
        time.sleep(0.05)
    raise AssertionError(f"任务 {job_id} 超时未结束")


def snapshot(client: TestClient, project_id: str) -> dict:
    return client.get(f"{PROJECTS}/{project_id}/canvas").json()


def nodes_map(client: TestClient, project_id: str) -> dict[str, dict]:
    return {node["id"]: node for node in snapshot(client, project_id)["nodes"]}


# ================================================================ 单节点运行


class TestRunNode:
    def test_run_text_node_wait_true(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text", config={"text": "一个悬疑开场"})

        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True}
        )
        assert response.status_code == 202, response.text
        job = response.json()
        assert job["status"] == "success"
        assert job["progress"] == 100.0

        nodes = nodes_map(client, project_id)
        executed = nodes[node["id"]]
        assert executed["status"] == "success"
        assert executed["takes"], "应生成至少一个 Take"
        assert executed["takes"][0]["media_type"] == "text"
        assert executed["selected_take_id"]

    def test_run_image_node_generates_png(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(
            client, project_id, "image", config={"prompt": "雨夜街道", "width": 64, "height": 64}
        )
        job = client.post(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True}
        ).json()
        assert job["status"] == "success"

        take = job["result"].get("result")
        nodes = nodes_map(client, project_id)
        image_take = nodes[node["id"]]["takes"][0]
        assert image_take["file_url"].startswith("/media/")
        assert take is not None or image_take["file_url"]

        served = client.get(image_take["file_url"])
        assert served.status_code == 200
        assert served.content.startswith(b"\x89PNG")

    def test_run_audio_node_has_duration(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "audio", config={"text": "这是一句测试台词"})
        client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True})

        nodes = nodes_map(client, project_id)
        take = nodes[node["id"]]["takes"][0]
        assert take["media_type"] == "audio"
        assert take["duration_ms"] > 0
        assert client.get(take["file_url"]).status_code == 200

    def test_run_script_node_writes_shots(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(
            client, project_id, "script", config={"story": "深夜他推开那扇门", "shot_count": 3}
        )
        client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True})

        nodes = nodes_map(client, project_id)
        assert len(nodes[node["id"]]["config"]["shots"]) == 3
        assert nodes[node["id"]]["takes"][0]["media_type"] == "script"

    def test_run_unknown_node_404(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.post(f"{PROJECTS}/{project_id}/nodes/ghost/run", json={"wait": True})
        assert response.status_code == 404

    def test_run_video_node_now_supported(self, client: TestClient) -> None:
        """M4 起视频节点可执行（NodeTake 写入 mp4）。"""
        project_id = make_project(client)
        node = add_node(
            client,
            project_id,
            "video",
            config={"prompt": "雨夜街道推镜", "duration": 1, "aspect_ratio": "1:1"},
        )
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True}
        )
        assert response.status_code == 202, response.text
        assert response.json()["status"] == "success"

        take = nodes_map(client, project_id)[node["id"]]["takes"][0]
        assert take["media_type"] == "video"
        assert take["file_url"].endswith(".mp4")
        served = client.get(take["file_url"])
        assert served.status_code == 200
        assert served.content[4:12] == b"ftypisom"

    def test_run_video_without_input_rejected(self, client: TestClient) -> None:
        """既无提示词也无首帧图时应明确报错。"""
        project_id = make_project(client)
        node = add_node(client, project_id, "video", config={})
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True}
        )
        assert response.status_code == 422
        assert "缺少输入" in response.json()["message"]

    def test_run_group_node_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "group")
        response = client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={})
        assert response.status_code == 422

    def test_empty_text_node_fails_cleanly(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text", config={})
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True}
        )
        # 同步模式下领域异常直接以 422 返回
        assert response.status_code == 422

    def test_async_mode_returns_job_and_completes(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text", config={"text": "异步执行"})

        response = client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={})
        assert response.status_code == 202
        job = response.json()
        assert job["status"] in {"pending", "running", "success"}
        assert job["poll_url"].endswith(job["id"])

        done = wait_job(client, job["id"])
        assert done["status"] == "success"
        assert done["progress"] == 100.0


# ================================================================ 局部重算


class TestRunDownstream:
    def test_recomputes_topological_chain(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text", config={"text": "上游故事"})
        image = add_node(
            client, project_id, "image", config={"prompt": "画面", "width": 32, "height": 32}
        )
        connect(client, project_id, text, "text_out", image, "prompt_in")

        job = client.post(
            f"{PROJECTS}/{project_id}/nodes/{text['id']}/run-downstream",
            json={"wait": True, "include_self": True},
        ).json()

        assert job["status"] == "success"
        result = job["result"]
        assert result["total"] == 2
        # 拓扑序：上游先于下游
        order = result["order"]
        assert order.index(text["id"]) < order.index(image["id"])
        assert len(result["executed"]) == 2
        assert result["failed"] == []

    def test_include_self_false_skips_root(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text", config={"text": "上游"})
        image = add_node(
            client, project_id, "image", config={"prompt": "x", "width": 32, "height": 32}
        )
        connect(client, project_id, text, "text_out", image, "prompt_in")

        job = client.post(
            f"{PROJECTS}/{project_id}/nodes/{text['id']}/run-downstream",
            json={"wait": True, "include_self": False},
        ).json()
        assert job["result"]["order"] == [image["id"]]

    def test_leaf_node_without_downstream_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text", config={"text": "x"})
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}/run-downstream",
            json={"wait": True, "include_self": False},
        )
        assert response.status_code == 422
        assert "没有可执行的下游" in response.json()["message"]

    def test_includes_video_node_in_downstream(self, client: TestClient) -> None:
        """M4 起 video 也是可执行节点，应被纳入拓扑集合。"""
        project_id = make_project(client)
        text = add_node(client, project_id, "text", config={"text": "上游"})
        image = add_node(
            client, project_id, "image", config={"prompt": "x", "width": 32, "height": 32}
        )
        video = add_node(client, project_id, "video", config={"duration": 1})
        connect(client, project_id, text, "text_out", image, "prompt_in")
        connect(client, project_id, image, "image_out", video, "first_frame")

        job = client.post(
            f"{PROJECTS}/{project_id}/nodes/{text['id']}/run-downstream",
            json={"wait": True},
        ).json()
        assert job["status"] == "success"
        assert job["result"]["total"] == 3
        assert video["id"] in job["result"]["order"]
        # 拓扑序：图片先于视频
        order = job["result"]["order"]
        assert order.index(image["id"]) < order.index(video["id"])

    def test_node_status_becomes_success(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text", config={"text": "一段文本"})
        client.post(
            f"{PROJECTS}/{project_id}/nodes/{text['id']}/run-downstream",
            json={"wait": True},
        )
        assert nodes_map(client, project_id)[text["id"]]["status"] == "success"

    def test_script_then_downstream_chain(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = add_node(
            client, project_id, "script", config={"story": "故事", "shot_count": 2}
        )
        audio = add_node(client, project_id, "audio", config={})
        connect(client, project_id, script, "shots_out", audio, "text_in")

        job = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/run-downstream",
            json={"wait": True},
        ).json()
        assert job["status"] == "success"
        nodes = nodes_map(client, project_id)
        assert nodes[audio["id"]]["takes"], "下游音频应生成 Take"


# ================================================================ 脚本展开
