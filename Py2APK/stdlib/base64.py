"""Base64 encoding and decoding (API 21 compatible; no java.util.Base64)."""

from __future__ import annotations

from typing import cast

from java.io import ByteArrayOutputStream
from java.lang import String
from py2apk import is_array

_ALPHABET = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def b64encode(s: bytes) -> bytes:
    """Encode bytes using standard Base64."""
    n = len(s)
    if n == 0:
        return b""
    out = ByteArrayOutputStream()
    i = 0
    while i < n:
        b0 = s[i] & 0xFF
        out.write(_ALPHABET[b0 >> 2] & 0xFF)
        if i + 1 < n:
            b1 = s[i + 1] & 0xFF
            out.write(_ALPHABET[((b0 & 0x03) << 4) | (b1 >> 4)] & 0xFF)
            if i + 2 < n:
                b2 = s[i + 2] & 0xFF
                out.write(_ALPHABET[((b1 & 0x0F) << 2) | (b2 >> 6)] & 0xFF)
                out.write(_ALPHABET[b2 & 0x3F] & 0xFF)
            else:
                out.write(_ALPHABET[(b1 & 0x0F) << 2] & 0xFF)
                out.write(61)
        else:
            out.write(_ALPHABET[(b0 & 0x03) << 4] & 0xFF)
            out.write(61)
            out.write(61)
        i += 3
    return out.toByteArray()


def _decode_char(code: int) -> int:
    if 65 <= code <= 90:
        return code - 65
    if 97 <= code <= 122:
        return code - 71
    if 48 <= code <= 57:
        return code + 4
    if code == 43:
        return 62
    if code == 47:
        return 63
    return -1


def b64decode(s: object) -> bytes:
    """Decode standard Base64 bytes or ASCII str."""
    if isinstance(s, String):
        raw = cast(str, s).encode("ascii")
    elif is_array(s):
        raw = cast(bytes, s)
    else:
        raise TypeError("b64decode requires bytes or str")
    out = ByteArrayOutputStream()
    acc = 0
    bits = 0
    n = len(raw)
    i = 0
    while i < n:
        code = raw[i] & 0xFF
        i += 1
        if code == 61:
            break
        val = _decode_char(code)
        if val < 0:
            continue
        acc = (acc << 6) | val
        bits += 6
        if bits >= 8:
            bits -= 8
            out.write((acc >> bits) & 0xFF)
    return out.toByteArray()
