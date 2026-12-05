from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from urllib.parse import quote, unquote, urlparse, urlunparse

from app.core.config import settings

_VERSION_PREFIX = "enc:v1:"


def _derive_root_key() -> bytes:
    """Return 32-byte key material for authenticating/encrypting stored camera credentials."""
    raw = (settings.CAMERA_CREDENTIALS_KEY or "").strip()
    if raw:
        return hashlib.sha256(raw.encode("utf-8")).digest()

    if settings.APP_ENV in ("prod", "staging"):
        raise RuntimeError(
            "CAMERA_CREDENTIALS_KEY must be configured when storing camera credentials in prod/staging."
        )

    fallback = settings.effective_jwt_secret
    if not fallback:
        raise RuntimeError("No key material available for camera credential encryption.")
    return hmac.new(fallback.encode("utf-8"), b"siteguard-cam-creds-v1", hashlib.sha256).digest()


def _subkeys(root_key: bytes) -> tuple[bytes, bytes]:
    enc_key = hmac.new(root_key, b"siteguard-enc-subkey", hashlib.sha256).digest()
    mac_key = hmac.new(root_key, b"siteguard-mac-subkey", hashlib.sha256).digest()
    return enc_key, mac_key


def _ctr_xor(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
    out = bytearray(len(data))
    offset = 0
    counter = 0
    while offset < len(data):
        block = hmac.new(
            enc_key,
            nonce + counter.to_bytes(4, "big"),
            hashlib.sha256,
        ).digest()
        chunk = data[offset : offset + len(block)]
        for idx, b in enumerate(chunk):
            out[offset + idx] = b ^ block[idx]
        offset += len(chunk)
        counter += 1
    return bytes(out)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt plaintext using HKDF-derived CTR-SHA256 + Encrypt-then-MAC HMAC-SHA256."""
    root_key = _derive_root_key()
    enc_key, mac_key = _subkeys(root_key)
    nonce = secrets.token_bytes(16)
    ciphertext = _ctr_xor(enc_key, nonce, plaintext.encode("utf-8"))
    tag = hmac.new(mac_key, b"enc:v1:" + nonce + ciphertext, hashlib.sha256).digest()
    return (
        f"{_VERSION_PREFIX}"
        f"{base64.urlsafe_b64encode(nonce).decode('ascii')}:"
        f"{base64.urlsafe_b64encode(ciphertext).decode('ascii')}:"
        f"{base64.urlsafe_b64encode(tag).decode('ascii')}"
    )


def decrypt_secret(token: str) -> str:
    """Verify HMAC and decrypt a token produced by encrypt_secret."""
    if not token or not token.startswith(_VERSION_PREFIX):
        raise ValueError("Invalid encrypted credential payload")
    parts = token[len(_VERSION_PREFIX) :].split(":")
    if len(parts) != 3:
        raise ValueError("Malformed encrypted credential payload")

    nonce = base64.urlsafe_b64decode(parts[0].encode("ascii"))
    ciphertext = base64.urlsafe_b64decode(parts[1].encode("ascii"))
    tag = base64.urlsafe_b64decode(parts[2].encode("ascii"))

    root_key = _derive_root_key()
    enc_key, mac_key = _subkeys(root_key)
    expected_tag = hmac.new(mac_key, b"enc:v1:" + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Credential integrity verification failed")

    plaintext = _ctr_xor(enc_key, nonce, ciphertext)
    return plaintext.decode("utf-8")


def split_rtsp_credentials(uri: str) -> tuple[str, str | None, str | None]:
    """
    Separate optional user:password from an RTSP/RTSPS URI.

    Returns ``(sanitized_uri_without_userinfo, username, password)``.
    """
    parsed = urlparse(uri.strip())
    username = unquote(parsed.username) if parsed.username is not None else None
    password = unquote(parsed.password) if parsed.password is not None else None
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port_part = f":{parsed.port}" if parsed.port else ""
    clean_uri = urlunparse(
        (parsed.scheme.lower(), f"{host}{port_part}", parsed.path, parsed.params, parsed.query, "")
    )
    return clean_uri, username, password


def format_rtsp_display_uri(clean_uri: str, has_credentials: bool) -> str:
    """Return a frontend-safe RTSP URI, masking credential slots without leaking secrets."""
    if not clean_uri or "://" not in clean_uri:
        return clean_uri
    parsed = urlparse(clean_uri)
    if not has_credentials and parsed.username is None and parsed.password is None:
        return clean_uri
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port_part = f":{parsed.port}" if parsed.port else ""
    return urlunparse(
        (parsed.scheme, f"***:***@{host}{port_part}", parsed.path, parsed.params, parsed.query, "")
    )


def inject_rtsp_credentials(
    clean_uri: str,
    username: str | None,
    password: str | None,
) -> str:
    """Reconstruct runtime RTSP URI with credentials in memory only."""
    if not username and not password:
        return clean_uri
    parsed = urlparse(clean_uri)
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port_part = f":{parsed.port}" if parsed.port else ""
    user_enc = quote(username or "", safe="")
    pass_enc = quote(password or "", safe="")
    userinfo = f"{user_enc}:{pass_enc}" if password is not None else user_enc
    return urlunparse(
        (
            parsed.scheme,
            f"{userinfo}@{host}{port_part}",
            parsed.path,
            parsed.params,
            parsed.query,
            "",
        )
    )


def encrypt_camera_credentials(username: str | None, password: str | None) -> str | None:
    """Serialize and encrypt optional camera credentials for DB persistence."""
    if not username and not password:
        return None
    payload = json.dumps({"u": username or "", "p": password or ""}, separators=(",", ":"))
    return encrypt_secret(payload)


def decrypt_camera_credentials(blob: str | None) -> tuple[str | None, str | None]:
    """Decrypt stored camera credentials blob into ``(username, password)``."""
    if not blob:
        return None, None
    data = json.loads(decrypt_secret(blob))
    return (data.get("u") or None), (data.get("p") or None)
