"""Socket wrapper over ``_socket`` (``java.net``)."""

from __future__ import annotations

import _socket

from java.net import UnknownHostException

AF_INET: int = 2
AF_INET6: int = 10
SOCK_STREAM: int = 1
SOCK_DGRAM: int = 2


def inet_aton(ip: str) -> bytes:
    return _socket.inet_aton(ip)


def inet_ntoa(packed: bytes) -> str:
    return _socket.inet_ntoa(packed)


class gaierror(UnknownHostException):
    message: str

    def __init__(self, message: str) -> None:
        self.message = message

    def getMessage(self) -> str:
        return self.message


class socket(_socket.socket):
    pass
