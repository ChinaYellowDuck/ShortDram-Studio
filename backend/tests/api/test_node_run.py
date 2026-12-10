"""节点执行 API 测试：run / run-downstream / expand-script 与 Job 轮询。"""

from __future__ import annotations

import time

from app.config import settings
from app.models import CanvasNode, NodeTake
from fastapi.testclient import TestClient
from sqlalchemy import select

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


class TestExpandScript:
    def _prepared_script(self, client: TestClient, project_id: str) -> dict:
        script = add_node(
            client, project_id, "script", config={"story": "深夜他推开那扇门", "shot_count": 2}
        )
        client.post(f"{PROJECTS}/{project_id}/nodes/{script['id']}/run", json={"wait": True})
        return script

    def test_expands_to_image_video_audio(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = self._prepared_script(client, project_id)

        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        )
        assert response.status_code == 202, response.text
        job = response.json()
        assert job["status"] == "success"
        result = job["result"]

        assert result["shot_count"] == 2
        assert len(result["image_node_ids"]) == 2
        assert len(result["video_node_ids"]) == 2
        # mock 的台词可能为空，音频数量 <= 2
        assert len(result["audio_node_ids"]) <= 2

    def test_created_nodes_are_linked(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = self._prepared_script(client, project_id)
        result = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        ).json()["result"]

        edges = snapshot(client, project_id)["edges"]
        image_ids = set(result["image_node_ids"])
        video_ids = set(result["video_node_ids"])

        # 脚本 -> 图片
        assert any(
            e["source_node_id"] == script["id"] and e["target_node_id"] in image_ids
            for e in edges
        )
        # 图片 -> 视频（首帧）
        assert any(
            e["source_node_id"] in image_ids and e["target_node_id"] in video_ids
            for e in edges
        )

    def test_layout_is_columned(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = self._prepared_script(client, project_id)
        result = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        ).json()["result"]

        nodes = nodes_map(client, project_id)
        xs = [nodes[nid]["position_x"] for nid in result["image_node_ids"]]
        assert xs == sorted(xs)
        assert len(set(xs)) == len(xs), "每个镜头应占一列"

    def test_skip_video_and_audio_options(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = self._prepared_script(client, project_id)
        result = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script",
            json={"create_video": False, "create_audio": False},
        ).json()["result"]
        assert len(result["image_node_ids"]) == 2
        assert result["video_node_ids"] == []
        assert result["audio_node_ids"] == []

    def test_script_without_shots_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = add_node(client, project_id, "script", config={"story": "未运行过"})
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        )
        assert response.status_code == 422
        assert "尚无分镜数据" in response.json()["message"]

    def test_non_script_node_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text", config={"text": "x"})
        response = client.post(
            f"{PROJECTS}/{project_id}/nodes/{node['id']}/expand-script", json={}
        )
        assert response.status_code == 422
        assert "只有脚本节点" in response.json()["message"]

    def test_custom_title_prefix(self, client: TestClient) -> None:
        project_id = make_project(client)
        script = self._prepared_script(client, project_id)
        result = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script",
            json={"title_prefix": "分镜", "create_video": False, "create_audio": False},
        ).json()["result"]
        nodes = nodes_map(client, project_id)
        assert "分镜1" in nodes[result["image_node_ids"][0]]["title"]


# ================================================================ Job 接口


class TestJobApi:
    def _create_job(self, client: TestClient, project_id: str) -> dict:
        node = add_node(client, project_id, "text", config={"text": "任务"})
        return client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={}).json()

    def test_get_job(self, client: TestClient) -> None:
        project_id = make_project(client)
        job = self._create_job(client, project_id)
        wait_job(client, job["id"])
        fetched = client.get(f"{JOBS}/{job['id']}").json()
        assert fetched["id"] == job["id"]
        assert fetched["job_type"] == "node_run"

    def test_get_missing_job_404(self, client: TestClient) -> None:
        assert client.get(f"{JOBS}/ghost").status_code == 404

    def test_list_jobs_by_project(self, client: TestClient) -> None:
        project_id = make_project(client)
        self._create_job(client, project_id)
        self._create_job(client, project_id)
        body = client.get(JOBS, params={"project_id": project_id}).json()
        assert body["meta"]["total"] == 2

    def test_list_jobs_filter_by_status(self, client: TestClient) -> None:
        project_id = make_project(client)
        job = self._create_job(client, project_id)
        wait_job(client, job["id"])
        body = client.get(JOBS, params={"project_id": project_id, "status": "success"}).json()
        assert body["meta"]["total"] >= 1

    def test_cancel_completed_job_conflicts(self, client: TestClient) -> None:
        project_id = make_project(client)
        job = self._create_job(client, project_id)
        wait_job(client, job["id"])
        response = client.post(f"{JOBS}/{job['id']}/cancel")
        assert response.status_code == 409

    def test_cancel_pending_job(self, client: TestClient) -> None:
        project_id = make_project(client)
        job = self._create_job(client, project_id)
        # 立刻取消（可能已完成，两种情况都可接受，但不应 500）
        response = client.post(f"{JOBS}/{job['id']}/cancel")
        assert response.status_code in {200, 409}
        if response.status_code == 200:
            assert response.json()["status"] == "cancelled"

    def test_duplicate_run_rejected_while_active(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = add_node(client, project_id, "text", config={"text": "重复提交"})
        first = client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={})
        assert first.status_code == 202
        # 若首个任务尚未结束，第二个请求应 409
        if first.json()["status"] in {"pending", "running"}:
            second = client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={})
            assert second.status_code == 409
        wait_job(client, first.json()["id"])

    def test_delete_job_record(self, client: TestClient) -> None:
        project_id = make_project(client)
        job = self._create_job(client, project_id)
        wait_job(client, job["id"])
        assert client.delete(f"{JOBS}/{job['id']}").status_code == 200
        assert client.get(f"{JOBS}/{job['id']}").status_code == 404


# ================================================================ 端到端闭环


class TestEndToEndLoop:
    def test_text_image_script_expand_full_loop(self, client: TestClient) -> None:
        """文本 → 角色参考图 → 脚本拆镜 → 一键铺画布 → 批量生图与配音。"""
        project_id = make_project(client, "完整闭环")

        # 1) 文本 → 角色参考图
        text = add_node(client, project_id, "text", config={"text": "一个冷静的女主角"})
        client.post(f"{PROJECTS}/{project_id}/nodes/{text['id']}/run", json={"wait": True})

        image = add_node(client, project_id, "image", config={"width": 64, "height": 64})
        connect(client, project_id, text, "text_out", image, "prompt_in")
        client.post(f"{PROJECTS}/{project_id}/nodes/{image['id']}/run", json={"wait": True})

        nodes = nodes_map(client, project_id)
        assert nodes[image["id"]]["takes"], "角色参考图应产出"

        # 2) 脚本拆镜（引用上游文本）
        script = add_node(client, project_id, "script", config={"shot_count": 2})
        connect(client, project_id, text, "text_out", script, "text_in")
        client.post(f"{PROJECTS}/{project_id}/nodes/{script['id']}/run", json={"wait": True})
        assert len(nodes_map(client, project_id)[script["id"]]["config"]["shots"]) == 2

        # 3) 一键铺画布
        expanded = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/expand-script", json={}
        ).json()["result"]
        assert expanded["image_node_ids"]

        # 4) 批量跑下游（图片 + 视频之外的可执行节点 + 音频）
        run = client.post(
            f"{PROJECTS}/{project_id}/nodes/{script['id']}/run-downstream",
            json={"wait": True},
        ).json()
        assert run["status"] == "success"
        assert run["result"]["failed"] == []

        # 5) 所有图片节点应产出 PNG
        final = nodes_map(client, project_id)
        image_ids = expanded["image_node_ids"]
        produced = [nid for nid in image_ids if final[nid]["takes"]]
        assert produced, "批量生图应至少产出一张"
        for nid in produced:
            take = final[nid]["takes"][0]
            assert take["file_url"].startswith("/media/")
            assert client.get(take["file_url"]).status_code == 200


# ================================================================ 内部一致性


class TestTakeInvariants:
    def test_only_one_selected_take_per_node(self, client: TestClient, db_session) -> None:  # noqa: ANN001
        project_id = make_project(client)
        node = add_node(client, project_id, "text", config={"text": "多版本"})
        for _ in range(3):
            client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True})

        takes = list(
            db_session.scalars(
                select(NodeTake).where(NodeTake.node_id == node["id"]).order_by(NodeTake.created_at)
            ).all()
        )
        assert len(takes) == 3
        assert sum(1 for take in takes if take.is_selected) == 1

    def test_node_selected_take_points_to_existing(self, client: TestClient, db_session) -> None:  # noqa: ANN001
        project_id = make_project(client)
        node = add_node(client, project_id, "audio", config={"text": "台词"})
        client.post(f"{PROJECTS}/{project_id}/nodes/{node['id']}/run", json={"wait": True})

        stored = db_session.get(CanvasNode, node["id"])
        assert stored is not None
        db_session.refresh(stored)
        take = db_session.get(NodeTake, stored.selected_take_id)
        assert take is not None and take.node_id == stored.id
