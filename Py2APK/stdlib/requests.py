"""HTTP client backed by ``java.net.HttpURLConnection``."""

from __future__ import annotations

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
from java.lang import Object, String, StringBuilder, Throwable
from java.net import (
    URL,
    HttpURLConnection,
    ProtocolException,
    SocketTimeoutException,
)
from java.util import Collection, Map
from javax.net.ssl import SSLException
from py2apk import as_array, is_array, text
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


def _charset_from_headers(headers: CaseInsensitiveDict) -> str:
    content_type = headers.get("Content-Type")
    if content_type is None:
        return "utf-8"
    parts = content_type.split(";")
    index = 1
    while index < len(parts):
        item = parts[index].strip()
        if item.lower().startswith("charset="):
            value = item[8:].strip().strip('"').strip("'")
            if value:
                return value
        index += 1
    return "utf-8"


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


def _timeout_ms(timeout: float | None) -> int:
    if timeout is None:
        return 0
    if timeout <= 0.0:
        raise ValueError("timeout must be positive")
    raw = timeout * 1000.0
    ms = int(raw)
    if float(ms) < raw:
        ms += 1
    if ms < 1:
        ms = 1
    return ms


def _read_headers(connection: HttpURLConnection) -> CaseInsensitiveDict:
    headers = CaseInsensitiveDict()
    index = 0
    while True:
        key = connection.getHeaderFieldKey(index)
        value = connection.getHeaderField(index)
        if key is None and value is None:
            break
        if key is not None and value is not None:
            existing = headers.get(key)
            if existing is not None:
                headers[key] = existing + ", " + value
            else:
                headers[key] = value
        index += 1
    return headers


def _read_stream(stream: InputStream | None) -> bytes:
    if stream is None:
        return b""
    buffered = BufferedInputStream(stream)
    buffer = ByteArrayOutputStream()
    try:
        while (octet := buffered.read()) >= 0:
            buffer.write(octet)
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


def _open_connection(
    method: str,
    url: str,
    headers: CaseInsensitiveDict,
    payload: bytes | None,
    timeout_ms: int,
) -> HttpURLConnection:
    connection = cast(HttpURLConnection, URL(url).openConnection())
    connection.setInstanceFollowRedirects(False)
    if timeout_ms > 0:
        connection.setConnectTimeout(timeout_ms)
        connection.setReadTimeout(timeout_ms)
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


def _send_once(
    method: str,
    url: str,
    headers: CaseInsensitiveDict,
    body: bytes | None,
    timeout: float | None = None,
) -> Response:
    timeout_ms = _timeout_ms(timeout)
    payload = body
    if payload is None and (method == "POST" or method == "PUT" or method == "PATCH"):
        payload = b""
    connection = _open_connection(method, url, headers, payload, timeout_ms)
    try:
        connection.connect()
    except SocketTimeoutException as exc:
        connection.disconnect()
        raise ConnectTimeout(str(exc))  # noqa: B904
    except SSLException as exc:
        connection.disconnect()
        raise SSLError(str(exc))  # noqa: B904
    except IOException as exc:
        connection.disconnect()
        raise ConnectionError(str(exc))  # noqa: B904
    except Throwable:
        connection.disconnect()
        raise
    try:
        if payload is not None:
            _write_body(connection, payload)
        status = connection.getResponseCode()
        raw_reason = connection.getResponseMessage()
        reason = "" if raw_reason is None else raw_reason
        resp_headers = _read_headers(connection)
        stream = (
            connection.getErrorStream()
            if status >= 400
            else connection.getInputStream()
        )
        raw_body = _read_stream(stream)
    except SocketTimeoutException as exc:
        connection.disconnect()
        raise ReadTimeout(str(exc))  # noqa: B904
    except SSLException as exc:
        connection.disconnect()
        raise SSLError(str(exc))  # noqa: B904
    except IOException as exc:
        connection.disconnect()
        raise ConnectionError(str(exc))  # noqa: B904
    except Throwable:
        connection.disconnect()
        raise
    content = _unpack_gzip(raw_body, resp_headers)
    return Response(status, reason, url, resp_headers, content)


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
) -> Response:
    history: list[Response] = []
    current_method = method
    current_url = url
    current_headers = headers
    current_body = body
    previous_fragment = urlsplit(current_url).fragment
    while True:
        response = _send_once(
            current_method, current_url, current_headers, current_body, timeout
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

    def __init__(self) -> None:
        self.headers = CaseInsensitiveDict()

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
    ) -> Response:
        verb = method.upper()
        prepared_url = _prepare_url(url, params)
        request_headers = self.headers.copy()
        if headers is not None:
            request_headers.update(headers)
        body = _prepare_body(verb, data, json, request_headers)
        return _send_with_redirects(
            verb,
            prepared_url,
            request_headers,
            body,
            timeout,
            allow_redirects,
        )

    def get(
        self,
        url: str,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response:
        return self.request(
            "GET", url, params, None, headers, timeout, allow_redirects, None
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
    ) -> Response:
        return self.request(
            "POST", url, params, data, headers, timeout, allow_redirects, json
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
    ) -> Response:
        return self.request(
            "PUT", url, params, data, headers, timeout, allow_redirects, json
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
    ) -> Response:
        return self.request(
            "PATCH", url, params, data, headers, timeout, allow_redirects, json
        )

    def delete(
        self,
        url: str,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response:
        return self.request(
            "DELETE", url, params, None, headers, timeout, allow_redirects, None
        )

    def head(
        self,
        url: str,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = False,
    ) -> Response:
        return self.request(
            "HEAD", url, params, None, headers, timeout, allow_redirects, None
        )

    def options(
        self,
        url: str,
        params: Map | None = None,
        headers: object = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> Response:
        return self.request(
            "OPTIONS", url, params, None, headers, timeout, allow_redirects, None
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
) -> Response:
    client = session()
    return client.request(
        method, url, params, data, headers, timeout, allow_redirects, json
    )


def get(
    url: str,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response:
    client = session()
    return client.get(url, params, headers, timeout, allow_redirects)


def post(
    url: str,
    data: object = None,
    json: object = None,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response:
    client = session()
    return client.request(
        "POST", url, params, data, headers, timeout, allow_redirects, json
    )


def put(
    url: str,
    data: object = None,
    json: object = None,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response:
    client = session()
    return client.request(
        "PUT", url, params, data, headers, timeout, allow_redirects, json
    )


def patch(
    url: str,
    data: object = None,
    json: object = None,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response:
    client = session()
    return client.request(
        "PATCH", url, params, data, headers, timeout, allow_redirects, json
    )


def delete(
    url: str,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response:
    client = session()
    return client.delete(url, params, headers, timeout, allow_redirects)


def head(
    url: str,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = False,
) -> Response:
    client = session()
    return client.head(url, params, headers, timeout, allow_redirects)


def options(
    url: str,
    params: Map | None = None,
    headers: object = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
) -> Response:
    client = session()
    return client.options(url, params, headers, timeout, allow_redirects)
