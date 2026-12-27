"""Context helpers from ``contextlib``.

``@contextmanager`` is a marker. The compiler rewrites one ``yield`` into
``__enter__`` and ``__exit__``. ``suppress`` is a marker that ``with`` reads.
``nullcontext`` supports both ``with`` and ``async with``.
"""

from java.lang import AutoCloseable, Object, Throwable
from java.lang.reflect import (
    InvocationTargetException,  # ty: ignore[missing-module-member]
)
from py2apk import Promise


class contextmanager:
    pass


class suppress:
    pass


class closing:
    thing: AutoCloseable

    def __init__(self, thing: AutoCloseable) -> None:
        self.thing = thing

    def __enter__(self) -> AutoCloseable:
        return self.thing

    def __exit__(self, exc_type: Throwable, exc_value: Throwable, traceback: Throwable) -> bool:
        self.thing.close()
        return False


class aclosing:
    thing: Object

    def __init__(self, thing: Object) -> None:
        self.thing = thing

    async def __aenter__(self) -> Object:
        return self.thing

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        method = self.thing.getClass().getMethod("aclose", None)  # ty: ignore[missing-attribute]
        try:
            result = method.invoke(self.thing, None)
        except InvocationTargetException as error:
            cause = error.getCause()
            if cause is not None:
                raise cause  # noqa: B904
            raise
        if not isinstance(result, Promise):
            return
        pending: Promise[Object] = result  # ty: ignore[invalid-type-form]
        await pending


class nullcontext:
    value: Object

    def __init__(self, value: Object) -> None:
        self.value = value

    def __enter__(self) -> Object:
        return self.value

    def __exit__(self, exc_type: Throwable, exc_value: Throwable, traceback: Throwable) -> bool:
        return False

    async def __aenter__(self) -> Object:
        return self.value

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        return
