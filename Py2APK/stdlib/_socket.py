"""Low-level socket hook over ``java.net``."""

from __future__ import annotations

from java.io import ByteArrayOutputStream
from java.net import (
    InetAddress,
    InetSocketAddress,
    Socket,
    UnknownHostException,
)


def inet_aton(ip: str) -> bytes:
    return InetAddress.getByName(ip).getAddress()


def inet_ntoa(packed: bytes) -> str:
    return InetAddress.getByAddress(packed).getHostAddress()


class gaierror(UnknownHostException):
    message: str

    def __init__(self, message: str) -> None:
        self.message = message

    def getMessage(self) -> str:
        return self.message


class socket:
    raw: Socket

    def __init__(self) -> None:
        self.raw = Socket()

    def connect(self, host: str, port: int) -> None:
        self.raw.connect(InetSocketAddress(host, port))

    def send(self, data: bytes) -> int:
        stream = self.raw.getOutputStream()
        stream.write(data, 0, len(data))
        stream.flush()
        return len(data)

    def recv(self, size: int) -> bytes:
        if size <= 0:
            return b""
        stream = self.raw.getInputStream()
        buffer = ByteArrayOutputStream()
        first = stream.read()
        if first < 0:
            return b""
        buffer.write(first)
        count = 1
        while count < size and stream.available() > 0:
            octet = stream.read()
            if octet < 0:
                break
            buffer.write(octet)
            count = count + 1
        return buffer.toByteArray()

    def close(self) -> None:
        self.raw.close()

    def settimeout(self, seconds: int) -> None:
        self.raw.setSoTimeout(seconds * 1000)
