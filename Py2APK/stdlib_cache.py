"""Cache Jasmin for the packaged fallback. Dex is a later, per-API step."""

from __future__ import annotations

import hashlib
import os
import sqlite3
from contextlib import closing
from functools import cache as memoize
from pathlib import Path

from Py2APK.cli_fetch_platform import cache_root
from Py2APK.compiler_j import compile_py2j, index_project_types
from Py2APK.jar_index import MEMBER_SCHEMA, JarCatalog
from Py2APK.module_resolve import stdlib_root

_STAMP_NAME = ".compiler_stamp"


@memoize
def compiler_stamp() -> str:
    """Return a hash of the compiler sources. File times do not survive ``pip``."""
    package = Path(__file__).parent
    digest = hashlib.sha256(Path(__file__).read_bytes())
    for path in sorted((package / "compiler_j").rglob("*.py")):
        digest.update(path.relative_to(package).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def stamp_matches(directory: Path, options: str = "") -> bool:
    """Return whether this compiler made all the Jasmin in ``directory``.

    ``options`` names the compile options that change the Jasmin.
    """
    stamp = directory / _STAMP_NAME
    if not stamp.is_file():
        return False
    return stamp.read_text(encoding="utf-8") == compiler_stamp() + options


def write_stamp(directory: Path, options: str = "") -> None:
    _ = (directory / _STAMP_NAME).write_text(
        compiler_stamp() + options, encoding="utf-8"
    )


def cache_directory() -> Path:
    return cache_root() / "stdlib_j"


def cached_jasmin(source: Path, cache: Path | None = None) -> Path:
    """Return the cached ``.j`` that mirrors ``source`` under the fallback tree."""
    root = stdlib_root().resolve()
    relative = source.resolve().relative_to(root)
    return (cache_directory() if cache is None else cache) / relative.with_suffix(".j")


def ensure_stdlib_jasmin(
    cache: Path | None = None,
    source_root: Path | None = None,
) -> Path:
    """Rebuild the Jasmin cache when the fallback tree or the compiler changes."""
    sources = stdlib_root() if source_root is None else source_root
    destination = cache_directory() if cache is None else cache
    if not _stale(sources, destination):
        return destination
    destination.mkdir(parents=True, exist_ok=True)
    # A build that fails leaves no stamp, so the next call builds again.
    (destination / _STAMP_NAME).unlink(missing_ok=True)
    files = sorted(path for path in sources.rglob("*.py") if path.is_file())
    database = destination / "jars.db"
    if database.exists():
        database.unlink()
    _runtime_catalog(database)
    project = index_project_types(destination / "absent", files)
    catalog = JarCatalog(database)
    try:
        for source in files:
            output = destination / source.relative_to(sources).with_suffix(".j")
            output.parent.mkdir(parents=True, exist_ok=True)
            written = compile_py2j(source, output, catalog, project)
            _ = output.with_suffix(".j.list").write_text(
                "\n".join(path.name for path in written) + "\n",
                encoding="utf-8",
            )
    finally:
        catalog.close()
    write_stamp(destination)
    os.utime(destination, None)
    return destination


def _stale(source_root: Path, cache: Path) -> bool:
    if not stamp_matches(cache):
        return True
    cache_stamp = cache.stat().st_mtime_ns
    if source_root.stat().st_mtime_ns > cache_stamp:
        return True
    return any(
        path.stat().st_mtime_ns > cache_stamp
        for path in source_root.rglob("*.py")
        if path.is_file()
    )


_STRING = "Ljava/lang/String;"
_BUILDER = "Ljava/lang/StringBuilder;"
_BIG_INTEGER = "Ljava/math/BigInteger;"
_INPUT_STREAM = "Ljava/io/InputStream;"
_OUTPUT_STREAM = "Ljava/io/OutputStream;"

_LOCALE_TYPE = "Ljava/util/Locale;"
_REGEX_PATTERN = "java/util/regex/Pattern"
_REGEX_MATCHER = "java/util/regex/Matcher"
_MATCHER = "Ljava/util/regex/Matcher;"
_BUFFER = "Ljava/lang/StringBuffer;"

_RUNTIME_REGEX_CLASSES = (
    ("java/lang/CharSequence", "java/lang/Object", 1),
    ("java/lang/String", "java/lang/Object", 0),
    ("java/lang/StringBuffer", "java/lang/Object", 0),
    (_REGEX_PATTERN, "java/lang/Object", 0),
    (_REGEX_MATCHER, "java/lang/Object", 0),
    (
        "java/util/regex/PatternSyntaxException",
        "java/lang/IllegalArgumentException",
        0,
    ),
)

# Pattern.UNICODE_CHARACTER_CLASS is not here, because it needs API 24.
_RUNTIME_REGEX_FIELDS = tuple(
    (_REGEX_PATTERN, name, "I", 1)
    for name in (
        "UNIX_LINES",
        "CASE_INSENSITIVE",
        "MULTILINE",
        "DOTALL",
        "UNICODE_CASE",
    )
)

_RUNTIME_REGEX_METHODS = (
    (_REGEX_PATTERN, "compile", _STRING + "I", "Ljava/util/regex/Pattern;", 1, "invokestatic"),
    (_REGEX_PATTERN, "quote", _STRING, _STRING, 1, "invokestatic"),
    (_REGEX_PATTERN, "matcher", "Ljava/lang/CharSequence;", _MATCHER, 0, "invokevirtual"),
    (_REGEX_PATTERN, "pattern", "", _STRING, 0, "invokevirtual"),
    (_REGEX_PATTERN, "flags", "", "I", 0, "invokevirtual"),
    (_REGEX_MATCHER, "quoteReplacement", _STRING, _STRING, 1, "invokestatic"),
    *(
        (_REGEX_MATCHER, name, params, result, 0, "invokevirtual")
        for name, params, result in (
            ("find", "", "Z"),
            ("lookingAt", "", "Z"),
            ("matches", "", "Z"),
            ("group", "", _STRING),
            ("group", "I", _STRING),
            ("groupCount", "", "I"),
            ("start", "", "I"),
            ("start", "I", "I"),
            ("end", "", "I"),
            ("end", "I", "I"),
            ("region", "II", _MATCHER),
            ("useAnchoringBounds", "Z", _MATCHER),
            ("useTransparentBounds", "Z", _MATCHER),
            ("replaceAll", _STRING, _STRING),
            ("replaceFirst", _STRING, _STRING),
            ("appendReplacement", _BUFFER + _STRING, _MATCHER),
            ("appendTail", _BUFFER, _BUFFER),
        )
    ),
    ("java/lang/StringBuffer", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/StringBuffer", "toString", "", _STRING, 0, "invokevirtual"),
    ("java/lang/Throwable", "getMessage", "", _STRING, 0, "invokevirtual"),
    ("java/lang/Integer", "parseInt", _STRING + "I", "I", 1, "invokestatic"),
    ("java/lang/Math", "min", "II", "I", 1, "invokestatic"),
    ("java/lang/Math", "max", "II", "I", 1, "invokestatic"),
    ("java/lang/String", "split", _STRING + "I", "[" + _STRING, 0, "invokevirtual"),
    ("java/lang/String", "toLowerCase", "", _STRING, 0, "invokevirtual"),
    ("java/util/ArrayList", "toArray", "[Ljava/lang/Object;", "[Ljava/lang/Object;", 0, "invokevirtual"),
)

_CONTAINER_CLASSES = (
    ("java/util/Arrays", "java/lang/Object", 0),
    ("java/lang/Boolean", "java/lang/Object", 0),
    ("java/lang/Byte", "java/lang/Number", 0),
    ("java/lang/Class", "java/lang/Object", 0),
    ("java/lang/ClassCastException", "java/lang/RuntimeException", 0),
    ("java/lang/IndexOutOfBoundsException", "java/lang/RuntimeException", 0),
    ("java/lang/Number", "java/lang/Object", 0),
    ("java/lang/StringBuilder", "java/lang/Object", 0),
    ("java/lang/reflect/Array", "java/lang/Object", 0),
    ("java/util/ArrayList", "java/lang/Object", 0),
    ("java/util/Collection", "java/lang/Object", 1),
    ("java/util/Collections", "java/lang/Object", 0),
    ("java/util/Comparator", "java/lang/Object", 1),
    ("java/util/HashSet", "java/lang/Object", 0),
    ("java/util/LinkedHashMap", "java/lang/Object", 0),
    ("java/util/List", "java/lang/Object", 1),
    ("java/util/Map", "java/lang/Object", 1),
    ("java/util/Map$Entry", "java/lang/Object", 1),
    ("java/util/Set", "java/lang/Object", 1),
)
_CONTAINER_INTERFACES = (
    ("java/lang/StringBuilder", "java/lang/CharSequence"),
    ("java/util/ArrayList", "java/util/List"),
    ("java/util/Collection", "java/lang/Iterable"),
    ("java/util/HashSet", "java/util/Set"),
    ("java/util/LinkedHashMap", "java/util/Map"),
    ("java/util/List", "java/util/Collection"),
    ("java/util/Set", "java/util/Collection"),
)
_ANY = "Ljava/lang/Object;"
_COLLECTION = "Ljava/util/Collection;"


def _rows(
    owner: str, opcode: str, members: str
) -> tuple[tuple[str, str, str, str, int, str], ...]:
    """Return the catalog rows for a list of ``name(params)result`` words."""
    static = int(opcode == "invokestatic")
    found: list[tuple[str, str, str, str, int, str]] = []
    for member in members.split():
        name, _, rest = member.partition("(")
        params, _, result = rest.partition(")")
        found.append((owner, name, params, result, static, opcode))
    return tuple(found)


_REFLECT_METHODS = (
    *_rows("java/lang/Class", "invokevirtual", f"getMethod({_STRING}[Ljava/lang/Class;)Ljava/lang/reflect/Method;"),
    *_rows("java/lang/reflect/Method", "invokevirtual", f"invoke({_ANY}[{_ANY}){_ANY}"),
    *_rows("java/lang/reflect/InvocationTargetException", "invokevirtual", "getCause()Ljava/lang/Throwable;"),
)

_ORDER_METHODS = (
    *_rows("java/util/Collections", "invokestatic", "sort(Ljava/util/List;Ljava/util/Comparator;)V"),
    *_rows("java/util/List", "invokeinterface", f"get(I){_ANY}"),
    *_rows("java/util/Map$Entry", "invokeinterface", f"getKey(){_ANY} getValue(){_ANY}"),
)

_CONTAINER_METHODS = (
    *_rows("java/util/Arrays", "invokestatic", f"copyOfRange([BII)[B copyOfRange([{_ANY}II)[{_ANY}"),
    *_rows("java/lang/Object", "invokevirtual", f"getClass()Ljava/lang/Class; equals({_ANY})Z toString(){_STRING}"),
    *_rows("java/lang/Class", "invokevirtual", f"isArray()Z getComponentType()Ljava/lang/Class; getName(){_STRING}"),
    *_rows("java/lang/reflect/Array", "invokestatic", f"getLength({_ANY})I get({_ANY}I){_ANY}"),
    *_rows("java/lang/Number", "invokevirtual", "doubleValue()D intValue()I"),
    *_rows("java/lang/Integer", "invokevirtual", "intValue()I"),
    *_rows("java/lang/Boolean", "invokevirtual", "booleanValue()Z"),
    *_rows("java/math/BigDecimal", "invokevirtual", "doubleValue()D"),
    *_rows("java/lang/IndexOutOfBoundsException", "invokespecial", f"<init>({_STRING})V"),
    *_rows("java/lang/ClassCastException", "invokespecial", f"<init>({_STRING})V"),
    *_rows("java/util/NoSuchElementException", "invokespecial", f"<init>({_STRING})V"),
    *_rows("java/io/EOFException", "invokespecial", f"<init>()V <init>({_STRING})V"),
    *_rows("java/lang/StringBuilder", "invokevirtual", "length()I"),
    *_rows("java/io/ByteArrayOutputStream", "invokevirtual", "write([BII)V"),
    *_rows(
        "java/lang/Character",
        "invokestatic",
        "isLetter(I)Z isDigit(I)Z isWhitespace(I)Z isSpaceChar(I)Z",
    ),
    *_rows(
        "java/lang/String",
        "invokevirtual",
        f"equals({_ANY})Z getBytes({_STRING})[B lastIndexOf({_STRING})I "
        f"contains(Ljava/lang/CharSequence;)Z toLowerCase({_LOCALE_TYPE}){_STRING}",
    ),
    *_rows(
        "java/lang/StringBuilder",
        "invokevirtual",
        f"append({_ANY}){_BUILDER}",
    ),
    *_rows("java/util/ArrayList", "invokespecial", f"<init>({_COLLECTION})V"),
    *_rows(
        "java/util/ArrayList",
        "invokevirtual",
        f"get(I){_ANY} remove(I){_ANY} add(I{_ANY})V indexOf({_ANY})I clear()V "
        f"addAll({_COLLECTION})Z toArray()[{_ANY}",
    ),
    *_rows("java/util/HashSet", "invokespecial", f"<init>({_COLLECTION})V"),
    *_rows(
        "java/util/HashSet",
        "invokevirtual",
        f"remove({_ANY})Z addAll({_COLLECTION})Z retainAll({_COLLECTION})Z "
        f"removeAll({_COLLECTION})Z",
    ),
    *_rows("java/util/Collection", "invokeinterface", f"size()I toArray()[{_ANY}"),
    *_rows(
        "java/util/Map",
        "invokeinterface",
        f"get({_ANY}){_ANY} put({_ANY}{_ANY}){_ANY} putAll(Ljava/util/Map;)V "
        f"containsKey({_ANY})Z remove({_ANY}){_ANY} keySet()Ljava/util/Set; size()I",
    ),
    *_rows("java/util/LinkedHashMap", "invokespecial", "<init>()V <init>(Ljava/util/Map;)V"),
    *_rows("java/util/LinkedHashMap", "invokevirtual", f"put({_ANY}{_ANY}){_ANY} putAll(Ljava/util/Map;)V"),
    *_rows("java/util/HashSet", "invokespecial", "<init>()V"),
    *_rows("java/util/HashSet", "invokevirtual", f"add({_ANY})Z size()I"),
    *_rows("java/util/Set", "invokeinterface", f"size()I contains({_ANY})Z"),
)

_TLS = "javax/net/ssl"
_NIO = "java/nio"
_NIO_CH = "java/nio/channels"
_NETWORK_CLASSES = (
    ("java/lang/ArithmeticException", "java/lang/RuntimeException", 0),
    ("java/lang/Long", "java/lang/Number", 0),
    ("java/lang/Enum", "java/lang/Object", 0),
    ("java/lang/Error", "java/lang/Throwable", 0),
    ("java/lang/LinkageError", "java/lang/Error", 0),
    ("java/lang/UnsupportedOperationException", "java/lang/RuntimeException", 0),
    ("java/io/EOFException", "java/io/IOException", 0),
    ("java/net/SocketTimeoutException", "java/io/IOException", 0),
    ("java/net/ProtocolException", "java/io/IOException", 0),
    (f"{_TLS}/SSLException", "java/io/IOException", 0),
    (f"{_TLS}/SSLHandshakeException", f"{_TLS}/SSLException", 0),
    (f"{_TLS}/SSLParameters", "java/lang/Object", 0),
    (f"{_TLS}/SSLContext", "java/lang/Object", 0),
    (f"{_TLS}/SSLEngine", "java/lang/Object", 0),
    (f"{_TLS}/SSLEngineResult", "java/lang/Object", 0),
    (f"{_TLS}/SSLEngineResult$Status", "java/lang/Enum", 0),
    (f"{_TLS}/SSLEngineResult$HandshakeStatus", "java/lang/Enum", 0),
    (f"{_TLS}/SSLSession", "java/lang/Object", 1),
    (f"{_TLS}/HttpsURLConnection", "java/net/HttpURLConnection", 0),
    (f"{_TLS}/HostnameVerifier", "java/lang/Object", 1),
    (f"{_TLS}/SSLSocket", "java/net/Socket", 0),
    (f"{_TLS}/SSLSocketFactory", "javax/net/SocketFactory", 0),
    ("javax/net/SocketFactory", "java/lang/Object", 0),
    (f"{_NIO}/Buffer", "java/lang/Object", 0),
    (f"{_NIO}/ByteBuffer", f"{_NIO}/Buffer", 0),
    (f"{_NIO_CH}/Channel", "java/io/Closeable", 1),
    (f"{_NIO_CH}/SelectableChannel", "java/lang/Object", 0),
    (f"{_NIO_CH}/SocketChannel", f"{_NIO_CH}/SelectableChannel", 0),
    (f"{_NIO_CH}/Selector", "java/lang/Object", 0),
    (f"{_NIO_CH}/SelectionKey", "java/lang/Object", 0),
    ("java/util/concurrent/ConcurrentLinkedQueue", "java/lang/Object", 0),
    ("java/util/zip/Inflater", "java/lang/Object", 0),
    ("java/util/zip/DataFormatException", "java/lang/Exception", 0),
    ("java/util/zip/CRC32", "java/lang/Object", 0),
    ("java/security/MessageDigest", "java/lang/Object", 0),
    ("java/util/Random", "java/lang/Object", 0),
    ("java/security/SecureRandom", "java/util/Random", 0),
)
_NETWORK_METHODS = (
    *_rows("java/lang/Class", "invokestatic", f"forName({_STRING})Ljava/lang/Class;"),
    *_rows(
        "java/lang/Class",
        "invokevirtual",
        f"getSimpleName(){_STRING} isInstance({_ANY})Z",
    ),
    *_rows("java/lang/Boolean", "invokestatic", "valueOf(Z)Ljava/lang/Boolean;"),
    *_rows("java/lang/Float", "invokestatic", "valueOf(F)Ljava/lang/Float;"),
    *_rows("java/lang/Long", "invokestatic", f"parseLong({_STRING})J valueOf(J)Ljava/lang/Long;"),
    *_rows("java/lang/Long", "invokevirtual", "longValue()J"),
    *_rows(
        "java/lang/String",
        "invokevirtual",
        f"charAt(I)C startsWith({_STRING}I)Z trim(){_STRING} "
        f"toLowerCase(){_STRING} toUpperCase(){_STRING}",
    ),
    *_rows("java/lang/String", "invokespecial", f"<init>([B{_STRING})V"),
    *_rows("java/lang/ArithmeticException", "invokespecial", f"<init>({_STRING})V"),
    *_rows("java/lang/Math", "invokestatic", "floor(D)D pow(DD)D"),
    *_rows("java/lang/Number", "invokevirtual", "floatValue()F longValue()J"),
    *_rows("java/lang/Double", "invokevirtual", "longValue()J"),
    *_rows("java/lang/Float", "invokevirtual", "floatValue()F"),
    *_rows("java/util/ArrayList", "invokevirtual", f"set(I{_ANY}){_ANY}"),
    *_rows("java/lang/Integer", "invokestatic", f"valueOf({_STRING})Ljava/lang/Integer;"),
    *_rows(
        "java/lang/Long",
        "invokestatic",
        f"toString(J){_STRING} toBinaryString(J){_STRING} "
        f"toOctalString(J){_STRING} toHexString(J){_STRING}",
    ),
    *_rows(
        "java/lang/String",
        "invokevirtual",
        f"compareTo({_STRING})I concat({_STRING}){_STRING}",
    ),
    *_rows(
        "java/io/ByteArrayOutputStream",
        "invokevirtual",
        "size()I reset()V write(I)V toByteArray()[B",
    ),
    *_rows("java/io/BufferedInputStream", "invokevirtual", "read()I available()I mark(I)V reset()V"),
    *_rows("java/net/Socket", "invokevirtual", "isClosed()Z"),
    *_rows(
        f"{_TLS}/SSLSocketFactory",
        "invokevirtual",
        f"createSocket(Ljava/net/Socket;{_STRING}IZ)Ljava/net/Socket;",
    ),
    *_rows(
        f"{_TLS}/SSLSocketFactory",
        "invokestatic",
        "getDefault()Ljavax/net/SocketFactory;",
    ),
    *_rows(
        f"{_TLS}/SSLSocket",
        "invokevirtual",
        f"getSSLParameters()L{_TLS}/SSLParameters; startHandshake()V "
        f"setSSLParameters(L{_TLS}/SSLParameters;)V",
    ),
    *_rows(
        f"{_TLS}/SSLParameters",
        "invokevirtual",
        f"setEndpointIdentificationAlgorithm({_STRING})V",
    ),
    *_rows(
        f"{_TLS}/SSLContext",
        "invokestatic",
        f"getDefault()L{_TLS}/SSLContext;",
    ),
    *_rows(
        f"{_TLS}/SSLContext",
        "invokevirtual",
        f"createSSLEngine({_STRING}I)L{_TLS}/SSLEngine; createSSLEngine()L{_TLS}/SSLEngine;",
    ),
    *_rows(
        f"{_TLS}/SSLEngine",
        "invokevirtual",
        f"setUseClientMode(Z)V getSSLParameters()L{_TLS}/SSLParameters; "
        f"setSSLParameters(L{_TLS}/SSLParameters;)V beginHandshake()V "
        f"getHandshakeStatus()L{_TLS}/SSLEngineResult$HandshakeStatus; "
        f"wrap(L{_NIO}/ByteBuffer;L{_NIO}/ByteBuffer;)L{_TLS}/SSLEngineResult; "
        f"unwrap(L{_NIO}/ByteBuffer;L{_NIO}/ByteBuffer;)L{_TLS}/SSLEngineResult; "
        f"getDelegatedTask()Ljava/lang/Runnable; getSession()L{_TLS}/SSLSession; "
        "closeOutbound()V closeInbound()V isOutboundDone()Z isInboundDone()Z",
    ),
    *_rows(
        f"{_TLS}/SSLEngineResult",
        "invokevirtual",
        f"getStatus()L{_TLS}/SSLEngineResult$Status; "
        f"getHandshakeStatus()L{_TLS}/SSLEngineResult$HandshakeStatus; "
        "bytesConsumed()I bytesProduced()I",
    ),
    *_rows(
        f"{_TLS}/SSLSession",
        "invokeinterface",
        f"getApplicationBufferSize()I getPacketBufferSize()I "
        f"getPeerHost(){_STRING} getPeerPort()I getProtocol(){_STRING} "
        f"getCipherSuite(){_STRING}",
    ),
    *_rows(
        f"{_TLS}/SSLHandshakeException",
        "invokespecial",
        f"<init>({_STRING})V",
    ),
    *_rows(
        f"{_TLS}/HttpsURLConnection",
        "invokestatic",
        f"getDefaultHostnameVerifier()L{_TLS}/HostnameVerifier;",
    ),
    *_rows(
        f"{_TLS}/HostnameVerifier",
        "invokeinterface",
        f"verify({_STRING}L{_TLS}/SSLSession;)Z",
    ),
    *_rows("java/lang/Enum", "invokevirtual", f"name(){_STRING}"),
    *_rows(
        f"{_NIO}/Buffer",
        "invokevirtual",
        f"flip()L{_NIO}/Buffer; clear()L{_NIO}/Buffer; position()I "
        f"position(I)L{_NIO}/Buffer; limit()I limit(I)L{_NIO}/Buffer; "
        "remaining()I hasRemaining()Z capacity()I",
    ),
    *_rows(
        f"{_NIO}/ByteBuffer",
        "invokestatic",
        f"allocate(I)L{_NIO}/ByteBuffer; wrap([B)L{_NIO}/ByteBuffer; "
        f"wrap([BII)L{_NIO}/ByteBuffer;",
    ),
    *_rows(
        f"{_NIO}/ByteBuffer",
        "invokevirtual",
        f"compact()L{_NIO}/ByteBuffer; get([B)L{_NIO}/ByteBuffer; "
        f"get([BII)L{_NIO}/ByteBuffer; put([B)L{_NIO}/ByteBuffer; "
        f"put([BII)L{_NIO}/ByteBuffer; put(L{_NIO}/ByteBuffer;)L{_NIO}/ByteBuffer; "
        "array()[B arrayOffset()I hasArray()Z",
    ),
    *_rows(
        f"{_NIO_CH}/SelectableChannel",
        "invokevirtual",
        f"configureBlocking(Z)L{_NIO_CH}/SelectableChannel; "
        f"register(L{_NIO_CH}/Selector;ILjava/lang/Object;)L{_NIO_CH}/SelectionKey; "
        f"register(L{_NIO_CH}/Selector;I)L{_NIO_CH}/SelectionKey; "
        "isOpen()Z close()V",
    ),
    *_rows(
        f"{_NIO_CH}/SocketChannel",
        "invokestatic",
        f"open()L{_NIO_CH}/SocketChannel;",
    ),
    *_rows(
        f"{_NIO_CH}/SocketChannel",
        "invokevirtual",
        f"connect(Ljava/net/SocketAddress;)Z finishConnect()Z isConnected()Z "
        f"read(L{_NIO}/ByteBuffer;)I write(L{_NIO}/ByteBuffer;)I "
        "socket()Ljava/net/Socket;",
    ),
    *_rows(
        f"{_NIO_CH}/Selector",
        "invokestatic",
        f"open()L{_NIO_CH}/Selector;",
    ),
    *_rows(
        f"{_NIO_CH}/Selector",
        "invokevirtual",
        f"select()I select(J)I selectNow()I selectedKeys()Ljava/util/Set; "
        f"keys()Ljava/util/Set; wakeup()L{_NIO_CH}/Selector; close()V isOpen()Z",
    ),
    *_rows(
        f"{_NIO_CH}/SelectionKey",
        "invokevirtual",
        f"isValid()Z readyOps()I interestOps()I "
        f"interestOps(I)L{_NIO_CH}/SelectionKey; cancel()V "
        f"attachment(){_ANY} attach({_ANY}){_ANY} "
        f"channel()L{_NIO_CH}/SelectableChannel; "
        "isReadable()Z isWritable()Z isConnectable()Z",
    ),
    *_rows(
        "java/net/InetAddress",
        "invokestatic",
        f"getAllByName({_STRING})[Ljava/net/InetAddress;",
    ),
    *_rows(
        "java/net/InetSocketAddress",
        "invokespecial",
        "<init>(Ljava/net/InetAddress;I)V",
    ),
    *_rows(
        "java/net/InetSocketAddress",
        "invokevirtual",
        "getAddress()Ljava/net/InetAddress; getPort()I",
    ),
    *_rows(
        "java/net/Socket",
        "invokevirtual",
        "setTcpNoDelay(Z)V shutdownOutput()V getLocalAddress()Ljava/net/InetAddress; "
        "getLocalPort()I getInetAddress()Ljava/net/InetAddress; getPort()I",
    ),
    *_rows(
        "java/util/concurrent/ConcurrentLinkedQueue",
        "invokespecial",
        "<init>()V",
    ),
    *_rows(
        "java/util/concurrent/ConcurrentLinkedQueue",
        "invokevirtual",
        f"add({_ANY})Z poll(){_ANY} isEmpty()Z",
    ),
    *_rows(
        "java/lang/Thread",
        "invokespecial",
        f"<init>(Ljava/lang/Runnable;{_STRING})V",
    ),
    *_rows("java/lang/Runnable", "invokeinterface", "run()V"),
    *_rows("java/lang/Thread", "invokevirtual", "start()V"),
    *_rows(
        "java/lang/System",
        "invokestatic",
        f"getProperty({_STRING}){_STRING} getenv({_STRING}){_STRING}",
    ),
    *_rows("java/util/Set", "invokeinterface", "iterator()Ljava/util/Iterator; clear()V"),
    *_rows("java/util/zip/Inflater", "invokespecial", "<init>(Z)V"),
    *_rows(
        "java/util/zip/Inflater",
        "invokevirtual",
        "setInput([BII)V inflate([BII)I needsInput()Z finished()Z end()V getRemaining()I",
    ),
    *_rows("java/util/zip/CRC32", "invokespecial", "<init>()V"),
    *_rows("java/util/zip/CRC32", "invokevirtual", "update([BII)V getValue()J"),
    *_rows(
        "java/security/MessageDigest",
        "invokestatic",
        f"getInstance({_STRING})Ljava/security/MessageDigest;",
    ),
    *_rows("java/security/MessageDigest", "invokevirtual", "digest([B)[B"),
    *_rows("java/security/SecureRandom", "invokespecial", "<init>()V"),
    *_rows("java/security/SecureRandom", "invokevirtual", "nextBytes([B)V"),
)

_RUNTIME_CLASSES = (
    ("java/lang/Object", None, 0),
    ("java/lang/AutoCloseable", "java/lang/Object", 1),
    ("java/lang/System", "java/lang/Object", 0),
    ("java/lang/Throwable", "java/lang/Object", 0),
    ("java/lang/reflect/Method", "java/lang/Object", 0),
    ("java/lang/reflect/InvocationTargetException", "java/lang/Exception", 0),
    ("java/lang/Exception", "java/lang/Throwable", 0),
    ("java/lang/RuntimeException", "java/lang/Exception", 0),
    ("java/lang/NullPointerException", "java/lang/RuntimeException", 0),
    ("java/lang/IllegalArgumentException", "java/lang/RuntimeException", 0),
    ("java/lang/Character", "java/lang/Object", 0),
    ("java/lang/Integer", "java/lang/Object", 0),
    ("java/lang/Double", "java/lang/Object", 0),
    ("java/lang/Float", "java/lang/Object", 0),
    ("java/lang/Math", "java/lang/Object", 0),
    ("java/util/Locale", "java/lang/Object", 0),
    ("java/math/BigDecimal", "java/lang/Object", 0),
    ("java/math/BigInteger", "java/lang/Object", 0),
    ("java/math/MathContext", "java/lang/Object", 0),
    ("java/math/RoundingMode", "java/lang/Object", 0),
    ("java/util/NoSuchElementException", "java/lang/RuntimeException", 0),
    ("java/io/IOException", "java/lang/Exception", 0),
    ("java/io/InputStream", "java/lang/Object", 0),
    ("java/io/BufferedInputStream", "java/io/FilterInputStream", 0),
    ("java/net/URI", "java/lang/Object", 0),
    ("java/net/URL", "java/lang/Object", 0),
    ("java/net/URLConnection", "java/lang/Object", 0),
    ("java/net/HttpURLConnection", "java/net/URLConnection", 0),
    ("java/net/Proxy", "java/lang/Object", 0),
    ("java/net/Proxy$Type", "java/lang/Enum", 0),
    ("java/net/CookiePolicy", "java/lang/Object", 1),
    ("java/net/CookieStore", "java/lang/Object", 1),
    ("java/net/CookieHandler", "java/lang/Object", 0),
    ("java/net/CookieManager", "java/net/CookieHandler", 0),
    ("java/net/SocketException", "java/io/IOException", 0),
    ("java/net/ConnectException", "java/net/SocketException", 0),
    ("java/net/UnknownHostException", "java/io/IOException", 0),
    ("java/util/HashMap", "java/lang/Object", 0),
    ("java/net/InetAddress", "java/lang/Object", 0),
    ("java/net/SocketAddress", "java/lang/Object", 0),
    ("java/net/InetSocketAddress", "java/net/SocketAddress", 0),
    ("java/net/Socket", "java/lang/Object", 0),
    ("java/io/OutputStream", "java/lang/Object", 0),
    ("java/io/ByteArrayInputStream", "java/io/InputStream", 0),
    ("java/io/ByteArrayOutputStream", "java/io/OutputStream", 0),
    ("java/io/FilterInputStream", "java/io/InputStream", 0),
    ("java/util/zip/InflaterInputStream", "java/io/FilterInputStream", 0),
    ("java/util/zip/GZIPInputStream", "java/util/zip/InflaterInputStream", 0),
    ("java/io/FilterOutputStream", "java/io/OutputStream", 0),
    ("java/io/PrintStream", "java/io/FilterOutputStream", 0),
    ("java/util/zip/DeflaterOutputStream", "java/io/FilterOutputStream", 0),
    ("java/util/zip/GZIPOutputStream", "java/util/zip/DeflaterOutputStream", 0),
    ("java/util/zip/Deflater", "java/lang/Object", 0),
    ("java/lang/Thread", "java/lang/Object", 0),
    ("java/lang/Runnable", "java/lang/Object", 1),
    ("java/util/concurrent/ThreadFactory", "java/lang/Object", 1),
    ("java/util/concurrent/Executor", "java/lang/Object", 1),
    ("java/util/concurrent/ExecutorService", "java/lang/Object", 1),
    ("java/util/concurrent/Future", "java/lang/Object", 1),
    ("java/util/concurrent/Executors", "java/lang/Object", 0),
    ("java/util/concurrent/Semaphore", "java/lang/Object", 0),
    ("java/util/concurrent/atomic/AtomicBoolean", "java/lang/Object", 0),
    *_RUNTIME_REGEX_CLASSES,
    *_CONTAINER_CLASSES,
    *_NETWORK_CLASSES,
)

_RUNTIME_INTERFACES = (
    ("java/util/concurrent/ExecutorService", "java/util/concurrent/Executor"),
    ("java/lang/String", "java/lang/CharSequence"),
    ("java/util/HashMap", "java/util/Map"),
    *_CONTAINER_INTERFACES,
)

_LOCALE = "Ljava/util/Locale;"

_BIG_DECIMAL = "Ljava/math/BigDecimal;"
_ROUNDING_MODE = "Ljava/math/RoundingMode;"

_RUNTIME_FIELDS = (
    ("java/lang/Byte", "TYPE", "Ljava/lang/Class;", 1),
    ("java/lang/System", "err", "Ljava/io/PrintStream;", 1),
    ("java/util/Locale", "ROOT", _LOCALE, 1),
    ("java/math/RoundingMode", "HALF_EVEN", _ROUNDING_MODE, 1),
    ("java/lang/Float", "POSITIVE_INFINITY", "F", 1),
    ("java/lang/Float", "NEGATIVE_INFINITY", "F", 1),
    ("java/lang/Float", "NaN", "F", 1),
    ("java/lang/Double", "POSITIVE_INFINITY", "D", 1),
    ("java/lang/Double", "NEGATIVE_INFINITY", "D", 1),
    ("java/lang/Double", "NaN", "D", 1),
    ("java/math/BigInteger", "ONE", _BIG_INTEGER, 1),
    ("java/net/Proxy$Type", "HTTP", "Ljava/net/Proxy$Type;", 1),
    ("java/net/CookiePolicy", "ACCEPT_ORIGINAL_SERVER", "Ljava/net/CookiePolicy;", 1),
    ("java/net/CookiePolicy", "ACCEPT_ALL", "Ljava/net/CookiePolicy;", 1),
    (f"{_NIO_CH}/SelectionKey", "OP_READ", "I", 1),
    (f"{_NIO_CH}/SelectionKey", "OP_WRITE", "I", 1),
    (f"{_NIO_CH}/SelectionKey", "OP_CONNECT", "I", 1),
    *_RUNTIME_REGEX_FIELDS,
)

_RUNTIME_DECIMAL_METHODS = (
    ("java/math/BigDecimal", "<init>", "D", "V", 0, "invokespecial"),
    ("java/math/BigDecimal", "setScale", "I" + _ROUNDING_MODE, _BIG_DECIMAL, 0, "invokevirtual"),
    ("java/math/BigDecimal", "round", "Ljava/math/MathContext;", _BIG_DECIMAL, 0, "invokevirtual"),
    ("java/math/BigDecimal", "toPlainString", "", _STRING, 0, "invokevirtual"),
    ("java/math/BigDecimal", "unscaledValue", "", "Ljava/math/BigInteger;", 0, "invokevirtual"),
    ("java/math/BigDecimal", "scale", "", "I", 0, "invokevirtual"),
    ("java/math/BigDecimal", "precision", "", "I", 0, "invokevirtual"),
    ("java/math/BigDecimal", "signum", "", "I", 0, "invokevirtual"),
    ("java/math/BigInteger", "toString", "", _STRING, 0, "invokevirtual"),
    *_rows("java/lang/Object", "invokevirtual", "hashCode()I"),
    *_rows("java/math/BigInteger", "invokestatic", f"valueOf(J){_BIG_INTEGER}"),
    *_rows(
        "java/math/BigInteger",
        "invokevirtual",
        f"abs(){_BIG_INTEGER} gcd({_BIG_INTEGER}){_BIG_INTEGER} longValue()J signum()I"
        f" modPow({_BIG_INTEGER}{_BIG_INTEGER}){_BIG_INTEGER} bitLength()I"
        f" multiply({_BIG_INTEGER}){_BIG_INTEGER}",
    ),
    ("java/math/MathContext", "<init>", "I" + _ROUNDING_MODE, "V", 0, "invokespecial"),
)

_RUNTIME_FORMAT_METHODS = (
    ("java/lang/IllegalArgumentException", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/lang/String", "format", _LOCALE + _STRING + "[Ljava/lang/Object;", _STRING, 1, "invokestatic"),
    ("java/lang/String", "valueOf", "D", _STRING, 1, "invokestatic"),
    ("java/lang/String", "valueOf", "F", _STRING, 1, "invokestatic"),
    ("java/lang/String", "substring", "II", _STRING, 0, "invokevirtual"),
    ("java/lang/String", "codePointAt", "I", "I", 0, "invokevirtual"),
    ("java/lang/String", "codePointCount", "II", "I", 0, "invokevirtual"),
    ("java/lang/String", "offsetByCodePoints", "II", "I", 0, "invokevirtual"),
    ("java/lang/String", "indexOf", _STRING + "I", "I", 0, "invokevirtual"),
    ("java/lang/String", "startsWith", _STRING, "Z", 0, "invokevirtual"),
    ("java/lang/String", "endsWith", _STRING, "Z", 0, "invokevirtual"),
    ("java/lang/String", "toUpperCase", _LOCALE, _STRING, 0, "invokevirtual"),
    ("java/lang/StringBuilder", "appendCodePoint", "I", _BUILDER, 0, "invokevirtual"),
    ("java/lang/Character", "charCount", "I", "I", 1, "invokestatic"),
    ("java/lang/Character", "getType", "I", "I", 1, "invokestatic"),
    ("java/lang/Integer", "toString", "I", _STRING, 1, "invokestatic"),
    ("java/lang/Integer", "parseInt", _STRING, "I", 1, "invokestatic"),
    ("java/lang/Integer", "toBinaryString", "I", _STRING, 1, "invokestatic"),
    ("java/lang/Integer", "toOctalString", "I", _STRING, 1, "invokestatic"),
    ("java/lang/Integer", "toHexString", "I", _STRING, 1, "invokestatic"),
    ("java/lang/Double", "isNaN", "D", "Z", 1, "invokestatic"),
    ("java/lang/Double", "isInfinite", "D", "Z", 1, "invokestatic"),
    ("java/lang/Double", "compare", "DD", "I", 1, "invokestatic"),
    ("java/lang/Double", "valueOf", "D", "Ljava/lang/Double;", 1, "invokestatic"),
    ("java/lang/Double", "toString", "D", _STRING, 1, "invokestatic"),
    ("java/lang/Double", "parseDouble", _STRING, "D", 1, "invokestatic"),
    ("java/lang/Double", "doubleValue", "", "D", 0, "invokevirtual"),
    ("java/lang/Double", "intValue", "", "I", 0, "invokevirtual"),
    ("java/lang/Float", "toString", "F", _STRING, 1, "invokestatic"),
    ("java/lang/Math", "abs", "D", "D", 1, "invokestatic"),
)

_RUNTIME_EXCEPTION_METHODS = (
    ("java/lang/Throwable", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/Throwable", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/lang/Exception", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/Exception", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/lang/RuntimeException", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/RuntimeException", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/io/IOException", "<init>", "", "V", 0, "invokespecial"),
    ("java/io/IOException", "<init>", _STRING, "V", 0, "invokespecial"),
)

_RUNTIME_EXTRA_METHODS = (
    ("java/lang/NullPointerException", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/util/NoSuchElementException", "<init>", "", "V", 0, "invokespecial"),
    ("java/util/concurrent/Semaphore", "<init>", "IZ", "V", 0, "invokespecial"),
    ("java/util/concurrent/Semaphore", "acquireUninterruptibly", "", "V", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "availablePermits", "", "I", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "tryAcquire", "", "Z", 0, "invokevirtual"),
    ("java/util/concurrent/atomic/AtomicBoolean", "set", "Z", "V", 0, "invokevirtual"),
    *_RUNTIME_FORMAT_METHODS,
    *_RUNTIME_DECIMAL_METHODS,
    ("java/net/URLConnection", "setConnectTimeout", "I", "V", 0, "invokevirtual"),
    ("java/net/URLConnection", "setReadTimeout", "I", "V", 0, "invokevirtual"),
    ("java/io/InputStream", "read", "[BII", "I", 0, "invokevirtual"),
    ("java/net/URI", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/net/Proxy", "<init>", "Ljava/net/Proxy$Type;Ljava/net/SocketAddress;", "V", 0, "invokespecial"),
    ("java/net/URL", "openConnection", "Ljava/net/Proxy;", "Ljava/net/URLConnection;", 0, "invokevirtual"),
    ("java/net/CookieManager", "<init>", "", "V", 0, "invokespecial"),
    ("java/net/CookieManager", "<init>", "Ljava/net/CookieStore;Ljava/net/CookiePolicy;", "V", 0, "invokespecial"),
    ("java/net/CookieManager", "get", "Ljava/net/URI;Ljava/util/Map;", "Ljava/util/Map;", 0, "invokevirtual"),
    ("java/net/CookieManager", "put", "Ljava/net/URI;Ljava/util/Map;", "V", 0, "invokevirtual"),
    ("java/util/HashMap", "<init>", "", "V", 0, "invokespecial"),
)

_RUNTIME_SOCKET_METHODS = (
    ("java/io/InputStream", "available", "", "I", 0, "invokevirtual"),
    ("java/io/OutputStream", "flush", "", "V", 0, "invokevirtual"),
    ("java/net/UnknownHostException", "<init>", "", "V", 0, "invokespecial"),
    ("java/net/UnknownHostException", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/net/InetAddress", "getByName", _STRING, "Ljava/net/InetAddress;", 1, "invokestatic"),
    ("java/net/InetAddress", "getByAddress", "[B", "Ljava/net/InetAddress;", 1, "invokestatic"),
    ("java/net/InetAddress", "getAddress", "", "[B", 0, "invokevirtual"),
    ("java/net/InetAddress", "getHostAddress", "", _STRING, 0, "invokevirtual"),
    ("java/net/InetSocketAddress", "<init>", _STRING + "I", "V", 0, "invokespecial"),
    ("java/net/Socket", "<init>", "", "V", 0, "invokespecial"),
    ("java/net/Socket", "connect", "Ljava/net/SocketAddress;", "V", 0, "invokevirtual"),
    ("java/net/Socket", "getInputStream", "", _INPUT_STREAM, 0, "invokevirtual"),
    ("java/net/Socket", "getOutputStream", "", _OUTPUT_STREAM, 0, "invokevirtual"),
    ("java/net/Socket", "setSoTimeout", "I", "V", 0, "invokevirtual"),
    ("java/net/Socket", "close", "", "V", 0, "invokevirtual"),
)


_RUNTIME_METHODS = (
    ("java/lang/String", "valueOf", "I", _STRING, 1, "invokestatic"),
    ("java/lang/String", "format", _STRING + "[Ljava/lang/Object;", _STRING, 1, "invokestatic"),
    ("java/lang/String", "length", "", "I", 0, "invokevirtual"),
    ("java/lang/String", "indexOf", _STRING, "I", 0, "invokevirtual"),
    ("java/lang/String", "replace", "Ljava/lang/CharSequence;" * 2, _STRING, 0, "invokevirtual"),
    ("java/lang/StringBuilder", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/StringBuilder", "append", _STRING, _BUILDER, 0, "invokevirtual"),
    ("java/lang/StringBuilder", "append", "I", _BUILDER, 0, "invokevirtual"),
    ("java/lang/StringBuilder", "toString", "", _STRING, 0, "invokevirtual"),
    ("java/lang/Integer", "valueOf", "I", "Ljava/lang/Integer;", 1, "invokestatic"),
    ("java/lang/Math", "abs", "I", "I", 1, "invokestatic"),
    ("java/lang/System", "currentTimeMillis", "", "J", 1, "invokestatic"),
    ("java/io/PrintStream", "println", "Ljava/lang/Object;", "V", 0, "invokevirtual"),
    ("java/io/PrintStream", "println", _STRING, "V", 0, "invokevirtual"),
    ("java/io/PrintStream", "flush", "", "V", 0, "invokevirtual"),
    ("java/lang/Thread", "sleep", "J", "V", 1, "invokestatic"),
    ("java/util/ArrayList", "<init>", "", "V", 0, "invokespecial"),
    ("java/util/ArrayList", "add", "Ljava/lang/Object;", "Z", 0, "invokevirtual"),
    ("java/util/ArrayList", "size", "", "I", 0, "invokevirtual"),
    ("java/lang/AutoCloseable", "close", "", "V", 0, "invokeinterface"),
    ("java/io/InputStream", "read", "", "I", 0, "invokevirtual"),
    ("java/io/InputStream", "close", "", "V", 0, "invokevirtual"),
    ("java/io/ByteArrayInputStream", "<init>", "[B", "V", 0, "invokespecial"),
    ("java/io/OutputStream", "write", "I", "V", 0, "invokevirtual"),
    ("java/io/OutputStream", "write", "[BII", "V", 0, "invokevirtual"),
    ("java/io/OutputStream", "close", "", "V", 0, "invokevirtual"),
    ("java/io/ByteArrayOutputStream", "<init>", "", "V", 0, "invokespecial"),
    ("java/io/ByteArrayOutputStream", "write", "I", "V", 0, "invokevirtual"),
    ("java/io/ByteArrayOutputStream", "toByteArray", "", "[B", 0, "invokevirtual"),
    ("java/util/zip/GZIPInputStream", "<init>", _INPUT_STREAM, "V", 0, "invokespecial"),
    ("java/util/zip/GZIPInputStream", "close", "", "V", 0, "invokevirtual"),
    ("java/util/zip/GZIPOutputStream", "<init>", _OUTPUT_STREAM, "V", 0, "invokespecial"),
    ("java/util/zip/GZIPOutputStream", "write", "[BII", "V", 0, "invokevirtual"),
    ("java/util/zip/GZIPOutputStream", "close", "", "V", 0, "invokevirtual"),
    ("java/util/zip/Deflater", "<init>", "IZ", "V", 0, "invokespecial"),
    ("java/util/zip/Deflater", "setInput", "[BII", "V", 0, "invokevirtual"),
    ("java/util/zip/Deflater", "finish", "", "V", 0, "invokevirtual"),
    ("java/util/zip/Deflater", "finished", "", "Z", 0, "invokevirtual"),
    ("java/util/zip/Deflater", "deflate", "[BII", "I", 0, "invokevirtual"),
    ("java/util/zip/Deflater", "end", "", "V", 0, "invokevirtual"),
    *_RUNTIME_EXCEPTION_METHODS,
    ("java/io/BufferedInputStream", "<init>", _INPUT_STREAM, "V", 0, "invokespecial"),
    ("java/net/SocketTimeoutException", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/net/URL", "<init>", _STRING, "V", 0, "invokespecial"),
    ("java/net/URL", "<init>", "Ljava/net/URL;" + _STRING, "V", 0, "invokespecial"),
    ("java/net/URL", "openConnection", "", "Ljava/net/URLConnection;", 0, "invokevirtual"),
    ("java/net/URL", "toString", "", _STRING, 0, "invokevirtual"),
    ("java/net/URLConnection", "connect", "", "V", 0, "invokevirtual"),
    ("java/net/URLConnection", "setDoOutput", "Z", "V", 0, "invokevirtual"),
    ("java/net/URLConnection", "getOutputStream", "", _OUTPUT_STREAM, 0, "invokevirtual"),
    ("java/net/URLConnection", "getHeaderFieldKey", "I", _STRING, 0, "invokevirtual"),
    ("java/net/URLConnection", "getHeaderField", "I", _STRING, 0, "invokevirtual"),
    ("java/net/URLConnection", "getHeaderField", _STRING, _STRING, 0, "invokevirtual"),
    ("java/net/URLConnection", "getInputStream", "", _INPUT_STREAM, 0, "invokevirtual"),
    ("java/net/URLConnection", "setRequestProperty", _STRING + _STRING, "V", 0, "invokevirtual"),
    ("java/net/URLConnection", "getURL", "", "Ljava/net/URL;", 0, "invokevirtual"),
    ("java/net/HttpURLConnection", "setRequestMethod", _STRING, "V", 0, "invokevirtual"),
    ("java/net/HttpURLConnection", "setInstanceFollowRedirects", "Z", "V", 0, "invokevirtual"),
    ("java/net/HttpURLConnection", "setFixedLengthStreamingMode", "I", "V", 0, "invokevirtual"),
    ("java/net/HttpURLConnection", "getErrorStream", "", _INPUT_STREAM, 0, "invokevirtual"),
    ("java/net/HttpURLConnection", "getResponseMessage", "", _STRING, 0, "invokevirtual"),
    ("java/net/HttpURLConnection", "getResponseCode", "", "I", 0, "invokevirtual"),
    ("java/net/HttpURLConnection", "disconnect", "", "V", 0, "invokevirtual"),
    *_RUNTIME_SOCKET_METHODS,
    ("java/lang/Object", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/Thread", "<init>", "Ljava/lang/Runnable;", "V", 0, "invokespecial"),
    ("java/lang/Thread", "setDaemon", "Z", "V", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "<init>", "I", "V", 0, "invokespecial"),
    ("java/util/concurrent/Semaphore", "acquire", "", "V", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "release", "", "V", 0, "invokevirtual"),
    ("java/util/concurrent/atomic/AtomicBoolean", "<init>", "Z", "V", 0, "invokespecial"),
    ("java/util/concurrent/atomic/AtomicBoolean", "compareAndSet", "ZZ", "Z", 0, "invokevirtual"),
    ("java/util/concurrent/atomic/AtomicBoolean", "get", "", "Z", 0, "invokevirtual"),
    *_RUNTIME_EXTRA_METHODS,
    *_RUNTIME_REGEX_METHODS,
    *_CONTAINER_METHODS,
    *_ORDER_METHODS,
    *_REFLECT_METHODS,
    *_NETWORK_METHODS,
    ("java/util/concurrent/Executors", "newCachedThreadPool", "Ljava/util/concurrent/ThreadFactory;", "Ljava/util/concurrent/ExecutorService;", 1, "invokestatic"),
    ("java/util/concurrent/Executor", "execute", "Ljava/lang/Runnable;", "V", 0, "invokeinterface"),
    ("java/util/concurrent/ThreadFactory", "newThread", "Ljava/lang/Runnable;", "Ljava/lang/Thread;", 0, "invokeinterface"),
    ("java/util/concurrent/Future", "get", "", "Ljava/lang/Object;", 0, "invokeinterface"),
)


def _runtime_catalog(database: Path) -> None:
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript(MEMBER_SCHEMA)
        _ = connection.executemany(
            "INSERT INTO classes (internal, super_internal, is_interface) VALUES (?, ?, ?)",
            _RUNTIME_CLASSES,
        )
        _ = connection.executemany(
            "INSERT INTO class_interfaces (owner, interface) VALUES (?, ?)",
            _RUNTIME_INTERFACES,
        )
        _ = connection.executemany(
            "INSERT INTO methods (owner, name, params, result, is_static, opcode) VALUES (?, ?, ?, ?, ?, ?)",
            _RUNTIME_METHODS,
        )
        _ = connection.executemany(
            "INSERT INTO fields (owner, name, descriptor, is_static) VALUES (?, ?, ?, ?)",
            _RUNTIME_FIELDS,
        )
        connection.commit()
