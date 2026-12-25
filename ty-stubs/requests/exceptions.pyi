from __future__ import annotations

from json import JSONDecodeError as JSONDecodeError
from typing import Any

from java.io import IOException
from requests import Response

class RequestException(IOException):
    def __init__(self, message: str = "") -> None: ...

class HTTPError(RequestException):
    response: Response | None

    def __init__(self, message: str = "", response: Any = None) -> None: ...


class ConnectionError(RequestException):
    def __init__(self, message: str = "") -> None: ...


class SSLError(ConnectionError):
    def __init__(self, message: str = "") -> None: ...


class Timeout(RequestException):
    def __init__(self, message: str = "") -> None: ...


class ConnectTimeout(Timeout):
    def __init__(self, message: str = "") -> None: ...


class ReadTimeout(Timeout):
    def __init__(self, message: str = "") -> None: ...


class TooManyRedirects(RequestException):
    def __init__(self, message: str = "") -> None: ...


class InvalidURL(RequestException):
    def __init__(self, message: str = "") -> None: ...


class MissingSchema(RequestException):
    def __init__(self, message: str = "") -> None: ...


class InvalidSchema(RequestException):
    def __init__(self, message: str = "") -> None: ...


class _UnknownHostError(ConnectionError):
    def __init__(self, message: str = "") -> None: ...


class _ConnectError(ConnectionError):
    def __init__(self, message: str = "") -> None: ...


class _DisconnectedError(ConnectionError):
    def __init__(self, message: str = "") -> None: ...


class _PayloadError(ConnectionError):
    def __init__(self, message: str = "") -> None: ...


class _TotalTimeoutError(Timeout):
    def __init__(self, message: str = "") -> None: ...
