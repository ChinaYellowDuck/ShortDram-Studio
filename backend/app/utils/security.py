"""Fernet 对称加密与敏感信息脱敏工具。

- 落库格式：`enc:v1:<fernet_token>`，便于未来平滑升级加密算法；
- 密钥由 `SECRET_KEY` 经 SHA-256 派生为 32 字节 urlsafe base64 的 Fernet key；
- 所有对外 API 响应必须经过 `mask_secret` 脱敏。
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

ENC_PREFIX = "enc:v1:"
MASK = "******"


def derive_fernet_key(secret_key: str) -> bytes:
    """从任意长度的 SECRET_KEY 派生合法的 Fernet 密钥。"""
    digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class SecretCipher:
    """Fernet 加解密门面（无状态，可安全复用）。"""

    def __init__(self, secret_key: str | None = None) -> None:
        key = derive_fernet_key(secret_key or settings.secret_key)
        self._fernet = Fernet(key)

    def encrypt(self, plaintext: str) -> str:
        """加密明文；已加密的字符串原样返回（幂等）。"""
        if plaintext is None:
            raise ValueError("待加密内容不能为 None")
        if plaintext.startswith(ENC_PREFIX):
            return plaintext
        token = self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")
        return f"{ENC_PREFIX}{token}"

    def decrypt(self, ciphertext: str) -> str:
        """解密 `enc:v1:` 密文；非加密内容原样返回（兼容历史明文）。"""
        if ciphertext is None:
            raise ValueError("待解密内容不能为 None")
        if not ciphertext.startswith(ENC_PREFIX):
            return ciphertext
        token = ciphertext[len(ENC_PREFIX) :]
        try:
            return self._fernet.decrypt(token.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:  # pragma: no cover - 密钥不匹配场景
            raise ValueError("密文解密失败：密钥不匹配或数据已损坏") from exc

    def is_encrypted(self, value: str | None) -> bool:
        return bool(value) and value.startswith(ENC_PREFIX)


_cipher = SecretCipher()


def encrypt_secret(plaintext: str) -> str:
    """加密并加前缀，便于识别是否已加密。"""
    return _cipher.encrypt(plaintext)


def decrypt_secret(ciphertext: str) -> str:
    """解密 `enc:v1:` 前缀密文。"""
    return _cipher.decrypt(ciphertext)


def is_encrypted(value: str | None) -> bool:
    """判断字符串是否为密文。"""
    return _cipher.is_encrypted(value)


def mask_secret(value: str | None, *, visible_tail: int = 4) -> str:
    """脱敏展示：保留末尾若干位，其余替换为星号。

    - `None` / 空串 → 空串
    - 长度 ≤ 4 → 固定 `******`
    - 其他 → `******` + 末尾 N 位
    """
    if not value:
        return ""
    if visible_tail <= 0 or len(value) <= visible_tail:
        return MASK
    return f"{MASK}{value[-visible_tail:]}"
