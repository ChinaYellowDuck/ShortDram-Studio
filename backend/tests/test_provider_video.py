"""视频 Provider 与 VideoExecutor 测试：Ken Burns、占位回退、各运镜与端口收集。"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from app.engine.executors.video_executor import VideoExecutor
from app.models import CanvasNode
from app.providers.base import ProviderUnavailableError
from app.providers.video import (
    ASPECT_SIZES,
    CAMERA_PRESETS,
    KenBurnsOptions,
    KlingVideoProvider,
    MiniMaxVideoProvider,
    MockVideoProvider,
    SeedanceVideoProvider,
    build_video_provider,
    ffmpeg_available,
    find_ffmpeg,
    make_placeholder_mp4,
)
from app.services.canvas_service import CanvasService
from app.services.exceptions import ValidationError
from app.services.project_service import ProjectService
from app.services.storage_service import StorageService

HAS_FFMPEG = ffmpeg_available()


@pytest.fixture
def storage(tmp_path: Path) -> StorageService:
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="视频测试").id


@pytest.fixture
def canvas(db_session) -> CanvasService:  # noqa: ANN001
    return CanvasService(db_session)


# ================================================================ FFmpeg 探测


class TestFfmpegDetection:
    def test_find_ffmpeg_returns_path_or_none(self) -> None:
        result = find_ffmpeg()
        assert result is None or isinstance(result, str)

    def test_ffmpeg_available_matches_find(self) -> None:
        assert ffmpeg_available() is (find_ffmpeg() is not None)


# ================================================================ 占位 MP4


class TestPlaceholderMp4:
    def test_structure(self) -> None:
        data = make_placeholder_mp4(320, 240, 1000)
        assert data[4:8] == b"ftyp"
        assert b"moov" in data
        assert b"mvhd" in data

    def test_starts_with_size_prefix(self) -> None:
        import struct

        data = make_placeholder_mp4()
        size = struct.unpack(">I", data[:4])[0]
        assert data[4:8] == b"ftyp"
        assert size > 8

    def test_is_not_playable_but_parseable(self) -> None:
        """占位文件没有视频轨（莫因为它是合法容器就当成真视频）。"""
        data = make_placeholder_mp4()
        assert b"avc1" not in data
        assert b"mdat" not in data


# ================================================================ Ken Burns 滤镜


class TestKenBurnsFilter:
    def test_zoom_in_expression_has_upper_bound(self) -> None:
        chain = KenBurnsOptions(camera="推镜").filter_chain()
        assert "zoompan" in chain
        assert "1.2800" in chain  # 推镜上限 1.28
        assert chain.endswith("format=yuv420p")

    def test_zoom_out_starts_large(self) -> None:
        chain = KenBurnsOptions(camera="拉镜").filter_chain()
        assert "1.2800" in chain

    @pytest.mark.parametrize("camera", ["平移", "左移", "上移", "固定"])
    def test_pan_directions_produce_x_or_y_expressions(self, camera: str) -> None:
        chain = KenBurnsOptions(camera=camera).filter_chain()
        assert "zoompan" in chain
        assert ":x=" in chain and ":y=" in chain

    def test_unknown_camera_falls_back(self) -> None:
        chain = KenBurnsOptions(camera="穿越").filter_chain()
        assert "zoompan" in chain

    def test_size_reflected_in_filter(self) -> None:
        chain = KenBurnsOptions(width=480, height=854).filter_chain()
        assert "s=480x854" in chain

    def test_fps_and_duration(self) -> None:
        options = KenBurnsOptions(duration_ms=2000, fps=25)
        chain = options.filter_chain()
        assert "fps=25" in chain
        assert "d=50" in chain  # 2s * 25fps

    def test_camera_presets_cover_documented_ones(self) -> None:
        for name in ("推镜", "拉镜", "平移", "固定"):
            assert name in CAMERA_PRESETS

    def test_aspect_sizes(self) -> None:
        assert ASPECT_SIZES["9:16"] == (720, 1280)
        assert ASPECT_SIZES["16:9"] == (1280, 720)
        assert ASPECT_SIZES["1:1"] == (1024, 1024)


# ================================================================ Mock 视频


@pytest.mark.skipif(not HAS_FFMPEG, reason="本机无 ffmpeg，跳过真实渲染断言")
class TestMockVideoWithFfmpeg:
    def test_generates_playable_mp4(self, storage: StorageService) -> None:
        provider = MockVideoProvider(storage=storage)
        result = provider.generate_video(
            "雨夜霓虹", width=192, height=320, duration_ms=1000, camera="推镜"
        )
        data = storage.read_bytes(result.relative_path)
        assert data[4:12] == b"ftypisom"
        assert b"moov" in data
        assert b"avc1" in data, "应有 H.264 视频轨"
        assert result.raw["mode"] == "ffmpeg-ken-burns"
        assert result.raw["placeholder"] is False

    @pytest.mark.parametrize("camera", ["推镜", "拉镜", "平移", "左移", "上移", "固定"])
    def test_all_cameras_render(self, storage: StorageService, camera: str) -> None:
        provider = MockVideoProvider(storage=storage)
        result = provider.generate_video(
            "测试画面", width=128, height=128, duration_ms=800, camera=camera
        )
        data = storage.read_bytes(result.relative_path)
        assert b"avc1" in data
        assert result.raw["camera"] == camera

    def test_uses_first_frame_image(self, storage: StorageService) -> None:
        from app.providers.media import make_png_bytes

        relative, url = storage.save_bytes(
            make_png_bytes(128, 128, seed_text="首帧"), "frame.png", category="test"
        )
        provider = MockVideoProvider(storage=storage)
        result = provider.generate_video(
            "基于首帧", first_frame_url=url, width=128, height=128, duration_ms=800
        )
        assert result.raw["has_first_frame"] is True
        assert storage.exists(result.relative_path)

    def test_missing_first_frame_falls_back_to_placeholder_image(
        self, storage: StorageService
    ) -> None:
        provider = MockVideoProvider(storage=storage)
        result = provider.generate_video(
            "无首帧", first_frame_url="/media/not-exist.png", width=96, height=96, duration_ms=600
        )
        # 仍应产出可解析视频
        assert b"moov" in storage.read_bytes(result.relative_path)


class TestMockVideoFallback:
    def test_strict_mode_error_mentions_ffmpeg(self, storage: StorageService, monkeypatch) -> None:
        """模拟无 ffmpeg 环境：strict 模式给可行动报错。"""
        # render_ken_burns 在 video_render 模块内查找 ffmpeg，patch 该处
        monkeypatch.setattr("app.providers.video_render.find_ffmpeg", lambda: None)
        provider = MockVideoProvider(storage=storage, strict=True)
        with pytest.raises(ProviderUnavailableError, match="ffmpeg"):
            provider.generate_video("x", width=64, height=64, duration_ms=500)

    def test_non_strict_produces_placeholder(self, storage: StorageService, monkeypatch) -> None:
        """无 ffmpeg 且非 strict：产出结构合法占位并明确标记。"""
        monkeypatch.setattr("app.providers.video_render.find_ffmpeg", lambda: None)
        provider = MockVideoProvider(storage=storage)
        result = provider.generate_video("x", width=64, height=64, duration_ms=500)
        data = storage.read_bytes(result.relative_path)
        assert data[4:8] == b"ftyp"
        assert b"moov" in data
        # 占位容器没有真正的 H.264 视频轨
        assert b"mdat" not in data
        assert result.raw["mode"] == "placeholder-mp4"
        assert result.raw["placeholder"] is True


# ================================================================ 远端协议


def _patch_client(handler):  # noqa: ANN001, ANN202
    original = httpx.Client

    def factory(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        kwargs["transport"] = httpx.MockTransport(handler)
        return original(*args, **kwargs)

    return factory


class TestSeedanceProvider:
    def test_submit_poll_download(self, monkeypatch, storage: StorageService) -> None:
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(f"{request.method} {request.url.path}")
            if request.method == "POST":
                body = json.loads(request.content)
                assert body["model"]
                assert any(c["type"] == "text" for c in body["content"])
                return httpx.Response(200, json={"id": "task-1"})
            if request.method == "GET" and "tasks" in str(request.url):
                return httpx.Response(
                    200,
                    json={
                        "status": "succeeded",
                        "content": {"video_url": "https://cdn.example.com/v.mp4"},
                    },
                )
            return httpx.Response(200, content=b"\x00\x00\x00 ftypisom-fake-video")

        monkeypatch.setattr(httpx, "Client", _patch_client(handler))
        provider = SeedanceVideoProvider(api_key="key-1", model_name="seedance-1-0")
        result = provider.generate_video(
            "皑狱", storage=storage, width=128, height=128, duration_ms=1000
        )
        assert result.file_url.startswith("/media/")
        assert any("POST" in c for c in calls)

    def test_missing_key_raises(self, storage: StorageService) -> None:
        with pytest.raises(ProviderUnavailableError):
            SeedanceVideoProvider(api_key=None).generate_video("x", storage=storage)

    def test_failed_task_raises(self, monkeypatch, storage: StorageService) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.method == "POST":
                return httpx.Response(200, json={"id": "t2"})
            return httpx.Response(200, json={"status": "failed"})

        monkeypatch.setattr(httpx, "Client", _patch_client(handler))
        with pytest.raises(Exception, match="失败"):
            SeedanceVideoProvider(api_key="k").generate_video("x", storage=storage)


class TestKlingProvider:
    def test_task_status_mapping(self, monkeypatch, storage: StorageService) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.method == "POST":
                return httpx.Response(200, json={"data": {"task_id": "k1"}})
            if "videos" in str(request.url):
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "task_status": "succeed",
                            "task_result": {"videos": [{"url": "https://cdn/k.mp4"}]},
                        }
                    },
                )
            return httpx.Response(200, content=b"\x00\x00\x00\x08ftypisom")

        monkeypatch.setattr(httpx, "Client", _patch_client(handler))
        result = KlingVideoProvider(api_key="k").generate_video(
            "镜头", first_frame_url="/media/a.png", storage=storage
        )
        assert result.raw["provider"] == "kling"

    def test_payload_contains_image_and_tail(self, monkeypatch, storage: StorageService) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.method == "POST":
                captured.update(json.loads(request.content))
                return httpx.Response(200, json={"data": {"task_id": "k2"}})
            if "videos" in str(request.url):
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "task_status": "succeed",
                            "task_result": {"videos": [{"url": "https://cdn/k.mp4"}]},
                        }
                    },
                )
            return httpx.Response(200, content=b"ftypisom")

        monkeypatch.setattr(httpx, "Client", _patch_client(handler))
        KlingVideoProvider(api_key="k").generate_video(
            "p",
            first_frame_url="/media/f.png",
            last_frame_url="/media/l.png",
            storage=storage,
        )
        assert captured["image"] == "/media/f.png"
        assert captured["image_tail"] == "/media/l.png"


class TestMiniMaxProvider:
    def test_provider_name_and_duration_floor(self, monkeypatch, storage: StorageService) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.method == "POST":
                captured.update(json.loads(request.content))
                return httpx.Response(200, json={"task_id": "m1"})
            if "query" in str(request.url):
                return httpx.Response(200, json={"status": "success", "file_id": "f1"})
            return httpx.Response(200, content=b"ftypisom")

        monkeypatch.setattr(httpx, "Client", _patch_client(handler))
        result = MiniMaxVideoProvider(api_key="k").generate_video(
            "x", storage=storage, duration_ms=1000
        )
        assert captured["duration"] >= 6  # MiniMax 最短 6 秒
        assert result.raw["provider"] == "minimax"


class TestVideoProviderFactory:
    def test_mock(self, storage: StorageService) -> None:
        provider = build_video_provider("mock", api_key=None, storage=storage)
        assert isinstance(provider, MockVideoProvider)

    @pytest.mark.parametrize(
        ("name", "cls"),
        [
            ("seedance", SeedanceVideoProvider),
            ("volcengine", SeedanceVideoProvider),
            ("kling", KlingVideoProvider),
            ("minimax", MiniMaxVideoProvider),
        ],
    )
    def test_remote_providers(self, name: str, cls: type) -> None:
        assert isinstance(build_video_provider(name, api_key="k"), cls)

    def test_unknown_raises(self) -> None:
        with pytest.raises(ProviderUnavailableError, match="不支持"):
            build_video_provider("runway", api_key="k")


# ================================================================ VideoExecutor


class TestVideoExecutor:
    def _node(
        self, canvas: CanvasService, project_id: str, config: dict | None = None
    ) -> CanvasNode:
        return canvas.create_node(project_id, {"node_type": "video", "config": config or {}})

    def test_requires_prompt_or_first_frame(self, db_session, canvas, project_id) -> None:  # noqa: ANN001
        node = self._node(canvas, project_id, {})
        with pytest.raises(ValidationError, match="缺少输入"):
            VideoExecutor(db_session).run(node)

    def test_runs_with_prompt_only(self, db_session, canvas, project_id) -> None:  # noqa: ANN001
        node = self._node(
            canvas, project_id, {"prompt": "雨夜街道", "duration": 1, "aspect_ratio": "16:9"}
        )
        result = VideoExecutor(db_session).run(node)
        assert result["video_url"].endswith(".mp4")
        assert result["aspect_ratio"] == "16:9"
        assert node.status == "success"

    def test_collects_prompt_from_upstream_text(self, db_session, canvas, project_id) -> None:  # noqa: ANN001
        text = canvas.create_node(
            project_id, {"node_type": "text", "config": {"text": "雨夜霓虹"}}
        )
        video = self._node(canvas, project_id, {"duration": 1})
        canvas.create_edge(
            project_id,
            {
                "source_node_id": text.id,
                "source_handle": "text_out",
                "target_node_id": video.id,
                "target_handle": "prompt_in",
            },
        )
        result = VideoExecutor(db_session).run(video)
        assert result["video_url"]
        assert result["duration_ms"] == 1000

    def test_uses_first_frame_from_upstream_image(self, db_session, canvas, project_id) -> None:  # noqa: ANN001
        image = canvas.create_node(project_id, {"node_type": "image", "config": {"prompt": "参考"}})
        video = self._node(canvas, project_id, {"duration": 1})
        canvas.create_edge(
            project_id,
            {
                "source_node_id": image.id,
                "source_handle": "image_out",
                "target_node_id": video.id,
                "target_handle": "first_frame",
            },
        )
        # 先跑图片节点以产生 thumbs
        from app.engine.executors.image_executor import ImageExecutor

        ImageExecutor(db_session).run(image)

        result = VideoExecutor(db_session).run(video)
        take = db_session.get(type(video), video.id)
        assert result["video_url"].endswith(".mp4")
        assert take is not None

    def test_camera_and_duration_persisted_in_meta(self, db_session, canvas, project_id) -> None:  # noqa: ANN001
        node = self._node(
            canvas,
            project_id,
            {"prompt": "镜头", "duration": 2, "camera": "拉镜", "aspect_ratio": "1:1"},
        )
        VideoExecutor(db_session).run(node)

        from app.models import NodeTake
        from sqlalchemy import select

        take = db_session.scalars(
            select(NodeTake).where(NodeTake.node_id == node.id)
        ).first()
        assert take is not None
        assert take.media_type == "video"
        assert take.meta["camera"] == "拉镜"
        assert take.meta["aspect_ratio"] == "1:1"
        assert take.duration_ms == 2000

    def test_cancellation_stops_execution(self, db_session, canvas, project_id) -> None:  # noqa: ANN001
        node = self._node(canvas, project_id, {"prompt": "x"})
        result = VideoExecutor(db_session).run(node, is_cancelled=lambda: True)
        assert result == {}
