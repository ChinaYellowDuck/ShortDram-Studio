"""VideoExecutor 测试：入边收集、参数持久化、取消。"""

from __future__ import annotations

from pathlib import Path

import pytest
from app.engine.executors.video_executor import VideoExecutor
from app.models import CanvasNode, NodeTake
from app.providers.video import ffmpeg_available
from app.services.canvas_service import CanvasService
from app.services.exceptions import ValidationError
from app.services.project_service import ProjectService
from app.services.storage_service import StorageService
from sqlalchemy import select

HAS_FFMPEG = ffmpeg_available()
requires_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="本机无 ffmpeg")


@pytest.fixture
def storage(tmp_path: Path) -> StorageService:
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


@pytest.fixture
def project_id(db_session) -> str:
    return ProjectService(db_session).create_project(name="视频测试").id


@pytest.fixture
def canvas(db_session) -> CanvasService:
    return CanvasService(db_session)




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
