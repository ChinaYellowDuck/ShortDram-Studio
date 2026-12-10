"""剪映草稿导出测试：ZIP 结构与 draft_content / draft_meta_info 内容。"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest
from app.providers.media import make_png_bytes, make_wav_bytes
from app.providers.video_render import KenBurnsOptions, ffmpeg_available, render_ken_burns
from app.services.exceptions import ValidationError
from app.services.export_service import SubtitleEntry
from app.services.jianying_service import (
    MICROSECOND,
    DraftClip,
    JianyingDraftOptions,
    JianyingDraftService,
    build_draft_content,
    build_draft_meta_info,
    clips_from_urls,
)
from app.services.storage_service import StorageService

HAS_FFMPEG = ffmpeg_available()


@pytest.fixture
def storage(tmp_path: Path) -> StorageService:
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


@pytest.fixture
def draft_service(storage: StorageService) -> JianyingDraftService:
    return JianyingDraftService(storage)


def make_video(storage: StorageService, *, seed: str, duration_ms: int = 1000) -> str:
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        png = Path(tmpdir) / "f.png"
        png.write_bytes(make_png_bytes(180, 320, seed_text=seed))
        mp4 = Path(tmpdir) / "v.mp4"
        ok = render_ken_burns(
            png.read_bytes(), mp4,
            options=KenBurnsOptions(width=180, height=320, duration_ms=duration_ms),
        )
        assert ok
        _, url = storage.save_bytes(mp4.read_bytes(), f"{seed}.mp4", category="mock/videos")
    return url


def make_audio(storage: StorageService, *, duration_ms: int = 1000, seed: str = "a") -> str:
    _, url = storage.save_bytes(make_wav_bytes(duration_ms), f"{seed}.wav", category="mock/audio")
    return url


def read_zip(storage: StorageService, relative: str) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(storage.read_bytes(relative)))


# ================================================================ 纯函数结构


class TestDraftContentStructure:
    def test_top_level_keys(self) -> None:
        options = JianyingDraftOptions(
            draft_name="草稿",
            video_clips=[DraftClip("/media/v.mp4", "镜头", 1000, 0)],
        )
        content = build_draft_content(options, {"/media/v.mp4": "videos/clip0.mp4"})

        assert content["version"]
        assert content["fps"] == 25.0
        assert set(content["materials"]) == {"videos", "audios", "texts"}
        assert isinstance(content["tracks"], list)

    def test_canvas_config_matches_aspect(self) -> None:
        options = JianyingDraftOptions(aspect_ratio="16:9")
        content = build_draft_content(options, {})
        assert content["canvas_config"] == {"width": 1280, "height": 720, "ratio": "16:9"}

    def test_duration_in_microseconds(self) -> None:
        options = JianyingDraftOptions(
            video_clips=[
                DraftClip("/media/a.mp4", "a", 1000, 0),
                DraftClip("/media/b.mp4", "b", 2000, 1000),
            ]
        )
        content = build_draft_content(options, {})
        # 总时长 = 3000ms = 3 秒 = 3_000_000 微秒
        assert content["duration"] == 3000 * 1000
        assert content["duration"] // MICROSECOND == 3, "MICROSECOND 为 1 秒的微秒数"

    def test_video_track_segments(self) -> None:
        options = JianyingDraftOptions(
            video_clips=[DraftClip("/media/a.mp4", "a", 1000, 0)]
        )
        content = build_draft_content(options, {})
        video_track = next(t for t in content["tracks"] if t["type"] == "video")
        assert len(video_track["segments"]) == 1
        segment = video_track["segments"][0]
        assert segment["target_timerange"]["duration"] == 1000 * 1000
        assert segment["speed"] == 1.0

    def test_audio_track_present_when_audio(self) -> None:
        options = JianyingDraftOptions(audio_clips=[DraftClip("/media/a.wav", "配音", 800, 0)])
        content = build_draft_content(options, {})
        assert any(t["type"] == "audio" for t in content["tracks"])

    def test_no_audio_track_when_none(self) -> None:
        options = JianyingDraftOptions(video_clips=[DraftClip("/media/a.mp4", "a", 1000)])
        content = build_draft_content(options, {})
        assert not any(t["type"] == "audio" for t in content["tracks"])

    def test_text_track_from_subtitles(self) -> None:
        options = JianyingDraftOptions(
            video_clips=[DraftClip("/media/a.mp4", "a", 1000)],
            subtitles=[SubtitleEntry("台词", 0, 1000)],
        )
        content = build_draft_content(options, {})
        text_track = next(t for t in content["tracks"] if t["type"] == "text")
        assert text_track["segments"][0]["content"] == "台词"

    def test_material_paths_are_relative(self) -> None:
        options = JianyingDraftOptions(video_clips=[DraftClip("/media/a.mp4", "a", 1000)])
        content = build_draft_content(options, {"/media/a.mp4": "videos/clip0.mp4"})
        material = content["materials"]["videos"][0]
        assert material["path"] == "videos/clip0.mp4"
        assert material["material_name"] == "clip0.mp4"

    def test_segment_ids_are_unique(self) -> None:
        options = JianyingDraftOptions(
            video_clips=[
                DraftClip("/media/a.mp4", "a", 1000),
                DraftClip("/media/b.mp4", "b", 1000),
            ],
        )
        content = build_draft_content(options, {})
        ids = [m["id"] for m in content["materials"]["videos"]]
        assert len(ids) == len(set(ids)) == 2


class TestDraftMetaInfo:
    def test_required_fields(self) -> None:
        options = JianyingDraftOptions(draft_name="我的草稿", aspect_ratio="9:16")
        meta = build_draft_meta_info(options, "DRAFTID123")

        assert meta["draft_id"] == "DRAFTID123"
        assert meta["draft_name"] == "我的草稿"
        assert meta["draft_canvas_config"] == {"width": 720, "height": 1280, "ratio": "9:16"}
        assert meta["draft_settings"]["fps"] == 25.0

    def test_draft_materials_buckets(self) -> None:
        meta = build_draft_meta_info(JianyingDraftOptions(), "X")
        assert [item["type"] for item in meta["draft_materials"]] == [0, 1, 2, 3]


class TestClipsFromUrls:
    def test_sequential_start_times(self) -> None:
        clips = clips_from_urls(
            [("/m/a.mp4", "a", 1000), ("/m/b.mp4", "b", 2500)]
        )
        assert clips[0].start_ms == 0
        assert clips[1].start_ms == 1000
        assert clips[1].duration_ms == 2500

    def test_zero_duration_clamped(self) -> None:
        clips = clips_from_urls([("/m/a.mp4", "a", 0)])
        assert clips[0].duration_ms >= 1


# ================================================================ ZIP 结构


class TestExportDraftZip:
    @pytest.mark.skipif(not HAS_FFMPEG, reason="本机无 ffmpeg")
    def test_zip_structure_complete(
        self, draft_service: JianyingDraftService, storage: StorageService
    ) -> None:
        video_url = make_video(storage, seed="zv")
        audio_url = make_audio(storage, duration_ms=1000)
        result = draft_service.export_draft(
            JianyingDraftOptions(
                draft_name="完整草稿",
                video_clips=clips_from_urls([(video_url, "镜头1", 1000)]),
                audio_clips=clips_from_urls([(audio_url, "配音", 1000)]),
                subtitles=[SubtitleEntry("台词", 0, 1000)],
            )
        )

        with read_zip(storage, result["relative_path"]) as zf:
            names = zf.namelist()
            prefix = "完整草稿"
            assert f"{prefix}/draft_content.json" in names
            assert f"{prefix}/draft_meta_info.json" in names
            assert any(n.startswith(f"{prefix}/videos/") for n in names)
            assert any(n.startswith(f"{prefix}/audios/") for n in names)
            assert f"{prefix}/subtitles/subtitles.srt" in names

            content = json.loads(zf.read(f"{prefix}/draft_content.json"))
            meta = json.loads(zf.read(f"{prefix}/draft_meta_info.json"))
            assert content["canvas_config"]["ratio"] == "9:16"
            assert meta["draft_name"] == "完整草稿"

    @pytest.mark.skipif(not HAS_FFMPEG, reason="本机无 ffmpeg")
    def test_material_files_are_real(
        self, draft_service: JianyingDraftService, storage: StorageService
    ) -> None:
        video_url = make_video(storage, seed="real")
        result = draft_service.export_draft(
            JianyingDraftOptions(
                draft_name="素材", video_clips=clips_from_urls([(video_url, "v", 1000)])
            )
        )
        with read_zip(storage, result["relative_path"]) as zf:
            videos = [n for n in zf.namelist() if "/videos/" in n and n.endswith(".mp4")]
            assert videos
            data = zf.read(videos[0])
            assert data[4:12] == b"ftypisom", "ZIP 内应是真实 MP4"

    def test_empty_directories_placeholder(
        self, draft_service: JianyingDraftService, storage: StorageService
    ) -> None:
        """只有视频时，audios/subtitles 目录用 .keep 占位保持结构完整。"""
        video_url = make_video_if_possible(storage)
        result = draft_service.export_draft(
            JianyingDraftOptions(
                draft_name="仅视频", video_clips=clips_from_urls([(video_url, "v", 1000)])
            )
        )
        with read_zip(storage, result["relative_path"]) as zf:
            names = zf.namelist()
            assert "仅视频/videos/.keep" not in names, "videos 已有真实素材，不应再放 .keep"
            assert "仅视频/audios/.keep" in names
            assert "仅视频/subtitles/.keep" in names

    def test_requires_any_clip(self, draft_service: JianyingDraftService) -> None:
        with pytest.raises(ValidationError, match="至少需要一个视频或音频"):
            draft_service.export_draft(JianyingDraftOptions())

    def test_missing_material_does_not_crash(
        self, draft_service: JianyingDraftService, storage: StorageService
    ) -> None:
        """素材丢失时应跳过该文件而不是整份草稿失败。"""
        result = draft_service.export_draft(
            JianyingDraftOptions(
                draft_name="缺失素材",
                video_clips=[DraftClip("/media/ghost.mp4", "ghost", 1000, 0)],
            )
        )
        assert result["size_bytes"] > 0
        with read_zip(storage, result["relative_path"]) as zf:
            # 仍应有 JSON 与目录占位
            names = zf.namelist()
            assert "缺失素材/draft_content.json" in names
            assert any(n.endswith(".keep") for n in names)


def make_video_if_possible(storage: StorageService) -> str:
    """无论是否有 ffmpeg，都给出一个可读素材 URL。"""
    if HAS_FFMPEG:
        return make_video(storage, seed="any")
    # 无 ffmpeg 时用 PNG 冒充视频文件（仅测试 ZIP 结构逻辑）
    _, url = storage.save_bytes(make_png_bytes(64, 64), "fake.mp4", category="mock/videos")
    return url
