from collections.abc import Callable
from typing import overload

from java.lang import Object, Runnable, Thread

class Executor:
    def execute(self, task: Runnable) -> None: ...


class ExecutorService(Executor):
    pass


class ThreadFactory:
    def newThread(self, task: Runnable) -> Thread: ...


class Executors:
    @staticmethod
    def newCachedThreadPool(factory: ThreadFactory) -> ExecutorService: ...


class Future:
    def get(self) -> Object: ...


class FutureTask(Future, Runnable):
    @overload
    def __init__(self, task: Callable[[], Object]) -> None: ...
    @overload
    def __init__(self, task: Runnable, result: Object) -> None: ...
    def run(self) -> None: ...
    def get(self) -> Object: ...


class Semaphore:
    def __init__(self, permits: int) -> None: ...
    def acquire(self) -> None: ...
    def acquireUninterruptibly(self) -> None: ...
    def release(self) -> None: ...
