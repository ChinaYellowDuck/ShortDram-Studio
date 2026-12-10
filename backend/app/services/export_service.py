"""成片导出：FFmpeg 拼接 + 混音 + 字幕烧录。

流程（与任务板 M5-1 一致）：
1. 按用户选定顺序收集视频片段（本地 `/media/...` 文件）；
2. 用 concat demuxer 无损拼接；
3. 统一画幅（scale + pad）并按需烧录 SRT 字幕；
4. 混入配音/BGM 音轨（`-shortest` 对齐）；
5. 输出 H.264 + AAC 的 MP4，落盘 StorageService 供下载。

无 ffmpeg 时抛 `ProviderUnavailableError` 并给出可行动指引。
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.providers.video_render import find_ffmpeg
from app.services.exceptions import ValidationError
from app.services.storage_service import StorageService, get_storage_service
from app.utils.logger import logger

#: 画幅 -> (宽, 高)
ASPECT_SIZES: dict[str, tuple[int, int]] = {
    "9:16": (720, 1280),
    "16:9": (1280, 720),
    "1:1": (1024, 1024),
}

DEFAULT_ASPECT = "9:16"


@dataclass(slots=True)
class SubtitleEntry:
    """一条字幕（文本 + 起止毫秒）。"""

    text: str
    start_ms: int
    end_ms: int


@dataclass(slots=True)
class ExportVideoClip:
    """一个要拼接的视频片段。"""

    file_url: str
    label: str = ""


@dataclass(slots=True)
class ExportAudioClip:
    """一条要混入的音轨。"""

    file_url: str
    label: str = ""
    volume: float = 1.0


@dataclass(slots=True)
class ExportMp4Options:
    """MP4 导出参数。"""

    aspect_ratio: str = DEFAULT_ASPECT
    burn_subtitles: bool = True
    subtitle_font_size: int = 20
    subtitle_color: str = "&HFFFFFF"
    audio_volume: float = 1.0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def size(self) -> tuple[int, int]:
        return ASPECT_SIZES.get(self.aspect_ratio, ASPECT_SIZES[DEFAULT_ASPECT])


# ================================================================ SRT 生成


def _format_srt_time(ms: int) -> str:
    """毫秒 → SRT 时间戳 `HH:MM:SS,mmm`。"""
    ms = max(0, int(ms))
    hours, remainder = divmod(ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def build_srt(entries: list[SubtitleEntry]) -> str:
    """把字幕条目序列化为标准 SRT 文本。"""
    blocks: list[str] = []
    for index, entry in enumerate(entries, start=1):
        start = _format_srt_time(entry.start_ms)
        end = _format_srt_time(max(entry.end_ms, entry.start_ms + 1))
        blocks.append(f"{index}\n{start} --> {end}\n{entry.text.strip()}\n")
    return "\n".join(blocks)


def auto_subtitles_from_clips(
    clips: list[ExportVideoClip],
    durations_ms: list[int],
    lines: list[str] | None = None,
) -> list[SubtitleEntry]:
    """按片段时长自动铺排字幕（每片段一句）。"""
    entries: list[SubtitleEntry] = []
    cursor = 0
    for index, duration in enumerate(durations_ms):
        duration = max(1, int(duration))
        text = ""
        if lines and index < len(lines):
            text = str(lines[index])
        elif index < len(clips):
            text = clips[index].label
        if text:
            entries.append(
                SubtitleEntry(text=text, start_ms=cursor, end_ms=cursor + duration)
            )
        cursor += duration
    return entries


# ================================================================ ffmpeg 执行


def _escape_subtitle_path(path: Path | str) -> str:
    """构造 subtitles 滤镜可用的路径（Windows 反斜杠与冒号需转义）。"""
    raw = Path(path).as_posix() if not isinstance(path, str) else path.replace("\\", "/")
    # 盘符冒号与单引号在 filtergraph 中需要转义
    return raw.replace(":", "\\:").replace("'", "\\'")


def _run(cmd: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    logger.debug("ffmpeg: {}", " ".join(cmd))
    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=600, check=False, cwd=str(cwd) if cwd else None
    )


class ExportService:
    """成片导出服务。"""

    def __init__(self, storage: StorageService | None = None) -> None:
        self.storage = storage or get_storage_service()

    # ---------------------------------------------------------------- 前置检查
    @staticmethod
    def ffmpeg_path() -> str:
        exe = find_ffmpeg()
        if not exe:
            raise ValidationError(
                "本机未安装 ffmpeg，无法导出成片。"
                "请执行 `pip install imageio-ffmpeg` 或安装 ffmpeg 到 PATH",
                details={"missing": "ffmpeg"},
            )
        return exe

    def _resolve_local(self, file_url: str) -> Path:
        """把 `/media/...` URL 解析为磁盘绝对路径。"""
        relative = self.storage.to_relative(file_url)
        path = self.storage.root / relative
        if not path.is_file():
            raise ValidationError(f"素材文件不存在：{file_url}")
        return path

    # ---------------------------------------------------------------- MP4
    def export_mp4(
        self,
        video_clips: list[ExportVideoClip],
        audio_clips: list[ExportAudioClip] | None = None,
        subtitles: list[SubtitleEntry] | None = None,
        options: ExportMp4Options | None = None,
        *,
        filename: str = "export.mp4",
    ) -> dict[str, Any]:
        """拼接视频 + 混音 + 字幕，返回落盘结果。"""
        if not video_clips:
            raise ValidationError("至少需要一个视频片段才能导出成片")

        options = options or ExportMp4Options()
        audio_clips = audio_clips or []
        width, height = options.size
        ffmpeg = self.ffmpeg_path()

        clip_paths = [self._resolve_local(clip.file_url) for clip in video_clips]
        audio_paths = [self._resolve_local(clip.file_url) for clip in audio_clips]

        with tempfile.TemporaryDirectory(prefix="export_mp4_") as tmpdir:
            workdir = Path(tmpdir)

            # 1) 拼接
            joined = workdir / "joined.mp4"
            concat_list = workdir / "concat.txt"
            concat_list.write_text(
                "".join(f"file '{p.as_posix()}'\n" for p in clip_paths), encoding="utf-8"
            )
            join_result = _run(
                [
                    ffmpeg, "-y", "-loglevel", "error",
                    "-f", "concat", "-safe", "0",
                    "-i", str(concat_list),
                    "-c", "copy",
                    str(joined),
                ]
            )
            if join_result.returncode != 0 or not joined.exists():
                # 片段参数不一致时 concat -c copy 会失败，退回重编码
                joined = self._join_with_reencode(ffmpeg, clip_paths, workdir, width, height)
                if joined is None:
                    raise ValidationError(
                        "视频拼接失败，请检查素材是否损坏",
                        details={"stderr": (join_result.stderr or "")[-500:]},
                    )

            # 2) 统一画幅 + 可选字幕
            filters: list[str] = [
                f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black",
            ]

            srt_path: Path | None = None
            if options.burn_subtitles and subtitles:
                srt_path = workdir / "subs.srt"
                srt_path.write_text(build_srt(subtitles), encoding="utf-8")
                style = (
                    f"FontSize={options.subtitle_font_size},"
                    f"PrimaryColour={options.subtitle_color},"
                    "BorderStyle=1,Outline=1,Shadow=0,"
                    "Alignment=2,MarginV=40"
                )
                filters.append(
                    f"subtitles='{_escape_subtitle_path(srt_path.name)}':force_style='{style}'"
                )

            filters.append("format=yuv420p")

            output = workdir / "final.mp4"
            cmd: list[str] = [
                ffmpeg, "-y", "-loglevel", "error",
                "-i", str(joined),
            ]
            for audio_path in audio_paths:
                cmd += ["-i", str(audio_path)]

            cmd += ["-vf", ",".join(filters), "-c:v", "libx264", "-preset", "veryfast"]

            if audio_paths:
                # 多音轨混音；单音轨直接映射并按音量调节
                if len(audio_paths) == 1:
                    volume = audio_clips[0].volume * options.audio_volume
                    cmd += ["-filter_complex", f"[1:a]volume={volume:.3f}[aout]"]
                    cmd += ["-map", "0:v", "-map", "[aout]"]
                else:
                    mix_inputs = "".join(
                        f"[{index + 1}:a]volume={clip.volume * options.audio_volume:.3f}[a{index}];"
                        for index, clip in enumerate(audio_clips)
                    )
                    labels = "".join(f"[a{index}]" for index in range(len(audio_clips)))
                    cmd += [
                        "-filter_complex",
                        f"{mix_inputs}{labels}amix=inputs={len(audio_clips)}:duration=longest[aout]",
                        "-map", "0:v", "-map", "[aout]",
                    ]
                cmd += ["-c:a", "aac", "-b:a", "160k", "-shortest"]
            else:
                cmd += ["-an"]

            cmd += ["-movflags", "+faststart", str(output)]

            # 字幕滤镜使用相对路径，需在 workdir 中执行（规避 Windows 路径转义问题）
            result = _run(cmd, cwd=workdir)
            if result.returncode != 0 or not output.exists() or output.stat().st_size == 0:
                raise ValidationError(
                    "成片编码失败",
                    details={"stderr": (result.stderr or "")[-800:]},
                )

            data = output.read_bytes()

        relative, url = self.storage.save_bytes(
            data, filename, category="exports/mp4"
        )
        logger.info("成片导出完成：{}（{} 字节）", relative, len(data))

        return {
            "file_url": url,
            "relative_path": relative,
            "size_bytes": len(data),
            "width": width,
            "height": height,
            "aspect_ratio": options.aspect_ratio,
            "clip_count": len(video_clips),
            "audio_count": len(audio_clips),
            "subtitle_count": len(subtitles or []),
            "has_subtitles": bool(options.burn_subtitles and subtitles),
        }

    def _join_with_reencode(
        self,
        ffmpeg: str,
        clip_paths: list[Path],
        workdir: Path,
        width: int,
        height: int,
    ) -> Path | None:
        """退化方案：逐段统一参数后重编码拼接（片段编码参数不一致时使用）。"""
        normalized: list[Path] = []
        for index, path in enumerate(clip_paths):
            target = workdir / f"norm{index}.mp4"
            result = _run(
                [
                    ffmpeg, "-y", "-loglevel", "error",
                    "-i", str(path),
                    "-vf",
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1",
                    "-r", "25", "-c:v", "libx264", "-preset", "veryfast",
                    "-pix_fmt", "yuv420p", "-an",
                    str(target),
                ]
            )
            if result.returncode != 0 or not target.exists():
                return None
            normalized.append(target)

        concat_list = workdir / "concat_norm.txt"
        concat_list.write_text(
            "".join(f"file '{p.name}'\n" for p in normalized), encoding="utf-8"
        )
        joined = workdir / "joined.mp4"
        result = _run(
            [
                ffmpeg, "-y", "-loglevel", "error",
                "-f", "concat", "-safe", "0",
                "-i", str(concat_list),
                "-c", "copy",
                str(joined),
            ],
            cwd=workdir,
        )
        return joined if result.returncode == 0 and joined.exists() else None


def probe_duration_ms(path: Path) -> int:
    """用 ffprobe 读取媒体时长（毫秒）；不可用时回退 0。

    ffprobe 与 ffmpeg 通常同目录；imageio-ffmpeg 只附带 ffmpeg，
    因此本函数在缺失 ffprobe 时返回 0，调用方需容忍。
    """
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return 0

    candidates: list[str] = []
    ffmpeg_path = Path(ffmpeg)
    candidates.append(
        str(ffmpeg_path.with_name("ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe"))
    )
    found = shutil.which("ffprobe")
    if found:
        candidates.append(found)

    ffprobe = next((c for c in candidates if c and Path(c).is_file()), None)
    if ffprobe is None:
        return 0

    try:
        result = subprocess.run(
            [
                ffprobe, "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return 0

    if result.returncode != 0:
        return 0
    try:
        return int(round(float((result.stdout or "0").strip()) * 1000))
    except ValueError:
        return 0


__all__ = [
    "ASPECT_SIZES",
    "DEFAULT_ASPECT",
    "ExportAudioClip",
    "ExportMp4Options",
    "ExportService",
    "ExportVideoClip",
    "SubtitleEntry",
    "auto_subtitles_from_clips",
    "build_srt",
    "probe_duration_ms",
]
