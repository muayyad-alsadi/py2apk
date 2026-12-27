"""Async HTTP/1.1 and WebSocket client over non-blocking NIO ``asyncio`` streams."""

from __future__ import annotations

import asyncio as _asyncio
from base64 import b64encode as _b64encode
from collections.abc import AsyncIterator as _AsyncIterator
from collections.abc import Generator as _Generator
from collections.abc import Iterator as _Iterator
from json import dumps as _json_dumps
from json import loads as _json_loads
from ssl import SSLContext as _SSLContext
from ssl import create_default_context as _create_default_context
from typing import Any as _Any
from typing import cast
from urllib.parse import unquote as _unquote
from urllib.parse import urlsplit as _urlsplit

from java.io import ByteArrayOutputStream as _ByteArrayOutputStream
from java.io import EOFException as _EOFException
from java.io import IOException as _IOException
from java.lang import Boolean as _Boolean
from java.lang import Class as _JavaClass
from java.lang import Object as _Object
from java.lang import Runnable as _Runnable
from java.lang import String as _String
from java.lang import System as _System
from java.lang import Throwable as _Throwable
from java.net import ConnectException as _ConnectException
from java.net import CookieManager as _CookieManager
from java.net import CookiePolicy as _CookiePolicy
from java.net import SocketTimeoutException as _SocketTimeoutException
from java.net import UnknownHostException as _UnknownHostException
from java.security import MessageDigest as _MessageDigest
from java.security import SecureRandom as _SecureRandom
from java.util import ArrayList as _ArrayList
from java.util import HashMap as _HashMap
from java.util import Map as _Map
from java.util.concurrent import Semaphore as _JavaSemaphore
from java.util.zip import CRC32 as _CRC32
from java.util.zip import DataFormatException as _DataFormatException
from java.util.zip import Inflater as _Inflater
from javax.net.ssl import SSLException as _SSLException
from py2apk import CancelledError as _CancelledError
from py2apk import Promise as _Promise
from py2apk import text as _text
from requests import CaseInsensitiveDict as _CaseInsensitiveDict
from requests import InvalidSchema as _ReqInvalidSchema
from requests import InvalidURL as _ReqInvalidURL
from requests import MissingSchema as _ReqMissingSchema
from requests import RequestException as _ReqException
from requests import (
    _basic_auth_header,
    _build_multipart,
    _cookie_header_for,
    _extract_charset,
    _now_ms,
    _prepare_body,
    _prepare_url,
    _resolve_location,
    _seconds_to_ms,
    _should_strip_auth,
    _store_cookies,
    _to_bytes,
)

_MAX_HEADER_BYTES: int = 65536
_MAX_HEADER_COUNT: int = 100
_MAX_REDIRECT_DRAIN: int = 65536
_WS_GUID: str = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

_MODE_NONE: int = 0
_MODE_LENGTH: int = 1
_MODE_CHUNKED: int = 2
_MODE_EOF: int = 3

_ZERO_64: bytes = (
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
)


def _alloc_buf(size: int) -> bytes:
    out = _ByteArrayOutputStream()
    rem = size
    while rem >= 64:
        out.write(_ZERO_64, 0, 64)
        rem = rem - 64
    if rem > 0:
        out.write(_ZERO_64, 0, rem)
    return out.toByteArray()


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
        found: list[str] = []
        for name, value in self._pairs:
            if name.lower() == low:
                found.append(value)
        if len(found) > 0:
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
        return list(self._pairs)

    def __len__(self) -> int:
        return len(self._pairs)

    def __iter__(self) -> _Iterator[str]:
        return iter(self.keys())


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


class WSServerHandshakeError(ClientResponseError):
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
        total: float | None = 300.0,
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


def _check_cleartext_allowed(host: str) -> None:
    """Enforce Android NetworkSecurityPolicy on plain HTTP/WS."""
    try:
        nsp_cls = _JavaClass.forName("android.security.NetworkSecurityPolicy")
    except _Throwable:
        return
    try:
        get_inst = nsp_cls.getMethod("getInstance", [])
        policy = get_inst.invoke(cast(_Object, None), [])
        if policy is None:
            return
        allowed = True
        try:
            str_cls = _JavaClass.forName("java.lang.String")
            m_host = nsp_cls.getMethod("isCleartextTrafficPermitted", [str_cls])
            res = m_host.invoke(policy, [cast(_Object, host)])
            if isinstance(res, _Boolean):
                allowed = cast(_Boolean, cast(_Object, res)).booleanValue()
        except _Throwable:
            m_any = nsp_cls.getMethod("isCleartextTrafficPermitted", [])
            res2 = m_any.invoke(policy, [])
            if isinstance(res2, _Boolean):
                allowed = cast(_Boolean, cast(_Object, res2)).booleanValue()
    except _Throwable:
        return
    if not allowed:
        raise ClientConnectorError(
            "CLEARTEXT communication to "
            + host
            + " not permitted by network security policy"
        )


def _no_proxy_match(host: str, no_proxy: str) -> bool:
    if no_proxy.strip() == "":
        return False
    low_host = host.lower()
    for raw in no_proxy.split(","):
        item = raw.strip().lower()
        if item == "":
            continue
        if item == "*":
            return True
        if item.startswith("."):
            if low_host.endswith(item) or low_host == item[1:]:
                return True
        elif low_host == item or low_host.endswith("." + item):
            return True
    return False


def _env_proxy_for(scheme: str, host: str) -> str | None:
    no_proxy = _System.getenv("NO_PROXY")
    if no_proxy is None:
        no_proxy = _System.getenv("no_proxy")
    if no_proxy is not None and _no_proxy_match(host, no_proxy):
        return None
    is_tls = scheme == "https" or scheme == "wss"
    if is_tls:
        val = _System.getenv("HTTPS_PROXY")
        if val is None:
            val = _System.getenv("https_proxy")
    else:
        val = _System.getenv("HTTP_PROXY")
        if val is None:
            val = _System.getenv("http_proxy")
    if val is not None and val.strip() != "":
        return val.strip()
    prop_host = _System.getProperty("https.proxyHost" if is_tls else "http.proxyHost")
    if prop_host is not None and prop_host.strip() != "":
        prop_port = _System.getProperty(
            "https.proxyPort" if is_tls else "http.proxyPort"
        )
        port_str = prop_port.strip() if (prop_port is not None and prop_port.strip() != "") else "8080"
        return "http://" + prop_host.strip() + ":" + port_str
    return None


def _parse_proxy_parts(proxy_url: str) -> tuple[str, int, str | None]:
    parts = _urlsplit(proxy_url)
    host = parts.hostname
    if not host:
        raise InvalidURL(f"Invalid proxy URL: {proxy_url!r}")
    port = parts.port if parts.port is not None else (443 if parts.scheme == "https" else 8080)
    auth_hdr: str | None = None
    netloc = parts.netloc
    at_pos = netloc.rfind("@")
    if at_pos >= 0:
        userinfo = netloc[:at_pos]
        colon_pos = userinfo.find(":")
        if colon_pos >= 0:
            user = _unquote(userinfo[:colon_pos])
            pwd = _unquote(userinfo[colon_pos + 1 :])
        else:
            user = _unquote(userinfo)
            pwd = ""
        auth_hdr = _basic_auth_header(user, pwd)
    return (host, port, auth_hdr)


def _validate_header_line(name: str, value: str) -> None:
    if "\r" in name or "\n" in name or "\r" in value or "\n" in value:
        raise ValueError("Newline in header name or value")


def _rem_seconds(
    limit_s: float | None, has_deadline: bool, deadline_ms: int
) -> float | None:
    rem_s: float | None = None
    if has_deadline:
        left_ms = deadline_ms - _now_ms()
        if left_ms <= 0:
            raise _asyncio.TimeoutError("total timeout expired")
        rem_s = float(left_ms) / 1000.0
    if limit_s is None or limit_s <= 0.0:
        return rem_s
    if rem_s is None:
        return limit_s
    return limit_s if limit_s < rem_s else rem_s


def _is_total_expired(has_deadline: bool, deadline_ms: int) -> bool:
    return has_deadline and (deadline_ms - _now_ms()) <= 0


def _map_connect_error(exc: _Throwable) -> BaseException:
    if isinstance(exc, ClientError) or isinstance(exc, _CancelledError):  # noqa: SIM101
        return exc
    if isinstance(exc, ServerTimeoutError):
        return exc
    if isinstance(exc, _UnknownHostException):
        return ClientConnectorDNSError(str(exc))
    if isinstance(exc, _SSLException):
        return ClientSSLError(str(exc))
    if isinstance(exc, _ConnectException) or isinstance(exc, _IOException):  # noqa: SIM101
        return ClientConnectorError(str(exc))
    return exc


def _is_idempotent(method: str) -> bool:
    return (
        method == "GET"
        or method == "HEAD"
        or method == "OPTIONS"
        or method == "TRACE"
        or method == "PUT"
        or method == "DELETE"
    )


class _IdleEntry:
    pool_key: str
    reader: _asyncio.StreamReader
    writer: _asyncio.StreamWriter
    expires_ms: int
    watcher: _IdleWatcher

    def __init__(
        self,
        pool_key: str,
        reader: _asyncio.StreamReader,
        writer: _asyncio.StreamWriter,
        expires_ms: int,
        connector: TCPConnector,
    ) -> None:
        self.pool_key = pool_key
        self.reader = reader
        self.writer = writer
        self.expires_ms = expires_ms
        self.watcher = _IdleWatcher(connector, self)


class _IdleWatcher(_Runnable):
    connector: TCPConnector
    entry: _IdleEntry

    def __init__(self, connector: TCPConnector, entry: _IdleEntry) -> None:
        self.connector = connector
        self.entry = entry

    def run(self) -> None:
        self.connector._evict_idle(self.entry)


class TCPConnector:
    """Connection pool with keep-alive, Selector EOF eviction, and limits."""

    limit: int
    limit_per_host: int
    ttl_dns_cache: int
    keepalive_timeout: float
    force_close: bool
    _ssl: _Object | None
    _limit_sem: _asyncio.Semaphore | None
    _host_sems: _HashMap
    _idle: _HashMap
    _guard: _JavaSemaphore
    _closed: bool

    def __init__(
        self,
        limit: int = 100,
        limit_per_host: int = 0,
        ttl_dns_cache: int = 10,
        keepalive_timeout: float = 15.0,
        force_close: bool = False,
        ssl: object = None,
    ) -> None:
        self.limit = limit
        self.limit_per_host = limit_per_host
        self.ttl_dns_cache = ttl_dns_cache
        self.keepalive_timeout = keepalive_timeout
        self.force_close = force_close
        self._ssl = cast(_Object, ssl) if ssl is not None else None
        self._limit_sem = _asyncio.Semaphore(limit) if limit > 0 else None
        self._host_sems = _HashMap()
        self._idle = _HashMap()
        self._guard = _JavaSemaphore(1, True)
        self._closed = False

    def _host_semaphore(self, host_key: str) -> _asyncio.Semaphore | None:
        if self.limit_per_host <= 0:
            return None
        self._guard.acquireUninterruptibly()
        try:
            existing = self._host_sems.get(host_key)
            if existing is not None:
                return cast(_asyncio.Semaphore, existing)
            created = _asyncio.Semaphore(self.limit_per_host)
            self._host_sems.put(host_key, cast(_Object, created))
            return created
        finally:
            self._guard.release()

    def _evict_idle(self, entry: _IdleEntry) -> None:
        removed = False
        self._guard.acquireUninterruptibly()
        try:
            bucket_obj = self._idle.get(entry.pool_key)
            if bucket_obj is not None:
                bucket = cast(_ArrayList, bucket_obj)
                i = bucket.size() - 1
                while i >= 0:
                    if bucket.get(i) is entry:
                        bucket.remove(i)
                        removed = True
                        break
                    i = i - 1
        finally:
            self._guard.release()
        if removed:
            entry.writer.close()

    def _pop_idle(self, pool_key: str) -> _IdleEntry | None:
        now = _now_ms()
        stale = _ArrayList()
        chosen: _IdleEntry | None = None
        self._guard.acquireUninterruptibly()
        try:
            bucket_obj = self._idle.get(pool_key)
            if bucket_obj is not None:
                bucket = cast(_ArrayList, bucket_obj)
                while bucket.size() > 0:
                    cand = cast(_IdleEntry, bucket.remove(bucket.size() - 1))
                    if cand.writer.is_closing() or (now - cand.expires_ms) >= 0:
                        stale.add(cand)
                    else:
                        chosen = cand
                        break
        finally:
            self._guard.release()
        i = 0
        n = stale.size()
        while i < n:
            cast(_IdleEntry, stale.get(i)).writer.close()
            i = i + 1
        if chosen is not None:
            chosen.reader._conn.unwatch_idle(chosen.watcher)  # ty: ignore[missing-attribute]
        return chosen

    async def _acquire_permits(
        self,
        host_key: str,
        connect_s: float | None,
        has_deadline: bool,
        deadline_ms: int,
    ) -> None:
        eff = _rem_seconds(connect_s, has_deadline, deadline_ms)
        if self._limit_sem is not None:
            try:
                if eff is not None:
                    await _asyncio.wait_for(self._limit_sem.acquire(), eff)
                else:
                    await self._limit_sem.acquire()
            except _asyncio.TimeoutError as exc:
                if _is_total_expired(has_deadline, deadline_ms):
                    raise
                raise ConnectionTimeoutError(str(exc)) from exc
        host_sem = self._host_semaphore(host_key)
        if host_sem is not None:
            eff2 = _rem_seconds(connect_s, has_deadline, deadline_ms)
            try:
                if eff2 is not None:
                    await _asyncio.wait_for(host_sem.acquire(), eff2)
                else:
                    await host_sem.acquire()
            except _Throwable as exc:
                if self._limit_sem is not None:
                    self._limit_sem.release()
                if isinstance(exc, _asyncio.TimeoutError):
                    if _is_total_expired(has_deadline, deadline_ms):
                        raise
                    raise ConnectionTimeoutError(str(exc)) from exc
                raise

    def _release_permits(self, host_key: str) -> None:
        host_sem = self._host_semaphore(host_key)
        if host_sem is not None:
            host_sem.release()
        if self._limit_sem is not None:
            self._limit_sem.release()

    async def _open_direct_or_proxy(
        self,
        host: str,
        port: int,
        is_ssl: bool,
        proxy_url: str | None,
        ssl_ctx: _SSLContext | None,
    ) -> tuple[_asyncio.StreamReader, _asyncio.StreamWriter]:
        ttl_ms = self.ttl_dns_cache * 1000 if self.ttl_dns_cache > 0 else 0
        if proxy_url is None:
            if not is_ssl:
                _check_cleartext_allowed(host)
            ssl_arg = cast(_Object, ssl_ctx) if is_ssl else None
            return await _asyncio.open_connection(
                host, port, ssl=ssl_arg, ttl_dns_cache=ttl_ms
            )
        p_host, p_port, p_auth = _parse_proxy_parts(proxy_url)
        reader, writer = await _asyncio.open_connection(
            p_host, p_port, ssl=None, ttl_dns_cache=ttl_ms
        )
        if not is_ssl:
            return (reader, writer)
        try:
            target = f"{host}:{port}"
            req = f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n"
            if p_auth is not None:
                req = req + f"Proxy-Authorization: {p_auth}\r\n"
            req = req + "\r\n"
            writer.write(req.encode("utf-8"))
            await writer.drain()
            status_line = await reader.readline()
            if len(status_line) == 0:
                raise ServerDisconnectedError("Proxy closed during CONNECT")
            parts = status_line.decode("utf-8").strip().split(" ", 2)
            if len(parts) < 2 or int(parts[1]) != 200:
                raise ClientConnectorError(
                    "Proxy CONNECT failed: " + status_line.decode("utf-8").strip()
                )
            while True:
                hline = await reader.readline()
                if len(hline) == 0 or hline == b"\r\n" or hline == b"\n":
                    break
            ctx = ssl_ctx if ssl_ctx is not None else _create_default_context()
            await writer.start_tls(ctx, server_hostname=host)  # ty: ignore[missing-attribute]
        except _Throwable:
            writer.close()
            raise
        return (reader, writer)

    def _resolve_ssl_ctx(self, is_ssl: bool) -> _SSLContext | None:
        if not is_ssl:
            return None
        if self._ssl is not None and isinstance(self._ssl, _SSLContext):
            return cast(_SSLContext, cast(_Object, self._ssl))
        return _create_default_context()

    async def acquire(
        self,
        scheme: str,
        host: str,
        port: int,
        proxy_url: str | None,
        connect_s: float | None,
        sock_connect_s: float | None,
        has_deadline: bool,
        deadline_ms: int,
        allow_reuse: bool,
    ) -> tuple[_asyncio.StreamReader, _asyncio.StreamWriter, bool, str, str]:
        if self._closed:
            raise RuntimeError("Connector is closed")
        is_ssl = scheme == "https" or scheme == "wss"
        host_key = f"{scheme}://{host.lower()}:{port}"
        pool_key = host_key + "|" + (proxy_url if proxy_url is not None else "")
        await self._acquire_permits(host_key, connect_s, has_deadline, deadline_ms)
        if allow_reuse and not self.force_close:
            idle = self._pop_idle(pool_key)
            if idle is not None:
                return (idle.reader, idle.writer, True, pool_key, host_key)
        eff_sc = _rem_seconds(sock_connect_s, has_deadline, deadline_ms)
        eff_c = _rem_seconds(connect_s, has_deadline, deadline_ms)
        eff = eff_sc
        if eff is None or (eff_c is not None and eff_c < eff):
            eff = eff_c
        ssl_ctx = self._resolve_ssl_ctx(is_ssl)
        try:
            coro = self._open_direct_or_proxy(
                host, port, is_ssl, proxy_url, ssl_ctx
            )
            if eff is not None:
                reader, writer = await _asyncio.wait_for(coro, eff)
            else:
                reader, writer = await coro
        except _asyncio.TimeoutError as exc:
            self._release_permits(host_key)
            if _is_total_expired(has_deadline, deadline_ms):
                raise
            raise ConnectionTimeoutError(str(exc)) from exc
        except _Throwable as exc:
            self._release_permits(host_key)
            mapped = _map_connect_error(exc)
            if mapped is exc:
                raise
            raise mapped from exc
        return (reader, writer, False, pool_key, host_key)

    def release(
        self,
        pool_key: str,
        host_key: str,
        reader: _asyncio.StreamReader,
        writer: _asyncio.StreamWriter,
        reusable: bool,
    ) -> None:
        self._release_permits(host_key)
        keep_ms = int(self.keepalive_timeout * 1000.0)
        can_pool = (
            reusable
            and not self.force_close
            and not self._closed
            and keep_ms > 0
            and not writer.is_closing()
            and not reader.at_eof()
        )
        if not can_pool:
            writer.close()
            return
        entry = _IdleEntry(pool_key, reader, writer, _now_ms() + keep_ms, self)
        stored = False
        self._guard.acquireUninterruptibly()
        try:
            if not self._closed:
                bucket_obj = self._idle.get(pool_key)
                if bucket_obj is None:
                    bucket = _ArrayList()
                    self._idle.put(pool_key, bucket)
                else:
                    bucket = cast(_ArrayList, bucket_obj)
                bucket.add(entry)
                stored = True
        finally:
            self._guard.release()
        if stored:
            reader._conn.watch_idle(entry.watcher)  # ty: ignore[missing-attribute]
        else:
            writer.close()

    def close_sync(self) -> None:
        to_close = _ArrayList()
        self._guard.acquireUninterruptibly()
        try:
            self._closed = True
            keys = self._idle.keySet().toArray()
            i = 0
            n = len(keys)
            while i < n:
                bucket = cast(_ArrayList, self._idle.remove(keys[i]))
                j = 0
                m = bucket.size()
                while j < m:
                    to_close.add(bucket.get(j))
                    j = j + 1
                i = i + 1
        finally:
            self._guard.release()
        i = 0
        n = to_close.size()
        while i < n:
            cast(_IdleEntry, to_close.get(i)).writer.close()
            i = i + 1

    async def close(self) -> None:
        self.close_sync()


class _GzipDecoder:
    """Streaming gzip decoder using java.util.zip.Inflater(True) + CRC32."""

    _inflater: _Inflater
    _crc: _CRC32
    _hdr_buf: bytes
    _hdr_done: bool
    _trailer: bytes
    _total_out: int
    _ended: bool
    _seen_any: bool

    def __init__(self) -> None:
        self._inflater = _Inflater(True)
        self._crc = _CRC32()
        self._hdr_buf = b""
        self._hdr_done = False
        self._trailer = b""
        self._total_out = 0
        self._ended = False
        self._seen_any = False

    def _try_parse_header(self) -> int:
        buf = self._hdr_buf
        n = len(buf)
        if n < 10:
            return -1
        if buf[0] != 0x1F or buf[1] != 0x8B or buf[2] != 8:
            raise ClientPayloadError("Invalid gzip header")
        flg = buf[3]
        pos = 10
        if (flg & 0x04) != 0:
            if n < pos + 2:
                return -1
            xlen = buf[pos] + (buf[pos + 1] << 8)
            pos = pos + 2 + xlen
            if n < pos:
                return -1
        if (flg & 0x08) != 0:
            z = _find_bytes(buf, b"\x00", pos)
            if z < 0:
                return -1
            pos = z + 1
        if (flg & 0x10) != 0:
            z2 = _find_bytes(buf, b"\x00", pos)
            if z2 < 0:
                return -1
            pos = z2 + 1
        if (flg & 0x02) != 0:
            if n < pos + 2:
                return -1
            pos = pos + 2
        return pos

    def feed(self, data: bytes) -> bytes:
        if len(data) == 0 or self._ended:
            return b""
        self._seen_any = True
        payload = data
        if not self._hdr_done:
            self._hdr_buf = self._hdr_buf + data
            pos = self._try_parse_header()
            if pos < 0:
                return b""
            self._hdr_done = True
            payload = self._hdr_buf[pos:]
            self._hdr_buf = b""
            if len(payload) == 0:
                return b""
        if self._inflater.finished():
            self._trailer = self._trailer + payload
            return b""
        out = _ByteArrayOutputStream()
        scratch = _alloc_buf(8192)
        self._inflater.setInput(payload, 0, len(payload))
        try:
            while not self._inflater.finished() and not self._inflater.needsInput():
                count = self._inflater.inflate(scratch, 0, 8192)
                if count > 0:
                    self._crc.update(scratch, 0, count)
                    self._total_out = self._total_out + count
                    out.write(scratch, 0, count)
                elif self._inflater.needsInput():
                    break
        except _DataFormatException as exc:
            self.close()
            raise ClientPayloadError(str(exc)) from exc
        if self._inflater.finished():
            rem = self._inflater.getRemaining()
            if rem > 0:
                self._trailer = self._trailer + payload[len(payload) - rem :]
        return out.toByteArray()

    def finish(self) -> bytes:
        try:
            if not self._seen_any:
                return b""
            if not self._hdr_done or not self._inflater.finished():
                raise ClientPayloadError("Truncated gzip stream")
            if len(self._trailer) < 8:
                raise ClientPayloadError("Truncated gzip trailer")
            t = self._trailer
            exp_crc = (
                (t[0] & 0xFF)
                | ((t[1] & 0xFF) << 8)
                | ((t[2] & 0xFF) << 16)
                | ((t[3] & 0xFF) << 24)
            )
            exp_len = (
                (t[4] & 0xFF)
                | ((t[5] & 0xFF) << 8)
                | ((t[6] & 0xFF) << 16)
                | ((t[7] & 0xFF) << 24)
            )
            actual_crc = int(self._crc.getValue())
            if actual_crc != exp_crc:
                raise ClientPayloadError("Gzip CRC32 mismatch")
            if self._total_out != exp_len:
                raise ClientPayloadError("Gzip length mismatch")
            return b""
        finally:
            self.close()

    def close(self) -> None:
        if not self._ended:
            self._ended = True
            self._inflater.end()


class _DeflateDecoder:
    """Streaming deflate decoder (zlib-wrapped with raw-deflate fallback)."""

    _inflater: _Inflater
    _raw_tried: bool
    _seen_out: bool
    _ended: bool

    def __init__(self) -> None:
        self._inflater = _Inflater(False)
        self._raw_tried = False
        self._seen_out = False
        self._ended = False

    def feed(self, data: bytes) -> bytes:
        if len(data) == 0 or self._ended:
            return b""
        out = _ByteArrayOutputStream()
        scratch = _alloc_buf(8192)
        self._inflater.setInput(data, 0, len(data))
        try:
            while not self._inflater.finished() and not self._inflater.needsInput():
                count = self._inflater.inflate(scratch, 0, 8192)
                if count > 0:
                    self._seen_out = True
                    out.write(scratch, 0, count)
                elif self._inflater.needsInput():
                    break
            return out.toByteArray()
        except _DataFormatException as exc:
            if not self._seen_out and not self._raw_tried:
                self._raw_tried = True
                self._inflater.end()
                self._inflater = _Inflater(True)
                return self.feed(data)
            self.close()
            raise ClientPayloadError(str(exc)) from exc

    def finish(self) -> bytes:
        self.close()
        return b""

    def close(self) -> None:
        if not self._ended:
            self._ended = True
            self._inflater.end()


class _StreamReader:
    """Incremental HTTP response body reader."""

    _reader: _asyncio.StreamReader | None
    _writer: _asyncio.StreamWriter | None
    _connector: TCPConnector | None
    _pool_key: str
    _host_key: str
    _mode: int
    _remaining: int
    _keepalive: bool
    _sock_read_s: float | None
    _has_deadline: bool
    _deadline_ms: int
    _gzip: _GzipDecoder | None
    _deflate: _DeflateDecoder | None
    _buf: bytes
    _eof: bool
    _released: bool
    _chunk_rem: int

    def __init__(
        self,
        reader: _asyncio.StreamReader | None,
        writer: _asyncio.StreamWriter | None,
        connector: TCPConnector | None,
        pool_key: str,
        host_key: str,
        mode: int,
        content_length: int,
        keepalive: bool,
        sock_read_s: float | None,
        has_deadline: bool,
        deadline_ms: int,
        encoding: str,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._connector = connector
        self._pool_key = pool_key
        self._host_key = host_key
        self._mode = mode
        self._remaining = content_length
        self._keepalive = keepalive
        self._sock_read_s = sock_read_s
        self._has_deadline = has_deadline
        self._deadline_ms = deadline_ms
        self._gzip = _GzipDecoder() if encoding == "gzip" else None
        self._deflate = _DeflateDecoder() if encoding == "deflate" else None
        self._buf = b""
        self._eof = mode == _MODE_NONE
        self._released = False
        self._chunk_rem = 0
        if self._eof:
            self._finish_conn(True)

    def at_eof(self) -> bool:
        return self._eof and len(self._buf) == 0

    def _finish_conn(self, reusable: bool) -> None:
        if self._gzip is not None:
            self._gzip.close()
        if self._deflate is not None:
            self._deflate.close()
        r = self._reader
        w = self._writer
        c = self._connector
        self._reader = None
        self._writer = None
        self._connector = None
        if r is not None and w is not None and c is not None:
            c.release(self._pool_key, self._host_key, r, w, reusable and self._keepalive)
        elif w is not None:
            w.close()

    def release(self) -> None:
        self._released = True
        self._finish_conn(self._eof)

    def close(self) -> None:
        self._released = True
        self._finish_conn(False)

    async def _timed_read(self, n: int) -> bytes:
        r = self._reader
        if r is None:
            raise ClientConnectionError("Connection closed")
        eff = _rem_seconds(
            self._sock_read_s, self._has_deadline, self._deadline_ms
        )
        try:
            if eff is not None:
                return await _asyncio.wait_for(r.read(n), eff)
            return await r.read(n)
        except _asyncio.TimeoutError as exc:
            self._finish_conn(False)
            if _is_total_expired(self._has_deadline, self._deadline_ms):
                raise
            raise SocketTimeoutError(str(exc)) from exc
        except _Throwable as exc:
            self._finish_conn(False)
            if isinstance(exc, _CancelledError):
                raise
            raise ClientPayloadError(str(exc)) from exc

    async def _timed_readexactly(self, n: int) -> bytes:
        r = self._reader
        if r is None:
            raise ClientConnectionError("Connection closed")
        eff = _rem_seconds(
            self._sock_read_s, self._has_deadline, self._deadline_ms
        )
        try:
            if eff is not None:
                return await _asyncio.wait_for(r.readexactly(n), eff)
            return await r.readexactly(n)
        except _asyncio.TimeoutError as exc:
            self._finish_conn(False)
            if _is_total_expired(self._has_deadline, self._deadline_ms):
                raise
            raise SocketTimeoutError(str(exc)) from exc
        except _asyncio.IncompleteReadError as exc:
            self._finish_conn(False)
            raise ClientPayloadError("Response payload is not completed") from exc
        except _Throwable as exc:
            self._finish_conn(False)
            if isinstance(exc, _CancelledError):
                raise
            raise ClientPayloadError(str(exc)) from exc

    async def _timed_readline(self) -> bytes:
        r = self._reader
        if r is None:
            raise ClientConnectionError("Connection closed")
        eff = _rem_seconds(
            self._sock_read_s, self._has_deadline, self._deadline_ms
        )
        try:
            if eff is not None:
                return await _asyncio.wait_for(r.readline(), eff)
            return await r.readline()
        except _asyncio.TimeoutError as exc:
            self._finish_conn(False)
            if _is_total_expired(self._has_deadline, self._deadline_ms):
                raise
            raise SocketTimeoutError(str(exc)) from exc
        except _Throwable as exc:
            self._finish_conn(False)
            if isinstance(exc, _CancelledError):
                raise
            raise ClientPayloadError(str(exc)) from exc

    def _decode_chunk(self, raw: bytes) -> bytes:
        if self._gzip is not None:
            return self._gzip.feed(raw)
        if self._deflate is not None:
            return self._deflate.feed(raw)
        return raw

    def _finish_decode(self) -> bytes:
        if self._gzip is not None:
            return self._gzip.finish()
        if self._deflate is not None:
            return self._deflate.finish()
        return b""

    async def _next_raw_chunk(self) -> bytes:
        if self._mode == _MODE_LENGTH:
            if self._remaining <= 0:
                return b""
            want = 16384 if self._remaining > 16384 else self._remaining
            chunk = await self._timed_read(want)
            if len(chunk) == 0:
                self._finish_conn(False)
                raise ClientPayloadError("Response payload is not completed")
            self._remaining = self._remaining - len(chunk)
            return chunk
        if self._mode == _MODE_EOF:
            return await self._timed_read(16384)
        # _MODE_CHUNKED
        if self._chunk_rem == 0:
            line = await self._timed_readline()
            if len(line) == 0:
                self._finish_conn(False)
                raise ClientPayloadError("Truncated chunked stream")
            size_txt = line.decode("utf-8").strip().split(";", 1)[0].strip()
            try:
                sz = int(size_txt, 16)
            except ValueError as exc:
                self._finish_conn(False)
                raise ClientPayloadError("Invalid chunk size") from exc
            if sz < 0:
                self._finish_conn(False)
                raise ClientPayloadError("Negative chunk size")
            if sz == 0:
                # Skip trailer headers until empty line.
                while True:
                    tline = await self._timed_readline()
                    if len(tline) == 0:
                        self._finish_conn(False)
                        raise ClientPayloadError("Truncated chunk trailer")
                    if tline == b"\r\n" or tline == b"\n":
                        break
                return b""
            self._chunk_rem = sz
        want = 16384 if self._chunk_rem > 16384 else self._chunk_rem
        chunk = await self._timed_read(want)
        if len(chunk) == 0:
            self._finish_conn(False)
            raise ClientPayloadError("Truncated chunk body")
        self._chunk_rem = self._chunk_rem - len(chunk)
        if self._chunk_rem == 0:
            crlf = await self._timed_readexactly(2)
            if crlf != b"\r\n":
                self._finish_conn(False)
                raise ClientPayloadError("Missing CRLF after chunk")
        return chunk

    async def _fill(self) -> bool:
        if self._eof:
            return False
        if self._released:
            raise ClientConnectionError("Connection closed")
        while not self._eof:
            raw = await self._next_raw_chunk()
            if len(raw) == 0:
                tail = self._finish_decode()
                self._eof = True
                self._finish_conn(self._mode != _MODE_EOF)
                if len(tail) > 0:
                    self._buf = self._buf + tail
                    return True
                return False
            decoded = self._decode_chunk(raw)
            if len(decoded) > 0:
                self._buf = self._buf + decoded
                return True
        return False

    async def readany(self) -> bytes:
        if len(self._buf) == 0:
            if self._released and not self._eof:
                raise ClientConnectionError("Connection closed")
            await self._fill()
        if len(self._buf) == 0:
            return b""
        res = self._buf
        self._buf = b""
        return res

    async def read(self, n: int = -1) -> bytes:
        if n == 0:
            return b""
        if self._released and not self._eof:
            raise ClientConnectionError("Connection closed")
        if n < 0:
            out = _ByteArrayOutputStream()
            if len(self._buf) > 0:
                out.write(self._buf, 0, len(self._buf))
                self._buf = b""
            while await self._fill():
                out.write(self._buf, 0, len(self._buf))
                self._buf = b""
            return out.toByteArray()
        if len(self._buf) == 0:
            await self._fill()
        if len(self._buf) == 0:
            return b""
        if len(self._buf) <= n:
            res = self._buf
            self._buf = b""
            return res
        res = self._buf[:n]
        self._buf = self._buf[n:]
        return res

    async def readexactly(self, n: int) -> bytes:
        if n < 0:
            raise ValueError("readexactly size can not be less than zero")
        if n == 0:
            return b""
        while len(self._buf) < n:
            if not await self._fill():
                partial = self._buf
                self._buf = b""
                raise _asyncio.IncompleteReadError(partial, n)
        res = self._buf[:n]
        self._buf = self._buf[n:]
        return res

    async def readuntil(self, separator: bytes | None = None) -> bytes:
        sep = b"\n" if separator is None else separator
        sep_len = len(sep)
        if sep_len == 0:
            raise ValueError("Separator should be at least one-byte string")
        offset = 0
        while True:
            pos = _find_bytes(self._buf, sep, offset)
            if pos >= 0:
                end = pos + sep_len
                res = self._buf[:end]
                self._buf = self._buf[end:]
                return res
            if len(self._buf) > sep_len:
                offset = len(self._buf) + 1 - sep_len
            if not await self._fill():
                partial = self._buf
                self._buf = b""
                raise _asyncio.IncompleteReadError(partial, None)

    async def readline(self) -> bytes:
        try:
            return await self.readuntil(b"\n")
        except _asyncio.IncompleteReadError as exc:
            return exc.partial

    async def iter_chunked(self, n: int) -> _AsyncIterator[bytes]:
        if n <= 0:
            raise ValueError("Chunk size must be positive")
        while True:
            chunk = await self.read(n)
            if len(chunk) == 0:
                break
            yield chunk

    async def iter_any(self) -> _AsyncIterator[bytes]:
        while True:
            chunk = await self.readany()
            if len(chunk) == 0:
                break
            yield chunk

    async def iter_lines(self) -> _AsyncIterator[bytes]:
        while True:
            line = await self.readline()
            if len(line) == 0:
                break
            yield line

    def __aiter__(self) -> _StreamReader:
        return self

    async def __anext__(self) -> bytes:
        line = await self.readline()
        if len(line) == 0:
            raise StopAsyncIteration()
        return line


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
    _body: bytes | None
    _closed: bool
    _own_connector: TCPConnector | None

    def __init__(
        self,
        status: int,
        reason: str,
        url: str,
        method: str,
        headers: _Headers,
        content: _StreamReader,
        cookies: dict[str, str],
        history: list[ClientResponse],
        own_connector: TCPConnector | None = None,
    ) -> None:
        self.status = status
        self.reason = reason
        self.url = url
        self.method = method
        self.headers = headers
        self.cookies = cookies
        self.history = history
        self.content = content
        self._body = None
        self._closed = False
        self._own_connector = own_connector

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
        if self._body is not None:
            return self._body
        if self._closed:
            raise ClientConnectionError("Connection closed")
        data = await self.content.read(-1)
        self._body = data
        return data

    async def text(self, encoding: str | None = None) -> str:
        data = await self.read()
        enc = encoding if encoding is not None else (self.charset or "utf-8")
        return _String(data, enc).toString()

    async def json(
        self, content_type: str | None = "application/json"
    ) -> _Object:
        if content_type is not None:
            actual = self.content_type
            if not _content_type_matches(actual, content_type):
                raise ContentTypeError(
                    self.status,
                    f"Attempt to decode JSON with unexpected mimetype: {actual}",
                    self.headers,
                )
        data = await self.read()
        enc = self.charset or "UTF-8"
        raw_text = _String(data, enc).toString()
        if raw_text.strip() == "":
            return cast(_Object, None)
        return _json_loads(raw_text)

    def release(self) -> None:
        self._closed = True
        self.content.release()
        if self._own_connector is not None:
            self._own_connector.close_sync()

    def close(self) -> None:
        self._closed = True
        self.content.close()
        if self._own_connector is not None:
            self._own_connector.close_sync()

    def raise_for_status(self) -> None:
        if self.status >= 400:
            self.release()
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


def _parse_status_line(line: bytes) -> tuple[str, int, str]:
    text_line = line.decode("utf-8").strip()
    parts = text_line.split(" ", 2)
    if len(parts) < 2 or not parts[0].startswith("HTTP/1."):
        raise ClientPayloadError("Invalid HTTP status line: " + text_line)
    try:
        status = int(parts[1])
    except ValueError as exc:
        raise ClientPayloadError("Invalid HTTP status code") from exc
    reason = parts[2] if len(parts) >= 3 else ""
    return (parts[0], status, reason)


async def _read_http_head(
    reader: _asyncio.StreamReader,
    sock_read_s: float | None,
    has_deadline: bool,
    deadline_ms: int,
    stop_on_101: bool,
) -> tuple[str, int, str, list[tuple[str, str]]]:
    while True:
        eff = _rem_seconds(sock_read_s, has_deadline, deadline_ms)
        try:
            if eff is not None:
                sline = await _asyncio.wait_for(reader.readline(), eff)
            else:
                sline = await reader.readline()
        except _asyncio.TimeoutError as exc:
            if _is_total_expired(has_deadline, deadline_ms):
                raise
            raise SocketTimeoutError(str(exc)) from exc
        if len(sline) == 0:
            raise ServerDisconnectedError("Server disconnected")
        version, status, reason = _parse_status_line(sline)
        pairs: list[tuple[str, str]] = []
        total_bytes = len(sline)
        while True:
            eff_h = _rem_seconds(sock_read_s, has_deadline, deadline_ms)
            try:
                if eff_h is not None:
                    hline = await _asyncio.wait_for(reader.readline(), eff_h)
                else:
                    hline = await reader.readline()
            except _asyncio.TimeoutError as exc:
                if _is_total_expired(has_deadline, deadline_ms):
                    raise
                raise SocketTimeoutError(str(exc)) from exc
            if len(hline) == 0:
                raise ServerDisconnectedError("Server disconnected during headers")
            total_bytes = total_bytes + len(hline)
            if total_bytes > _MAX_HEADER_BYTES:
                raise ClientPayloadError("Response headers exceed size limit")
            if hline == b"\r\n" or hline == b"\n":
                break
            if len(pairs) >= _MAX_HEADER_COUNT:
                raise ClientPayloadError("Too many response headers")
            raw_h = hline.decode("utf-8").strip()
            colon = raw_h.find(":")
            if colon <= 0:
                raise ClientPayloadError("Malformed response header")
            pairs.append((raw_h[:colon].strip(), raw_h[colon + 1 :].strip()))
        # Skip 1xx informational responses (except 101 for WebSocket upgrade).
        if 100 <= status < 200 and not (stop_on_101 and status == 101):
            continue
        return (version, status, reason, pairs)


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
            for part in value.split(","):
                stripped = part.strip()
                if stripped == "":
                    raise ClientPayloadError("Empty Content-Length")
                try:
                    parsed = int(stripped)
                except ValueError as exc:
                    raise ClientPayloadError("Invalid Content-Length") from exc
                if parsed < 0:
                    raise ClientPayloadError("Negative Content-Length")
                if cl_value >= 0 and cl_value != parsed:
                    raise ClientPayloadError("Conflicting Content-Length headers")
                cl_value = parsed
        elif low == "connection":
            conn_hdr = conn_hdr + "," + value.lower()
        elif low == "content-encoding":
            content_enc = value.strip().lower()
    if has_chunked and cl_value >= 0:
        raise ClientPayloadError(
            "Both Transfer-Encoding: chunked and Content-Length present"
        )
    keepalive = version == "HTTP/1.1"
    if "close" in conn_hdr:
        keepalive = False
    elif "keep-alive" in conn_hdr:
        keepalive = True
    if method == "HEAD" or status == 204 or status == 304 or status < 200:
        return (_MODE_NONE, 0, keepalive, "")
    if has_chunked:
        return (_MODE_CHUNKED, 0, keepalive, content_enc)
    if cl_value >= 0:
        if cl_value == 0:
            return (_MODE_NONE, 0, keepalive, "")
        return (_MODE_LENGTH, cl_value, keepalive, content_enc)
    return (_MODE_EOF, 0, False, content_enc)


def _build_request_head(
    method: str,
    url: str,
    headers: _CaseInsensitiveDict,
    body: bytes | None,
    chunked_upload: bool,
    use_abs_uri: bool,
    proxy_auth: str | None,
    force_close: bool,
) -> bytes:
    parts = _urlsplit(url)
    host = parts.hostname or ""
    is_https = parts.scheme == "https"
    default_port = 443 if is_https else 80
    port = parts.port if parts.port is not None else default_port
    host_hdr = host if port == default_port else f"{host}:{port}"
    if use_abs_uri:
        target = url
    else:
        path = parts.path if parts.path else "/"
        target = path + ("?" + parts.query if parts.query else "")
    lines: list[str] = [f"{method} {target} HTTP/1.1"]
    if "host" not in headers:
        lines.append("Host: " + host_hdr)
    if "accept-encoding" not in headers:
        lines.append("Accept-Encoding: gzip, deflate")
    if "user-agent" not in headers:
        lines.append("User-Agent: Python/3.10 aiohttp/3.10")
    if "connection" not in headers:
        lines.append("Connection: close" if force_close else "Connection: keep-alive")
    if use_abs_uri and proxy_auth is not None and "proxy-authorization" not in headers:
        lines.append("Proxy-Authorization: " + proxy_auth)
    if chunked_upload:
        if "transfer-encoding" not in headers:
            lines.append("Transfer-Encoding: chunked")
    elif body is not None and "content-length" not in headers:
        lines.append("Content-Length: " + str(len(body)))
    for name, value in headers.items():
        _validate_header_line(name, value)
        lines.append(name + ": " + value)
    return ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")


async def _send_body_async(
    writer: _asyncio.StreamWriter,
    body: bytes | None,
    async_body: _AsyncIterator[bytes] | None,
) -> None:
    if async_body is not None:
        it: _AsyncIterator[bytes] = async_body
        async for raw_chunk in it:
            chunk = _to_bytes(raw_chunk)
            if len(chunk) > 0:
                size_hex = format(len(chunk), "x")
                writer.write((size_hex + "\r\n").encode("utf-8"))
                writer.write(chunk)
                writer.write(b"\r\n")
                await writer.drain()
        writer.write(b"0\r\n\r\n")
        await writer.drain()
        return
    if body is not None and len(body) > 0:
        writer.write(body)
        await writer.drain()


def _parse_response_cookies(pairs: list[tuple[str, str]]) -> dict[str, str]:
    jar: dict[str, str] = {}
    for name, value in pairs:
        if name.lower() != "set-cookie":
            continue
        first = value.split(";", 1)[0]
        if "=" in first:
            k, v = first.split("=", 1)
            k = k.strip()
            if k != "":
                jar[k] = v.strip()
    return jar


async def _exchange_stream(
    connector: TCPConnector,
    method: str,
    url: str,
    headers: _CaseInsensitiveDict,
    body: bytes | None,
    async_body: _AsyncIterator[bytes] | None,
    timeout: ClientTimeout,
    has_deadline: bool,
    deadline_ms: int,
    proxy_url: str | None,
    cookie_manager: _CookieManager | None,
    extra_cookies: _Map | None,
) -> tuple[int, str, list[tuple[str, str]], _StreamReader]:
    """Send one HTTP/1.1 hop on NIO streams with stale-keepalive retry."""
    parts = _urlsplit(url)
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    default_port = 443 if scheme == "https" else 80
    port = parts.port if parts.port is not None else default_port
    send_headers = headers.copy()
    if "cookie" not in send_headers:
        cookie_hdr = _cookie_header_for(cookie_manager, url, extra_cookies, True)
        if cookie_hdr is not None:
            send_headers["Cookie"] = cookie_hdr
    payload = body
    if (
        payload is None
        and async_body is None
        and (method == "POST" or method == "PUT" or method == "PATCH")
    ):
        payload = b""
    use_abs_uri = proxy_url is not None and scheme == "http"
    proxy_auth: str | None = None
    if use_abs_uri and proxy_url is not None:
        _, _, proxy_auth = _parse_proxy_parts(proxy_url)
    head_bytes = _build_request_head(
        method,
        url,
        send_headers,
        payload,
        async_body is not None,
        use_abs_uri,
        proxy_auth,
        connector.force_close,
    )
    attempt = 0
    while True:
        allow_reuse = attempt == 0 and async_body is None
        reader, writer, reused, pool_key, host_key = await connector.acquire(
            scheme,
            host,
            port,
            proxy_url,
            timeout.connect,
            timeout.sock_connect,
            has_deadline,
            deadline_ms,
            allow_reuse,
        )
        try:
            writer.write(head_bytes)
            await writer.drain()
            await _send_body_async(writer, payload, async_body)
            version, status, reason, resp_pairs = await _read_http_head(
                reader, timeout.sock_read, has_deadline, deadline_ms, False
            )
            mode, cl_len, keepalive, content_enc = _determine_framing(
                method, version, status, resp_pairs
            )
            _store_cookies(cookie_manager, url, resp_pairs, True)
            stream = _StreamReader(
                reader,
                writer,
                connector,
                pool_key,
                host_key,
                mode,
                cl_len,
                keepalive,
                timeout.sock_read,
                has_deadline,
                deadline_ms,
                content_enc,
            )
        except _Throwable as exc:
            connector.release(pool_key, host_key, reader, writer, False)
            can_retry = (
                reused
                and attempt == 0
                and _is_idempotent(method)
                and (
                    isinstance(exc, ServerDisconnectedError)  # noqa: SIM101
                    or isinstance(exc, _EOFException)
                    or isinstance(exc, _IOException)
                )
            )
            if can_retry:
                attempt = attempt + 1
                continue
            if (
                isinstance(exc, ClientError)  # noqa: SIM101
                or isinstance(exc, ServerTimeoutError)
                or isinstance(exc, _asyncio.TimeoutError)
                or isinstance(exc, _CancelledError)
            ):
                raise
            if isinstance(exc, _SSLException):
                raise ClientSSLError(str(exc)) from exc
            if isinstance(exc, _IOException):
                raise ServerDisconnectedError(str(exc)) from exc
            raise
        else:
            return (status, reason, resp_pairs, stream)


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
        raise ValueError(
            "url must be relative when base_url is set on ClientSession"
        )
    if base_url.endswith("/") and url.startswith("/"):
        return base_url + url[1:]
    if not base_url.endswith("/") and not url.startswith("/"):
        return base_url + "/" + url
    return base_url + url


def _prepare_aiohttp_url(url: str, params: _Map | None) -> str:
    try:
        prepared = _prepare_url(url, params)
    except _ReqInvalidSchema as exc:
        raise NonHttpUrlClientError(str(exc)) from exc
    except _ReqMissingSchema as exc:
        raise InvalidURL(str(exc)) from exc
    except _ReqInvalidURL as exc:
        raise InvalidURL(str(exc)) from exc
    parts = _urlsplit(prepared)
    scheme = parts.scheme.lower()
    if scheme != "http" and scheme != "https":
        raise NonHttpUrlClientError(prepared)
    if not parts.hostname:
        raise InvalidURL(prepared)
    return prepared


def _prepare_ws_url(url: str, params: _Map | None) -> str:
    parts = _urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme == "ws" or scheme == "wss":
        mapped = ("https" if scheme == "wss" else "http") + url[len(scheme) :]
        prep = _prepare_aiohttp_url(mapped, params)
        return scheme + prep[len("https" if scheme == "wss" else "http") :]
    if scheme == "http" or scheme == "https":
        prep = _prepare_aiohttp_url(url, params)
        ws_scheme = "wss" if scheme == "https" else "ws"
        return ws_scheme + prep[len(scheme) :]
    raise InvalidURL(url)


def _validate_timeout(timeout: object) -> ClientTimeout:
    if timeout is None:
        return ClientTimeout()
    if isinstance(timeout, ClientTimeout):
        return cast(ClientTimeout, cast(_Object, timeout))
    raise ValueError("timeout must be a ClientTimeout instance")


def _merge_cookies(
    session_cookies: _Map | None, request_cookies: _Map | None
) -> _Map | None:
    if session_cookies is None:
        return request_cookies
    if request_cookies is None:
        return session_cookies
    merged = _HashMap()
    merged.putAll(session_cookies)
    merged.putAll(request_cookies)
    return merged


def _is_async_iterator(obj: object) -> bool:
    if obj is None:
        return False
    try:
        iface = _JavaClass.forName("py2apk.AsyncIterator")
        return iface.isInstance(cast(_Object, obj))
    except _Throwable:
        return False


async def _drain_or_close_redirect(stream: _StreamReader) -> None:
    if stream.at_eof():
        stream.release()
        return
    if stream._mode == _MODE_LENGTH and stream._remaining <= _MAX_REDIRECT_DRAIN:
        drained = False
        try:
            await stream.read(-1)
            drained = True
        except _Throwable:
            pass
        if drained:
            stream.release()
            return
    stream.close()


async def _run_request(
    connector: TCPConnector,
    own_connector: TCPConnector | None,
    method: str,
    url: str,
    headers: _CaseInsensitiveDict,
    body: bytes | None,
    async_body: _AsyncIterator[bytes] | None,
    timeout: ClientTimeout,
    allow_redirects: bool,
    max_redirects: int,
    raise_status: bool,
    proxy_url: str | None,
    trust_env: bool,
    cookie_manager: _CookieManager | None,
    extra_cookies: _Map | None,
) -> ClientResponse:
    has_deadline = timeout.total is not None and timeout.total > 0.0
    deadline_ms = 0
    if has_deadline and timeout.total is not None:
        deadline_ms = _now_ms() + _seconds_to_ms(timeout.total)
    current_method = method
    current_url = url
    current_headers = headers
    current_body = body
    current_async = async_body
    history: list[ClientResponse] = []
    try:
        while True:
            eff_proxy = proxy_url
            if eff_proxy is None and trust_env:
                up = _urlsplit(current_url)
                eff_proxy = _env_proxy_for(up.scheme.lower(), up.hostname or "")
            status, reason, resp_pairs, stream = await _exchange_stream(
                connector,
                current_method,
                current_url,
                current_headers,
                current_body,
                current_async,
                timeout,
                has_deadline,
                deadline_ms,
                eff_proxy,
                cookie_manager,
                extra_cookies,
            )
            hdrs = _Headers(list(resp_pairs))
            resp_cookies = _parse_response_cookies(resp_pairs)
            resp = ClientResponse(
                status,
                reason,
                current_url,
                current_method,
                hdrs,
                stream,
                resp_cookies,
                history.copy(),
                own_connector,
            )
            if not allow_redirects or not _is_aiohttp_redirect(status, hdrs):
                if raise_status:
                    resp.raise_for_status()
                return resp
            await _drain_or_close_redirect(stream)
            if len(history) >= max_redirects:
                if own_connector is not None:
                    own_connector.close_sync()
                raise TooManyRedirects(
                    status,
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
            if _drops_body(current_method, status):
                current_body = None
                current_async = None
                current_headers.pop("Content-Type")
                current_headers.pop("Content-Length")
            if "Authorization" in current_headers and _should_strip_auth(
                current_url, next_url
            ):
                current_headers.pop("Authorization")
            current_method = _next_redirect_method(current_method, status)
            current_url = next_url
    except _Throwable:
        if own_connector is not None:
            own_connector.close_sync()
        raise


# ---------------------------------------------------------------------------
# WebSockets (RFC 6455)
# ---------------------------------------------------------------------------


class WSMsgType:
    CONTINUATION: int = 0
    TEXT: int = 1
    BINARY: int = 2
    CLOSE: int = 8
    PING: int = 9
    PONG: int = 10
    CLOSING: int = 256
    CLOSED: int = 257
    ERROR: int = 258


class WSMessage:
    type: int
    data: _Object | None
    extra: str | None

    def __init__(
        self, msg_type: int, data: object = None, extra: str | None = None
    ) -> None:
        self.type = msg_type
        self.data = cast(_Object, data) if data is not None else None
        self.extra = extra

    def json(self) -> _Object:
        if self.data is None:
            return cast(_Object, None)
        return _json_loads(_text(self.data))


def _is_valid_utf8(data: bytes) -> bool:
    n = len(data)
    i = 0
    while i < n:
        b0 = data[i] & 0xFF
        if b0 < 0x80:
            i = i + 1
        elif 0xC2 <= b0 <= 0xDF:
            if i + 1 >= n or (data[i + 1] & 0xC0) != 0x80:
                return False
            i = i + 2
        elif 0xE0 <= b0 <= 0xEF:
            if i + 2 >= n:
                return False
            b1 = data[i + 1] & 0xFF
            b2 = data[i + 2] & 0xFF
            if (b1 & 0xC0) != 0x80 or (b2 & 0xC0) != 0x80:
                return False
            if b0 == 0xE0 and b1 < 0xA0:
                return False
            if b0 == 0xED and b1 >= 0xA0:
                return False
            i = i + 3
        elif 0xF0 <= b0 <= 0xF4:
            if i + 3 >= n:
                return False
            b1 = data[i + 1] & 0xFF
            b2 = data[i + 2] & 0xFF
            b3 = data[i + 3] & 0xFF
            if (b1 & 0xC0) != 0x80 or (b2 & 0xC0) != 0x80 or (b3 & 0xC0) != 0x80:
                return False
            if b0 == 0xF0 and b1 < 0x90:
                return False
            if b0 == 0xF4 and b1 >= 0x90:
                return False
            i = i + 4
        else:
            return False
    return True


def _ws_build_frame(
    opcode: int, payload: bytes, rng: _SecureRandom
) -> bytes:
    out = _ByteArrayOutputStream()
    out.write(0x80 | (opcode & 0x0F))
    plen = len(payload)
    if plen < 126:
        out.write(0x80 | plen)
    elif plen <= 65535:
        out.write(0x80 | 126)
        out.write((plen >> 8) & 0xFF)
        out.write(plen & 0xFF)
    else:
        out.write(0x80 | 127)
        out.write(0)
        out.write(0)
        out.write(0)
        out.write(0)
        out.write((plen >> 24) & 0xFF)
        out.write((plen >> 16) & 0xFF)
        out.write((plen >> 8) & 0xFF)
        out.write(plen & 0xFF)
    mask = _alloc_buf(4)
    rng.nextBytes(mask)
    out.write(mask, 0, 4)
    i = 0
    while i < plen:
        out.write((payload[i] & 0xFF) ^ (mask[i & 3] & 0xFF))
        i = i + 1
    return out.toByteArray()


class ClientWebSocketResponse:
    _reader: _asyncio.StreamReader
    _writer: _asyncio.StreamWriter
    _connector: TCPConnector
    _pool_key: str
    _host_key: str
    _rng: _SecureRandom
    _write_guard: _JavaSemaphore
    _autoping: bool
    _max_msg_size: int
    _heartbeat: float | None
    _hb_task: _Promise | None
    _last_pong_ms: int
    closed: bool
    close_code: int | None
    protocol: str | None

    def __init__(
        self,
        reader: _asyncio.StreamReader,
        writer: _asyncio.StreamWriter,
        connector: TCPConnector,
        pool_key: str,
        host_key: str,
        protocol: str | None,
        autoping: bool,
        max_msg_size: int,
        heartbeat: float | None,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._connector = connector
        self._pool_key = pool_key
        self._host_key = host_key
        self._rng = _SecureRandom()
        self._write_guard = _JavaSemaphore(1, True)
        self._autoping = autoping
        self._max_msg_size = max_msg_size
        self._heartbeat = heartbeat
        self._hb_task = None
        self._last_pong_ms = _now_ms()
        self.closed = False
        self.close_code = None
        self.protocol = protocol
        if heartbeat is not None and heartbeat > 0.0:
            self._hb_task = cast(
                _Promise, cast(_Object, self._heartbeat_loop(heartbeat))
            )

    async def _heartbeat_loop(self, interval: float) -> None:
        try:
            while not self.closed:
                await _asyncio.sleep(interval)
                if self.closed:
                    return
                sent_ms = _now_ms()
                await self.ping(b"")
                await _asyncio.sleep(interval * 0.5)
                if not self.closed and (self._last_pong_ms - sent_ms) < 0:
                    await self.close(1000, b"")
                    return
        except _Throwable:
            return

    async def _send_frame(self, opcode: int, payload: bytes) -> None:
        if self.closed and opcode != WSMsgType.CLOSE:
            raise ClientConnectionError("WebSocket is closed")
        frame = _ws_build_frame(opcode, payload, self._rng)
        self._write_guard.acquireUninterruptibly()
        try:
            self._writer.write(frame)
        finally:
            self._write_guard.release()
        await self._writer.drain()

    async def send_str(self, data: str) -> None:
        await self._send_frame(WSMsgType.TEXT, data.encode("utf-8"))

    async def send_bytes(self, data: bytes) -> None:
        await self._send_frame(WSMsgType.BINARY, data)

    async def send_json(self, data: object) -> None:
        await self.send_str(_json_dumps(data))

    async def ping(self, message: bytes | None = None) -> None:
        await self._send_frame(
            WSMsgType.PING, b"" if message is None else message
        )

    async def pong(self, message: bytes | None = None) -> None:
        await self._send_frame(
            WSMsgType.PONG, b"" if message is None else message
        )

    async def _read_frame(self) -> tuple[bool, int, bytes]:
        hdr = await self._reader.readexactly(2)
        b0 = hdr[0] & 0xFF
        b1 = hdr[1] & 0xFF
        fin = (b0 & 0x80) != 0
        opcode = b0 & 0x0F
        masked = (b1 & 0x80) != 0
        plen = b1 & 0x7F
        if plen == 126:
            ext = await self._reader.readexactly(2)
            plen = ((ext[0] & 0xFF) << 8) | (ext[1] & 0xFF)
        elif plen == 127:
            ext8 = await self._reader.readexactly(8)
            plen = (
                ((ext8[4] & 0xFF) << 24)
                | ((ext8[5] & 0xFF) << 16)
                | ((ext8[6] & 0xFF) << 8)
                | (ext8[7] & 0xFF)
            )
        if self._max_msg_size > 0 and plen > self._max_msg_size:
            await self.close(1009, b"")
            raise ClientPayloadError("WebSocket message exceeds max_msg_size")
        mask_key = await self._reader.readexactly(4) if masked else b""
        payload = await self._reader.readexactly(plen) if plen > 0 else b""
        if masked and plen > 0:
            unmasked = _ByteArrayOutputStream()
            i = 0
            while i < plen:
                unmasked.write((payload[i] & 0xFF) ^ (mask_key[i & 3] & 0xFF))
                i = i + 1
            payload = unmasked.toByteArray()
        return (fin, opcode, payload)

    async def _handle_control(self, opcode: int, payload: bytes) -> WSMessage | None:
        if opcode == WSMsgType.PING:
            if self._autoping:
                await self.pong(payload)
                return None
            return WSMessage(WSMsgType.PING, payload)
        if opcode == WSMsgType.PONG:
            self._last_pong_ms = _now_ms()
            if self._autoping:
                return None
            return WSMessage(WSMsgType.PONG, payload)
        if opcode == WSMsgType.CLOSE:
            code = 1005
            extra = ""
            if len(payload) >= 2:
                code = ((payload[0] & 0xFF) << 8) | (payload[1] & 0xFF)
                if len(payload) > 2:
                    extra = payload[2:].decode("utf-8")
            self.close_code = code
            if not self.closed:
                await self.close(code, b"")
            return WSMessage(WSMsgType.CLOSE, code, extra)
        return None

    async def _receive_once(self) -> WSMessage:
        frag_op = -1
        frag_buf = _ByteArrayOutputStream()
        while True:
            if self.closed:
                return WSMessage(WSMsgType.CLOSED)
            try:
                fin, opcode, payload = await self._read_frame()
            except _asyncio.IncompleteReadError:
                self._finish_ws()
                return WSMessage(WSMsgType.CLOSED)
            except _Throwable as exc:
                self._finish_ws()
                return WSMessage(WSMsgType.ERROR, exc)
            if opcode >= 8:
                ctrl = await self._handle_control(opcode, payload)
                if ctrl is not None:
                    return ctrl
                continue
            if opcode == WSMsgType.CONTINUATION:
                if frag_op < 0:
                    await self.close(1002, b"")
                    return WSMessage(
                        WSMsgType.ERROR, ClientPayloadError("Unexpected continuation")
                    )
            else:
                frag_op = opcode
                frag_buf.reset()
            if len(payload) > 0:
                if (
                    self._max_msg_size > 0
                    and frag_buf.size() + len(payload) > self._max_msg_size
                ):
                    await self.close(1009, b"")
                    return WSMessage(
                        WSMsgType.ERROR,
                        ClientPayloadError("WebSocket message exceeds max_msg_size"),
                    )
                frag_buf.write(payload, 0, len(payload))
            if fin:
                data = frag_buf.toByteArray()
                if frag_op == WSMsgType.TEXT:
                    if not _is_valid_utf8(data):
                        await self.close(1007, b"")
                        return WSMessage(
                            WSMsgType.ERROR,
                            ClientPayloadError("Invalid UTF-8 in text frame"),
                        )
                    return WSMessage(WSMsgType.TEXT, data.decode("utf-8"))
                return WSMessage(WSMsgType.BINARY, data)

    async def receive(self, timeout: float | None = None) -> WSMessage:
        if timeout is not None:
            return await _asyncio.wait_for(self._receive_once(), timeout)
        return await self._receive_once()

    async def receive_str(self, timeout: float | None = None) -> str:
        msg = await self.receive(timeout)
        if msg.type != WSMsgType.TEXT:
            raise TypeError(f"Received message {msg.type} is not str")
        return cast(str, msg.data)

    async def receive_bytes(self, timeout: float | None = None) -> bytes:
        msg = await self.receive(timeout)
        if msg.type != WSMsgType.BINARY:
            raise TypeError(f"Received message {msg.type} is not bytes")
        return cast(bytes, msg.data)

    async def receive_json(self, timeout: float | None = None) -> _Object:
        text_val = await self.receive_str(timeout)
        return _json_loads(text_val)

    def _finish_ws(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self._hb_task is not None:
            self._hb_task.cancel()
            self._hb_task = None
        self._connector.release(
            self._pool_key, self._host_key, self._reader, self._writer, False
        )

    async def close(
        self, code: int = 1000, message: bytes | None = None
    ) -> bool:
        if self.closed:
            return False
        if self.close_code is None:
            self.close_code = code
        payload = _ByteArrayOutputStream()
        payload.write((code >> 8) & 0xFF)
        payload.write(code & 0xFF)
        if message is not None and len(message) > 0:
            payload.write(message, 0, len(message))
        try:  # noqa: SIM105
            await self._send_frame(WSMsgType.CLOSE, payload.toByteArray())
        except _Throwable:
            pass
        self._finish_ws()
        return True

    def __aiter__(self) -> ClientWebSocketResponse:
        return self

    async def __anext__(self) -> WSMessage:
        msg = await self.receive()
        if (
            msg.type == WSMsgType.CLOSE
            or msg.type == WSMsgType.CLOSING
            or msg.type == WSMsgType.CLOSED
        ):
            raise StopAsyncIteration()
        return msg

    async def __aenter__(self) -> ClientWebSocketResponse:
        return self

    async def __aexit__(
        self,
        exc_type: _Throwable,
        exc_value: _Throwable,
        traceback: _Throwable,
    ) -> bool:
        await self.close()
        return False


def _ws_accept_value(key: str) -> str:
    md = _MessageDigest.getInstance("SHA-1")
    digest = md.digest((key + _WS_GUID).encode("utf-8"))
    return _String(_b64encode(digest), "UTF-8").toString()


async def _run_ws_connect(
    connector: TCPConnector,
    url: str,
    headers: _CaseInsensitiveDict,
    protocols: list[str] | None,
    timeout: ClientTimeout,
    proxy_url: str | None,
    trust_env: bool,
    cookie_manager: _CookieManager | None,
    extra_cookies: _Map | None,
    autoping: bool,
    max_msg_size: int,
    heartbeat: float | None,
) -> ClientWebSocketResponse:
    parts = _urlsplit(url)
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    is_wss = scheme == "wss"
    default_port = 443 if is_wss else 80
    port = parts.port if parts.port is not None else default_port
    eff_proxy = proxy_url
    if eff_proxy is None and trust_env:
        eff_proxy = _env_proxy_for(scheme, host)
    has_deadline = timeout.total is not None and timeout.total > 0.0
    deadline_ms = (
        _now_ms() + _seconds_to_ms(timeout.total)
        if (has_deadline and timeout.total is not None)
        else 0
    )
    reader, writer, _, pool_key, host_key = await connector.acquire(
        scheme,
        host,
        port,
        eff_proxy,
        timeout.connect,
        timeout.sock_connect,
        has_deadline,
        deadline_ms,
        False,
    )
    try:
        rng = _SecureRandom()
        nonce = _alloc_buf(16)
        rng.nextBytes(nonce)
        ws_key = _String(_b64encode(nonce), "UTF-8").toString()
        host_hdr = host if port == default_port else f"{host}:{port}"
        path = parts.path if parts.path else "/"
        target = path + ("?" + parts.query if parts.query else "")
        send_headers = headers.copy()
        if "cookie" not in send_headers:
            http_url = ("https" if is_wss else "http") + url[len(scheme) :]
            cookie_hdr = _cookie_header_for(
                cookie_manager, http_url, extra_cookies, True
            )
            if cookie_hdr is not None:
                send_headers["Cookie"] = cookie_hdr
        lines: list[str] = [
            f"GET {target} HTTP/1.1",
            "Host: " + host_hdr,
            "Upgrade: websocket",
            "Connection: Upgrade",
            "Sec-WebSocket-Version: 13",
            "Sec-WebSocket-Key: " + ws_key,
        ]
        if protocols is not None and len(protocols) > 0:
            lines.append("Sec-WebSocket-Protocol: " + ", ".join(protocols))
        for name, value in send_headers.items():
            _validate_header_line(name, value)
            lines.append(name + ": " + value)
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("utf-8"))
        await writer.drain()
        _, status, reason, resp_pairs = await _read_http_head(
            reader, timeout.sock_read, has_deadline, deadline_ms, True
        )
        hdrs = _Headers(list(resp_pairs))
        if status != 101:
            raise WSServerHandshakeError(status, reason, hdrs)
        upgrade = hdrs.get("Upgrade")
        if upgrade is None or upgrade.lower() != "websocket":
            raise WSServerHandshakeError(status, "Invalid Upgrade header", hdrs)
        accept = hdrs.get("Sec-WebSocket-Accept")
        if accept is None or accept.strip() != _ws_accept_value(ws_key):
            raise WSServerHandshakeError(
                status, "Invalid Sec-WebSocket-Accept header", hdrs
            )
        chosen_proto = hdrs.get("Sec-WebSocket-Protocol")
        return ClientWebSocketResponse(
            reader,
            writer,
            connector,
            pool_key,
            host_key,
            chosen_proto,
            autoping,
            max_msg_size,
            heartbeat,
        )
    except _Throwable:
        connector.release(pool_key, host_key, reader, writer, False)
        raise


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


class _WSContextManager:
    _promise: _Promise[ClientWebSocketResponse]  # ty: ignore[invalid-type-form]
    _ws: ClientWebSocketResponse | None

    def __init__(
        self,
        promise: _Promise[ClientWebSocketResponse],  # ty: ignore[invalid-type-form]
    ) -> None:
        self._promise = promise
        self._ws = None

    async def __aenter__(self) -> ClientWebSocketResponse:
        self._ws = await self._promise
        return self._ws

    async def __aexit__(
        self,
        exc_type: _Throwable,
        exc_value: _Throwable,
        traceback: _Throwable,
    ) -> bool:
        if self._ws is not None:
            await self._ws.close()
        return False

    def __await__(self) -> _Generator[_Any, None, ClientWebSocketResponse]:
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
    _connector: TCPConnector
    _connector_owner: bool
    _trust_env: bool

    def __init__(
        self,
        base_url: str | None = None,
        headers: object = None,
        cookies: _Map | None = None,
        auth: BasicAuth | None = None,
        timeout: object = None,
        raise_for_status: bool = False,
        connector: TCPConnector | None = None,
        trust_env: bool = False,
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
        if connector is not None:
            self._connector = connector
            self._connector_owner = False
        else:
            self._connector = TCPConnector()
            self._connector_owner = True
        self._trust_env = trust_env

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
            raise ValueError(
                "data and json parameters can not be used at the same time"
            )
        verb = method.upper()
        full_url = _join_base_url(self._base_url, url)
        prepared_url = _prepare_aiohttp_url(full_url, params)
        req_headers = self.headers.copy()
        if headers is not None:
            req_headers.update(headers)
        eff_auth = auth if auth is not None else self._auth
        if eff_auth is not None and "authorization" not in req_headers:
            req_headers["Authorization"] = eff_auth.encode()
        body: bytes | None = None
        async_body: _AsyncIterator[bytes] | None = None
        if isinstance(data, FormData):
            body, content_type = _build_multipart(
                cast(FormData, cast(_Object, data))._fields
            )
            if "content-type" not in req_headers:
                req_headers["Content-Type"] = content_type
            if verb == "GET" or verb == "HEAD":
                raise ClientError(f"{verb} request with a body is not supported")
        elif _is_async_iterator(data):
            if verb == "GET" or verb == "HEAD":
                raise ClientError(f"{verb} request with a body is not supported")
            async_body = cast(_AsyncIterator[bytes], data)
        else:
            try:
                body = _prepare_body(verb, data, json, req_headers)
            except _ReqException as exc:
                raise ClientError(str(exc)) from exc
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
            self._connector,
            None,
            verb,
            prepared_url,
            req_headers,
            body,
            async_body,
            eff_timeout,
            allow_redirects,
            max_redirects,
            eff_raise,
            proxy,
            self._trust_env,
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

    def ws_connect(
        self,
        url: str,
        protocols: list[str] | None = None,
        timeout: object = None,
        autoping: bool = True,
        heartbeat: float | None = None,
        auth: BasicAuth | None = None,
        headers: object = None,
        cookies: _Map | None = None,
        params: _Map | None = None,
        proxy: str | None = None,
        max_msg_size: int = 4194304,
    ) -> _WSContextManager:
        if self.closed:
            raise RuntimeError("Session is closed")
        full_url = _join_base_url(self._base_url, url)
        ws_url = _prepare_ws_url(full_url, params)
        req_headers = self.headers.copy()
        if headers is not None:
            req_headers.update(headers)
        eff_auth = auth if auth is not None else self._auth
        if eff_auth is not None and "authorization" not in req_headers:
            req_headers["Authorization"] = eff_auth.encode()
        eff_timeout = (
            self._timeout if timeout is None else _validate_timeout(timeout)
        )
        merged_cookies = _merge_cookies(self._cookies, cookies)
        return _WSContextManager(
            _run_ws_connect(
                self._connector,
                ws_url,
                req_headers,
                protocols,
                eff_timeout,
                proxy,
                self._trust_env,
                self._cookie_manager,
                merged_cookies,
                autoping,
                max_msg_size,
                heartbeat,
            )
        )

    async def close(self) -> None:
        self.closed = True
        if self._connector_owner:
            await self._connector.close()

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
    raise_for_status: bool = False,
    proxy: str | None = None,
    connector: TCPConnector | None = None,
    trust_env: bool = False,
) -> _RequestContextManager:
    if data is not None and json is not None:
        raise ValueError(
            "data and json parameters can not be used at the same time"
        )
    verb = method.upper()
    prepared_url = _prepare_aiohttp_url(url, params)
    req_headers = _CaseInsensitiveDict()
    if headers is not None:
        req_headers.update(headers)
    if auth is not None and "authorization" not in req_headers:
        req_headers["Authorization"] = auth.encode()
    body: bytes | None = None
    async_body: _AsyncIterator[bytes] | None = None
    if isinstance(data, FormData):
        body, content_type = _build_multipart(
            cast(FormData, cast(_Object, data))._fields
        )
        if "content-type" not in req_headers:
            req_headers["Content-Type"] = content_type
        if verb == "GET" or verb == "HEAD":
            raise ClientError(f"{verb} request with a body is not supported")
    elif _is_async_iterator(data):
        if verb == "GET" or verb == "HEAD":
            raise ClientError(f"{verb} request with a body is not supported")
        async_body = cast(_AsyncIterator[bytes], data)
    else:
        try:
            body = _prepare_body(verb, data, json, req_headers)
        except _ReqException as exc:
            raise ClientError(str(exc)) from exc
    eff_timeout = _validate_timeout(timeout)
    own_conn: TCPConnector | None = None
    if connector is None:
        own_conn = TCPConnector(force_close=True)
        eff_conn = own_conn
    else:
        eff_conn = connector
    return _RequestContextManager(
        _run_request(
            eff_conn,
            own_conn,
            verb,
            prepared_url,
            req_headers,
            body,
            async_body,
            eff_timeout,
            allow_redirects,
            max_redirects,
            raise_for_status,
            proxy,
            trust_env,
            None,
            cookies,
        )
    )
