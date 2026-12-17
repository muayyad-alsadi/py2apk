"""Socket wrapper over ``_socket`` (``java.net``)."""

from __future__ import annotations

import _socket
from _socket import gaierror as gaierror
from _socket import socket as socket

AF_INET: int = 2
AF_INET6: int = 10
SOCK_STREAM: int = 1
SOCK_DGRAM: int = 2


def inet_aton(ip: str) -> bytes:
    return _socket.inet_aton(ip)


def inet_ntoa(packed: bytes) -> str:
    return _socket.inet_ntoa(packed)
