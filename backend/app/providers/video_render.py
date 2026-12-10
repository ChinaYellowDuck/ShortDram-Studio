"""本地 Ken Burns 视频渲染（FFmpeg zoompan 运镜）。

从 `providers/video.py` 抽出，保持单文件 ≤400 行规范。

能力：
- `find_ffmpeg()`：优先 imageio-ffmpeg 自带静态二进制，其次系统 PATH；
- `render_ken_burns()`：单张图 + zoompan 生成真实 H.264 MP4；
- `make_placeholder_mp4()`：无 ffmpeg 时的结构合法占位容器。
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.utils.logger import logger

#: 画幅 -> (宽, 高)
ASPECT_SIZES: dict[str, tuple[int, int]] = {
    "9:16": (720, 1280),
    "16:9": (1280, 720),
    "1:1": (1024, 1024),
}

#: 运镜预设 -> (起始缩放, 结束缩放, 平移方向)
CAMERA_PRESETS: dict[str, tuple[float, float, str]] = {
    "推镜": (1.0, 1.28, "center"),
    "拉镜": (1.28, 1.0, "center"),
    "平移": (1.15, 1.15, "right"),
    "左移": (1.15, 1.15, "left"),
    "上移": (1.15, 1.15, "up"),
    "下移": (1.15, 1.15, "down"),
    "环绕": (1.05, 1.22, "center"),
    "固定": (1.0, 1.0, "center"),
}

DEFAULT_CAMERA = "推镜"


def find_ffmpeg() -> str | None:
    """查找可用的 ffmpeg：优先 imageio-ffmpeg 内置二进制，其次系统 PATH。"""
    try:
        import imageio_ffmpeg  # noqa: PLC0415  —— 可选依赖

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:  # noqa: BLE001  —— 任意导入/取路径失败都退回 PATH 探测
        pass

    return shutil.which("ffmpeg")


def ffmpeg_available() -> bool:
    return find_ffmpeg() is not None


def make_placeholder_mp4(width: int = 320, height: int = 240, duration_ms: int = 1000) -> bytes:
    """生成结构合法的最小 MP4 容器（无 ffmpeg 时的兜底占位）。

    只含 ftyp + moov(mvhd)，能被容器解析器识别为 MP4，但**不含视频轨**——
    用于明确表达「这是占位文件」。
    """

    def box(fourcc: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload) + 8) + fourcc + payload

    ftyp = box(b"ftyp", b"isom" + struct.pack(">I", 0x200) + b"isomiso2mp41")
    mvhd_body = (
        b"\x00\x00\x00\x00"
        + struct.pack(">I", 0)
        + struct.pack(">I", 0)
        + struct.pack(">I", 1000)  # timescale
        + struct.pack(">I", max(1, duration_ms))
        + struct.pack(">I", 0x00010000)
        + struct.pack(">H", 0x0100)
        + b"\x00" * 10
        + b"\x00" * 36
        + b"\x00" * 24
        + struct.pack(">I", 2)
    )
    return ftyp + box(b"moov", box(b"mvhd", mvhd_body))


@dataclass(slots=True)
class KenBurnsOptions:
    """Ken Burns 运镜参数。"""

    width: int = 720
    height: int = 1280
    duration_ms: int = 5000
    camera: str = DEFAULT_CAMERA
    fps: int = 25

    def _frames(self) -> int:
        return max(1, int(self.duration_ms / 1000 * self.fps))

    def filter_chain(self) -> str:
        """构造 zoompan（缩放 + 平移）滤镜串。"""
        start, end, direction = CAMERA_PRESETS.get(
            self.camera, CAMERA_PRESETS[DEFAULT_CAMERA]
        )
        frames = self._frames()

        if start == end:
            zoom_expr = f"{start:.4f}"
        else:
            step = (end - start) / frames
            low, high = min(start, end), max(start, end)
            zoom_expr = f"min(max(zoom+{step:.6f}\\,{low:.4f})\\,{high:.4f})"

        pan_x = max(1, int(self.width * 0.12))
        pan_y = max(1, int(self.height * 0.12))
        step_x = max(1, pan_x // frames)
        step_y = max(1, pan_y // frames)
        center_x = "iw/2-(iw/zoom/2)"
        center_y = "ih/2-(ih/zoom/2)"

        if direction == "right":
            x_expr, y_expr = f"min(on*{step_x}\\,{pan_x})", center_y
        elif direction == "left":
            x_expr, y_expr = f"max({pan_x}-on*{step_x}\\,0)", center_y
        elif direction == "up":
            x_expr, y_expr = center_x, f"max({pan_y}-on*{step_y}\\,0)"
        elif direction == "down":
            x_expr, y_expr = center_x, f"min(on*{step_y}\\,{pan_y})"
        else:
            x_expr, y_expr = center_x, center_y

        return (
            f"zoompan=z={zoom_expr}:x={x_expr}:y={y_expr}"
            f":d={frames}:s={self.width}x{self.height}:fps={self.fps},"
            f"format=yuv420p"
        )


def render_ken_burns(
    frame_bytes: bytes,
    destination: Path,
    *,
    options: KenBurnsOptions,
) -> bool:
    """用单张首帧图 + zoompan 渲染 Ken Burns MP4。

    返回 True 表示成功；ffmpeg 缺失或渲染失败返回 False（由调用方决定回退策略）。
    """
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        return False

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kenburns_") as tmpdir:
        src = Path(tmpdir) / "frame.png"
        src.write_bytes(frame_bytes)

        cmd = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-loop",
            "1",
            "-i",
            str(src),
            "-vf",
            options.filter_chain(),
            "-t",
            f"{max(1, options.duration_ms / 1000):.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(destination),
        ]
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=180, check=False
            )
        except (OSError, subprocess.SubprocessError) as exc:
            logger.warning("Ken Burns 渲染失败（进程异常）：{}", exc)
            return False

        if result.returncode != 0:
            logger.warning(
                "Ken Burns 渲染失败（ffmpeg rc={}）：{}",
                result.returncode,
                (result.stderr or "")[-600:],
            )
            return False

        return destination.exists() and destination.stat().st_size > 0


__all__ = [
    "ASPECT_SIZES",
    "CAMERA_PRESETS",
    "DEFAULT_CAMERA",
    "KenBurnsOptions",
    "ffmpeg_available",
    "find_ffmpeg",
    "make_placeholder_mp4",
    "render_ken_burns",
]
