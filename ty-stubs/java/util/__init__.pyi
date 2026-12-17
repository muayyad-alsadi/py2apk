from typing import ClassVar

from java.lang import Object, RuntimeException

class NoSuchElementException(RuntimeException): ...


class Locale(Object):
    ROOT: ClassVar[Locale]
