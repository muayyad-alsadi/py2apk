"""Async HTTP client backed by ``requests`` helpers over ``HttpURLConnection``.

All network I/O goes through ``_exchange`` so a later goal can swap the
transport without changing any public behavior.
"""

from __future__ import annotations

from collections.abc import AsyncIterator as _AsyncIterator
from collections.abc import Generator as _Generator
from collections.abc import Iterator as _Iterator
from json import loads as _json_loads
from typing import Any as _Any
from typing import cast
from urllib.parse import urlsplit as _urlsplit

from java.lang import Object as _Object
from java.lang import Runnable as _Runnable
from java.lang import String as _String
from java.lang import Throwable as _Throwable
from java.net import CookieManager as _CookieManager
from java.net import CookiePolicy as _CookiePolicy
from java.net import SocketTimeoutException as _SocketTimeoutException
from java.util import Map as _Map
from py2apk import Promise as _Promise
from py2apk import cancel_delay as _cancel_delay
from py2apk import schedule_delay as _schedule_delay
from py2apk import submit_io as _submit_io
from py2apk import text as _text
from requests import CaseInsensitiveDict as _CaseInsensitiveDict
from requests import ConnectTimeout as _ReqConnectTimeout
from requests import InvalidSchema as _ReqInvalidSchema
from requests import InvalidURL as _ReqInvalidURL
from requests import MissingSchema as _ReqMissingSchema
from requests import ReadTimeout as _ReqReadTimeout
from requests import RequestException as _ReqException
from requests import SSLError as _ReqSSLError
from requests import (
    _basic_auth_header,
    _build_multipart,
    _ConnectionCancel,
    _extract_charset,
    _headers_from_pairs,
    _now_ms,
    _prepare_body,
    _prepare_url,
    _resolve_location,
    _seconds_to_ms,
    _send_raw,
    _should_strip_auth,
    _to_bytes,
    _unpack_gzip,
)
from requests.exceptions import _ConnectError as _ReqConnectError
from requests.exceptions import _DisconnectedError as _ReqDisconnectedError
from requests.exceptions import _PayloadError as _ReqPayloadError
from requests.exceptions import _TotalTimeoutError as _ReqTotalTimeoutError
from requests.exceptions import _UnknownHostError as _ReqUnknownHostError


class ClientError(Exception):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ClientConnectionError(ClientError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ClientOSError(ClientConnectionError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ClientConnectorError(ClientOSError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ClientConnectorDNSError(ClientConnectorError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ClientSSLError(ClientConnectorError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ServerConnectionError(ClientConnectionError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ServerDisconnectedError(ServerConnectionError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ClientPayloadError(ClientError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class InvalidURL(ClientError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class NonHttpUrlClientError(ClientError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class _Headers:
    _pairs: list[tuple[str, str]]

    def __init__(self, pairs: list[tuple[str, str]]) -> None:
        self._pairs = pairs

    def __getitem__(self, key: str) -> str:
        low = key.lower()
        for name, value in self._pairs:
            if name.lower() == low:
                return value
        raise KeyError(key)

    def get(self, key: str, default: str | None = None) -> str | None:
        low = key.lower()
        for name, value in self._pairs:
            if name.lower() == low:
                return value
        return default

    def getall(
        self, key: str, default: list[str] | None = None
    ) -> list[str]:
        low = key.lower()
        found: list[str] = [
            value for name, value in self._pairs if name.lower() == low
        ]
        if found:
            return found
        if default is not None:
            return default
        raise KeyError(key)

    def __contains__(self, key: str) -> bool:
        low = key.lower()
        return any(name.lower() == low for name, _ in self._pairs)

    def keys(self) -> list[str]:
        return [name for name, _ in self._pairs]

    def items(self) -> list[tuple[str, str]]:
        return self._pairs.copy()

    def __len__(self) -> int:
        return len(self._pairs)

    def __iter__(self) -> _Iterator[str]:
        for name, _ in self._pairs:
            yield name


class ClientResponseError(ClientError):
    status: int
    message: str
    headers: _Headers | None

    def __init__(
        self,
        status: int = 0,
        message: str = "",
        headers: _Headers | None = None,
    ) -> None:
        super().__init__(f"{status}, message={message!r}")
        self.status = status
        self.message = message
        self.headers = headers


class ContentTypeError(ClientResponseError):
    def __init__(
        self,
        status: int = 0,
        message: str = "",
        headers: _Headers | None = None,
    ) -> None:
        super().__init__(status, message, headers)


class TooManyRedirects(ClientResponseError):
    def __init__(
        self,
        status: int = 0,
        message: str = "",
        headers: _Headers | None = None,
    ) -> None:
        super().__init__(status, message, headers)


class ServerTimeoutError(_SocketTimeoutException):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ConnectionTimeoutError(ServerTimeoutError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class SocketTimeoutError(ServerTimeoutError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ClientTimeout:
    total: float | None
    connect: float | None
    sock_read: float | None
    sock_connect: float | None

    def __init__(
        self,
        total: float | None = None,
        connect: float | None = None,
        sock_read: float | None = None,
        sock_connect: float | None = None,
    ) -> None:
        self.total = total
        self.connect = connect
        self.sock_read = sock_read
        self.sock_connect = sock_connect


class BasicAuth:
    login: str
    password: str
    encoding: str

    def __init__(
        self, login: str, password: str = "", encoding: str = "latin1"
    ) -> None:
        self.login = login
        self.password = password
        self.encoding = encoding

    def encode(self) -> str:
        return _basic_auth_header(self.login, self.password)


class FormData:
    _fields: list[tuple[str, bytes, str | None, str | None]]

    def __init__(self) -> None:
        self._fields = []

    def add_field(
        self,
        name: str,
        value: object,
        filename: str | None = None,
        content_type: str | None = None,
    ) -> None:
        self._fields.append((name, _to_bytes(value), filename, content_type))


class _StreamReader:
    _data: bytes
    _pos: int

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    async def read(self, n: int = -1) -> bytes:
        total = len(self._data)
        if self._pos >= total:
            return b""
        if n < 0 or self._pos + n >= total:
            chunk = self._data[self._pos :]
            self._pos = total
            return chunk
        end = self._pos + n
        chunk = self._data[self._pos : end]
        self._pos = end
        return chunk

    async def readline(self) -> bytes:
        total = len(self._data)
        if self._pos >= total:
            return b""
        idx = self._pos
        while idx < total:
            if (self._data[idx] & 0xFF) == 10:
                idx += 1
                break
            idx += 1
        line = self._data[self._pos : idx]
        self._pos = idx
        return line

    async def iter_chunked(self, n: int) -> _AsyncIterator[bytes]:
        if n <= 0:
            raise ValueError("chunk size must be positive")
        while True:
            chunk = await self.read(n)
            if len(chunk) == 0:
                break
            yield chunk

    async def iter_any(self) -> _AsyncIterator[bytes]:
        chunk = await self.read(-1)
        if len(chunk) > 0:
            yield chunk


def _parse_response_cookies(pairs: list[tuple[str, str]]) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for name, value in pairs:
        if name.lower() != "set-cookie":
            continue
        first = value.split(";", 1)[0]
        if "=" in first:
            k, _, v = first.partition("=")
            cookies[k.strip()] = v.strip()
    return cookies


def _content_type_matches(actual: str, expected: str) -> bool:
    if actual == expected:
        return True
    return expected == "application/json" and actual.endswith("+json")


class ClientResponse:
    status: int
    reason: str
    url: str
    method: str
    headers: _Headers
    cookies: dict[str, str]
    history: list[ClientResponse]
    content: _StreamReader
    _body: bytes
    _closed: bool

    def __init__(
        self,
        status: int,
        reason: str,
        url: str,
        method: str,
        headers: _Headers,
        body: bytes,
        cookies: dict[str, str],
        history: list[ClientResponse],
    ) -> None:
        self.status = status
        self.reason = reason
        self.url = url
        self.method = method
        self.headers = headers
        self.cookies = cookies
        self.history = history
        self._body = body
        self.content = _StreamReader(body)
        self._closed = False

    @property
    def ok(self) -> bool:
        return self.status < 400

    @property
    def content_type(self) -> str:
        raw = self.headers.get("Content-Type")
        if raw is None or raw.strip() == "":
            return "application/octet-stream"
        return raw.split(";", 1)[0].strip().lower()

    @property
    def charset(self) -> str | None:
        return _extract_charset(self.headers.get("Content-Type"))

    async def read(self) -> bytes:
        return self._body

    async def text(self, encoding: str | None = None) -> str:
        enc = encoding if encoding is not None else (self.charset or "utf-8")
        return _String(self._body, enc).toString()

    async def json(self, content_type: str | None = "application/json") -> _Object:
        if content_type is not None:
            actual = self.content_type
            if not _content_type_matches(actual, content_type):
                raise ContentTypeError(
                    self.status,
                    f"Attempt to decode JSON with unexpected mimetype: {actual}",
                    self.headers,
                )
        enc = self.charset or "UTF-8"
        raw_text = _String(self._body, enc).toString()
        if raw_text.strip() == "":
            return cast(_Object, None)
        return _json_loads(raw_text)

    def release(self) -> None:
        self._closed = True

    def close(self) -> None:
        self._closed = True

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise ClientResponseError(self.status, self.reason, self.headers)

    async def __aenter__(self) -> ClientResponse:
        return self

    async def __aexit__(
        self,
        exc_type: _Throwable,
        exc_value: _Throwable,
        traceback: _Throwable,
    ) -> bool:
        self.release()
        return False


class _Reply:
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


def _limit_ms(value: float | None) -> int:
    if value is None or value <= 0.0:
        return 0
    return _seconds_to_ms(value)


def _map_req_error(exc: _Throwable) -> _Throwable:
    if isinstance(exc, _ReqTotalTimeoutError):
        return cast(_Throwable, TimeoutError(str(exc)))
    if isinstance(exc, _ReqConnectTimeout):
        return cast(_Throwable, ConnectionTimeoutError(str(exc)))
    if isinstance(exc, _ReqReadTimeout):
        return cast(_Throwable, SocketTimeoutError(str(exc)))
    if isinstance(exc, _ReqUnknownHostError):
        return cast(_Throwable, ClientConnectorDNSError(str(exc)))
    if isinstance(exc, _ReqSSLError):
        return cast(_Throwable, ClientSSLError(str(exc)))
    if isinstance(exc, _ReqConnectError):
        return cast(_Throwable, ClientConnectorError(str(exc)))
    if isinstance(exc, _ReqDisconnectedError):
        return cast(_Throwable, ServerDisconnectedError(str(exc)))
    if isinstance(exc, _ReqPayloadError):
        return cast(_Throwable, ClientPayloadError(str(exc)))
    if isinstance(exc, _ReqInvalidSchema):
        return cast(_Throwable, NonHttpUrlClientError(str(exc)))
    if isinstance(exc, _ReqMissingSchema):
        return cast(_Throwable, InvalidURL(str(exc)))
    if isinstance(exc, _ReqInvalidURL):
        return cast(_Throwable, InvalidURL(str(exc)))
    if isinstance(exc, _ReqException):
        return cast(_Throwable, ClientError(str(exc)))
    return exc


class _ExchangeTimeout(_Runnable):
    target: _Promise
    canceller: _ConnectionCancel

    def __init__(self, target: _Promise, canceller: _ConnectionCancel) -> None:
        self.target = target
        self.canceller = canceller

    def run(self) -> None:
        if self.target.try_fail(cast(_Throwable, TimeoutError("total timeout expired"))):
            self.canceller.run()


class _ExchangeCancel(_Runnable):
    canceller: _ConnectionCancel
    timer: _Object

    def __init__(self, canceller: _ConnectionCancel, timer: _Object) -> None:
        self.canceller = canceller
        self.timer = timer

    def run(self) -> None:
        _cancel_delay(self.timer)
        self.canceller.run()


class _ExchangeJob(_Runnable):
    target: _Promise
    canceller: _ConnectionCancel
    timer: _Object
    method: str
    url: str
    headers: _CaseInsensitiveDict
    body: bytes | None
    connect_ms: int
    read_ms: int
    has_deadline: bool
    deadline_ms: int
    proxy_url: str | None
    cookie_manager: _CookieManager | None
    extra_cookies: _Map | None

    def __init__(
        self,
        target: _Promise,
        canceller: _ConnectionCancel,
        timer: _Object,
        method: str,
        url: str,
        headers: _CaseInsensitiveDict,
        body: bytes | None,
        connect_ms: int,
        read_ms: int,
        has_deadline: bool,
        deadline_ms: int,
        proxy_url: str | None,
        cookie_manager: _CookieManager | None,
        extra_cookies: _Map | None,
    ) -> None:
        self.target = target
        self.canceller = canceller
        self.timer = timer
        self.method = method
        self.url = url
        self.headers = headers
        self.body = body
        self.connect_ms = connect_ms
        self.read_ms = read_ms
        self.has_deadline = has_deadline
        self.deadline_ms = deadline_ms
        self.proxy_url = proxy_url
        self.cookie_manager = cookie_manager
        self.extra_cookies = extra_cookies

    def run(self) -> None:
        try:
            raw = _send_raw(
                self.method,
                self.url,
                self.headers,
                self.body,
                self.connect_ms,
                self.read_ms,
                self.has_deadline,
                self.deadline_ms,
                self.proxy_url,
                self.cookie_manager,
                self.extra_cookies,
                True,
                self.canceller,
            )
            _cancel_delay(self.timer)
            self.target.try_complete(
                _Reply(raw.status, raw.reason, raw.headers, raw.body)
            )
        except _Throwable as exc:
            _cancel_delay(self.timer)
            self.target.try_fail(_map_req_error(exc))


async def _exchange(
    method: str,
    url: str,
    headers: _CaseInsensitiveDict,
    body: bytes | None,
    connect_ms: int,
    read_ms: int,
    has_deadline: bool,
    deadline_ms: int,
    proxy_url: str | None,
    cookie_manager: _CookieManager | None,
    extra_cookies: _Map | None,
) -> _Reply:
    """Send one HTTP hop on the I/O pool and return the raw reply."""
    target: _Promise[_Reply] = _Promise()  # ty: ignore[invalid-type-form]
    canceller = _ConnectionCancel()
    timer = cast(_Object, None)
    if has_deadline:
        rem = deadline_ms - _now_ms()
        if rem <= 0:
            raise TimeoutError("total timeout expired")
        timer = _schedule_delay(int(rem), _ExchangeTimeout(target, canceller))
    target.set_cancel_hook(_ExchangeCancel(canceller, timer))
    _submit_io(
        _ExchangeJob(
            target,
            canceller,
            timer,
            method,
            url,
            headers,
            body,
            connect_ms,
            read_ms,
            has_deadline,
            deadline_ms,
            proxy_url,
            cookie_manager,
            extra_cookies,
        )
    )
    return await target  # ty: ignore[invalid-await]


def _is_aiohttp_redirect(status: int, headers: _Headers) -> bool:
    if (
        status != 301
        and status != 302
        and status != 303
        and status != 307
        and status != 308
    ):
        return False
    loc = headers.get("Location")
    return loc is not None and loc.strip() != ""


def _next_redirect_method(method: str, status: int) -> str:
    if status == 303 and method != "HEAD":
        return "GET"
    if (status == 301 or status == 302) and method == "POST":
        return "GET"
    return method


def _drops_body(method: str, status: int) -> bool:
    if status == 303 and method != "HEAD":
        return True
    return (status == 301 or status == 302) and method == "POST"


def _join_base_url(base_url: str | None, url: str) -> str:
    if base_url is None:
        return url
    parts = _urlsplit(url)
    if parts.scheme:
        return url
    return _resolve_location(base_url, url)


def _prepare_aiohttp_url(url: str, params: _Map | None) -> str:
    try:
        return _prepare_url(url, params)
    except _ReqInvalidSchema as exc:
        raise NonHttpUrlClientError(str(exc))  # noqa: B904
    except _ReqMissingSchema as exc:
        raise InvalidURL(str(exc))  # noqa: B904
    except _ReqInvalidURL as exc:
        raise InvalidURL(str(exc))  # noqa: B904


def _merge_cookies(
    session_cookies: _Map | None, call_cookies: _Map | None
) -> _Map | None:
    if session_cookies is None:
        return call_cookies
    if call_cookies is None:
        return session_cookies
    merged: dict[str, str] = {}
    for key in session_cookies.keySet().toArray():
        merged[_text(key)] = _text(session_cookies.get(key))
    for key in call_cookies.keySet().toArray():
        merged[_text(key)] = _text(call_cookies.get(key))
    return cast(_Map, merged)


def _validate_timeout(timeout: object) -> ClientTimeout:
    if timeout is None:
        return ClientTimeout(total=300.0, sock_connect=30.0)
    if isinstance(timeout, ClientTimeout):
        return timeout
    raise ValueError("timeout must be a ClientTimeout instance")


async def _run_request(
    method: str,
    url: str,
    headers: _CaseInsensitiveDict,
    body: bytes | None,
    timeout: ClientTimeout,
    allow_redirects: bool,
    max_redirects: int,
    raise_status: bool,
    proxy_url: str | None,
    cookie_manager: _CookieManager | None,
    extra_cookies: _Map | None,
) -> ClientResponse:
    connect_val = (
        timeout.sock_connect if timeout.sock_connect is not None else timeout.connect
    )
    connect_ms = _limit_ms(connect_val)
    read_ms = _limit_ms(timeout.sock_read)
    total_ms = _limit_ms(timeout.total)
    has_deadline = total_ms > 0
    deadline_ms = _now_ms() + total_ms if has_deadline else 0

    history: list[ClientResponse] = []
    current_method = method
    current_url = url
    current_headers = headers
    current_body = body

    while True:
        reply = await _exchange(
            current_method,
            current_url,
            current_headers,
            current_body,
            connect_ms,
            read_ms,
            has_deadline,
            deadline_ms,
            proxy_url,
            cookie_manager,
            extra_cookies,
        )
        hdrs = _Headers(reply.headers)
        ci = _headers_from_pairs(reply.headers)
        try:
            unpacked = _unpack_gzip(reply.body, ci)
        except _ReqException as exc:
            raise ClientPayloadError(str(exc))  # noqa: B904
        resp_cookies = _parse_response_cookies(reply.headers)
        resp = ClientResponse(
            reply.status,
            reply.reason,
            current_url,
            current_method,
            hdrs,
            unpacked,
            resp_cookies,
            history.copy(),
        )
        if not allow_redirects or not _is_aiohttp_redirect(reply.status, hdrs):
            if raise_status:
                resp.raise_for_status()
            return resp
        if len(history) >= max_redirects:
            raise TooManyRedirects(
                reply.status,
                f"Exceeded {max_redirects} redirects",
                hdrs,
            )
        history.append(resp)
        location = hdrs.get("Location")
        if location is None:
            return resp
        next_url = _prepare_aiohttp_url(
            _resolve_location(current_url, location.strip()), None
        )
        if _drops_body(current_method, reply.status):
            current_body = None
            current_headers.pop("Content-Type")
            current_headers.pop("Content-Length")
        if "Authorization" in current_headers and _should_strip_auth(
            current_url, next_url
        ):
            current_headers.pop("Authorization")
        current_method = _next_redirect_method(current_method, reply.status)
        current_url = next_url


class _RequestContextManager:
    _promise: _Promise[ClientResponse]  # ty: ignore[invalid-type-form]
    _resp: ClientResponse | None

    def __init__(
        self, promise: _Promise[ClientResponse]  # ty: ignore[invalid-type-form]
    ) -> None:
        self._promise = promise
        self._resp = None

    async def __aenter__(self) -> ClientResponse:
        self._resp = await self._promise
        return self._resp

    async def __aexit__(
        self,
        exc_type: _Throwable,
        exc_value: _Throwable,
        traceback: _Throwable,
    ) -> bool:
        if self._resp is not None:
            self._resp.release()
        return False


class _SessionRequestContextManager(_RequestContextManager):
    def __init__(
        self, promise: _Promise[ClientResponse]  # ty: ignore[invalid-type-form]
    ) -> None:
        super().__init__(promise)

    def __await__(self) -> _Generator[_Any, None, ClientResponse]:
        return self._promise.__await__()


class ClientSession:
    headers: _CaseInsensitiveDict
    closed: bool
    _base_url: str | None
    _cookies: _Map | None
    _auth: BasicAuth | None
    _timeout: ClientTimeout
    _raise_for_status: bool
    _cookie_manager: _CookieManager

    def __init__(
        self,
        base_url: str | None = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        raise_for_status: bool = False,
    ) -> None:
        self._timeout = _validate_timeout(timeout)
        self.headers = _CaseInsensitiveDict()
        if headers is not None:
            self.headers.update(headers)
        self._base_url = base_url
        self._cookies = cookies
        self._auth = auth
        self._raise_for_status = raise_for_status
        self.closed = False
        self._cookie_manager = _CookieManager(
            None, _CookiePolicy.ACCEPT_ORIGINAL_SERVER
        )

    def _start(
        self,
        method: str,
        url: str,
        params: _Map | None,
        data: object,
        json: object,
        headers: object,
        cookies: _Map | None,
        auth: BasicAuth | None,
        timeout: object,
        allow_redirects: bool,
        max_redirects: int,
        raise_for_status: bool | None,
        proxy: str | None,
    ) -> _Promise[ClientResponse]:  # ty: ignore[invalid-type-form]
        if self.closed:
            raise RuntimeError("Session is closed")
        if data is not None and json is not None:
            raise ValueError("data and json parameters can not be used at the same time")
        verb = method.upper()
        full_url = _join_base_url(self._base_url, url)
        prepared_url = _prepare_aiohttp_url(full_url, params)
        req_headers = self.headers.copy()
        if headers is not None:
            req_headers.update(headers)
        eff_auth = auth if auth is not None else self._auth
        if eff_auth is not None and "authorization" not in req_headers:
            req_headers["Authorization"] = eff_auth.encode()
        if isinstance(data, FormData):
            body, content_type = _build_multipart(data._fields)
            if "content-type" not in req_headers:
                req_headers["Content-Type"] = content_type
            if verb == "GET" or verb == "HEAD":
                raise ClientError(f"{verb} request with a body is not supported")
        else:
            try:
                body = _prepare_body(verb, data, json, req_headers)
            except _ReqException as exc:
                raise ClientError(str(exc))  # noqa: B904
        eff_timeout = (
            self._timeout if timeout is None else _validate_timeout(timeout)
        )
        eff_raise = (
            self._raise_for_status
            if raise_for_status is None
            else raise_for_status
        )
        merged_cookies = _merge_cookies(self._cookies, cookies)
        return _run_request(
            verb,
            prepared_url,
            req_headers,
            body,
            eff_timeout,
            allow_redirects,
            max_redirects,
            eff_raise,
            proxy,
            self._cookie_manager,
            merged_cookies,
        )

    def request(
        self,
        method: str,
        url: str,
        params: _Map | None = None,
        data: object = None,
        json: object = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager:
        return _SessionRequestContextManager(
            self._start(
                method,
                url,
                params,
                data,
                json,
                headers,
                cookies,
                auth,
                timeout,
                allow_redirects,
                max_redirects,
                raise_for_status,
                proxy,
            )
        )

    def get(
        self,
        url: str,
        params: _Map | None = None,
        data: object = None,
        json: object = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager:
        return self.request(
            "GET",
            url,
            params,
            data,
            json,
            headers,
            cookies,
            auth,
            timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
        )

    def post(
        self,
        url: str,
        params: _Map | None = None,
        data: object = None,
        json: object = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager:
        return self.request(
            "POST",
            url,
            params,
            data,
            json,
            headers,
            cookies,
            auth,
            timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
        )

    def put(
        self,
        url: str,
        params: _Map | None = None,
        data: object = None,
        json: object = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager:
        return self.request(
            "PUT",
            url,
            params,
            data,
            json,
            headers,
            cookies,
            auth,
            timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
        )

    def patch(
        self,
        url: str,
        params: _Map | None = None,
        data: object = None,
        json: object = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager:
        return self.request(
            "PATCH",
            url,
            params,
            data,
            json,
            headers,
            cookies,
            auth,
            timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
        )

    def delete(
        self,
        url: str,
        params: _Map | None = None,
        data: object = None,
        json: object = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager:
        return self.request(
            "DELETE",
            url,
            params,
            data,
            json,
            headers,
            cookies,
            auth,
            timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
        )

    def head(
        self,
        url: str,
        params: _Map | None = None,
        data: object = None,
        json: object = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        allow_redirects: bool = False,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager:
        return self.request(
            "HEAD",
            url,
            params,
            data,
            json,
            headers,
            cookies,
            auth,
            timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
        )

    def options(
        self,
        url: str,
        params: _Map | None = None,
        data: object = None,
        json: object = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        allow_redirects: bool = True,
        max_redirects: int = 10,
        raise_for_status: bool | None = None,
        proxy: str | None = None,
    ) -> _SessionRequestContextManager:
        return self.request(
            "OPTIONS",
            url,
            params,
            data,
            json,
            headers,
            cookies,
            auth,
            timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
        )

    async def close(self) -> None:
        self.closed = True

    async def __aenter__(self) -> ClientSession:
        return self

    async def __aexit__(
        self,
        exc_type: _Throwable,
        exc_value: _Throwable,
        traceback: _Throwable,
    ) -> bool:
        await self.close()
        return False


def request(
    method: str,
    url: str,
    params: _Map | None = None,
    data: object = None,
    json: object = None,
    headers: object = None,
    cookies: _Map | None = None,
    auth: BasicAuth | None = None,
    timeout: object = None,
    allow_redirects: bool = True,
    max_redirects: int = 10,
    raise_for_status: bool | None = None,
    proxy: str | None = None,
) -> _RequestContextManager:
    session = ClientSession()
    return _RequestContextManager(
        session._start(
            method,
            url,
            params,
            data,
            json,
            headers,
            cookies,
            auth,
            timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
        )
    )
