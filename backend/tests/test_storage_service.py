"""StorageService 测试：保存/读取/删除与路径穿越防护。"""

from __future__ import annotations

import io

import pytest
from app.services.exceptions import NotFoundError, ValidationError
from app.services.storage_service import StorageService, sanitize_filename


@pytest.fixture
def storage(tmp_path) -> StorageService:  # noqa: ANN001
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


class TestSaveAndRead:
    def test_save_bytes_returns_relative_and_url(self, storage: StorageService) -> None:
        relative, url = storage.save_bytes(b"hello", "a.txt", category="projects/p1")
        assert relative.startswith("projects/p1/")
        assert url == f"/media/{relative}"
        assert storage.exists(relative)

    def test_read_bytes_roundtrip(self, storage: StorageService) -> None:
        relative, _ = storage.save_bytes(b"binary\x00data", "b.bin")
        assert storage.read_bytes(relative) == b"binary\x00data"

    def test_save_stream(self, storage: StorageService) -> None:
        relative, url = storage.save_stream(io.BytesIO(b"stream-data"), "c.mp3")
        assert storage.read_bytes(relative) == b"stream-data"
        assert url.endswith(relative)

    def test_empty_content_rejected(self, storage: StorageService) -> None:
        with pytest.raises(ValidationError, match="内容为空"):
            storage.save_bytes(b"", "empty.txt")

    def test_empty_stream_rejected(self, storage: StorageService) -> None:
        with pytest.raises(ValidationError, match="内容为空"):
            storage.save_stream(io.BytesIO(b""), "empty.txt")

    def test_filename_is_unique(self, storage: StorageService) -> None:
        rel_a, _ = storage.save_bytes(b"a", "same.png")
        rel_b, _ = storage.save_bytes(b"b", "same.png")
        assert rel_a != rel_b
        assert storage.read_bytes(rel_a) == b"a"
        assert storage.read_bytes(rel_b) == b"b"


class TestPathTraversalDefense:
    @pytest.mark.parametrize(
        "evil",
        [
            "../../etc/passwd",
            "..\\..\\windows\\system32\\config",
            "projects/../../../secret.txt",
            "/etc/passwd",
            "C:\\Windows\\win.ini",
            "D:/data/x.txt",
        ],
    )
    def test_rejects_traversal(self, storage: StorageService, evil: str) -> None:
        with pytest.raises(ValidationError):
            storage._resolve_safe(evil)

    def test_rejects_traversal_on_read(self, storage: StorageService) -> None:
        with pytest.raises(ValidationError):
            storage.read_bytes("../../etc/passwd")

    def test_rejects_traversal_on_delete(self, storage: StorageService) -> None:
        with pytest.raises(ValidationError):
            storage.delete("../../important.txt")

    def test_exists_returns_false_for_traversal(self, storage: StorageService) -> None:
        assert storage.exists("../../nope.txt") is False

    def test_accepts_nested_relative_path(self, storage: StorageService) -> None:
        relative, _ = storage.save_bytes(b"ok", "deep.txt", category="a/b/c")
        assert storage.exists(relative)
        assert storage.read_bytes(relative) == b"ok"


class TestDeleteAndLookup:
    def test_delete_existing(self, storage: StorageService) -> None:
        relative, _ = storage.save_bytes(b"x", "d.txt")
        assert storage.delete(relative) is True
        assert storage.exists(relative) is False

    def test_delete_missing_returns_false(self, storage: StorageService) -> None:
        assert storage.delete("not-there.txt") is False

    def test_read_missing_raises(self, storage: StorageService) -> None:
        with pytest.raises(NotFoundError):
            storage.read_bytes("missing-file.txt")

    def test_to_url_and_back(self, storage: StorageService) -> None:
        relative, url = storage.save_bytes(b"z", "e.png")
        assert storage.to_relative(url) == relative

    def test_is_supported_media(self, storage: StorageService) -> None:
        assert storage.is_supported_media("a.PNG")
        assert storage.is_supported_media("b.mp4")
        assert not storage.is_supported_media("c.exe")


class TestSanitizeFilename:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("a.png", "a.png"),
            ("../../evil.png", "evil.png"),
            ("C:\\path\\to\\x.txt", "x.txt"),
            ("", "unnamed"),
            ("..", "unnamed"),
            ("bad name!.png", "bad_name_.png"),
        ],
    )
    def test_sanitize(self, raw: str, expected: str) -> None:
        assert sanitize_filename(raw) == expected
