"""TLS for ``asyncio`` streams, over ``javax.net.ssl``."""

from __future__ import annotations

from typing import cast

from java.net import Socket
from javax.net.ssl import (
    SSLContext as JavaSSLContext,
)
from javax.net.ssl import (
    SSLEngine,
    SSLSocket,
    SSLSocketFactory,
)
from py2apk import slot_get, slot_lock, slot_set


def _default_ssl_context() -> JavaSSLContext:
    found = slot_get("ssl.default_ctx")
    if found is not None:
        return cast(JavaSSLContext, found)
    guard = slot_lock("ssl.default_ctx")
    guard.acquireUninterruptibly()
    try:
        found = slot_get("ssl.default_ctx")
        if found is None:
            ctx = JavaSSLContext.getDefault()
            slot_set("ssl.default_ctx", ctx)
            return ctx
        return cast(JavaSSLContext, found)
    finally:
        guard.release()


class SSLContext:
    """A client context. It checks the certificate and the host name."""

    _java_ctx: JavaSSLContext | None

    def __init__(self, java_ctx: JavaSSLContext | None = None) -> None:
        self._java_ctx = java_ctx

    def _context(self) -> JavaSSLContext:
        if self._java_ctx is not None:
            return self._java_ctx
        return _default_ssl_context()

    def create_engine(self, host: str, port: int) -> SSLEngine:
        """Create a client-mode ``SSLEngine`` with SNI for ``host`` and ``port``."""
        engine = self._context().createSSLEngine(host, port)
        engine.setUseClientMode(True)
        return engine

    def secured(self, raw: Socket, host: str, port: int) -> Socket:
        """Return a TLS socket on ``raw`` after a correct handshake."""
        factory = cast(SSLSocketFactory, SSLSocketFactory.getDefault())
        made = cast(SSLSocket, factory.createSocket(raw, host, port, True))
        parameters = made.getSSLParameters()
        # Without this line Java accepts the certificate of any host.
        parameters.setEndpointIdentificationAlgorithm("HTTPS")
        made.setSSLParameters(parameters)
        made.startHandshake()
        return made


def create_default_context() -> SSLContext:
    return SSLContext()
