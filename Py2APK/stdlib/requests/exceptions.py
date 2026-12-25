"""Exception classes for the packaged ``requests`` HTTP client."""

from __future__ import annotations

from json import JSONDecodeError as JSONDecodeError

from java.io import IOException
from requests import Response


class RequestException(IOException):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class HTTPError(RequestException):
    response: Response | None

    def __init__(self, message: str = "", response: Response | None = None) -> None:
        super().__init__(message)
        self.response = response


class ConnectionError(RequestException):  # noqa: A001
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class SSLError(ConnectionError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class Timeout(RequestException):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ConnectTimeout(Timeout):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ReadTimeout(Timeout):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class TooManyRedirects(RequestException):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class InvalidURL(RequestException):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class MissingSchema(RequestException):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class InvalidSchema(RequestException):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class _UnknownHostError(ConnectionError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class _ConnectError(ConnectionError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class _DisconnectedError(ConnectionError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class _PayloadError(ConnectionError):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class _TotalTimeoutError(Timeout):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)
