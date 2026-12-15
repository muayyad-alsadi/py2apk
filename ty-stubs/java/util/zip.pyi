from java.io import InputStream, OutputStream

class GZIPInputStream(InputStream):
    def __init__(self, source: InputStream) -> None: ...

class GZIPOutputStream(OutputStream):
    def __init__(self, target: OutputStream) -> None: ...
