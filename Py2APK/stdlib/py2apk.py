"""Helpers the compiler calls. This is not a CPython module.

``slice_start`` and ``slice_stop`` are ``slice.indices``. ``present`` is
``0`` when the bound was missing. ``chr`` is a stub: the compiler replaces
that method with the one-character ``String`` sequence. ``Error`` is the
throwable ``raise`` builds. ``cause`` starts null. ``raise Error() from other``
is the only writer.
"""

from collections.abc import Iterator
from typing import cast

from java.lang import (
    Exception,  # noqa: A004
    NullPointerException,
    Object,
    Runnable,
    StringBuilder,
    Throwable,
)
from java.util import NoSuchElementException
from java.util.concurrent import ExecutorService, Semaphore
from java.util.concurrent.atomic import AtomicBoolean


class Error(Exception):
    cause: Exception


class Promise:
    value: Object
    error: Throwable
    sem: Semaphore
    settled: AtomicBoolean
    published: AtomicBoolean

    def __init__(self) -> None:
        self.value = cast(Object, None)
        self.error = cast(Throwable, None)
        self.sem = Semaphore(0)
        self.settled = AtomicBoolean(False)
        self.published = AtomicBoolean(False)

    def _claim(self) -> bool:
        return self.settled.compareAndSet(False, True)

    def _publish(self) -> None:
        self.published.set(True)
        self.sem.release()

    def complete(self, value: Object) -> None:
        if not self._claim():
            return
        self.value = value
        self._publish()

    def fail(self, error: Throwable) -> None:
        if error is None:
            raise NullPointerException(
                "Promise.fail requires a non-null Throwable"
            )
        if not self._claim():
            return
        self.error = error
        self._publish()

    def get(self) -> Object:
        self.sem.acquireUninterruptibly()
        self.sem.release()
        if self.error is not None:
            raise self.error
        return self.value

    def is_done(self) -> bool:
        return self.published.get()


class _AnextDefaultTask(Runnable):
    source: Promise
    default: Object
    target: Promise

    def __init__(self, source: Promise, default: Object, target: Promise) -> None:
        self.source = source
        self.default = default
        self.target = target

    def run(self) -> None:
        try:
            value = self.source.get()
        except NoSuchElementException:
            self.target.complete(self.default)
            return
        except Throwable as error:
            self.target.fail(error)
            return
        self.target.complete(value)


def slice_start(length: int, bound: int, step: int, present: int) -> int:
    if present == 0:
        if step < 0:
            return length - 1
        return 0
    return _adjust(length, bound, step)


def slice_stop(length: int, bound: int, step: int, present: int) -> int:
    if present == 0:
        if step < 0:
            return -1
        return length
    return _adjust(length, bound, step)


def _adjust(length: int, bound: int, step: int) -> int:
    if bound < 0:
        bound = bound + length
    if bound < 0:
        if step < 0:
            return -1
        return 0
    if bound >= length:
        if step < 0:
            return length - 1
        return length
    return bound


def chr(code: int) -> str:
    return ""


def str_join(sep: str, parts: list[str]) -> str:
    built = StringBuilder()
    index = 0
    size = len(parts)
    while index < size:
        if index > 0:
            built.append(sep)
        built.append(parts[index])
        index = index + 1
    return built.toString()


def resolved(value: Object) -> Promise:
    promise = Promise()
    promise.complete(value)
    return promise


def rejected(error: Throwable) -> Promise:
    promise = Promise()
    promise.fail(error)
    return promise


def executor() -> ExecutorService:
    return cast(ExecutorService, None)


def submit(task: Runnable) -> None:
    executor().execute(task)


def anext_default(source: Promise, value: Object) -> Promise:
    result = Promise()
    submit(_AnextDefaultTask(source, value, result))
    return result


def range(start: int, stop: int, step: int) -> Iterator[int]:
    value = start
    if step > 0:
        while value < stop:
            yield value
            value = value + step
    if step < 0:
        while value > stop:
            yield value
            value = value + step
