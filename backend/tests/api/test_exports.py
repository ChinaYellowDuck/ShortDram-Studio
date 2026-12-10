"""导出 API 测试：候选素材、MP4 异步/同步导出、剪映草稿导出。"""

from __future__ import annotations

import io
import time
import zipfile

import pytest
from app.config import settings
from app.providers.video_render import ffmpeg_available
from app.services.export_service import ASPECT_SIZES
from fastapi.testclient import TestClient

API = settings.api_v1_prefix
PROJECTS = f"{API}/projects"
HAS_FFMPEG = ffmpeg_available()

requires_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="本机无 ffmpeg")


def make_project(client: TestClient, name: str = "导出项目") -> str:
    return client.post(PROJECTS, json={"name": name}).json()["id"]


def add_node(client: TestClient, project_id: str, node_type: str, **kwargs) -> dict:
    response = client.post(
        f"{PROJECTS}/{project_id}/nodes", json={"node_type": node_type, **kwargs}
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_edge(client: TestClient, project_id: str, src: dict, sh: str, tgt: dict, th: str) -> None:
    client.post(
        f"{PROJECTS}/{project_id}/edges",
        json={
            "source_node_id": src["id"],
            "source_handle": sh,
            "target_node_id": tgt["id"],
            "target_handle": th,
        },
    )


def run_node(client: TestClient, project_id: str, node_id: str) -> dict:
    return client.post(
        f"{PROJECTS}/{project_id}/nodes/{node_id}/run", json={"wait": True}
    ).json()


def wait_job(client: TestClient, job_id: str, timeout: float = 180.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"{API}/jobs/{job_id}").json()
        if job["status"] in {"success", "failed", "cancelled"}:
            return job
        time.sleep(0.1)
    raise AssertionError(f"job {job_id} 超时")


def build_video_node(client: TestClient, project_id: str, title: str = "镜头") -> dict:
    """建一个可执行的视频节点（带 prompt）。"""
    return add_node(
        client,
        project_id,
        "video",
        title=title,
        config={"prompt": f"{title} 画面", "duration": 1, "aspect_ratio": "9:16"},
    )


# ================================================================ 候选素材


class TestExportCandidates:
    def test_empty_project(self, client: TestClient) -> None:
        project_id = make_project(client)
        body = client.get(f"{PROJECTS}/{project_id}/exports/candidates").json()
        assert body["videos"] == []
        assert body["audios"] == []
        assert set(body["aspect_options"]) == {"9:16", "16:9", "1:1"}

    def test_lists_nodes_with_takes(self, client: TestClient) -> None:
        project_id = make_project(client)
        video = build_video_node(client, project_id, "镜头A")
        run_node(client, project_id, video["id"])

        body = client.get(f"{PROJECTS}/{project_id}/exports/candidates").json()
        assert body["video_count"] == 1
        item = body["videos"][0]
        assert item["node_id"] == video["id"]
        assert item["file_url"].endswith(".mp4")
        assert item["duration_ms"] == 1000

    def test_excludes_nodes_without_takes(self, client: TestClient) -> None:
        project_id = make_project(client)
        build_video_node(client, project_id, "未运行")
        body = client.get(f"{PROJECTS}/{project_id}/exports/candidates").json()
        assert body["video_count"] == 0

    def test_lists_audio_separately(self, client: TestClient) -> None:
        project_id = make_project(client)
        audio = add_node(client, project_id, "audio", config={"text": "一句台词"})
        run_node(client, project_id, audio["id"])

        body = client.get(f"{PROJECTS}/{project_id}/exports/candidates").json()
        assert body["audio_count"] == 1
        assert body["videos"] == []

    def test_unknown_project_404(self, client: TestClient) -> None:
        assert client.get(f"{PROJECTS}/ghost/exports/candidates").status_code == 404


# ================================================================ MP4 导出


@requires_ffmpeg
class TestExportMp4Api:
    def _prepare(self, client: TestClient) -> tuple[str, list[str], list[str]]:
        project_id = make_project(client)
        video_ids: list[str] = []
        for index in range(2):
            node = build_video_node(client, project_id, f"镜头{index + 1}")
            run_node(client, project_id, node["id"])
            video_ids.append(node["id"])

        audio = add_node(client, project_id, "audio", config={"text": "配音台词"})
        run_node(client, project_id, audio["id"])
        return project_id, video_ids, [audio["id"]]

    def test_sync_export_produces_mp4(self, client: TestClient) -> None:
        project_id, video_ids, audio_ids = self._prepare(client)

        response = client.post(
            f"{PROJECTS}/{project_id}/exports/mp4/sync",
            json={
                "video_node_ids": video_ids,
                "audio_node_ids": audio_ids,
                "aspect_ratio": "9:16",
                "burn_subtitles": True,
            },
        )
        assert response.status_code == 200, response.text
        body = response.json()

        assert body["size_bytes"] > 0
        assert body["clip_count"] == 2
        assert body["audio_count"] == 1
        assert (body["width"], body["height"]) == ASPECT_SIZES["9:16"]
        assert body["file_url"].startswith("/media/exports/mp4/")

        # 下载产物并校验是真 MP4
        served = client.get(body["file_url"])
        assert served.status_code == 200
        assert served.content[4:12] == b"ftypisom"
        assert b"avc1" in served.content
        assert b"mp4a" in served.content

    @pytest.mark.parametrize("aspect", ["9:16", "16:9", "1:1"])
    def test_aspect_variants(self, client: TestClient, aspect: str) -> None:
        project_id = make_project(client)
        node = build_video_node(client, project_id)
        run_node(client, project_id, node["id"])

        body = client.post(
            f"{PROJECTS}/{project_id}/exports/mp4/sync",
            json={
                "video_node_ids": [node["id"]],
                "aspect_ratio": aspect,
                "burn_subtitles": False,
            },
        ).json()
        assert (body["width"], body["height"]) == ASPECT_SIZES[aspect]

    def test_async_export_returns_job(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = build_video_node(client, project_id)
        run_node(client, project_id, node["id"])

        response = client.post(
            f"{PROJECTS}/{project_id}/exports/mp4",
            json={"video_node_ids": [node["id"]], "burn_subtitles": False},
        )
        assert response.status_code == 202, response.text
        job = response.json()
        assert job["job_type"] == "export"

        finished = wait_job(client, job["id"])
        assert finished["status"] == "success"
        assert finished["result"]["file_url"].startswith("/media/")

    def test_preserves_node_order(self, client: TestClient) -> None:
        project_id = make_project(client)
        first = build_video_node(client, project_id, "第一镜")
        second = build_video_node(client, project_id, "第二镜")
        run_node(client, project_id, first["id"])
        run_node(client, project_id, second["id"])

        body = client.post(
            f"{PROJECTS}/{project_id}/exports/mp4/sync",
            json={
                "video_node_ids": [second["id"], first["id"]],
                "burn_subtitles": False,
            },
        ).json()
        titles = [item["title"] for item in body["timeline"]]
        assert titles == ["第二镜", "第一镜"]

    def test_requires_video_ids(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.post(
            f"{PROJECTS}/{project_id}/exports/mp4", json={"video_node_ids": []}
        )
        assert response.status_code == 422

    def test_node_without_take_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = build_video_node(client, project_id, "未运行")
        response = client.post(
            f"{PROJECTS}/{project_id}/exports/mp4/sync",
            json={"video_node_ids": [node["id"]]},
        )
        assert response.status_code == 422
        assert "还没有生成产物" in response.json()["message"]

    def test_wrong_node_type_rejected(self, client: TestClient) -> None:
        project_id = make_project(client)
        text = add_node(client, project_id, "text", config={"text": "x"})
        response = client.post(
            f"{PROJECTS}/{project_id}/exports/mp4/sync",
            json={"video_node_ids": [text["id"]]},
        )
        assert response.status_code == 422
        assert "不能放入 video 轨道" in response.json()["message"]

    def test_custom_subtitles(self, client: TestClient) -> None:
        project_id = make_project(client)
        node = build_video_node(client, project_id)
        run_node(client, project_id, node["id"])

        body = client.post(
            f"{PROJECTS}/{project_id}/exports/mp4/sync",
            json={
                "video_node_ids": [node["id"]],
                "burn_subtitles": True,
                "subtitles": [{"text": "自定义字幕", "start_ms": 0, "end_ms": 800}],
            },
        ).json()
        assert body["subtitle_count"] == 1
        assert body["has_subtitles"] is True


# ================================================================ 剪映草稿


@requires_ffmpeg
class TestExportJianyingApi:
    def test_export_draft_zip(self, client: TestClient) -> None:
        project_id = make_project(client)
        video = build_video_node(client, project_id, "镜头1")
        run_node(client, project_id, video["id"])
        audio = add_node(client, project_id, "audio", config={"text": "台词"})
        run_node(client, project_id, audio["id"])

        response = client.post(
            f"{PROJECTS}/{project_id}/exports/jianying",
            json={
                "video_node_ids": [video["id"]],
                "audio_node_ids": [audio["id"]],
                "draft_name": "接口草稿",
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()

        assert body["draft_name"] == "接口草稿"
        assert body["video_count"] == 1
        assert body["audio_count"] == 1
        assert body["file_url"].endswith(".zip")

        served = client.get(body["file_url"])
        assert served.status_code == 200

        with zipfile.ZipFile(io.BytesIO(served.content)) as zf:
            names = zf.namelist()
            assert "接口草稿/draft_content.json" in names
            assert "接口草稿/draft_meta_info.json" in names
            assert any("/videos/" in n and n.endswith(".mp4") for n in names)
            assert any("/audios/" in n for n in names)

    def test_draft_json_is_valid(self, client: TestClient) -> None:
        import json

        project_id = make_project(client)
        video = build_video_node(client, project_id)
        run_node(client, project_id, video["id"])

        body = client.post(
            f"{PROJECTS}/{project_id}/exports/jianying",
            json={"video_node_ids": [video["id"]], "draft_name": "结构校验"},
        ).json()

        served = client.get(body["file_url"])
        with zipfile.ZipFile(io.BytesIO(served.content)) as zf:
            content = json.loads(zf.read("结构校验/draft_content.json"))
            meta = json.loads(zf.read("结构校验/draft_meta_info.json"))

        assert content["canvas_config"]["width"] == 720
        assert any(track["type"] == "video" for track in content["tracks"])
        assert meta["draft_id"]

    def test_requires_any_node(self, client: TestClient) -> None:
        project_id = make_project(client)
        response = client.post(f"{PROJECTS}/{project_id}/exports/jianying", json={})
        assert response.status_code == 422

    def test_audio_only_draft(self, client: TestClient) -> None:
        project_id = make_project(client)
        audio = add_node(client, project_id, "audio", config={"text": "旁白"})
        run_node(client, project_id, audio["id"])

        body = client.post(
            f"{PROJECTS}/{project_id}/exports/jianying",
            json={"video_node_ids": [], "audio_node_ids": [audio["id"]], "draft_name": "纯音频"},
        ).json()
        assert body["audio_count"] == 1
        assert body["video_count"] == 0


# ================================================================ OpenAPI 契约


class TestExportOpenApiContract:
    EXPECTED = {
        "/api/v1/projects/{project_id}/exports/candidates",
        "/api/v1/projects/{project_id}/exports/mp4",
        "/api/v1/projects/{project_id}/exports/mp4/sync",
        "/api/v1/projects/{project_id}/exports/jianying",
        "/api/v1/projects/{project_id}/exports/download-url",
    }

    def test_all_export_paths(self, client: TestClient) -> None:
        paths = set(client.get("/api/openapi.json").json()["paths"])
        missing = self.EXPECTED - paths
        assert not missing, f"缺少路由：{sorted(missing)}"
