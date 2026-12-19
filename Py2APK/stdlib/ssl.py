"""TLS for ``asyncio`` streams, over ``javax.net.ssl``."""

from __future__ import annotations

from typing import cast

from java.net import Socket
from javax.net.ssl import SSLSocket, SSLSocketFactory


class SSLContext:
    """A client context. It checks the certificate and the host name."""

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
