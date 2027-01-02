"""Gzip byte helpers backed by ``java.util.zip`` streams."""

from java.io import ByteArrayInputStream, ByteArrayOutputStream
from java.util.zip import CRC32, Deflater, GZIPInputStream

_ZERO_64 = (
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
)


def _alloc_buf(size: int) -> bytes:
    out = ByteArrayOutputStream()
    rem = size
    while rem >= 64:
        out.write(_ZERO_64, 0, 64)
        rem = rem - 64
    if rem > 0:
        out.write(_ZERO_64, 0, rem)
    return out.toByteArray()


def _write_le32(out: ByteArrayOutputStream, value: int) -> None:
    out.write(value & 0xFF)
    out.write((value >> 8) & 0xFF)
    out.write((value >> 16) & 0xFF)
    out.write((value >> 24) & 0xFF)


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


def compress(data: bytes, compresslevel: int = 9, mtime: int = 0) -> bytes:
    if compresslevel < 0 or compresslevel > 9:
        raise ValueError("Bad compression level")
    out = ByteArrayOutputStream()
    out.write(0x1F)
    out.write(0x8B)
    out.write(0x08)
    out.write(0x00)
    _write_le32(out, mtime)
    if compresslevel == 9:
        out.write(0x02)
    elif compresslevel <= 1:
        out.write(0x04)
    else:
        out.write(0x00)
    out.write(0xFF)

    crc = CRC32()
    crc.update(data, 0, len(data))

    deflater = Deflater(compresslevel, True)
    try:
        deflater.setInput(data, 0, len(data))
        deflater.finish()
        buf = _alloc_buf(4096)
        while not deflater.finished():
            written = deflater.deflate(buf, 0, len(buf))
            if written > 0:
                out.write(buf, 0, written)
            else:
                break
    finally:
        deflater.end()

    _write_le32(out, int(crc.getValue()))
    _write_le32(out, len(data))
    return out.toByteArray()
