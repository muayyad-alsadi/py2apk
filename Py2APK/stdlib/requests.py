"""HTTP client backed by ``java.net.HttpURLConnection``."""

from __future__ import annotations

from base64 import b64encode as _b64encode
from collections.abc import Iterator
from gzip import decompress as _gzip_decompress
from json import dumps as _json_dumps
from json import loads as _json_loads
from typing import cast
from urllib.parse import quote, quote_plus, urlsplit

from java.io import (
    BufferedInputStream,
    ByteArrayOutputStream,
    InputStream,
    IOException,
)
from java.lang import Object, Runnable, String, StringBuilder, System, Throwable
from java.net import (
    URI,
    URL,
    ConnectException,
    CookieManager,
    CookiePolicy,
    HttpURLConnection,
    InetSocketAddress,
    ProtocolException,
    Proxy,
    SocketTimeoutException,
    UnknownHostException,
)
from java.util import ArrayList, Collection, HashMap, List, Map
from java.util.concurrent import Semaphore as _JavaSemaphore
from javax.net.ssl import SSLException
from py2apk import (
    CancelledError,
    as_array,
    bare,
    is_array,
    is_list,
    is_tuple,
    submit_io_close,
    text,
)
from requests.exceptions import (
    ConnectionError as ConnectionError,  # noqa: A004
)
from requests.exceptions import (
    ConnectTimeout as ConnectTimeout,
)
from requests.exceptions import (
    HTTPError as HTTPError,
)
from requests.exceptions import (
    InvalidSchema as InvalidSchema,
)
from requests.exceptions import (
    InvalidURL as InvalidURL,
)
from requests.exceptions import (
    JSONDecodeError as JSONDecodeError,
)
from requests.exceptions import (
    MissingSchema as MissingSchema,
)
from requests.exceptions import (
    ReadTimeout as ReadTimeout,
)
from requests.exceptions import (
    RequestException as RequestException,
)
from requests.exceptions import (
    SSLError as SSLError,
)
from requests.exceptions import (
    Timeout as Timeout,
)
from requests.exceptions import (
    TooManyRedirects as TooManyRedirects,
)
from requests.exceptions import (
    _ConnectError,
    _DisconnectedError,
    _PayloadError,
    _TotalTimeoutError,
    _UnknownHostError,
)

_SAFE_URL_CHARS = "!#$%&'()*+,/:;=?@[]~"


class CaseInsensitiveDict:
    _names: dict[str, str]
    _values: dict[str, str]

    def __init__(self) -> None:
        self._names = {}
        self._values = {}

    def __setitem__(self, key: str, value: str) -> None:
        lower = key.lower()
        self._names[lower] = key
        self._values[lower] = value

    def __getitem__(self, key: str) -> str:
        lower = key.lower()
        if lower not in self._values:
            raise KeyError(key)
        return self._values[lower]

    def __contains__(self, key: str) -> bool:
        return key.lower() in self._values

    def get(self, key: str, default: str | None = None) -> str | None:
        lower = key.lower()
        if lower in self._values:
            return self._values[lower]
        return default

    def pop(self, key: str, default: str | None = None) -> str | None:
        lower = key.lower()
        if lower not in self._values:
            return default
        value = self._values[lower]
        del self._names[lower]
        del self._values[lower]
        return value

    def update(self, other: object) -> None:
        if isinstance(other, CaseInsensitiveDict):
            for lower in other._names:
                self._names[lower] = other._names[lower]
                self._values[lower] = other._values[lower]
            return
        if isinstance(other, Map):
            for key in other.keySet().toArray():
                name = text(key)
                self[name] = text(other.get(key))
            return
        raise TypeError("headers must be a mapping")

    def copy(self) -> CaseInsensitiveDict:
        cloned = CaseInsensitiveDict()
        cloned.update(self)
        return cloned

    def keys(self) -> list[str]:
        return [self._names[lower] for lower in self._names]

    def items(self) -> list[tuple[str, str]]:
        return [(self._names[lower], self._values[lower]) for lower in self._names]

    def __len__(self) -> int:
        return len(self._values)

    def __iter__(self) -> Iterator[str]:
        for lower in self._names:
            yield self._names[lower]


class Response:
    status_code: int
    reason: str
    url: str
    headers: CaseInsensitiveDict
    history: list[Response]
    content: bytes
    encoding: str

    def __init__(
        self,
        status_code: int,
        reason: str,
        url: str,
        headers: CaseInsensitiveDict,
        content: bytes,
    ) -> None:
        self.status_code = status_code
        self.reason = reason
        self.url = url
        self.headers = headers
        self.history = []
        self.content = content
        self.encoding = _charset_from_headers(headers)

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    @property
    def text(self) -> str:
        charset = self.encoding if self.encoding else "utf-8"
        return String(self.content, charset).toString()

    def json(self) -> Object:
        return _json_loads(String(self.content, "UTF-8").toString())

    def raise_for_status(self) -> None:
        if 400 <= self.status_code < 600:
            kind = "Client" if self.status_code < 500 else "Server"
            raise HTTPError(
                f"{self.status_code} {kind} Error: {self.reason} for url: {self.url}",
                self,
            )

    def close(self) -> None:
        return

    def __enter__(self) -> Response:
        return self

    def __exit__(
        self, exc_type: Throwable, exc_value: Throwable, traceback: Throwable
    ) -> bool:
        self.close()
        return False

    def __repr__(self) -> str:
        return f"<Response [{self.status_code}]>"


def _extract_charset(content_type: str | None) -> str | None:
    if content_type is None:
        return None
    parts = content_type.split(";")
    index = 1
    while index < len(parts):
        item = parts[index].strip()
        if item.lower().startswith("charset="):
            value = item[8:].strip().strip('"').strip("'")
            if value:
                return value
        index += 1
    return None


def _charset_from_headers(headers: CaseInsensitiveDict) -> str:
    found = _extract_charset(headers.get("Content-Type"))
    return found if found is not None else "utf-8"


def _validate_url(url: str) -> None:
    parts = urlsplit(url)
    if not parts.scheme:
        raise MissingSchema(f"Invalid URL {url!r}: No scheme supplied")
    if parts.scheme != "http" and parts.scheme != "https":
        raise InvalidSchema(f"No connection adapters were found for {url!r}")
    if not parts.hostname:
        raise InvalidURL(f"Invalid URL {url!r}: No host supplied")


def _append_pair(built: StringBuilder, key: str, value: Object) -> None:
    if built.length() > 0:
        built.append("&")
    built.append(key).append("=").append(quote_plus(text(value)))


def _append_many(built: StringBuilder, key: str, items: list[Object]) -> None:
    for item in items:
        if item is not None:
            _append_pair(built, key, item)


def _encode_params(params: Map) -> str:
    built = StringBuilder()
    for key in params.keySet().toArray():
        value = params.get(key)
        if value is None:
            continue
        encoded_key = quote_plus(text(key))
        if isinstance(value, Collection):
            _append_many(built, encoded_key, value.toArray())
        elif is_array(value):
            _append_many(built, encoded_key, as_array(value))
        else:
            _append_pair(built, encoded_key, value)
    return built.toString()


def _prepare_url(url: str, params: Map | None = None) -> str:
    _validate_url(url)
    target = url
    if params is not None:
        query = _encode_params(params)
        if query:
            base, hash_mark, fragment = target.partition("#")
            sep = "&" if "?" in base else "?"
            target = base + sep + query + hash_mark + fragment
    return quote(target, safe=_SAFE_URL_CHARS)


def _body_from_data(data: object) -> tuple[bytes | None, str | None]:
    if data is None:
        return None, None
    if isinstance(data, String):
        raw = cast(str, data)
        return (raw.encode("utf-8"), None) if len(raw) > 0 else (None, None)
    if is_array(data):
        raw_bytes = cast(bytes, data)
        return (raw_bytes, None) if len(raw_bytes) > 0 else (None, None)
    if isinstance(data, Map):
        if data.size() == 0:
            return None, None
        return (
            _encode_params(data).encode("utf-8"),
            "application/x-www-form-urlencoded",
        )
    raise RequestException("unsupported request body type")


def _prepare_body(
    method: str,
    data: object,
    json_data: object,
    headers: CaseInsensitiveDict,
) -> bytes | None:
    body, content_type = _body_from_data(data)
    if body is None and json_data is not None:
        body = _json_dumps(json_data).encode("utf-8")
        content_type = "application/json"
    if body is not None and (method == "GET" or method == "HEAD"):
        raise RequestException(f"{method} request with a body is not supported")
    if content_type is not None and "content-type" not in headers:
        headers["Content-Type"] = content_type
    return body


class _RawReply:
    status: int
    reason: str
    headers: list[tuple[str, str]]
    body: bytes

    def __init__(
        self,
        status: int,
        reason: str,
        headers: list[tuple[str, str]],
        body: bytes,
    ) -> None:
        self.status = status
        self.reason = reason
        self.headers = headers
        self.body = body


def _seconds_to_ms(value: float) -> int:
    raw = value * 1000.0
    ms = int(raw)
    if float(ms) < raw:
        ms += 1
    if ms < 1:
        ms = 1
    return ms


def _timeout_ms(timeout: float | None) -> int:
    if timeout is None:
        return 0
    if timeout <= 0.0:
        raise ValueError("timeout must be positive")
    return _seconds_to_ms(timeout)


def _now_ms() -> int:
    return int(System.currentTimeMillis())


def _remaining_ms(has_deadline: bool, deadline_ms: int) -> int:
    if not has_deadline:
        return 0
    left = deadline_ms - _now_ms()
    if left <= 0:
        raise _TotalTimeoutError("Request timed out")
    return left


def _deadline_expired(has_deadline: bool, deadline_ms: int) -> bool:
    return has_deadline and (deadline_ms - _now_ms()) <= 0


def _effective_ms(limit_ms: int, has_deadline: bool, deadline_ms: int) -> int:
    rem = _remaining_ms(has_deadline, deadline_ms)
    if limit_ms <= 0:
        return rem
    if rem <= 0:
        return limit_ms
    return rem if rem < limit_ms else limit_ms


def _is_ip_host(host: str) -> bool:
    if not host:
        return False
    if ":" in host:
        return True
    parts = host.split(".")
    if len(parts) != 4:
        return False
    for part in parts:
        if not part or len(part) > 3:
            return False
        for ch in part:
            if ch < "0" or ch > "9":
                return False
        if int(part) > 255:
            return False
    return True


def _basic_auth_header(login: str, password: str) -> str:
    token = String(_b64encode((login + ":" + password).encode("utf-8")), "UTF-8").toString()
    return "Basic " + token


def _sequence_items(value: object) -> list[Object] | None:
    unwrapped = bare(value)
    if isinstance(unwrapped, Collection):
        return unwrapped.toArray()
    if is_array(unwrapped):
        return as_array(unwrapped)
    return None


def _apply_auth(auth: object, headers: CaseInsensitiveDict) -> None:
    if auth is None or "authorization" in headers:
        return
    items = _sequence_items(auth)
    if items is None or len(items) != 2:
        raise TypeError("auth must be a (user, password) pair")
    headers["Authorization"] = _basic_auth_header(text(items[0]), text(items[1]))


def _cookie_header_for(
    cookie_manager: CookieManager | None,
    url: str,
    extra_cookies: Map | None,
    skip_ip: bool,
) -> str | None:
    pieces: list[str] = []
    seen_names: dict[str, bool] = {}
    if extra_cookies is not None:
        for key in extra_cookies.keySet().toArray():
            name = text(key)
            val = text(extra_cookies.get(key))
            pieces.append(name + "=" + val)
            seen_names[name] = True
    if cookie_manager is not None:
        host = urlsplit(url).hostname or ""
        if not (skip_ip and _is_ip_host(host)):
            got = cookie_manager.get(URI(url), HashMap())
            cookie_val = got.get("Cookie")
            if isinstance(cookie_val, List):
                for item in cookie_val.toArray():
                    entry = text(item)
                    cname = entry.partition("=")[0].strip()
                    if cname not in seen_names:
                        pieces.append(entry)
    if not pieces:
        return None
    return "; ".join(pieces)


def _store_cookies(
    cookie_manager: CookieManager | None,
    url: str,
    header_pairs: list[tuple[str, str]],
    skip_ip: bool,
) -> None:
    if cookie_manager is None:
        return
    host = urlsplit(url).hostname or ""
    if skip_ip and _is_ip_host(host):
        return
    set_cookies = ArrayList()
    for name, value in header_pairs:
        if name.lower() == "set-cookie":
            set_cookies.add(value)
    if set_cookies.size() == 0:
        return
    bag = HashMap()
    bag.put("Set-Cookie", set_cookies)
    cookie_manager.put(URI(url), bag)


def _escape_disp(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _build_multipart(
    parts: list[tuple[str, bytes, str | None, str | None]],
) -> tuple[bytes, str]:
    boundary = "----py2apkBoundary7MA4YWxkTrZu0gW"
    out = ByteArrayOutputStream()
    dash = ("--" + boundary + "\r\n").encode("ascii")
    crlf = b"\r\n"
    for name, payload, filename, content_type in parts:
        out.write(dash, 0, len(dash))
        disp = 'Content-Disposition: form-data; name="' + _escape_disp(name) + '"'
        if filename is not None:
            disp = disp + '; filename="' + _escape_disp(filename) + '"'
        disp_bytes = (disp + "\r\n").encode("utf-8")
        out.write(disp_bytes, 0, len(disp_bytes))
        if content_type is not None:
            ct_bytes = ("Content-Type: " + content_type + "\r\n").encode("utf-8")
            out.write(ct_bytes, 0, len(ct_bytes))
        out.write(crlf, 0, 2)
        if len(payload) > 0:
            out.write(payload, 0, len(payload))
        out.write(crlf, 0, 2)
    end = ("--" + boundary + "--\r\n").encode("ascii")
    out.write(end, 0, len(end))
    return out.toByteArray(), "multipart/form-data; boundary=" + boundary


def _to_bytes(value: object) -> bytes:
    if isinstance(value, String):
        return cast(str, value).encode("utf-8")
    if is_array(value):
        return cast(bytes, value)
    return text(value).encode("utf-8")


def _multipart_from_files(
    data: object, files: Map
) -> tuple[bytes, str]:
    parts: list[tuple[str, bytes, str | None, str | None]] = []
    if isinstance(data, Map):
        parts.extend(
            (text(key), _to_bytes(data.get(key)), None, None)
            for key in data.keySet().toArray()
        )
    for key in files.keySet().toArray():
        field_name = text(key)
        spec = files.get(key)
        if is_tuple(spec) or is_list(spec):
            seq = _sequence_items(spec)
            if seq is None or len(seq) < 2:
                raise ValueError("file tuple must have 2 or 3 items")
            if len(seq) == 2:
                parts.append((field_name, _to_bytes(seq[1]), text(seq[0]), None))
            else:
                ct = None if seq[2] is None else text(seq[2])
                parts.append((field_name, _to_bytes(seq[1]), text(seq[0]), ct))
        else:
            parts.append((field_name, _to_bytes(spec), field_name, None))
    return _build_multipart(parts)


def _proxy_for_url(proxies: Map | None, url: str) -> str | None:
    if proxies is None:
        return None
    scheme = urlsplit(url).scheme.lower()
    chosen = proxies.get(scheme)
    if chosen is None:
        chosen = proxies.get("all")
    if chosen is None:
        return None
    return text(chosen)


def _parse_proxy(proxy_url: str) -> Proxy:
    parts = urlsplit(proxy_url)
    if "@" in parts.netloc:
        raise RequestException("proxy authentication is not supported")
    if parts.scheme != "http" and parts.scheme != "https":
        raise InvalidSchema(f"unsupported proxy scheme in {proxy_url!r}")
    host = parts.hostname
    if not host:
        raise InvalidURL(f"Invalid proxy URL {proxy_url!r}: No host supplied")
    port = parts.port
    if port is None:
        port = 443 if parts.scheme == "https" else 80
    return Proxy(Proxy.Type.HTTP, InetSocketAddress(host, port))


def _read_header_pairs(connection: HttpURLConnection) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    index = 0
    while True:
        key = connection.getHeaderFieldKey(index)
        value = connection.getHeaderField(index)
        if key is None and value is None:
            break
        if key is not None and value is not None:
            pairs.append((key, value))
        index += 1
    return pairs


def _headers_from_pairs(pairs: list[tuple[str, str]]) -> CaseInsensitiveDict:
    headers = CaseInsensitiveDict()
    for key, value in pairs:
        existing = headers.get(key)
        if existing is not None:
            headers[key] = existing + ", " + value
        else:
            headers[key] = value
    return headers


_ZERO_64 = (
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
)


def _alloc_chunk() -> bytes:
    out = ByteArrayOutputStream()
    i = 0
    while i < 128:
        out.write(_ZERO_64, 0, 64)
        i += 1
    return out.toByteArray()


def _read_stream(
    stream: InputStream | None,
    connection: HttpURLConnection,
    read_timeout_ms: int,
    has_deadline: bool,
    deadline_ms: int,
) -> bytes:
    if stream is None:
        return b""
    buffered = BufferedInputStream(stream)
    buffer = ByteArrayOutputStream()
    chunk = _alloc_chunk()
    try:
        while True:
            eff = _effective_ms(read_timeout_ms, has_deadline, deadline_ms)
            if eff > 0:
                connection.setReadTimeout(eff)
            count = buffered.read(chunk, 0, 8192)
            if count < 0:
                break
            if count > 0:
                buffer.write(chunk, 0, count)
    finally:
        buffered.close()
    return buffer.toByteArray()


def _write_body(connection: HttpURLConnection, payload: bytes) -> None:
    out = connection.getOutputStream()
    try:
        if len(payload) > 0:
            out.write(payload, 0, len(payload))
        out.flush()
    finally:
        out.close()


def _unpack_gzip(raw_body: bytes, headers: CaseInsensitiveDict) -> bytes:
    encoding = headers.get("Content-Encoding")
    if encoding is None or encoding.strip().lower() != "gzip" or len(raw_body) == 0:
        return raw_body
    try:
        return _gzip_decompress(raw_body)
    except IOException as exc:
        raise RequestException(str(exc))  # noqa: B904


def _check_content_length(
    method: str,
    status: int,
    pairs: list[tuple[str, str]],
    raw_body: bytes,
) -> None:
    if method == "HEAD" or status == 204 or status == 304 or status < 200:
        return
    expected = -1
    for name, value in pairs:
        low = name.lower()
        if low == "transfer-encoding" and "chunked" in value.lower():
            return
        if low == "content-length":
            try:
                expected = int(value.strip())
            except ValueError:
                return
    if expected >= 0 and len(raw_body) < expected:
        raise _PayloadError(
            f"Response payload is not completed: expected {expected} bytes, got {len(raw_body)}"
        )


def _open_connection(
    method: str,
    url: str,
    headers: CaseInsensitiveDict,
    payload: bytes | None,
    connect_ms: int,
    read_ms: int,
    proxy_url: str | None,
) -> HttpURLConnection:
    target = URL(url)
    if proxy_url is not None:
        connection = cast(HttpURLConnection, target.openConnection(_parse_proxy(proxy_url)))
    else:
        connection = cast(HttpURLConnection, target.openConnection())
    connection.setInstanceFollowRedirects(False)
    if connect_ms > 0:
        connection.setConnectTimeout(connect_ms)
    if read_ms > 0:
        connection.setReadTimeout(read_ms)
    try:
        connection.setRequestMethod(method)
    except ProtocolException as exc:
        connection.disconnect()
        raise RequestException(str(exc))  # noqa: B904
    for name, value in headers.items():
        connection.setRequestProperty(name, value)
    if "accept-encoding" not in headers:
        connection.setRequestProperty("Accept-Encoding", "gzip")
    if payload is not None:
        connection.setDoOutput(True)
        connection.setFixedLengthStreamingMode(len(payload))
    return connection


def _connect_or_raise(
    connection: HttpURLConnection, has_deadline: bool, deadline_ms: int
) -> None:
    try:
        connection.connect()
    except SocketTimeoutException as exc:
        connection.disconnect()
        if _deadline_expired(has_deadline, deadline_ms):
            raise _TotalTimeoutError(str(exc))  # noqa: B904
        raise ConnectTimeout(str(exc))  # noqa: B904
    except UnknownHostException as exc:
        connection.disconnect()
        raise _UnknownHostError(str(exc))  # noqa: B904
    except SSLException as exc:
        connection.disconnect()
        raise SSLError(str(exc))  # noqa: B904
    except IOException as exc:
        connection.disconnect()
        raise _ConnectError(str(exc))  # noqa: B904
    except Throwable:
        connection.disconnect()
        raise


def _read_head_or_raise(
    connection: HttpURLConnection,
    payload: bytes | None,
    has_deadline: bool,
    deadline_ms: int,
) -> tuple[int, str, list[tuple[str, str]], InputStream | None]:
    try:
        if payload is not None:
            _write_body(connection, payload)
        status = connection.getResponseCode()
        raw_reason = connection.getResponseMessage()
        reason = "" if raw_reason is None else raw_reason
        header_pairs = _read_header_pairs(connection)
        stream = (
            connection.getErrorStream()
            if status >= 400
            else connection.getInputStream()
        )
    except SocketTimeoutException as exc:
        connection.disconnect()
        if _deadline_expired(has_deadline, deadline_ms):
            raise _TotalTimeoutError(str(exc))  # noqa: B904
        raise ReadTimeout(str(exc))  # noqa: B904
    except UnknownHostException as exc:
        connection.disconnect()
        raise _UnknownHostError(str(exc))  # noqa: B904
    except ConnectException as exc:
        connection.disconnect()
        raise _ConnectError(str(exc))  # noqa: B904
    except SSLException as exc:
        connection.disconnect()
        raise SSLError(str(exc))  # noqa: B904
    except IOException as exc:
        connection.disconnect()
        raise _DisconnectedError(str(exc))  # noqa: B904
    except Throwable:
        connection.disconnect()
        raise
    if status < 0:
        connection.disconnect()
        raise _DisconnectedError("Server disconnected without a status line")
    return status, reason, header_pairs, stream


def _read_body_or_raise(
    stream: InputStream | None,
    connection: HttpURLConnection,
    read_timeout_ms: int,
    has_deadline: bool,
    deadline_ms: int,
) -> bytes:
    try:
        return _read_stream(
            stream, connection, read_timeout_ms, has_deadline, deadline_ms
        )
    except _TotalTimeoutError:
        connection.disconnect()
        raise
    except SocketTimeoutException as exc:
        connection.disconnect()
        if _deadline_expired(has_deadline, deadline_ms):
            raise _TotalTimeoutError(str(exc))  # noqa: B904
        raise ReadTimeout(str(exc))  # noqa: B904
    except SSLException as exc:
        connection.disconnect()
        raise SSLError(str(exc))  # noqa: B904
    except IOException as exc:
        connection.disconnect()
        raise _PayloadError(str(exc))  # noqa: B904
    except Throwable:
        connection.disconnect()
        raise


class _Disconnect(Runnable):
    conn: HttpURLConnection

    def __init__(self, conn: HttpURLConnection) -> None:
        self.conn = conn

    def run(self) -> None:
        try:  # noqa: SIM105
            self.conn.disconnect()
        except Throwable:
            pass


class _ConnectionCancel(Runnable):
    """Cancel one exchange. ``run`` is a cancel hook, so it does not block."""

    guard: _JavaSemaphore
    conn: HttpURLConnection | None
    cancelled: bool

    def __init__(self) -> None:
        self.guard = _JavaSemaphore(1)
        self.conn = None
        self.cancelled = False

    def is_cancelled(self) -> bool:
        stopped = False
        self.guard.acquireUninterruptibly()
        try:
            stopped = self.cancelled
        finally:
            self.guard.release()
        return stopped

    def attach(self, conn: HttpURLConnection) -> None:
        """Keep ``conn`` to close it on cancel. Raise if already cancelled."""
        stopped = False
        self.guard.acquireUninterruptibly()
        try:
            self.conn = conn
            stopped = self.cancelled
        finally:
            self.guard.release()
        if stopped:
            raise CancelledError()

    def run(self) -> None:
        target = cast(HttpURLConnection, None)
        self.guard.acquireUninterruptibly()
        try:
            self.cancelled = True
            target = self.conn
            self.conn = None
        finally:
            self.guard.release()
        if target is not None:
            submit_io_close(_Disconnect(target))


def _stop_if_cancelled(canceller: _ConnectionCancel | None) -> None:
    if canceller is not None and canceller.is_cancelled():
        raise CancelledError()


def _send_raw(
    method: str,
    url: str,
    headers: CaseInsensitiveDict,
    body: bytes | None,
    connect_timeout_ms: int = 0,
    read_timeout_ms: int = 0,
    has_deadline: bool = False,
    deadline_ms: int = 0,
    proxy_url: str | None = None,
    cookie_manager: CookieManager | None = None,
    extra_cookies: Map | None = None,
    skip_ip_cookies: bool = False,
    canceller: _ConnectionCancel | None = None,
) -> _RawReply:
    _stop_if_cancelled(canceller)
    eff_connect = _effective_ms(connect_timeout_ms, has_deadline, deadline_ms)
    eff_read = _effective_ms(read_timeout_ms, has_deadline, deadline_ms)
    send_headers = headers.copy()
    if "cookie" not in send_headers:
        cookie_hdr = _cookie_header_for(
            cookie_manager, url, extra_cookies, skip_ip_cookies
        )
        if cookie_hdr is not None:
            send_headers["Cookie"] = cookie_hdr
    payload = body
    if payload is None and (method == "POST" or method == "PUT" or method == "PATCH"):
        payload = b""
    connection = _open_connection(
        method, url, send_headers, payload, eff_connect, eff_read, proxy_url
    )
    try:
        if canceller is not None:
            canceller.attach(connection)
        _connect_or_raise(connection, has_deadline, deadline_ms)
        # The head and the body are not sent yet. The next call sends them.
        _stop_if_cancelled(canceller)
        status, reason, header_pairs, stream = _read_head_or_raise(
            connection, payload, has_deadline, deadline_ms
        )
        raw_body = _read_body_or_raise(
            stream, connection, read_timeout_ms, has_deadline, deadline_ms
        )
        _check_content_length(method, status, header_pairs, raw_body)
        _store_cookies(cookie_manager, url, header_pairs, skip_ip_cookies)
        return _RawReply(status, reason, list(header_pairs), raw_body)
    except Throwable:
        # A cancel closes the connection, so report it, not the I/O error.
        if canceller is not None and canceller.is_cancelled():
            connection.disconnect()
            raise CancelledError()  # noqa: B904
        raise


def _send_once(
    method: str,
    url: str,
    headers: CaseInsensitiveDict,
    body: bytes | None,
    timeout: float | None = None,
    proxy_url: str | None = None,
    cookie_manager: CookieManager | None = None,
    extra_cookies: Map | None = None,
) -> Response:
    timeout_ms = _timeout_ms(timeout)
    reply = _send_raw(
        method,
        url,
        headers,
        body,
        timeout_ms,
        timeout_ms,
        False,
        0,
        proxy_url,
        cookie_manager,
        extra_cookies,
        False,
    )
    resp_headers = _headers_from_pairs(reply.headers)
    content = _unpack_gzip(reply.body, resp_headers)
    return Response(reply.status, reply.reason, url, resp_headers, content)


def _is_redirect(response: Response) -> bool:
    status = response.status_code
    if (
        status != 301
        and status != 302
        and status != 303
        and status != 307
        and status != 308
    ):
        return False
    return "Location" in response.headers


def _rebuild_method(method: str, status_code: int) -> str:
    if status_code == 303 and method != "HEAD":
        return "GET"
    if status_code == 302 and method != "HEAD":
        return "GET"
    if status_code == 301 and method == "POST":
        return "GET"
    return method


def _remove_dot_segments(path: str) -> str:
    leading = path.startswith("/")
    output: list[str] = []
    for segment in path.split("/"):
        if segment == ".":
            continue
        if segment == "..":
            if len(output) > 0 and output[len(output) - 1] != "":
                output.pop()
            continue
        output.append(segment)
    joined = "/".join(output)
    if leading and not joined.startswith("/"):
        joined = "/" + joined
    if leading and joined == "":
        return "/"
    return joined


def _merge_path(base_path: str, relative_path: str) -> str:
    if base_path == "":
        merged = "/" + relative_path
    else:
        slash = base_path.rfind("/")
        if slash < 0:
            merged = "/" + relative_path
        else:
            merged = base_path[: slash + 1] + relative_path
    return _remove_dot_segments(merged)


def _resolve_location(base_url: str, location: str) -> str:
    target_parts = urlsplit(location)
    base_parts = urlsplit(base_url)
    if target_parts.scheme:
        return location
    if location.startswith("//"):
        return base_parts.scheme + ":" + location
    base_prefix = base_parts.scheme + "://" + base_parts.netloc
    if location.startswith("#"):
        resolved = base_prefix + base_parts.path
        if base_parts.query != "":
            resolved = resolved + "?" + base_parts.query
        return resolved + location
    if location.startswith("?"):
        return base_prefix + base_parts.path + location
    suffix = ""
    if target_parts.query != "":
        suffix = suffix + "?" + target_parts.query
    if target_parts.fragment != "":
        suffix = suffix + "#" + target_parts.fragment
    if location.startswith("/"):
        return base_prefix + _remove_dot_segments(target_parts.path) + suffix
    if target_parts.path == "":
        return base_prefix + base_parts.path + suffix
    return base_prefix + _merge_path(base_parts.path, target_parts.path) + suffix


def _should_strip_auth(old_url: str, new_url: str) -> bool:
    old_parts = urlsplit(old_url)
    new_parts = urlsplit(new_url)
    if old_parts.hostname != new_parts.hostname:
        return True
    old_scheme = old_parts.scheme.lower()
    new_scheme = new_parts.scheme.lower()
    old_port = old_parts.port
    new_port = new_parts.port
    if (
        old_scheme == "http"
        and (old_port is None or old_port == 80)
        and new_scheme == "https"
        and (new_port is None or new_port == 443)
    ):
        return False
    if old_scheme == new_scheme:
        default_port = 80 if old_scheme == "http" else 443
        old_default = old_port is None or old_port == default_port
        new_default = new_port is None or new_port == default_port
        if old_default and new_default:
            return False
    return old_scheme != new_scheme or old_port != new_port


def _send_with_redirects(
    method: str,
    url: str,
    headers: CaseInsensitiveDict,
    body: bytes | None,
    timeout: float | None,
    allow_redirects: bool,
    proxies: Map | None = None,
    cookie_manager: CookieManager | None = None,
    extra_cookies: Map | None = None,
) -> Response:
    history: list[Response] = []
    current_method = method
    current_url = url
    current_headers = headers
    current_body = body
    previous_fragment = urlsplit(current_url).fragment
    while True:
        proxy_url = _proxy_for_url(proxies, current_url)
        response = _send_once(
            current_method,
            current_url,
            current_headers,
            current_body,
            timeout,
            proxy_url,
            cookie_manager,
            extra_cookies,
        )
        if not allow_redirects or not _is_redirect(response):
            response.history = history.copy()
            return response
        location = response.headers.get("Location")
        if location is None:
            response.history = history.copy()
            return response
        location = location.strip()
        if location == "":
            response.history = history.copy()
            return response
        response.history = history.copy()
        if len(history) >= 30:
            raise TooManyRedirects("Exceeded 30 redirects.")
        history.append(response)
        response.close()
        next_url = _resolve_location(current_url, location)
        next_parts = urlsplit(next_url)
        if next_parts.fragment == "":
            if previous_fragment != "":
                next_url = next_url + "#" + previous_fragment
        else:
            previous_fragment = next_parts.fragment
        next_url = _prepare_url(next_url)
        next_method = _rebuild_method(current_method, response.status_code)
        if response.status_code != 307 and response.status_code != 308:
            current_body = None
            current_headers.pop("Content-Type")
            current_headers.pop("Content-Length")
        if "Authorization" in current_headers and _should_strip_auth(
            current_url, next_url
        ):
            current_headers.pop("Authorization")
        current_method = next_method
        current_url = next_url


class Session:
    headers: CaseInsensitiveDict
    _cookie_manager: CookieManager

    def __init__(self) -> None:
        self.headers = CaseInsensitiveDict()
        self._cookie_manager = CookieManager(None, CookiePolicy.ACCEPT_ORIGINAL_SERVER)

    def request(
        self,
        method: str,
        url: str,
        params: Map | None = None,
        data: object = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        json: object = None,
        cookies: Map | None = None,
        auth: object = None,
        files: Map | None = None,
        proxies: Map | None = None,
    ) -> Response:
        verb = method.upper()
        prepared_url = _prepare_url(url, params)
        request_headers = self.headers.copy()
        if headers is not None:
            request_headers.update(headers)
        _apply_auth(auth, request_headers)
        if files is not None:
            body, content_type = _multipart_from_files(data, files)
            if "content-type" not in request_headers:
                request_headers["Content-Type"] = content_type
            if verb == "GET" or verb == "HEAD":
                raise RequestException(f"{verb} request with a body is not supported")
        else:
            body = _prepare_body(verb, data, json, request_headers)
        return _send_with_redirects(
            verb,
            prepared_url,
            request_headers,
            body,
            timeout,
            allow_redirects,
            proxies,
            self._cookie_manager,
            cookies,
        )

    def get(
        self,
        url: str,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        cookies: Map | None = None,
        auth: object = None,
        proxies: Map | None = None,
    ) -> Response:
        return self.request(
            "GET",
            url,
            params,
            None,
            headers,
            timeout,
            allow_redirects,
            None,
            cookies,
            auth,
            None,
            proxies,
        )

    def post(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        cookies: Map | None = None,
        auth: object = None,
        files: Map | None = None,
        proxies: Map | None = None,
    ) -> Response:
        return self.request(
            "POST",
            url,
            params,
            data,
            headers,
            timeout,
            allow_redirects,
            json,
            cookies,
            auth,
            files,
            proxies,
        )

    def put(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        cookies: Map | None = None,
        auth: object = None,
        files: Map | None = None,
        proxies: Map | None = None,
    ) -> Response:
        return self.request(
            "PUT",
            url,
            params,
            data,
            headers,
            timeout,
            allow_redirects,
            json,
            cookies,
            auth,
            files,
            proxies,
        )

    def patch(
        self,
        url: str,
        data: object = None,
        json: object = None,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        cookies: Map | None = None,
        auth: object = None,
        files: Map | None = None,
        proxies: Map | None = None,
    ) -> Response:
        return self.request(
            "PATCH",
            url,
            params,
            data,
            headers,
            timeout,
            allow_redirects,
            json,
            cookies,
            auth,
            files,
            proxies,
        )

    def delete(
        self,
        url: str,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        cookies: Map | None = None,
        auth: object = None,
        proxies: Map | None = None,
    ) -> Response:
        return self.request(
            "DELETE",
            url,
            params,
            None,
            headers,
            timeout,
            allow_redirects,
            None,
            cookies,
            auth,
            None,
            proxies,
        )

    def head(
        self,
        url: str,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = False,
        cookies: Map | None = None,
        auth: object = None,
        proxies: Map | None = None,
    ) -> Response:
        return self.request(
            "HEAD",
            url,
            params,
            None,
            headers,
            timeout,
            allow_redirects,
            None,
            cookies,
            auth,
            None,
            proxies,
        )

    def options(
        self,
        url: str,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        cookies: Map | None = None,
        auth: object = None,
        proxies: Map | None = None,
    ) -> Response:
        return self.request(
            "OPTIONS",
            url,
            params,
            None,
            headers,
            timeout,
            allow_redirects,
            None,
            cookies,
            auth,
            None,
            proxies,
        )

    def close(self) -> None:
        return

    def __enter__(self) -> Session:
        return self

    def __exit__(
        self, exc_type: Throwable, exc_value: Throwable, traceback: Throwable
    ) -> bool:
        self.close()
        return False


def session() -> Session:
    return Session()


def request(
    method: str,
    url: str,
    params: Map | None = None,
    data: object = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    json: object = None,
    cookies: Map | None = None,
    auth: object = None,
    files: Map | None = None,
    proxies: Map | None = None,
) -> Response:
    client = session()
    return client.request(
        method,
        url,
        params,
        data,
        headers,
        timeout,
        allow_redirects,
        json,
        cookies,
        auth,
        files,
        proxies,
    )


def get(
    url: str,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    cookies: Map | None = None,
    auth: object = None,
    proxies: Map | None = None,
) -> Response:
    client = session()
    return client.get(
        url, params, headers, timeout, allow_redirects, cookies, auth, proxies
    )


def post(
    url: str,
    data: object = None,
    json: object = None,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    cookies: Map | None = None,
    auth: object = None,
    files: Map | None = None,
    proxies: Map | None = None,
) -> Response:
    client = session()
    return client.post(
        url, data, json, params, headers, timeout, allow_redirects, cookies, auth, files, proxies
    )


def put(
    url: str,
    data: object = None,
    json: object = None,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    cookies: Map | None = None,
    auth: object = None,
    files: Map | None = None,
    proxies: Map | None = None,
) -> Response:
    client = session()
    return client.put(
        url, data, json, params, headers, timeout, allow_redirects, cookies, auth, files, proxies
    )


def patch(
    url: str,
    data: object = None,
    json: object = None,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    cookies: Map | None = None,
    auth: object = None,
    files: Map | None = None,
    proxies: Map | None = None,
) -> Response:
    client = session()
    return client.patch(
        url, data, json, params, headers, timeout, allow_redirects, cookies, auth, files, proxies
    )


def delete(
    url: str,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    cookies: Map | None = None,
    auth: object = None,
    proxies: Map | None = None,
) -> Response:
    client = session()
    return client.delete(
        url, params, headers, timeout, allow_redirects, cookies, auth, proxies
    )


def head(
    url: str,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = False,
    cookies: Map | None = None,
    auth: object = None,
    proxies: Map | None = None,
) -> Response:
    client = session()
    return client.head(
        url, params, headers, timeout, allow_redirects, cookies, auth, proxies
    )


def options(
    url: str,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    cookies: Map | None = None,
    auth: object = None,
    proxies: Map | None = None,
) -> Response:
    client = session()
    return client.options(
        url, params, headers, timeout, allow_redirects, cookies, auth, proxies
    )
