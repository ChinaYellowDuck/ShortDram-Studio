"""媒体生成器测试：PNG / WAV 必须是真实可解析的文件。"""

from __future__ import annotations

import io
import struct
import wave
import zlib

import pytest
from app.providers.media import (
    make_png_bytes,
    make_wav_bytes,
    png_size,
    wav_duration_ms,
    write_png,
    write_wav,
)


class TestPngGeneration:
    def test_has_valid_signature(self) -> None:
        data = make_png_bytes(64, 64)
        assert data.startswith(b"\x89PNG\r\n\x1a\n")

    def test_ends_with_iend(self) -> None:
        data = make_png_bytes(64, 64)
        assert data.endswith(b"IEND\xaeB`\x82")

    def test_dimensions_roundtrip(self) -> None:
        data = make_png_bytes(120, 90)
        assert png_size(data) == (120, 90)

    def test_chunks_are_walkable(self) -> None:
        """逐个 chunk 校验 CRC，确保不是伪 PNG。"""
        data = make_png_bytes(32, 32)
        offset = 8
        chunk_types: list[bytes] = []
        while offset < len(data):
            length = struct.unpack(">I", data[offset : offset + 4])[0]
            chunk_type = data[offset + 4 : offset + 8]
            payload = data[offset + 8 : offset + 8 + length]
            crc = struct.unpack(">I", data[offset + 8 + length : offset + 12 + length])[0]
            assert zlib.crc32(chunk_type + payload) & 0xFFFFFFFF == crc
            chunk_types.append(chunk_type)
            offset += 12 + length
        assert chunk_types == [b"IHDR", b"IDAT", b"IEND"]

    def test_idat_decompresses(self) -> None:
        width, height = 24, 18
        data = make_png_bytes(width, height)
        # 定位 IDAT
        offset = 8
        idat = b""
        while offset < len(data):
            length = struct.unpack(">I", data[offset : offset + 4])[0]
            chunk_type = data[offset + 4 : offset + 8]
            if chunk_type == b"IDAT":
                idat = data[offset + 8 : offset + 8 + length]
                break
            offset += 12 + length
        raw = zlib.decompress(idat)
        # 每行 1 字节 filter + width*3 字节 RGB
        assert len(raw) == height * (1 + width * 3)

    def test_different_seed_gives_different_bytes(self) -> None:
        a = make_png_bytes(48, 48, seed_text="角色A")
        b = make_png_bytes(48, 48, seed_text="角色B")
        assert a != b

    def test_same_seed_is_deterministic(self) -> None:
        a = make_png_bytes(48, 48, seed_text="稳定")
        b = make_png_bytes(48, 48, seed_text="稳定")
        assert a == b

    @pytest.mark.parametrize(("w", "h"), [(1, 1), (16, 16), (300, 200), (2048, 8)])
    def test_clamped_sizes_still_valid(self, w: int, h: int) -> None:
        data = make_png_bytes(w, h)
        size = png_size(data)
        assert size is not None
        assert size[0] >= 16 and size[1] >= 16

    def test_write_png_creates_file(self, tmp_path) -> None:
        path = tmp_path / "nested" / "out.png"
        written = write_png(path, 40, 40)
        assert path.exists()
        assert written == path.stat().st_size
        assert png_size(path.read_bytes()) == (40, 40)

    def test_png_size_rejects_non_png(self) -> None:
        assert png_size(b"not a png") is None


class TestWavGeneration:
    def test_is_parseable_by_wave_module(self) -> None:
        data = make_wav_bytes(1000)
        with wave.open(io.BytesIO(data), "rb") as handle:
            assert handle.getnchannels() == 1
            assert handle.getsampwidth() == 2
            assert handle.getframerate() == 24000

    def test_duration_matches_request(self) -> None:
        data = make_wav_bytes(2500)
        assert wav_duration_ms(data) == 2500

    def test_duration_various_lengths(self) -> None:
        for ms in (150, 600, 1200, 4000):
            assert wav_duration_ms(make_wav_bytes(ms)) == ms

    def test_frames_count_correct(self) -> None:
        data = make_wav_bytes(500, sample_rate=16000)
        with wave.open(io.BytesIO(data), "rb") as handle:
            assert handle.getnframes() == 8000  # 0.5s * 16000

    def test_clamped_minimum_duration(self) -> None:
        data = make_wav_bytes(1)
        assert wav_duration_ms(data) >= 100

    def test_write_wav_to_disk(self, tmp_path) -> None:
        path = tmp_path / "a" / "voice.wav"
        size = write_wav(path, 800)
        assert path.exists()
        assert size == path.stat().st_size
        assert wav_duration_ms(path.read_bytes()) == 800

    def test_amplitude_is_bounded(self) -> None:
        """样本值不得溢出 int16，否则是非法 WAV。"""
        data = make_wav_bytes(200, volume=1.0)
        with wave.open(io.BytesIO(data), "rb") as handle:
            frames = handle.readframes(handle.getnframes())
        samples = struct.unpack(f"<{len(frames) // 2}h", frames)
        assert max(abs(s) for s in samples) <= 32767
