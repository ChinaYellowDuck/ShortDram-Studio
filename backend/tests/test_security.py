"""安全加密与脱敏测试。"""

from __future__ import annotations

import pytest
from app.utils.security import (
    ENC_PREFIX,
    MASK,
    SecretCipher,
    decrypt_secret,
    derive_fernet_key,
    encrypt_secret,
    is_encrypted,
    mask_secret,
)


class TestFernetEncryption:
    def test_encrypt_adds_prefix(self) -> None:
        ciphertext = encrypt_secret("sk-test-123456")
        assert ciphertext.startswith(ENC_PREFIX)
        assert "sk-test-123456" not in ciphertext

    def test_encrypt_decrypt_roundtrip(self) -> None:
        plaintext = "sk-abcdef1234567890"
        assert decrypt_secret(encrypt_secret(plaintext)) == plaintext

    def test_encrypt_is_idempotent(self) -> None:
        once = encrypt_secret("sk-secret")
        assert encrypt_secret(once) == once

    def test_decrypt_plaintext_passthrough(self) -> None:
        """兼容历史明文数据：非 enc:v1: 前缀原样返回。"""
        assert decrypt_secret("legacy-plain-key") == "legacy-plain-key"

    def test_ciphertexts_differ_each_time(self) -> None:
        """Fernet 每次加密使用随机 IV，密文应不同但都能解回明文。"""
        a = encrypt_secret("same-secret")
        b = encrypt_secret("same-secret")
        assert a != b
        assert decrypt_secret(a) == decrypt_secret(b) == "same-secret"

    def test_is_encrypted(self) -> None:
        assert is_encrypted(encrypt_secret("x"))
        assert not is_encrypted("plain")
        assert not is_encrypted(None)

    def test_none_raises(self) -> None:
        with pytest.raises(ValueError):
            encrypt_secret(None)  # type: ignore[arg-type]

    def test_unicode_secret(self) -> None:
        plaintext = "密钥-中文-🔐-ünïcode"
        assert decrypt_secret(encrypt_secret(plaintext)) == plaintext

    def test_wrong_key_cannot_decrypt(self) -> None:
        cipher = SecretCipher("first-secret-key")
        other = SecretCipher("another-secret-key")
        ciphertext = cipher.encrypt("sk-very-secret")
        with pytest.raises(ValueError, match="解密失败"):
            other.decrypt(ciphertext)

    def test_derived_key_is_stable(self) -> None:
        assert derive_fernet_key("abc") == derive_fernet_key("abc")
        assert derive_fernet_key("abc") != derive_fernet_key("abd")


class TestMaskSecret:
    def test_masks_with_tail(self) -> None:
        assert mask_secret("sk-abcdefgh9999") == f"{MASK}9999"

    def test_empty_returns_empty(self) -> None:
        assert mask_secret(None) == ""
        assert mask_secret("") == ""

    def test_short_values_fully_masked(self) -> None:
        assert mask_secret("abc") == MASK
        assert mask_secret("abcd") == MASK

    def test_custom_tail(self) -> None:
        assert mask_secret("sk-1234567890", visible_tail=2) == f"{MASK}90"

    def test_zero_tail(self) -> None:
        assert mask_secret("sk-1234567890", visible_tail=0) == MASK

    def test_masked_output_never_contains_full_secret(self) -> None:
        secret = "sk-1234567890abcdef"
        assert secret not in mask_secret(secret)
