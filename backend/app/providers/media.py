"""纯标准库媒体生成器。

约束：**不依赖 Pillow / ffmpeg / numpy**，只用 `zlib` + `struct` + `wave` 生成
结构完全合法、可被浏览器与解析器正常读取的占位媒体文件。

- PNG：手工构造 IHDR / IDAT / IEND，真彩 RGB，带渐变与网格图案；
- WAV：16-bit PCM 单声道，正弦波 + 淡入淡出，时长可控。
"""

from __future__ import annotations

import math
import struct
import wave
import zlib
from pathlib import Path

# ================================================================ PNG


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    """构造一个 PNG chunk：长度 + 类型 + 数据 + CRC32。"""
    header = struct.pack(">I", len(data))
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return header + chunk_type + data + struct.pack(">I", crc)


def _hash_hue(text: str) -> int:
    """按文本生成稳定色相，保证同一提示词得到同一色调。"""
    total = 0
    for char in text:
        total = (total * 131 + ord(char)) % 360
    return total


def _hsv_to_rgb(hue: int, sat: float, val: float) -> tuple[int, int, int]:
    """HSV -> RGB（hue 为 0-360 度）。"""
    h = (hue % 360) / 60.0
    i = int(h)
    f = h - i
    p = val * (1 - sat)
    q = val * (1 - sat * f)
    t = val * (1 - sat * (1 - f))
    i %= 6
    if i == 0:
        rgb = (val, t, p)
    elif i == 1:
        rgb = (q, val, p)
    elif i == 2:
        rgb = (p, val, t)
    elif i == 3:
        rgb = (p, q, val)
    elif i == 4:
        rgb = (t, p, val)
    else:
        rgb = (val, p, q)
    return tuple(int(round(channel * 255)) for channel in rgb)


def make_png_bytes(
    width: int = 512,
    height: int = 512,
    *,
    seed_text: str = "shortdram",
    label: str = "",
) -> bytes:
    """生成一张真实可解析的 PNG（渐变背景 + 网格 + 居中色块）。

    纯手工编码 PNG，因此不依赖任何第三方图像库。
    """
    width = max(16, min(int(width), 2048))
    height = max(16, min(int(height), 2048))

    hue_base = _hash_hue(seed_text or label or "shortdram")
    hue_accent = (hue_base + 96) % 360

    # 中央标记块（视觉上区分不同提示词生成的占位图）
    box_w = max(8, width // 4)
    box_h = max(8, height // 4)
    box_x0 = (width - box_w) // 2
    box_y0 = (height - box_h) // 2
    box_x1 = box_x0 + box_w
    box_y1 = box_y0 + box_h

    raw_rows: list[bytearray] = []
    grid_step = max(16, width // 16)
    for y in range(height):
        row = bytearray(b"\x00")  # PNG filter type 0 (None)
        ratio_v = y / max(1, height - 1)
        for x in range(width):
            ratio_h = x / max(1, width - 1)
            # 对角渐变
            blend = (ratio_h * 0.65 + ratio_v * 0.35)
            hue = int(hue_base + (hue_accent - hue_base) * blend) % 360
            r, g, b = _hsv_to_rgb(hue, 0.62, 0.30 + 0.42 * (1 - blend))

            # 网格线
            if x % grid_step == 0 or y % grid_step == 0:
                r = min(255, r + 18)
                g = min(255, g + 18)
                b = min(255, b + 18)

            # 中央色块
            if box_x0 <= x < box_x1 and box_y0 <= y < box_y1:
                border = (
                    x in (box_x0, box_x1 - 1) or y in (box_y0, box_y1 - 1)
                )
                ar, ag, ab = _hsv_to_rgb(hue_accent, 0.72, 0.92)
                if border:
                    r, g, b = ar, ag, ab
                else:
                    r = min(255, (r + ar) // 2 + 20)
                    g = min(255, (g + ag) // 2 + 20)
                    b = min(255, (b + ab) // 2 + 20)

            row.extend((r, g, b))
        raw_rows.append(row)

    raw = b"".join(bytes(row) for row in raw_rows)
    compressed = zlib.compress(raw, 6)

    ihdr = struct.pack(
        ">IIBBBBB",
        width,
        height,
        8,  # bit depth
        2,  # color type: truecolour RGB
        0,  # compression
        0,  # filter
        0,  # interlace
    )

    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )


def write_png(
    path: Path,
    width: int = 512,
    height: int = 512,
    *,
    seed_text: str = "shortdram",
    label: str = "",
) -> int:
    """把 PNG 写入磁盘，返回字节数。"""
    data = make_png_bytes(width, height, seed_text=seed_text, label=label)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return len(data)


def png_size(data: bytes) -> tuple[int, int] | None:
    """从 PNG 字节流解析宽高（用于测试与校验）。"""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    if len(data) < 24:
        return None
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


# ================================================================ WAV


def make_wav_bytes(
    duration_ms: int = 2000,
    *,
    sample_rate: int = 24000,
    frequency: float = 440.0,
    volume: float = 0.28,
) -> bytes:
    """生成 16-bit PCM 单声道 WAV 字节流（正弦波 + 淡入淡出）。"""
    duration_ms = max(100, min(int(duration_ms), 600_000))
    sample_count = int(sample_rate * duration_ms / 1000)
    if sample_count <= 0:
        sample_count = sample_rate // 10

    fade = max(1, sample_count // 20)

    frames = bytearray()
    two_pi_f = 2.0 * math.pi * frequency
    for index in range(sample_count):
        t = index / sample_rate
        # 基频 + 轻微谐波，听感更像“语音占位”
        value = math.sin(two_pi_f * t) * 0.72 + math.sin(two_pi_f * 2.01 * t) * 0.2

        # 淡入 / 淡出，避免爆音
        if index < fade:
            value *= index / fade
        elif index > sample_count - fade:
            value *= max(0.0, (sample_count - index) / fade)

        value *= volume
        value = max(-1.0, min(1.0, value))
        frames.extend(struct.pack("<h", int(value * 32767)))

    import io

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))
    return buffer.getvalue()


def write_wav(
    path: Path,
    duration_ms: int = 2000,
    *,
    sample_rate: int = 24000,
    frequency: float = 440.0,
    volume: float = 0.28,
) -> int:
    """把 WAV 写入磁盘，返回字节数。"""
    data = make_wav_bytes(
        duration_ms, sample_rate=sample_rate, frequency=frequency, volume=volume
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return len(data)


def wav_duration_ms(data: bytes) -> int:
    """从 WAV 字节流精确读取时长（毫秒），同时可用于校验文件合法性。"""
    import io

    with wave.open(io.BytesIO(data), "rb") as handle:
        frames = handle.getnframes()
        rate = handle.getframerate()
    if rate <= 0:
        return 0
    return int(round(frames * 1000 / rate))


def wav_duration_ms_from_path(path: Path) -> int:
    """从磁盘 WAV 文件读取精确时长（毫秒）。"""
    with wave.open(str(path), "rb") as handle:
        frames = handle.getnframes()
        rate = handle.getframerate()
    if rate <= 0:
        return 0
    return int(round(frames * 1000 / rate))


__all__ = [
    "make_png_bytes",
    "make_wav_bytes",
    "png_size",
    "wav_duration_ms",
    "wav_duration_ms_from_path",
    "write_png",
    "write_wav",
]
