"""剪映草稿（JianyingPro Draft）导出。

产出符合剪映专业版草稿结构的 ZIP：

    draft.zip
    └── {draft_name}/
        ├── draft_content.json      # 轨道 / 片段 / 素材清单
        ├── draft_meta_info.json    # 草稿元信息
        ├── videos/                 # 视频素材
        ├── audios/                 # 音频素材
        └── subtitles/              # SRT 字幕

`draft_content.json` 采用剪映常见字段（`materials` / `tracks` / `canvas_config`），
字段名与结构参照剪映专业版导出格式，便于直接导入工程继续剪辑。
"""

from __future__ import annotations

import io
import json
import tempfile
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.services.exceptions import ValidationError
from app.services.export_service import (
    ASPECT_SIZES,
    DEFAULT_ASPECT,
    SubtitleEntry,
    build_srt,
)
from app.services.storage_service import StorageService, get_storage_service
from app.utils.logger import logger

#: 剪映时间单位：微秒（1 秒 = 1_000_000）
MICROSECOND = 1_000_000


@dataclass(slots=True)
class DraftClip:
    """草稿中的一个片段。"""

    file_url: str
    label: str = ""
    duration_ms: int = 3000
    start_ms: int = 0


@dataclass(slots=True)
class JianyingDraftOptions:
    """草稿生成参数。"""

    draft_name: str = "ShortDram 草稿"
    aspect_ratio: str = DEFAULT_ASPECT
    video_clips: list[DraftClip] = field(default_factory=list)
    audio_clips: list[DraftClip] = field(default_factory=list)
    subtitles: list[SubtitleEntry] = field(default_factory=list)
    app_version: str = "4.8.0"

    @property
    def canvas_size(self) -> tuple[int, int]:
        return ASPECT_SIZES.get(self.aspect_ratio, ASPECT_SIZES[DEFAULT_ASPECT])


def _us(ms: int) -> int:
    """毫秒 → 微秒。"""
    return max(0, int(ms)) * 1000


def _short_uuid() -> str:
    return uuid.uuid4().hex[:16].upper()


def build_draft_content(
    options: JianyingDraftOptions, material_paths: dict[str, str]
) -> dict[str, Any]:
    """构造 draft_content.json 结构。

    `material_paths`：素材 URL -> ZIP 内相对路径（如 `videos/clip0.mp4`）。
    """
    width, height = options.canvas_size

    materials_videos: list[dict[str, Any]] = []
    materials_audios: list[dict[str, Any]] = []
    video_segments: list[dict[str, Any]] = []
    audio_segments: list[dict[str, Any]] = []
    text_segments: list[dict[str, Any]] = []

    for index, clip in enumerate(options.video_clips):
        material_id = _short_uuid()
        relative = material_paths.get(clip.file_url, f"videos/clip{index}.mp4")
        materials_videos.append(
            {
                "id": material_id,
                "type": "video",
                "path": relative,
                "material_name": Path(relative).name,
                "duration": _us(clip.duration_ms),
                "width": width,
                "height": height,
            }
        )
        video_segments.append(
            {
                "id": _short_uuid(),
                "material_id": material_id,
                "target_timerange": {
                    "start": _us(clip.start_ms),
                    "duration": _us(clip.duration_ms),
                },
                "source_timerange": {"start": 0, "duration": _us(clip.duration_ms)},
                "speed": 1.0,
                "volume": 1.0,
                "visible": True,
            }
        )

    for index, clip in enumerate(options.audio_clips):
        material_id = _short_uuid()
        relative = material_paths.get(clip.file_url, f"audios/audio{index}.wav")
        materials_audios.append(
            {
                "id": material_id,
                "type": "extract_music",
                "path": relative,
                "material_name": Path(relative).name,
                "duration": _us(clip.duration_ms),
            }
        )
        audio_segments.append(
            {
                "id": _short_uuid(),
                "material_id": material_id,
                "target_timerange": {
                    "start": _us(clip.start_ms),
                    "duration": _us(clip.duration_ms),
                },
                "source_timerange": {"start": 0, "duration": _us(clip.duration_ms)},
                "volume": 0.8,
            }
        )

    for entry in options.subtitles:
        text_segments.append(
            {
                "id": _short_uuid(),
                "content": entry.text,
                "target_timerange": {
                    "start": _us(entry.start_ms),
                    "duration": _us(max(1, entry.end_ms - entry.start_ms)),
                },
            }
        )

    tracks: list[dict[str, Any]] = []
    if video_segments:
        tracks.append({"id": _short_uuid(), "type": "video", "segments": video_segments})
    if audio_segments:
        tracks.append({"id": _short_uuid(), "type": "audio", "segments": audio_segments})
    if text_segments:
        tracks.append({"id": _short_uuid(), "type": "text", "segments": text_segments})

    total_ms = max(
        [clip.start_ms + clip.duration_ms for clip in options.video_clips] or [0]
    )

    return {
        "id": _short_uuid(),
        "version": 360000,
        "fps": 25.0,
        "canvas_config": {
            "width": width,
            "height": height,
            "ratio": options.aspect_ratio,
        },
        "duration": _us(total_ms),
        "materials": {
            "videos": materials_videos,
            "audios": materials_audios,
            "texts": [{"id": seg["id"], "content": seg["content"]} for seg in text_segments],
        },
        "tracks": tracks,
        "extra_info": {"platform": "ShortDram Studio", "is_exported": False},
    }


def build_draft_meta_info(options: JianyingDraftOptions, draft_id: str) -> dict[str, Any]:
    """构造 draft_meta_info.json 结构。"""
    width, height = options.canvas_size
    return {
        "draft_id": draft_id,
        "draft_name": options.draft_name,
        "draft_fold_path": options.draft_name,
        "draft_removable": True,
        "draft_create_time": 0,
        "draft_timeline_materials_size": 0,
        "tm_draft_create": 0,
        "tm_draft_modified": 0,
        "draft_canvas_config": {
            "width": width,
            "height": height,
            "ratio": options.aspect_ratio,
        },
        "draft_settings": {"fps": 25.0, "app_version": options.app_version},
        "draft_materials": [
            {"type": 0, "value": []},
            {"type": 1, "value": []},
            {"type": 2, "value": []},
            {"type": 3, "value": []},
        ],
    }


class JianyingDraftService:
    """剪映草稿导出服务。"""

    def __init__(self, storage: StorageService | None = None) -> None:
        self.storage = storage or get_storage_service()

    def export_draft(
        self,
        options: JianyingDraftOptions,
        *,
        filename: str = "jianying_draft.zip",
    ) -> dict[str, Any]:
        """生成草稿目录并打包 ZIP，返回落盘结果。"""
        if not options.video_clips and not options.audio_clips:
            raise ValidationError("至少需要一个视频或音频片段才能导出剪映草稿")

        draft_id = _short_uuid()
        draft_content = build_draft_content(options, self._plan_paths(options))
        draft_meta = build_draft_meta_info(options, draft_id)

        buffer = io.BytesIO()
        with tempfile.TemporaryDirectory(prefix="jy_draft_") as tmpdir:
            workdir = Path(tmpdir)
            written_materials = self._write_materials(workdir, options)

            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                prefix = options.draft_name.replace("/", "_").replace("\\", "_")

                # JSON 工程文件
                archive.writestr(
                    f"{prefix}/draft_content.json",
                    json.dumps(draft_content, ensure_ascii=False, indent=2),
                )
                archive.writestr(
                    f"{prefix}/draft_meta_info.json",
                    json.dumps(draft_meta, ensure_ascii=False, indent=2),
                )

                # 分类素材目录
                for relative, source in written_materials.items():
                    archive.write(source, f"{prefix}/{relative}")

                # 字幕
                if options.subtitles:
                    srt_text = build_srt(options.subtitles)
                    archive.writestr(f"{prefix}/subtitles/subtitles.srt", srt_text)

                # 空目录占位（仅在该分类确实没有文件时才补 .keep，保证结构完整）
                written_names = archive.namelist()
                for folder in ("videos", "audios", "subtitles"):
                    has_file = any(
                        name.startswith(f"{prefix}/{folder}/") for name in written_names
                    )
                    if not has_file:
                        archive.writestr(f"{prefix}/{folder}/.keep", "")

        data = buffer.getvalue()
        relative, url = self.storage.save_bytes(data, filename, category="exports/drafts")
        logger.info("剪映草稿导出完成：{}（{} 字节）", relative, len(data))

        return {
            "file_url": url,
            "relative_path": relative,
            "size_bytes": len(data),
            "draft_id": draft_id,
            "draft_name": options.draft_name,
            "aspect_ratio": options.aspect_ratio,
            "video_count": len(options.video_clips),
            "audio_count": len(options.audio_clips),
            "subtitle_count": len(options.subtitles),
            "entry_files": [
                f"{options.draft_name}/draft_content.json",
                f"{options.draft_name}/draft_meta_info.json",
            ],
        }

    # ---------------------------------------------------------------- 内部
    @staticmethod
    def _plan_paths(options: JianyingDraftOptions) -> dict[str, str]:
        """规划每个素材在 ZIP 内的相对路径。"""
        mapping: dict[str, str] = {}
        for index, clip in enumerate(options.video_clips):
            suffix = Path(clip.file_url).suffix or ".mp4"
            mapping.setdefault(clip.file_url, f"videos/clip{index}{suffix}")
        for index, clip in enumerate(options.audio_clips):
            suffix = Path(clip.file_url).suffix or ".wav"
            mapping.setdefault(clip.file_url, f"audios/audio{index}{suffix}")
        return mapping

    def _write_materials(
        self, workdir: Path, options: JianyingDraftOptions
    ) -> dict[str, str]:
        """把素材从 StorageService 复制到临时目录，返回 相对路径 -> 临时文件。"""
        mapping = self._plan_paths(options)
        written: dict[str, str] = {}

        for file_url, relative in mapping.items():
            try:
                data = self.storage.read_bytes(file_url)
            except Exception as exc:  # noqa: BLE001  —— 素材缺失不应阻断整份草稿
                logger.warning("草稿素材不可读（{}）：{}", file_url, exc)
                continue
            target = workdir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            written[relative] = str(target)

        return written


def clips_from_urls(urls: list[tuple[str, str, int]]) -> list[DraftClip]:
    """把 (file_url, label, duration_ms) 元组列表转成 DraftClip，自动顺排起始时间。"""
    clips: list[DraftClip] = []
    cursor = 0
    for file_url, label, duration in urls:
        duration = max(1, int(duration))
        clips.append(
            DraftClip(
                file_url=file_url, label=label, duration_ms=duration, start_ms=cursor
            )
        )
        cursor += duration
    return clips


__all__ = [
    "DraftClip",
    "JianyingDraftOptions",
    "JianyingDraftService",
    "MICROSECOND",
    "build_draft_content",
    "build_draft_meta_info",
    "clips_from_urls",
]
