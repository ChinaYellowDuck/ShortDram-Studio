"""本地文件存储服务。

职责：
- 把上传内容落到 `UPLOAD_DIR/projects/{project_id}/{category}/` 之类分桶目录；
- 生成可通过 `/media/...` 访问的相对 URL；
- **路径穿越防护**：任何来自用户/前端的相对路径都必须经 `_resolve_safe()` 校验，
  解析结果必须仍位于上传根目录内，否则抛 `ValidationError`。
"""

from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path
from typing import BinaryIO

from loguru import logger

from app.config import settings
from app.services.exceptions import NotFoundError, ValidationError

# 仅保留 Unicode 字母/数字与 . _ -，其余替换为下划线（保留中文等非 ASCII 文件名）
_UNSAFE_CHARS = re.compile(r"[^\w.-]+", re.UNICODE)
# 控制字符（\w 已排除大部分，这里兜底清理零宽与不可见字符）
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\ufeff]")
_ALLOWED_MEDIA_SUFFIXES = {
    # 图片
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".bmp",
    # 视频
    ".mp4",
    ".mov",
    ".webm",
    ".mkv",
    # 音频
    ".mp3",
    ".wav",
    ".ogg",
    ".m4a",
    ".flac",
    # 文本/工程文件
    ".txt",
    ".json",
    ".srt",
    ".md",
}


_WINDOWS_RESERVED = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def sanitize_filename(filename: str) -> str:
    """清洗文件名，剔除目录分隔符与危险字符（保留中文等 Unicode 字符）。"""
    raw = str(filename or "").replace("\\", "/").split("/")[-1].strip()
    if not raw or raw in {".", ".."}:
        return "unnamed"
    cleaned = _CONTROL_CHARS.sub("", raw)
    cleaned = _UNSAFE_CHARS.sub("_", cleaned).strip("._-")
    if not cleaned:
        return "unnamed"
    # Windows 保留设备名规避
    stem = cleaned.split(".", 1)[0].lower()
    if stem in _WINDOWS_RESERVED:
        cleaned = f"file_{cleaned}"
    return cleaned


class StorageService:
    """本地磁盘存储服务。"""

    def __init__(
        self,
        root: Path | str | None = None,
        url_prefix: str | None = None,
    ) -> None:
        self.root = Path(root).resolve() if root is not None else settings.upload_path
        self.url_prefix = (url_prefix or settings.media_url_prefix).rstrip("/")
        self.root.mkdir(parents=True, exist_ok=True)

    # ---- 路径处理 ----
    def _resolve_safe(self, relative_path: str | Path) -> Path:
        """把相对路径安全解析为绝对路径，越界即拒绝。"""
        candidate = Path(str(relative_path).replace("\\", "/"))
        if candidate.is_absolute() or candidate.drive:
            raise ValidationError(f"非法的绝对路径：{relative_path}")
        if any(part == ".." for part in candidate.parts):
            raise ValidationError(f"非法路径（含上级引用）：{relative_path}")
        resolved = (self.root / candidate).resolve()
        # resolved 必须位于 root 之内（防御符号链接逃逸）
        if resolved != self.root and self.root not in resolved.parents:
            raise ValidationError(f"路径越界（疑似穿越攻击）：{relative_path}")
        return resolved

    @staticmethod
    def _build_relative(category: str | None, filename: str) -> str:
        """构造 `category/filename` 相对路径。

        category 允许 `a/b` 这类嵌套分桶，逐段清洗，避免出现 `..` 或空的中间层。
        """
        parts = [
            sanitize_filename(part)
            for part in str(category or "").replace("\\", "/").split("/")
            if part.strip()
        ]
        unique = f"{uuid.uuid4().hex[:12]}_{sanitize_filename(filename)}"
        return "/".join([*parts, unique])

    # ---- 写入 ----
    def save_bytes(
        self,
        content: bytes,
        filename: str,
        *,
        category: str | None = None,
    ) -> tuple[str, str]:
        """保存字节内容，返回 `(相对路径, 访问 URL)`。"""
        if not content:
            raise ValidationError("上传内容为空")
        if len(content) > settings.max_upload_size_bytes:
            raise ValidationError(
                f"文件超过大小上限 {settings.max_upload_size_mb}MB",
                details={"size": len(content), "limit": settings.max_upload_size_bytes},
            )
        relative = self._build_relative(category, filename)
        target = self._resolve_safe(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        logger.debug("已保存文件 {} -> {}", relative, target)
        return relative, self.to_url(relative)

    def save_stream(
        self,
        stream: BinaryIO,
        filename: str,
        *,
        category: str | None = None,
    ) -> tuple[str, str]:
        """保存文件流，返回 `(相对路径, 访问 URL)`。"""
        relative = self._build_relative(category, filename)
        target = self._resolve_safe(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        size = 0
        with target.open("wb") as fh:
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_size_bytes:
                    fh.close()
                    target.unlink(missing_ok=True)
                    raise ValidationError(
                        f"文件超过大小上限 {settings.max_upload_size_mb}MB"
                    )
                digest.update(chunk)
                fh.write(chunk)
        if size == 0:
            target.unlink(missing_ok=True)
            raise ValidationError("上传内容为空")
        return relative, self.to_url(relative)

    # ---- 读取/删除 ----
    def to_url(self, relative_path: str) -> str:
        """相对路径 → `/media/...` 访问 URL。"""
        normalized = str(relative_path).replace("\\", "/").lstrip("/")
        return f"{self.url_prefix}/{normalized}"

    def to_relative(self, url: str) -> str:
        """`/media/...` URL → 相对路径。"""
        if url.startswith(f"{self.url_prefix}/"):
            return url[len(self.url_prefix) + 1 :]
        return url

    def exists(self, relative_path: str) -> bool:
        try:
            return self._resolve_safe(self.to_relative(relative_path)).is_file()
        except ValidationError:
            return False

    def read_bytes(self, relative_path: str) -> bytes:
        target = self._resolve_safe(self.to_relative(relative_path))
        if not target.is_file():
            raise NotFoundError(f"文件不存在：{relative_path}")
        return target.read_bytes()

    def delete(self, relative_path: str) -> bool:
        """删除文件，成功返回 True；文件不存在返回 False。"""
        target = self._resolve_safe(self.to_relative(relative_path))
        if not target.is_file():
            return False
        target.unlink()
        return True

    def is_supported_media(self, filename: str) -> bool:
        return Path(filename).suffix.lower() in _ALLOWED_MEDIA_SUFFIXES


_default_storage: StorageService | None = None


def get_storage_service() -> StorageService:
    """返回进程内共享的存储服务实例。"""
    global _default_storage
    if _default_storage is None:
        _default_storage = StorageService()
    return _default_storage


__all__ = [
    "StorageService",
    "get_storage_service",
    "sanitize_filename",
]
