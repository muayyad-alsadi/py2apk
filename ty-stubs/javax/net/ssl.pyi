from typing import overload

from java.io import IOException
from java.net import Socket

class SSLException(IOException):
    @overload
    def __init__(self) -> None: ...
    @overload
    def __init__(self, message: str) -> None: ...


class SSLParameters:
    def setEndpointIdentificationAlgorithm(self, name: str) -> None: ...


class SSLSocket(Socket):
    def getSSLParameters(self) -> SSLParameters: ...
    def setSSLParameters(self, parameters: SSLParameters) -> None: ...
    def startHandshake(self) -> None: ...


class SSLSocketFactory:
    @staticmethod
    def getDefault() -> object: ...
    def createSocket(
        self, raw: Socket, host: str, port: int, close: bool
    ) -> Socket: ...
