"""HTTP/1.1 message rules that need no connection state."""

from __future__ import annotations

_MAX_HEADER_BYTES: int = 65536
_MAX_HEADER_COUNT: int = 100

_MODE_NONE: int = 0
_MODE_LENGTH: int = 1
_MODE_CHUNKED: int = 2
_MODE_EOF: int = 3


class _HttpError(Exception):
    """A message breaks the protocol. The caller raises its public error."""

    def __init__(self, message: str = "") -> None:
        super().__init__(message)


def _find_bytes(haystack: bytes, needle: bytes, start: int) -> int:
    nlen = len(needle)
    limit = len(haystack) - nlen
    i = start
    while i <= limit:
        j = 0
        while j < nlen and haystack[i + j] == needle[j]:
            j = j + 1
        if j == nlen:
            return i
        i = i + 1
    return -1


def _parse_status_line(line: bytes) -> tuple[str, int, str]:
    text_line = line.decode("utf-8").strip()
    parts = text_line.split(" ", 2)
    if len(parts) < 2 or not parts[0].startswith("HTTP/1."):
        raise _HttpError("Invalid HTTP status line: " + text_line)
    try:
        status = int(parts[1])
    except ValueError as exc:
        raise _HttpError("Invalid HTTP status code") from exc
    reason = parts[2] if len(parts) >= 3 else ""
    return (parts[0], status, reason)


def _add_head_bytes(total: int, line: bytes) -> int:
    """Return the new head size. Fail when it passes the limit."""
    size = total + len(line)
    if size > _MAX_HEADER_BYTES:
        raise _HttpError("Response headers exceed size limit")
    return size


def _is_blank_line(line: bytes) -> bool:
    return line == b"\r\n" or line == b"\n"


def _parse_header_line(line: bytes, count: int) -> tuple[str, str]:
    """Parse one header line. ``count`` is the number of headers before it."""
    if count >= _MAX_HEADER_COUNT:
        raise _HttpError("Too many response headers")
    text_line = line.decode("utf-8").strip()
    colon = text_line.find(":")
    if colon <= 0:
        raise _HttpError("Malformed response header")
    return (text_line[:colon].strip(), text_line[colon + 1 :].strip())


def _is_interim(status: int, stop_on_101: bool) -> bool:
    """Return whether to skip this 1xx response. 101 can end a WebSocket upgrade."""
    return 100 <= status < 200 and not (stop_on_101 and status == 101)


def _content_length(value: str, known: int) -> int:
    """Merge a Content-Length value into ``known``. -1 means no value yet."""
    length = known
    for part in value.split(","):
        stripped = part.strip()
        if stripped == "":
            raise _HttpError("Empty Content-Length")
        try:
            parsed = int(stripped)
        except ValueError as exc:
            raise _HttpError("Invalid Content-Length") from exc
        if parsed < 0:
            raise _HttpError("Negative Content-Length")
        if length >= 0 and length != parsed:
            raise _HttpError("Conflicting Content-Length headers")
        length = parsed
    return length


def _keeps_alive(version: str, connection: str) -> bool:
    if "close" in connection:
        return False
    if "keep-alive" in connection:
        return True
    return version == "HTTP/1.1"


def _determine_framing(
    method: str,
    version: str,
    status: int,
    pairs: list[tuple[str, str]],
) -> tuple[int, int, bool, str]:
    """Return (mode, content_length, keepalive, content_encoding)."""
    has_chunked = False
    cl_value = -1
    conn_hdr = ""
    content_enc = ""
    for name, value in pairs:
        low = name.lower()
        if low == "transfer-encoding":
            if "chunked" in value.lower():
                has_chunked = True
        elif low == "content-length":
            cl_value = _content_length(value, cl_value)
        elif low == "connection":
            conn_hdr = conn_hdr + "," + value.lower()
        elif low == "content-encoding":
            content_enc = value.strip().lower()
    if has_chunked and cl_value >= 0:
        raise _HttpError("Both Transfer-Encoding: chunked and Content-Length present")
    keepalive = _keeps_alive(version, conn_hdr)
    bodyless = method == "HEAD" or status == 204 or status == 304 or status < 200
    if bodyless:
        return (_MODE_NONE, 0, keepalive, "")
    return _body_framing(has_chunked, cl_value, keepalive, content_enc)


def _body_framing(
    has_chunked: bool, cl_value: int, keepalive: bool, content_enc: str
) -> tuple[int, int, bool, str]:
    """Choose how to read the body of a response that can have one."""
    if has_chunked:
        return (_MODE_CHUNKED, 0, keepalive, content_enc)
    if cl_value == 0:
        return (_MODE_NONE, 0, keepalive, "")
    if cl_value > 0:
        return (_MODE_LENGTH, cl_value, keepalive, content_enc)
    return (_MODE_EOF, 0, False, content_enc)


def _parse_chunk_size(line: bytes) -> int:
    size_txt = line.decode("utf-8").strip().split(";", 1)[0].strip()
    try:
        size = int(size_txt, 16)
    except ValueError as exc:
        raise _HttpError("Invalid chunk size") from exc
    if size < 0:
        raise _HttpError("Negative chunk size")
    return size
