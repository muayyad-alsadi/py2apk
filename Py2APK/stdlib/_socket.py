"""Low-level socket hook over ``java.net``."""

from __future__ import annotations

from typing import cast

from java.io import ByteArrayOutputStream, IOException
from java.lang import Throwable
from java.net import (
    InetAddress,
    InetSocketAddress,
    Socket,
    UnknownHostException,
)


def _digit_value(code: int) -> int:
    if code < 48 or code > 57:
        return -1
    return code - 48


def _validate_ipv4(ip: str) -> None:
    size = len(ip)
    if size == 0:
        raise IOException("illegal IP address string passed to inet_aton")
    octets = 0
    digits = 0
    value = 0
    index = 0
    while index < size:
        code = cast(int, ip[index])
        if code == 46:
            if digits == 0 or value > 255:
                raise IOException("illegal IP address string passed to inet_aton")
            octets = octets + 1
            digits = 0
            value = 0
            index = index + 1
            continue
        digit = _digit_value(code)
        if digit < 0 or digits >= 3:
            raise IOException("illegal IP address string passed to inet_aton")
        digits = digits + 1
        value = value * 10 + digit
        index = index + 1
    if octets != 3 or digits == 0 or value > 255:
        raise IOException("illegal IP address string passed to inet_aton")


def inet_aton(ip: str) -> bytes:
    _validate_ipv4(ip)
    return InetAddress.getByName(ip).getAddress()


def inet_ntoa(packed: bytes) -> str:
    if len(packed) != 4:
        raise IOException("packed IP wrong length for inet_ntoa")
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

    def __enter__(self) -> socket:
        return self

    def __exit__(
        self, exc_type: Throwable, exc_value: Throwable, traceback: Throwable
    ) -> bool:
        self.close()
        return False

    def connect(self, host: str, port: int) -> None:
        self.raw.connect(InetSocketAddress(host, port))

    def send(self, data: bytes) -> int:
        stream = self.raw.getOutputStream()
        stream.write(data, 0, len(data))
        stream.flush()
        return len(data)

    def recv(self, size: int) -> bytes:
        if size < 0:
            raise IOException("negative buffersize in recv")
        if size == 0:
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
        if seconds <= 0 or seconds > 2147483:
            raise IOException("timeout value out of range")
        self.raw.setSoTimeout(seconds * 1000)
