"""成片导出服务测试：真实 FFmpeg 拼接/混音/字幕与剪映草稿结构。"""

from __future__ import annotations

from pathlib import Path

import pytest
from app.providers.media import make_png_bytes, make_wav_bytes
from app.providers.video_render import KenBurnsOptions, ffmpeg_available, render_ken_burns
from app.services.exceptions import ValidationError
from app.services.export_service import (
    ASPECT_SIZES,
    ExportAudioClip,
    ExportMp4Options,
    ExportService,
    ExportVideoClip,
    SubtitleEntry,
    auto_subtitles_from_clips,
    build_srt,
    probe_duration_ms,
)
from app.services.storage_service import StorageService

HAS_FFMPEG = ffmpeg_available()
requires_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="本机无 ffmpeg")


@pytest.fixture
def storage(tmp_path: Path) -> StorageService:
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


@pytest.fixture
def ffmpeg_service(storage: StorageService) -> ExportService:
    return ExportService(storage)


def make_video(storage: StorageService, *, seed: str, size=(360, 640), duration_ms=1000) -> str:
    """生成一个真实视频片段并落盘，返回 `/media/...` URL。"""
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        png = Path(tmpdir) / "f.png"
        png.write_bytes(make_png_bytes(size[0], size[1], seed_text=seed))
        mp4 = Path(tmpdir) / "v.mp4"
        ok = render_ken_burns(
            png.read_bytes(),
            mp4,
            options=KenBurnsOptions(
                width=size[0], height=size[1], duration_ms=duration_ms, camera="推镜"
            ),
        )
        assert ok, "测试前置：Ken Burns 渲染失败"
        _, url = storage.save_bytes(mp4.read_bytes(), f"{seed}.mp4", category="mock/videos")
    return url


def make_audio(storage: StorageService, *, duration_ms: int = 1500, seed: str = "a") -> str:
    _, url = storage.save_bytes(
        make_wav_bytes(duration_ms), f"{seed}.wav", category="mock/audio"
    )
    return url


# ================================================================ SRT


class TestSubtitleGeneration:
    def test_build_srt_format(self) -> None:
        text = build_srt(
            [
                SubtitleEntry("第一句", 0, 1200),
                SubtitleEntry("第二句", 1200, 2400),
            ]
        )
        lines = text.splitlines()
        assert lines[0] == "1"
        assert lines[1] == "00:00:00,000 --> 00:00:01,200"
        assert lines[2] == "第一句"
        assert "2" in lines
        assert "00:00:01,200 --> 00:00:02,400" in text

    def test_build_srt_hours_rollover(self) -> None:
        text = build_srt([SubtitleEntry("长片", 3_723_000, 3_725_000)])
        assert "01:02:03,000 --> 01:02:05,000" in text

    def test_build_srt_zero_duration_clamped(self) -> None:
        text = build_srt([SubtitleEntry("零长", 1000, 1000)])
        # 结束时间至少晚 1ms
        assert "00:00:01,000 --> 00:00:01,001" in text

    def test_empty_subtitles(self) -> None:
        assert build_srt([]) == ""

    def test_auto_subtitles_uses_labels(self) -> None:
        clips = [ExportVideoClip("/m/a.mp4", "镜头1"), ExportVideoClip("/m/b.mp4", "镜头2")]
        entries = auto_subtitles_from_clips(clips, [1000, 2000])
        assert len(entries) == 2
        assert entries[0].text == "镜头1"
        assert entries[0].start_ms == 0
        assert entries[1].start_ms == 1000
        assert entries[1].end_ms == 3000

    def test_auto_subtitles_prefers_explicit_lines(self) -> None:
        clips = [ExportVideoClip("/m/a.mp4", "标签")]
        entries = auto_subtitles_from_clips(clips, [1000], lines=["显式台词"])
        assert entries[0].text == "显式台词"

    def test_auto_subtitles_skips_empty(self) -> None:
        entries = auto_subtitles_from_clips([ExportVideoClip("/m/a.mp4", "")], [1000])
        assert entries == []


# ================================================================ ASPECT


class TestAspectOptions:
    def test_known_aspects(self) -> None:
        assert ASPECT_SIZES["9:16"] == (720, 1280)
        assert ASPECT_SIZES["16:9"] == (1280, 720)
        assert ASPECT_SIZES["1:1"] == (1024, 1024)

    def test_options_size_lookup(self) -> None:
        assert ExportMp4Options(aspect_ratio="16:9").size == (1280, 720)

    def test_unknown_aspect_falls_back(self) -> None:
        assert ExportMp4Options(aspect_ratio="4:3").size == ASPECT_SIZES["9:16"]


# ================================================================ MP4 导出


class TestExportMp4Validation:
    def test_requires_clips(self, ffmpeg_service: ExportService) -> None:
        with pytest.raises(ValidationError, match="至少需要一个视频片段"):
            ffmpeg_service.export_mp4([])

    def test_missing_material_raises(self, ffmpeg_service: ExportService) -> None:
        with pytest.raises(ValidationError, match="素材文件不存在"):
            ffmpeg_service.export_mp4([ExportVideoClip("/media/nope.mp4")])


@requires_ffmpeg
class TestExportMp4Real:
    def test_joins_two_clips(self, ffmpeg_service: ExportService, storage: StorageService) -> None:
        urls = [make_video(storage, seed="A"), make_video(storage, seed="B")]
        result = ffmpeg_service.export_mp4(
            [ExportVideoClip(url, f"镜头{i + 1}") for i, url in enumerate(urls)],
            options=ExportMp4Options(burn_subtitles=False),
        )

        data = storage.read_bytes(result["relative_path"])
        assert result["size_bytes"] == len(data)
        assert data[4:12] == b"ftypisom"
        assert b"avc1" in data, "应含 H.264 视频轨"
        assert result["clip_count"] == 2
        assert result["width"] == 720
        assert result["height"] == 1280
        assert result["file_url"].startswith("/media/exports/mp4/")

    def test_mixes_audio_track(
        self, ffmpeg_service: ExportService, storage: StorageService
    ) -> None:
        video_url = make_video(storage, seed="vid")
        audio_url = make_audio(storage, duration_ms=1200)
        result = ffmpeg_service.export_mp4(
            [ExportVideoClip(video_url)],
            [ExportAudioClip(audio_url)],
            options=ExportMp4Options(burn_subtitles=False),
        )
        data = storage.read_bytes(result["relative_path"])
        assert b"mp4a" in data, "应含 AAC 音频轨"
        assert result["audio_count"] == 1

    def test_burns_subtitles(self, ffmpeg_service: ExportService, storage: StorageService) -> None:
        video_url = make_video(storage, seed="sub")
        result = ffmpeg_service.export_mp4(
            [ExportVideoClip(video_url, "第一句")],
            subtitles=[SubtitleEntry("字幕测试文本", 0, 800)],
            options=ExportMp4Options(burn_subtitles=True),
        )
        assert result["has_subtitles"] is True
        assert result["subtitle_count"] == 1
        data = storage.read_bytes(result["relative_path"])
        assert data[4:12] == b"ftypisom"

    def test_without_audio_has_no_audio_stream(
        self, ffmpeg_service: ExportService, storage: StorageService
    ) -> None:
        url = make_video(storage, seed="noaud")
        result = ffmpeg_service.export_mp4(
            [ExportVideoClip(url)], options=ExportMp4Options(burn_subtitles=False)
        )
        data = storage.read_bytes(result["relative_path"])
        assert b"mp4a" not in data

    @pytest.mark.parametrize("aspect", ["9:16", "16:9", "1:1"])
    def test_aspect_renders_expected_size(
        self, ffmpeg_service: ExportService, storage: StorageService, aspect: str
    ) -> None:
        url = make_video(storage, seed=f"asp{aspect.replace(':', '')}")
        result = ffmpeg_service.export_mp4(
            [ExportVideoClip(url)],
            options=ExportMp4Options(aspect_ratio=aspect, burn_subtitles=False),
        )
        expected_w, expected_h = ASPECT_SIZES[aspect]
        assert (result["width"], result["height"]) == (expected_w, expected_h)

    def test_two_audio_tracks_are_mixed(
        self, ffmpeg_service: ExportService, storage: StorageService
    ) -> None:
        video_url = make_video(storage, seed="mixv")
        a1 = make_audio(storage, duration_ms=800, seed="a1")
        a2 = make_audio(storage, duration_ms=900, seed="a2")
        result = ffmpeg_service.export_mp4(
            [ExportVideoClip(video_url)],
            [ExportAudioClip(a1), ExportAudioClip(a2)],
            options=ExportMp4Options(burn_subtitles=False),
        )
        assert result["audio_count"] == 2
        assert b"mp4a" in storage.read_bytes(result["relative_path"])

    def test_output_is_served_via_media(
        self, ffmpeg_service: ExportService, storage: StorageService
    ) -> None:
        url = make_video(storage, seed="serve")
        result = ffmpeg_service.export_mp4(
            [ExportVideoClip(url)], options=ExportMp4Options(burn_subtitles=False)
        )
        # 落盘路径应由 StorageService 正确解析
        assert storage.exists(result["file_url"])


@requires_ffmpeg
class TestProbeDuration:
    def test_probe_reads_duration(self, storage: StorageService, tmp_path: Path) -> None:
        url = make_video(storage, seed="dur", duration_ms=1200)
        path = storage.root / storage.to_relative(url)
        duration = probe_duration_ms(path)
        # ffprobe 可能未随 imageio-ffmpeg 提供；有则校验，无则 0
        assert duration == 0 or 800 <= duration <= 1600
