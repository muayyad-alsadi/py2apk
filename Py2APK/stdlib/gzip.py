"""Gzip byte helpers backed by ``java.util.zip`` streams."""

from java.io import ByteArrayInputStream, ByteArrayOutputStream
from java.util.zip import GZIPInputStream, GZIPOutputStream


def decompress(data: bytes) -> bytes:
    out = ByteArrayOutputStream()
    stream = GZIPInputStream(ByteArrayInputStream(data))
    try:
        byte = stream.read()
        while byte != -1:
            out.write(byte)
            byte = stream.read()
    finally:
        stream.close()
    return out.toByteArray()


def compress(data: bytes) -> bytes:
    out = ByteArrayOutputStream()
    stream = GZIPOutputStream(out)
    try:
        stream.write(data, 0, len(data))
    finally:
        stream.close()
    return out.toByteArray()
