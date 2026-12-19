"""URL helpers: split a URL, quote text, and make a query."""

from __future__ import annotations

from dataclasses import dataclass

from java.io import ByteArrayOutputStream
from java.lang import Object, StringBuilder
from java.util import Map
from py2apk import text

_SCHEME_MARKS = "abcdefghijklmnopqrstuvwxyz0123456789+-."
_PLAIN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~"
_HEX = "0123456789ABCDEF"


def _address(netloc: str) -> str:
    """Return ``host:port`` without the user name."""
    return netloc[netloc.rfind("@") + 1 :]


def _port_at(address: str) -> int:
    """Return the index of the ``:`` before the port, or -1."""
    found = address.rfind(":")
    return -1 if found < address.rfind("]") else found


def _hostname(netloc: str) -> str | None:
    address = _address(netloc)
    mark = _port_at(address)
    host = address if mark < 0 else address[:mark]
    if host.startswith("[") and host.endswith("]"):
        host = host[1 : len(host) - 1]
    return host.lower() if host else None


def _port(netloc: str) -> int | None:
    address = _address(netloc)
    mark = _port_at(address)
    found = "" if mark < 0 else address[mark + 1 :]
    if not found:
        return None
    if not found.isdigit():
        raise ValueError(
            f"Port could not be cast to integer value as '{found}'"
        )
    port = int(found)
    if port > 65535:
        raise ValueError("Port out of range 0-65535")
    return port


def _joined(scheme: str, netloc: str, path: str, query: str, fragment: str) -> str:
    url = path
    if netloc:
        if url and not url.startswith("/"):
            url = "/" + url
        url = "//" + netloc + url
    if scheme:
        url = scheme + ":" + url
    if query:
        url = url + "?" + query
    if fragment:
        url = url + "#" + fragment
    return url


@dataclass
class SplitResult:
    scheme: str
    netloc: str
    path: str
    query: str
    fragment: str

    @property
    def hostname(self) -> str | None:
        return _hostname(self.netloc)

    @property
    def port(self) -> int | None:
        return _port(self.netloc)

    def geturl(self) -> str:
        return _joined(self.scheme, self.netloc, self.path, self.query, self.fragment)


@dataclass
class ParseResult:
    scheme: str
    netloc: str
    path: str
    params: str
    query: str
    fragment: str

    @property
    def hostname(self) -> str | None:
        return _hostname(self.netloc)

    @property
    def port(self) -> int | None:
        return _port(self.netloc)

    def geturl(self) -> str:
        path = f"{self.path};{self.params}" if self.params else self.path
        return _joined(self.scheme, self.netloc, path, self.query, self.fragment)


def _scheme_end(url: str) -> int:
    """Return the index of the ``:`` after a correct scheme, or -1."""
    end = url.find(":")
    if end <= 0 or not url[0].isalpha():
        return -1
    for mark in url[:end].lower():
        if _SCHEME_MARKS.find(mark) < 0:
            return -1
    return end


def _authority_end(rest: str) -> int:
    end = len(rest)
    for mark in "/?#":
        found = rest.find(mark)
        if 0 <= found < end:
            end = found
    return end


def urlsplit(url: str, scheme: str = "") -> SplitResult:
    rest = url.strip()
    end = _scheme_end(rest)
    if end > 0:
        scheme = rest[:end].lower()
        rest = rest[end + 1 :]
    netloc = ""
    if rest.startswith("//"):
        rest = rest[2:]
        end = _authority_end(rest)
        netloc = rest[:end]
        rest = rest[end:]
    rest, _mark, fragment = rest.partition("#")
    path, _mark, query = rest.partition("?")
    return SplitResult(scheme, netloc, path, query, fragment)


def urlparse(url: str, scheme: str = "") -> ParseResult:
    parts = urlsplit(url, scheme)
    path = parts.path
    params = ""
    found = path.find(";", path.rfind("/") + 1)
    if found >= 0:
        params = path[found + 1 :]
        path = path[:found]
    return ParseResult(
        parts.scheme, parts.netloc, path, params, parts.query, parts.fragment
    )


def _escaped(string: str, safe: str, blank: str) -> str:
    built = StringBuilder()
    for code in string.encode("utf-8"):
        mark = chr(code)
        if code == 32:
            built.append(blank)
        elif code < 128 and (_PLAIN.find(mark) >= 0 or safe.find(mark) >= 0):
            built.append(mark)
        else:
            built.append("%").append(_HEX[code // 16]).append(_HEX[code % 16])
    return built.toString()


def quote(string: str, safe: str = "/") -> str:
    return _escaped(string, safe, " " if safe.find(" ") >= 0 else "%20")


def quote_plus(string: str, safe: str = "") -> str:
    return _escaped(string, safe, "+")


def _hex_value(string: str, index: int) -> int:
    """Return the byte of the two hexadecimal digits at ``index``, or -1."""
    if index + 2 > len(string):
        return -1
    high = _HEX.find(string[index].upper())
    low = _HEX.find(string[index + 1].upper())
    return -1 if high < 0 or low < 0 else high * 16 + low


def unquote(string: str) -> str:
    if string.find("%") < 0:
        return string
    out = ByteArrayOutputStream()
    index = 0
    start = 0
    while index < len(string):
        code = _hex_value(string, index + 1) if string[index] == "%" else -1
        if code < 0:
            index += 1
            continue
        _copy(out, string[start:index])
        out.write(code)
        index += 3
        start = index
    _copy(out, string[start:])
    return out.toByteArray().decode("utf-8")


def _copy(out: ByteArrayOutputStream, part: str) -> None:
    data = part.encode("utf-8")
    out.write(data, 0, len(data))


def unquote_plus(string: str) -> str:
    return unquote(string.replace("+", " "))


def urlencode(query: Map) -> str:
    built = StringBuilder()
    for key in query.keySet().toArray():
        if built.length() > 0:
            built.append("&")
        built.append(quote_plus(text(key))).append("=")
        built.append(_encoded(query.get(key)))
    return built.toString()


def _encoded(value: Object) -> str:
    return quote_plus(text(value))
