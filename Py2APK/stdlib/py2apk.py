"""Helpers the compiler calls. This is not a CPython module.

``slice_start`` and ``slice_stop`` are ``slice.indices``. ``present`` is
``0`` when the bound was missing. ``chr`` is a stub: the compiler replaces
that method with the one-character ``String`` sequence. ``next_or``,
``truth``, ``floor_div``, and ``floor_mod`` are stubs too: the compiler
writes the methods of ``compiler_j/runtime.py``. ``Error`` is the
throwable ``raise`` builds. ``cause`` starts null. ``raise Error() from other``
is the only writer.
"""

from collections.abc import Callable, Iterator
from typing import cast

from java.io import ByteArrayOutputStream
from java.lang import (
    ArithmeticException,
    AutoCloseable,
    Boolean,
    Byte,
    Character,
    ClassCastException,
    Double,
    Exception,  # noqa: A004
    Float,
    IllegalArgumentException,
    IndexOutOfBoundsException,
    Integer,
    Long,
    Math,
    NullPointerException,
    Number,
    Object,
    Runnable,
    String,
    StringBuilder,
    System,
    Throwable,
)
from java.lang.reflect import (
    Array,
    InvocationTargetException,  # ty: ignore[missing-module-member]
)
from java.math import BigDecimal, BigInteger, MathContext, RoundingMode
from java.util import (
    ArrayList,
    Collection,
    Collections,  # ty: ignore[missing-module-member]
    Comparator,  # ty: ignore[missing-module-member]
    HashSet,
    LinkedHashMap,
    List,
    Locale,
    Map,
    NoSuchElementException,
    Set,
)
from java.util.concurrent import ExecutorService, Semaphore
from java.util.concurrent.atomic import AtomicBoolean

double = float
long = int


class Error(Exception):
    cause: Exception


class GeneratorExit(Throwable):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class GeneratorClosed(Throwable):
    def __init__(self) -> None:
        super().__init__()


def _tuple_items_text(items: tuple[Object, ...]) -> str:
    built = StringBuilder()
    index = 0
    while index < len(items):
        if built.length() > 0:
            built.append(", ")
        built.append(represent(items[index]))
        index = index + 1
    return built.toString()


def _keyerror_message(args: tuple[Object, ...]) -> str:
    count = len(args)
    if count == 0:
        return ""
    if count == 1:
        return represent(args[0])
    return "(" + _tuple_items_text(args) + ")"


class LookupError(Exception):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class KeyError(LookupError):
    args: tuple[Object, ...]

    def __init__(self, *args: Object) -> None:
        super().__init__(_keyerror_message(args))
        self.args = args

    def __repr__(self) -> str:
        name = cast(Object, self).getClass().getSimpleName()
        count = len(self.args)
        if count == 0:
            return name + "()"
        if count == 1:
            return name + "(" + represent(self.args[0]) + ")"
        return name + "(" + _tuple_items_text(self.args) + ")"


class FrozenSet(HashSet):
    """A Python ``frozenset``. The compiler rejects the methods that change it."""

    def __init__(self, items: Collection) -> None:
        super().__init__(items)


def frozen(items: Collection) -> HashSet:
    """Return ``frozenset(items)``."""
    if isinstance(items, FrozenSet):
        return items
    return FrozenSet(items if isinstance(items, HashSet) else align_set(HashSet(), items))


def is_set(value: Object) -> bool:
    """Return ``isinstance(value, set)``. A ``frozenset`` is not a ``set``."""
    if isinstance(value, FrozenSet):
        return False
    return isinstance(value, Set)


class Tuple(Map.Entry):
    """A Python tuple that is an ``object``, a dict key, or an item.

    The compiler keeps each other tuple as a Java array. ``items`` is that
    array. A ``Tuple`` is a ``Map.Entry`` too, so it can take the place of an
    item of ``d.items()``.
    """

    def __init__(self, items: Object) -> None:
        self.items = items

    def getKey(self) -> Object:
        return as_array(self.items)[0]

    def getValue(self) -> Object:
        return as_array(self.items)[1]

    def setValue(self, _value: Object) -> Object:
        raise ClassCastException("a tuple does not support item assignment")

    def __eq__(self, other: object) -> bool:
        return same(self, other)

    def __hash__(self) -> int:
        return hash_of(self)

    def __str__(self) -> str:
        return represent(self)


def tuple_of(value: Object) -> Tuple | None:
    """Return the ``Tuple`` of an array, or of an item of ``d.items()``."""
    if value is None:
        return None
    if isinstance(value, Tuple):
        return value
    return Tuple(as_array(value) if isinstance(value, Map.Entry) else value)


def bare(value: Object) -> Object:
    """Return the array of a tuple. Another value does not change."""
    if isinstance(value, Tuple):
        return value.items
    return as_array(value) if isinstance(value, Map.Entry) else value


def is_tuple(value: Object) -> bool:
    return isinstance(value, Map.Entry)


def is_list(value: Object) -> bool:
    if isinstance(value, List):
        return True
    return is_array(value) and not is_tuple(value) and not _is_bytes(value)


def as_list(value: Object) -> List:
    """Return a list as a Java ``List``. The items of an array are copied."""
    return cast(List, value if isinstance(value, Collection) else _items(value))


def hash_of(value: Object) -> int:
    """Return one hash for two values that are equal in Python."""
    if value is None:
        return 0
    if isinstance(value, Boolean):
        return 1 if value.booleanValue() else 0
    if isinstance(value, Number):
        near = value.floatValue()
        form: Object = near
        whole = cast(Number, form).intValue()
        return whole if near == whole else form.hashCode()
    if isinstance(value, FrozenSet):
        total = 0
        for item in value.toArray():
            total += hash_of(item)
        return total
    if is_tuple(value) or _is_bytes(value):
        found = 1
        for item in as_array(value):
            found = found * 31 + hash_of(item)
        return found
    if is_array(value) or isinstance(value, Collection | Map):
        raise ClassCastException("unhashable type: " + represent(value))
    return value.hashCode()


class CancelledError(Throwable):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class InvalidStateError(Exception):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class ExceptionGroup(Exception):
    message: str
    exceptions: list[Throwable]

    def __init__(self, message: str, exceptions: list[Throwable]) -> None:
        super().__init__(message)
        self.message = message
        self.exceptions = exceptions


class _DoneCallbackTask(Runnable):
    callback: Callable[[Object], None]
    promise: Object

    def __init__(self, callback: Callable[[Object], None], promise: Object) -> None:
        self.callback = callback
        self.promise = promise

    def run(self) -> None:
        self.callback(self.promise)




class Promise(Runnable):
    value: Object
    error: Throwable
    sem: Semaphore
    settled: AtomicBoolean
    published: AtomicBoolean
    task: Runnable
    started: AtomicBoolean
    detached: AtomicBoolean
    observed: AtomicBoolean
    reported: AtomicBoolean
    ready: AtomicBoolean
    is_coroutine: bool
    inline: bool
    driven: bool
    cancelled_flag: AtomicBoolean
    cancel_sent: bool
    cancel_owner: Object
    outside_cancel: bool
    wait_lock: Semaphore
    waiters: ArrayList
    waiting_on: "Promise"
    caller: "Promise"
    cancel_hook: Runnable

    def __init__(self) -> None:
        self.value = cast(Object, None)
        self.error = cast(Throwable, None)
        self.sem = Semaphore(0)
        self.settled = AtomicBoolean(False)
        self.published = AtomicBoolean(False)
        self.task = cast(Runnable, None)
        self.started = AtomicBoolean(False)
        self.ready = AtomicBoolean(False)
        self.is_coroutine = False
        self.inline = False
        self.driven = False
        self.detached = AtomicBoolean(False)
        self.observed = AtomicBoolean(False)
        self.reported = AtomicBoolean(False)
        self.cancelled_flag = AtomicBoolean(False)
        self.cancel_sent = False
        self.cancel_owner = cast(Object, None)
        self.outside_cancel = False
        self.wait_lock = Semaphore(1)
        self.waiters = cast(ArrayList, None)
        self.waiting_on = cast(Promise, None)
        self.caller = cast(Promise, None)
        self.cancel_hook = cast(Runnable, None)

    def mark_coroutine(self) -> None:
        self.is_coroutine = True

    def start_inline(self) -> None:
        self.inline = True
        self.started.set(True)
        self.ready.set(False)

    def schedule_self(self) -> None:
        self.ready.set(True)
        executor().execute(self)

    def claim_step(self) -> bool:
        """Take the one turn to run. A stale copy in the queue gets ``False``."""
        if not self.ready.compareAndSet(True, False):
            return False
        self.started.set(True)
        return True

    def schedule(self, task: Runnable) -> None:
        self.task = task
        self.ready.set(True)
        executor().execute(self)

    def run(self) -> None:
        if not self.claim_step():
            return
        work = self.task
        self.task = cast(Runnable, None)
        if work is not None:
            run_task(work)

    def detach(self) -> None:
        self.detached.set(True)
        if (
            self.is_done()
            and self.error is not None
            and not self.observed.get()
            and self.reported.compareAndSet(False, True)
        ):
            report_error(self.error)

    def _claim(self) -> bool:
        return self.settled.compareAndSet(False, True)

    def _publish(self) -> None:
        """Show the result. Each waiter goes to the queue, never on this stack."""
        to_run = cast(ArrayList, None)
        self.wait_lock.acquireUninterruptibly()
        try:
            self.published.set(True)
            to_run = self.waiters
            self.waiters = cast(ArrayList, None)
            self.waiting_on = cast(Promise, None)
            self.cancel_hook = cast(Runnable, None)
        finally:
            self.wait_lock.release()
        self.sem.release()
        if to_run is not None:
            ex = executor()
            i = 0
            n = to_run.size()
            while i < n:
                waiter = cast(Runnable, to_run.get(i))
                if isinstance(waiter, Promise):
                    waiter.ready.set(True)
                ex.execute(waiter)
                i = i + 1
        pool_signal()

    def then(self, waiter: Runnable) -> bool:
        self.observed.set(True)
        if self.published.get():
            return False
        self.wait_lock.acquireUninterruptibly()
        try:
            if self.published.get():
                return False
            if self.waiters is None:
                self.waiters = ArrayList()
            self.waiters.add(waiter)
            return True
        finally:
            self.wait_lock.release()

    def _joined(self) -> bool:
        """Tell if CPython runs this in the task of its waiter, not in its own."""
        return self.inline or (self.driven and not self.is_coroutine)

    def _was_cancelled(self) -> bool:
        return self.settled.get() and isinstance(self.error, CancelledError)

    def _take_from_callers(self) -> bool:
        """Take a pending cancel of the tasks that run this one inline."""
        node: Promise = self
        while node.inline and node.caller is not None:
            node = node.caller
            if node.cancelled_flag.compareAndSet(True, False):
                return True
        return False

    def set_waiting(self, inner: "Promise") -> None:
        """Record the wait. A pending cancel goes to ``inner`` at once."""
        if inner is None:
            return
        pending = not inner._joined() and self._take_from_callers()
        self.wait_lock.acquireUninterruptibly()
        try:
            self.waiting_on = inner
            self.driven = True
            if self.cancelled_flag.compareAndSet(True, False):
                pending = True
            if self._was_cancelled():
                pending = True
            self.cancel_sent = pending
        finally:
            self.wait_lock.release()
        if pending and not inner.cancel():
            self.cancelled_flag.set(True)

    def set_cancel_hook(self, hook: Runnable) -> None:
        """Set the code that ``cancel`` runs on its own thread. It must not block."""
        self.wait_lock.acquireUninterruptibly()
        cancelled_now = False
        try:
            cancelled_now = self._was_cancelled()
            if not cancelled_now and not self.published.get():
                self.cancel_hook = hook
        finally:
            self.wait_lock.release()
        if cancelled_now and hook is not None:
            run_task(hook)

    def try_claim_value(self, value: Object) -> bool:
        if not self._claim():
            return False
        self.value = value
        return True

    def finish_publish(self) -> None:
        self._publish()

    def try_complete(self, value: Object) -> bool:
        if not self._claim():
            return False
        self.value = value
        self._publish()
        return True

    def try_fail(self, error: Throwable) -> bool:
        if error is None:
            raise NullPointerException(
                "Promise.try_fail requires a non-null Throwable"
            )
        if not self._claim():
            return False
        self.error = error
        self._publish()
        return True

    def add_done_callback(self, callback: Callable[[Object], None]) -> None:
        task = _DoneCallbackTask(callback, self)
        if not self.then(task):
            submit(task)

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
        if not self.observed.get() and not isinstance(error, CancelledError):
            if self.detached.get():
                if self.reported.compareAndSet(False, True):
                    report_error(error)
            else:
                watch_error(self, error, self.observed, self.reported)

    def cancel(self) -> bool:
        """Cancel the innermost wait. If there is none, the next wait raises."""
        return self._cancel(cast(Object, None))

    def cancel_from(self, owner: Object) -> bool:
        """Do ``cancel()``, and record ``owner`` as the sender."""
        return self._cancel(owner)

    def cancelled_by(self, owner: Object) -> bool:
        """Tell if ``owner`` sent the last cancel. An outside cancel wins."""
        self.wait_lock.acquireUninterruptibly()
        try:
            return owner is not None and self.cancel_owner is owner
        finally:
            self.wait_lock.release()

    def retract_cancel(self, owner: Object) -> bool:
        """Drop a cancel of ``owner`` that is not delivered yet."""
        self.wait_lock.acquireUninterruptibly()
        try:
            if owner is None or self.cancel_owner is not owner:
                return False
            return self.cancelled_flag.compareAndSet(True, False)
        finally:
            self.wait_lock.release()

    def forget_delivered_cancel(self) -> None:
        """Let a new owner count again. A cancel before its block is not its own."""
        self.wait_lock.acquireUninterruptibly()
        try:
            if not self.cancelled_flag.get():
                self.outside_cancel = False
        finally:
            self.wait_lock.release()

    def _note_cancel(self, owner: Object) -> None:
        """Record the sender. The caller holds ``wait_lock``."""
        if owner is None:
            self.outside_cancel = True
            self.cancel_owner = cast(Object, None)
        elif not self.outside_cancel:
            self.cancel_owner = owner

    def _cancel(self, owner: Object) -> bool:
        inner = cast(Promise, None)
        self.wait_lock.acquireUninterruptibly()
        try:
            if self.published.get():
                return False
            self._note_cancel(owner)
            inner = self.waiting_on
            self.cancel_sent = inner is not None
        finally:
            self.wait_lock.release()
        if not self._runs_own_code():
            return self._cancel_now()
        # No lock is held here: ``inner`` takes its own lock.
        while inner is None or not inner.cancel():
            seen = inner
            self.wait_lock.acquireUninterruptibly()
            try:
                if self.published.get():
                    return False
                inner = self.waiting_on
                if inner is None or inner is seen:
                    self.cancelled_flag.set(True)
                    return True
                self.cancel_sent = True
            finally:
                self.wait_lock.release()
        return True

    def _runs_own_code(self) -> bool:
        """Tell if code that has started must end this promise.

        A task that has not started gives its only turn to this thread, so
        its body never runs.
        """
        if self.driven:
            return True
        if not self.is_coroutine:
            return False
        if self.started.get() or not self.ready.compareAndSet(True, False):
            return True
        if not self.started.get():
            return False
        # It started and paused after the first check. Give the turn back.
        self.schedule_self()
        return True

    def _cancel_now(self) -> bool:
        if not self._claim():
            return False
        if self.task is None:
            self.ready.set(False)
        self.error = CancelledError()
        hook = cast(Runnable, None)
        self.wait_lock.acquireUninterruptibly()
        try:
            hook = self.cancel_hook
            self.cancel_hook = cast(Runnable, None)
        finally:
            self.wait_lock.release()
        self._publish()
        if hook is not None:
            run_task(hook)
        return True

    def cancelled(self) -> bool:
        return self.published.get() and isinstance(self.error, CancelledError)

    def done(self) -> bool:
        return self.published.get()

    def result(self) -> Object:
        if not self.published.get():
            raise InvalidStateError("Result is not set.")
        return self.value_or_throw()

    def exception(self) -> Throwable:
        if not self.published.get():
            raise InvalidStateError("Exception is not set.")
        if isinstance(self.error, CancelledError):
            raise self.error
        return self.error

    def value_or_throw(self) -> Object:
        self.observed.set(True)
        if self.error is not None:
            raise self.error
        return self.value

    def resume_wait(self, wait: "Promise") -> Object:
        """Return or raise the result of ``wait``, or deliver a pending cancel.

        When ``wait`` is a part of this same task (``_joined``), its value can
        be a lock that nobody else can hand back. So a pending cancel then
        stays for the next wait, as in CPython, where no cancel can come
        between the two.
        """
        sent = False
        self.wait_lock.acquireUninterruptibly()
        try:
            self.waiting_on = cast(Promise, None)
            sent = self.cancel_sent
            self.cancel_sent = False
        finally:
            self.wait_lock.release()
        joined = wait._joined()
        if (joined or sent) and wait.cancelled_flag.compareAndSet(True, False):
            self._keep_cancel(sent)
        if joined:
            return wait.value_or_throw()
        if (
            self.cancelled_flag.compareAndSet(True, False)
            or self._take_from_callers()
        ):
            wait.observed.set(True)
            if isinstance(wait.error, CancelledError):
                raise wait.error
            raise CancelledError()
        return wait.value_or_throw()

    def _keep_cancel(self, sent: bool) -> None:
        """Take over a cancel that the wait got but did not deliver."""
        self.wait_lock.acquireUninterruptibly()
        try:
            if not sent:
                self._note_cancel(cast(Object, None))
            self.cancelled_flag.set(True)
        finally:
            self.wait_lock.release()

    def _waits_for(self) -> "Promise":
        self.wait_lock.acquireUninterruptibly()
        try:
            return self.waiting_on
        finally:
            self.wait_lock.release()

    def _run_ready_wait(self) -> bool:
        """Run one step of the first task in the chain of waits that is ready.

        The limit stops a chain that waits for itself.
        """
        node: Promise = self
        depth = 0
        while node is not None and depth < 64:
            if node.ready.get():
                node.run()
                return True
            node = node._waits_for()
            depth = depth + 1
        return False

    def _help_until_done(self) -> None:
        """Wait on a pool thread, and run what the result can depend on.

        First the tasks that this promise waits for. A task of the queue runs
        here only when each pool thread waits in this loop, because this
        ``get`` cannot return before that task ends.
        """
        caller = swap_current_task(cast(Promise, None))
        pool_watch(1)
        try:
            while not self.is_done():
                epoch = pool_epoch()
                if not self._run_ready_wait() and not self.is_done():
                    _run_helped(pool_take(epoch))
        finally:
            pool_watch(-1)
            _ = swap_current_task(caller)

    def get(self) -> Object:
        self.observed.set(True)
        if not self.is_done():
            if is_pool_thread():
                self._help_until_done()
            else:
                check_not_ui_thread()
        self.sem.acquireUninterruptibly()
        self.sem.release()
        if self.error is not None:
            raise self.error
        return self.value

    def is_done(self) -> bool:
        return self.published.get()

    def __await__(self) -> "Promise":
        return self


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
            value = self.source.value_or_throw()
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


def next_or(_source: Iterator[Object], default: Object) -> Object:
    return default


def truth(value: Object) -> bool:
    return value is not None


def floor_div(left: int, _right: int) -> int:
    return left


def floor_mod(left: int, _right: int) -> int:
    return left


def list_first(items: ArrayList, index: int) -> Object:
    if items.size() == 0:
        raise IllegalArgumentException("iterable argument is empty")
    return items.get(index)


def list_pop(items: ArrayList, index: int) -> Object:
    if items.size() == 0:
        raise IndexOutOfBoundsException("pop from empty list")
    at = index + items.size() if index < 0 else index
    return items.remove(at)


def pop(owner: Object) -> Object:
    """Return ``owner.pop()`` for a value that has no type at compile time."""
    if isinstance(owner, ArrayList):
        return list_pop(owner, -1)
    if isinstance(owner, HashSet):
        return set_pop(owner)
    raise ClassCastException("pop() needs a list or a set here")


def pop_key(owner: Object, key: Object) -> Object:
    """Return ``owner.pop(key)`` for a value that has no type at compile time."""
    if isinstance(owner, Map):
        return dict_pop(owner, find_key(owner, key))
    if isinstance(owner, ArrayList) and _is_whole(_whole(key)):
        return list_pop(owner, to_int(key))
    raise ClassCastException("pop(key) needs a dict, or a list and an int")


def pop_or(owner: Object, key: Object, default: Object) -> Object:
    """Return ``owner.pop(key, default)`` for a value that has no type."""
    if not isinstance(owner, Map):
        raise ClassCastException("pop(key, default) needs a dict")
    return dict_take(owner, find_key(owner, key), default)


def list_insert(items: ArrayList, index: int, value: Object) -> None:
    size = items.size()
    at = index + size if index < 0 else index
    if at < 0:
        at = 0
    if at > size:
        at = size
    items.add(at, value)


def list_slice_assign(
    items: ArrayList,
    start: int,
    has_start: int,
    stop: int,
    has_stop: int,
    values: Collection,
) -> None:
    copy = ArrayList(values)
    length = items.size()
    lo = slice_start(length, start, 1, has_start)
    hi = slice_stop(length, stop, 1, has_stop)
    if hi < lo:
        hi = lo
    tail = ArrayList()
    index = hi
    while index < length:
        tail.add(items.get(index))
        index = index + 1
    while items.size() > lo:
        items.remove(items.size() - 1)
    items.addAll(copy)
    items.addAll(tail)


def list_slice_assign_step(
    items: ArrayList,
    start: int,
    has_start: int,
    stop: int,
    has_stop: int,
    step: int,
    values: Collection,
) -> None:
    if step == 0:
        raise IllegalArgumentException("slice step cannot be zero")
    if step == 1:
        list_slice_assign(items, start, has_start, stop, has_stop, values)
        return
    copy = ArrayList(values)
    length = items.size()
    lo = slice_start(length, start, step, has_start)
    hi = slice_stop(length, stop, step, has_stop)
    expected = range_len(lo, hi, step)
    if copy.size() != expected:
        raise IllegalArgumentException(
            "attempt to assign sequence of size "
            + str(copy.size())
            + " to extended slice of size "
            + str(expected)
        )
    idx = lo
    pos = 0
    while pos < expected:
        items.set(idx, copy.get(pos))
        idx = idx + step
        pos = pos + 1


def list_slice_delete_step(
    items: ArrayList,
    start: int,
    has_start: int,
    stop: int,
    has_stop: int,
    step: int,
) -> None:
    if step == 0:
        raise IllegalArgumentException("slice step cannot be zero")
    if step == 1:
        list_slice_assign(items, start, has_start, stop, has_stop, ArrayList())
        return
    length = items.size()
    lo = slice_start(length, start, step, has_start)
    hi = slice_stop(length, stop, step, has_stop)
    count = range_len(lo, hi, step)
    if count == 0:
        return
    if step > 0:
        idx = lo + (count - 1) * step
        pos = count - 1
        while pos >= 0:
            items.remove(idx)
            idx = idx - step
            pos = pos - 1
        return
    idx = lo
    pos = 0
    while pos < count:
        items.remove(idx)
        idx = idx + step
        pos = pos + 1


def list_index(items: ArrayList, value: Object) -> int:
    found = 0
    while found < items.size():
        if same(items.get(found), value):
            return found
        found += 1
    raise IllegalArgumentException(represent(value) + " is not in list")


def list_remove(items: ArrayList, value: Object) -> None:
    items.remove(list_index(items, value))


def list_count(items: ArrayList, value: Object) -> int:
    count = 0
    index = 0
    while index < items.size():
        if same(items.get(index), value):
            count += 1
        index += 1
    return count


def list_copy(items: ArrayList) -> ArrayList:
    return ArrayList(items)


def list_assign(items: ArrayList, other: ArrayList) -> None:
    items.clear()
    items.addAll(other)


def list_concat(left: ArrayList, right: ArrayList) -> ArrayList:
    joined = ArrayList(left)
    joined.addAll(right)
    return joined


def list_repeat(items: ArrayList, count: int) -> ArrayList:
    joined = ArrayList()
    while count > 0:
        joined.addAll(items)
        count -= 1
    return joined


def list_irepeat(items: ArrayList, count: int) -> None:
    if count <= 0:
        items.clear()
        return
    if count == 1:
        return
    chunk = ArrayList(items)
    while count > 1:
        items.addAll(chunk)
        count -= 1


def set_remove(items: HashSet, value: Object) -> None:
    if not items.remove(value):
        raise KeyError(value)


def set_pop(items: HashSet) -> Object:
    """Remove the first item that the ``Iterator`` gives, and return it."""
    for found in items:
        items.remove(found)
        return found
    raise KeyError("pop from an empty set")


def set_copy(items: HashSet) -> HashSet:
    return HashSet(items)


def set_union(left: Set, right: Collection) -> HashSet:
    made = HashSet(left)
    made.addAll(right)
    return made


def set_both(left: Set, right: Collection) -> HashSet:
    made = HashSet(left)
    made.retainAll(HashSet(right))
    return made


def set_minus(left: Set, right: Collection) -> HashSet:
    made = HashSet(left)
    for value in right:
        made.remove(value)
    return made


def set_either(left: Set, right: Collection) -> HashSet:
    made = HashSet(right)
    for value in left:
        if not made.remove(value):
            made.add(value)
    return made


def set_xor_update(left: HashSet, right: Collection) -> None:
    if left is right:
        left.removeAll(HashSet(left))
        return
    other = HashSet(right)
    only_right = HashSet(other)
    only_right.removeAll(left)
    left.removeAll(other)
    left.addAll(only_right)


def set_issubset(left: HashSet, right: Collection) -> bool:
    missing = HashSet(left)
    missing.removeAll(right)
    return missing.size() == 0


def set_isdisjoint(left: Set, right: Collection) -> bool:
    return not any(left.contains(value) for value in right)


def isdisjoint(owner: Object, items: Object) -> bool:
    """Return ``owner.isdisjoint(items)`` for a value that has no type."""
    if not isinstance(owner, Set):
        raise ClassCastException("isdisjoint() needs a set")
    held = _hashed(owner)
    return set_isdisjoint(held, align_set(held, _items(items)))


def _hashed(items: Collection) -> HashSet:
    """Return ``items`` as a Python set. An item of ``d.items()`` is a tuple."""
    return items if isinstance(items, HashSet) else align_set(HashSet(), items)


def _holds(left: Object, right: Object, sign: int) -> bool:
    """Return ``left < right``. The ``sign`` is 0 for <, 1 for <=, 2 for >, 3 for >=."""
    found = _method_order(left, right, sign)
    if found != 3:
        return found == 1
    placed = order(left, right) if sign < 2 else order(right, left)
    return placed < 0 or (placed == 0 and sign % 2 == 1)


def set_le(a: Object, b: Object) -> bool:
    """Return ``a <= b`` for two values that have an order. They can be sets."""
    return _holds(a, b, 1)


def set_lt(a: Object, b: Object) -> bool:
    return _holds(a, b, 0)


def set_ge(a: Object, b: Object) -> bool:
    return _holds(a, b, 3)


def set_gt(a: Object, b: Object) -> bool:
    return _holds(a, b, 2)


def order_with(_left: Object, _right: Object, _sign: int) -> int:
    return 3


def _method_order(left: Object, right: Object, sign: int) -> int:
    """Return 1 or 0 for ``left < right``, with the methods of the two classes.

    ``sign`` is 0 for ``<``, 1 for ``<=``, 2 for ``>``, and 3 for ``>=``. The
    result is 3 when neither class has an order method.
    """
    found = order_with(left, right, sign)
    if found < 2:
        return found
    other = order_with(right, left, (sign + 2) % 4)
    if other < 2:
        return other
    if found == 3 and other == 3:
        return 3
    raise _no_order(left, right)


def _no_order(left: Object, right: Object) -> ClassCastException:
    return ClassCastException(
        "an order needs two numbers, two str, two sets, or two sequences, not "
        + represent(left)
        + " and "
        + represent(right)
    )


def _set_order(a: Set, b: Set) -> int:
    """Return the order of two sets, or 2 when neither holds the other one."""
    if a.size() < b.size():
        return -1 if _has_all(b, a) else 2
    if not _has_all(a, b):
        return 2
    return 0 if a.size() == b.size() else 1


def _has_all(items: Set, wanted: Set) -> bool:
    held = _hashed(items)
    return all(held.contains(find_key(held, value)) for value in wanted.toArray())


def find_key(owner: Object, key: Object) -> Object:
    """Return the form of the number ``key`` that a dict or a set holds.

    Java gives ``1`` and ``1.0`` different hashes. The result is ``key`` when
    ``owner`` does not hold the number, or when ``key`` is not a number. An
    item of ``d.items()`` becomes a tuple.
    """
    if not _is_number(key):
        return tuple_of(key) if isinstance(key, Map.Entry) else key
    keys = owner.keySet() if isinstance(owner, Map) else cast(Set, owner)
    if keys.contains(key):
        return key
    for form in _number_forms(_whole(key)).toArray():
        if keys.contains(form) and _number_order(form, key) == 0:
            return form
    return key


def _number_forms(number: Object) -> ArrayList:
    """Return each Java number that can be equal to ``number``."""
    found = ArrayList()
    value = cast(Number, number)
    near = value.doubleValue()
    whole = value.longValue()
    if -2147483648 <= whole <= 2147483647:
        found.add(value.intValue())
    found.add(whole)
    found.add(near)
    found.add(value.floatValue())
    if isinstance(number, Float):
        found.add(wide(number))
    if whole == 0:
        found.add(False)
        found.add(double(-0.0))
        found.add(-0.0)
    if whole == 1:
        found.add(True)
    return found


def align_set(owner: Object, items: Collection) -> HashSet:
    """Return ``items`` as a set. A number has the form that ``owner`` holds."""
    made = HashSet()
    for value in items.toArray():
        made.add(find_key(made, find_key(owner, value)))
    return made


def align_dict(owner: Object, items: Map) -> LinkedHashMap:
    """Return ``items`` with the form of each number key that ``owner`` holds."""
    made = LinkedHashMap()
    for key in items.keySet().toArray():
        made.put(find_key(made, find_key(owner, key)), items.get(key))
    return made


def dict_item(items: Map, key: Object) -> Object:
    if not items.containsKey(key):
        raise KeyError(key)
    return items.get(key)


def dict_get(items: Map, key: Object, default: Object) -> Object:
    return items.get(key) if items.containsKey(key) else default


def dict_pop(items: Map, key: Object) -> Object:
    value = dict_item(items, key)
    items.remove(key)
    return value


def dict_popitem(items: Map) -> list[Object]:
    """Remove the last pair, and return ``[key, value]``.

    Java 21 has ``lastEntry()``, but older ones do not. So this walks the keys.
    """
    if items.size() == 0:
        raise KeyError("popitem(): dictionary is empty")
    last: Object | None = None
    for key in items:
        last = key
    value = items.get(last)
    items.remove(last)
    return [last, value]


def dict_take(items: Map, key: Object, default: Object) -> Object:
    return dict_pop(items, key) if items.containsKey(key) else default


def dict_setdefault(items: Map, key: Object, default: Object) -> Object:
    if not items.containsKey(key):
        items.put(key, default)
    return items.get(key)


def dict_copy(items: Map) -> LinkedHashMap:
    return LinkedHashMap(items)


def as_array(value: Object) -> list[Object]:
    """Return the items that a loop over an untyped value gives."""
    if isinstance(value, Collection):
        return value.toArray()
    if isinstance(value, Map):
        return value.keySet().toArray()
    if isinstance(value, Map.Entry) and not isinstance(value, Tuple):
        return [value.getKey(), value.getValue()]
    made = ArrayList()
    if isinstance(value, String):
        for mark in value:
            made.add(mark)
        return made.toArray()
    items = bare(value)
    if not is_array(items):
        raise ClassCastException("this value is not iterable")
    index = 0
    while index < Array.getLength(items):
        made.add(Array.get(items, index))
        index += 1
    return made.toArray()


def is_array(value: Object) -> bool:
    """Return whether ``value`` is a list, a tuple, or bytes, and no ``List``."""
    if value is None:
        return False
    return isinstance(value, Tuple) or value.getClass().isArray()


def item(value: Object, key: Object) -> Object:
    """Return ``value[key]`` for a value that has no type at compile time."""
    if isinstance(value, Map):
        return dict_item(value, find_key(value, key))
    if not isinstance(key, Integer):
        raise ClassCastException("list indices must be integers")
    items = as_array(value)
    return items[key.intValue()]


def wide(value: Object) -> double:
    """Return an untyped number with the digits that Python shows."""
    if isinstance(value, Float):
        return fmt_f2d(value.floatValue())
    if isinstance(value, Number):
        return value.doubleValue()
    raise ClassCastException("a number is needed, not " + represent(value))


def _is_ascii_digit(cp: int) -> bool:
    return cp >= 48 and cp <= 57


def _strip_float_spaces(text: str) -> str:
    j_text = cast(String, text)
    start = 0
    end = j_text.length()
    while start < end:
        cp = j_text.codePointAt(start)
        if not Character.isWhitespace(cp) and not Character.isSpaceChar(cp):
            break
        start = start + Character.charCount(cp)
    while end > start:
        prev = end - 1
        cp = j_text.codePointAt(prev)
        if not Character.isWhitespace(cp) and not Character.isSpaceChar(cp):
            break
        end = prev
    return j_text.substring(start, end)


def _clean_float_digits(j_body: String, pos: int, end: int, out: StringBuilder) -> int:
    count = 0
    prev_under = False
    while pos < end:
        cp = j_body.codePointAt(pos)
        if _is_ascii_digit(cp):
            out.appendCodePoint(cp)
            count = count + 1
            prev_under = False
            pos = pos + 1
        elif cp == 95:
            if count == 0 or prev_under:
                return -1
            prev_under = True
            pos = pos + 1
        else:
            break
    if prev_under:
        return -1
    return pos


def _bad_float_error(text: str) -> IllegalArgumentException:
    return IllegalArgumentException(
        "could not convert string to float: " + fmt_repr_str(text, False)
    )


def _scan_float_fraction(
    j_body: String, idx: int, b_len: int, out: StringBuilder
) -> int:
    if idx >= b_len or j_body.codePointAt(idx) != 46:
        return idx
    out.append(".")
    return _clean_float_digits(j_body, idx + 1, b_len, out)


def _scan_float_exponent(
    j_body: String, idx: int, b_len: int, out: StringBuilder
) -> int:
    if idx >= b_len:
        return idx
    ch = j_body.codePointAt(idx)
    if ch != 101 and ch != 69:
        return -1
    out.append("e")
    idx = idx + 1
    if idx < b_len:
        sc = j_body.codePointAt(idx)
        if sc == 43 or sc == 45:
            out.appendCodePoint(sc)
            idx = idx + 1
    exp_start = out.length()
    idx = _clean_float_digits(j_body, idx, b_len, out)
    if idx != b_len or out.length() == exp_start:
        return -1
    return idx


def _scan_float_number(body: str, neg: bool) -> str:
    out = StringBuilder()
    if neg:
        out.append("-")
    j_body = cast(String, body)
    b_len = j_body.length()
    before = out.length()
    idx = _clean_float_digits(j_body, 0, b_len, out)
    if idx < 0:
        return ""
    has_digits = out.length() > before
    before_frac = out.length()
    idx = _scan_float_fraction(j_body, idx, b_len, out)
    if idx < 0:
        return ""
    if out.length() > before_frac + 1:
        has_digits = True
    if not has_digits:
        return ""
    idx = _scan_float_exponent(j_body, idx, b_len, out)
    if idx < 0:
        return ""
    return out.toString()


def parse_float(text: str) -> double:
    """Parse a Python float string, including inf, nan, and underscores."""
    if text is None:
        raise ClassCastException("float() argument must be a string or a real number")
    trimmed = _strip_float_spaces(text)
    if len(trimmed) == 0:
        raise _bad_float_error(text)
    j_trim = cast(String, trimmed)
    first = j_trim.codePointAt(0)
    neg = first == 45
    pos = 1 if (neg or first == 43) else 0
    body = j_trim.substring(pos, j_trim.length())
    lower = cast(String, body).toLowerCase(Locale.ROOT)
    if lower == "inf" or lower == "infinity":
        return Double.NEGATIVE_INFINITY if neg else Double.POSITIVE_INFINITY
    if lower == "nan":
        return Double.NaN
    cleaned = _scan_float_number(body, neg)
    if len(cleaned) == 0:
        raise _bad_float_error(text)
    return Double.parseDouble(cleaned)


def double_to_int(value: double) -> int:
    if Double.isNaN(value):
        raise IllegalArgumentException("cannot convert float NaN to integer")
    if Double.isInfinite(value):
        raise ArithmeticException("cannot convert float infinity to integer")
    return Double.valueOf(value).intValue()


def double_mod(a: double, b: double) -> double:
    if b == 0.0:
        raise ArithmeticException("float modulo")
    if Double.isNaN(a) or Double.isNaN(b) or Double.isInfinite(a):
        return Double.NaN
    if Double.isInfinite(b):
        if a == 0.0:
            return double(0.0) if b > 0.0 else double(0.0) / double(-1.0)
        if (a < 0.0) != (b < 0.0):
            return b
        return a
    q = Math.floor(a / b)
    r = a - q * b
    if r == 0.0:
        return double(0.0) if b > 0.0 else double(0.0) / double(-1.0)
    if (b > 0.0 and r < 0.0) or (b < 0.0 and r > 0.0):
        r = r + b
    if (b > 0.0 and r >= b) or (b < 0.0 and r <= b):
        r = r - b
    return r


def double_floordiv(a: double, b: double) -> double:
    if b == 0.0:
        raise ArithmeticException("float floor division by zero")
    if Double.isNaN(a) or Double.isNaN(b) or Double.isInfinite(a):
        return Double.NaN
    if Double.isInfinite(b):
        if a == 0.0:
            return a / b
        if (a < 0.0) != (b < 0.0):
            return double(-1.0)
        return double(0.0)
    return Math.floor(a / b)


def to_double(value: Object) -> double:
    """Return ``float(value)``."""
    if isinstance(value, String):
        return parse_float(value)
    return wide(_whole(value))


def to_int(value: Object) -> int:
    """Return ``int(value)``."""
    if isinstance(value, String):
        return Integer.parseInt(value.trim())
    return fmt_float_to_int(wide(_whole(value)))


def int_base(text: str, base: int) -> int:
    """Return ``int(text, base)``."""
    return Integer.parseInt(text.trim(), base)


def _whole(value: Object) -> Object:
    """Return 1 or 0 for a bool, and any other value as it is."""
    if isinstance(value, Boolean):
        return 1 if value.booleanValue() else 0
    return value


def order(left: Object, right: Object) -> int:
    """Return -1, 0, or 1 for ``left`` and ``right``, or 2 when they have no order.

    NaN has no order, and two sets can have none. So test only ``< 0`` or
    ``<= 0``, and change the sides for ``>`` and ``>=``.
    """
    if isinstance(left, String) and isinstance(right, String):
        return text_order(left, right)
    if _is_number(left) and _is_number(right):
        return _number_order(left, right)
    if isinstance(left, Set) and isinstance(right, Set):
        return _set_order(left, right)
    if _is_sequence(left) and _is_sequence(right):
        return _sequence_order(left, right, False)
    found = _method_order(left, right, 0)
    if found == 3:
        raise _no_order(left, right)
    return -1 if found == 1 else 1


def sort_order(left: Object, right: Object) -> int:
    """Return the order that ``sorted`` uses. Each pair has one.

    Java stops with an error when the order of a sort is not consistent. So NaN
    is after each number, and two sets have the order of their sizes.
    """
    if _is_number(left) and _is_number(right):
        return _number_sort_order(left, right)
    if _is_sequence(left) and _is_sequence(right):
        return _sequence_order(left, right, True)
    if isinstance(left, Set) and isinstance(right, Set):
        return left.size() - right.size()
    found = order(left, right)
    if found != 1 or isinstance(left, String):
        return found
    return 1 if order(right, left) < 0 else 0


def real_sort_order(left: double, right: double) -> int:
    """Return the order of two real numbers, with NaN last."""
    found = _real_order(left, right)
    if found != 2:
        return found
    if Double.isNaN(left):
        return 0 if Double.isNaN(right) else 1
    return -1


def _number_sort_order(left: Object, right: Object) -> int:
    a = _whole(left)
    b = _whole(right)
    if isinstance(a, Float) != isinstance(b, Float):
        # The digits that Python shows keep the order of a mixed list consistent.
        a = wide(a) if isinstance(a, Float) else a
        b = wide(b) if isinstance(b, Float) else b
    found = _plain_order(a, b)
    if found != 2:
        return found
    return real_sort_order(
        cast(Number, a).doubleValue(), cast(Number, b).doubleValue()
    )


class _SortOrder(Comparator):
    def compare(self, left: Object, right: Object) -> int:
        return sort_order(left, right)


def sort_items(items: ArrayList) -> None:
    """Sort ``items`` in place. Equal items keep their places."""
    Collections.sort(items, _SortOrder())


def text_order(left: String, right: String) -> int:
    """Return -1, 0, or 1. Python compares the code points of two ``str``.

    Java compares UTF-16 units, so an emoji comes before ``"\\uFFFF"`` there.
    """
    first = left.length()
    second = right.length()
    index = 0
    while index < first and index < second:
        found = _int_order(left.codePointAt(index), right.codePointAt(index))
        if found != 0:
            return found
        index += 1
    return _int_order(first, second)


def _int_order(left: int, right: int) -> int:
    if left == right:
        return 0
    return -1 if left < right else 1


def _sequence_order(left: Object, right: Object, total: bool) -> int:
    """Return the order of the first two items that are not equal.

    ``total`` selects the order of ``sorted``.
    """
    raw = _is_bytes(left)
    if raw != _is_bytes(right) or is_tuple(left) != is_tuple(right):
        raise _no_order(left, right)
    left = bare(left)
    right = bare(right)
    first = size(left)
    second = size(right)
    index = 0
    while index < first and index < second:
        a = _item_at(left, index)
        b = _item_at(right, index)
        index += 1
        if same(a, b):
            continue
        if raw:
            return _int_order(to_int(a) & 255, to_int(b) & 255)
        found = sort_order(a, b) if total else order(a, b)
        if found != 0:
            return found
    return _int_order(first, second)


def _item_at(items: Object, index: int) -> Object:
    return items.get(index) if isinstance(items, List) else Array.get(items, index)


def _is_number(value: Object) -> bool:
    return isinstance(value, Number | Boolean)


def _is_whole(value: Object) -> bool:
    return isinstance(value, Integer | Long | Byte)


def _number_order(left: Object, right: Object) -> int:
    """Return -1, 0, or 1 for the exact values, or 2 when one of them is NaN."""
    a = _whole(left)
    b = _whole(right)
    if not isinstance(a, Number):
        raise ClassCastException("a number is needed, not " + represent(a))
    if not isinstance(b, Number):
        raise ClassCastException("a number is needed, not " + represent(b))
    found = _plain_order(a, b)
    if isinstance(a, Float) and _is_near(a, b):
        return 0 if _plain_order(wide(a), b) == 0 else found
    if isinstance(b, Float) and _is_near(b, a):
        return 0 if _plain_order(a, wide(b)) == 0 else found
    return found


def _is_near(value: Float, other: Number) -> bool:
    """Return whether ``other`` can have the digits that ``value`` shows.

    ``0.1`` is one number in Python, but not as a ``Float`` and a ``Double``.
    """
    return not isinstance(other, Float) and other.floatValue() == value.floatValue()


def _plain_order(left: Object, right: Object) -> int:
    a = cast(Number, left)
    b = cast(Number, right)
    if not _is_whole(left):
        if _is_whole(right):
            return real_order(a.doubleValue(), b.longValue())
        return _real_order(a.doubleValue(), b.doubleValue())
    if not _is_whole(right):
        return whole_order(a.longValue(), b.doubleValue())
    first = a.longValue()
    second = b.longValue()
    if first == second:
        return 0
    return -1 if first < second else 1


def _real_order(left: double, right: double) -> int:
    if left < right:
        return -1
    if left > right:
        return 1
    return 0 if left == right else 2


def whole_order(left: long, right: double) -> int:
    """Return -1, 0, or 1 for ``left`` and ``right``, or 2 when ``right`` is NaN.

    A ``double`` cannot hold each ``long``, so ``left`` never becomes one.
    """
    if Double.isNaN(right):
        return 2
    if right >= 9223372036854775808.0:
        return -1
    if right < -9223372036854775808.0:
        return 1
    whole = Double.valueOf(right).longValue()
    if left < whole:
        return -1
    if left > whole:
        return 1
    return _real_order(double(whole), right)


def real_order(left: double, right: long) -> int:
    """Return -1, 0, or 1 for ``left`` and ``right``, or 2 when ``left`` is NaN."""
    found = whole_order(right, left)
    return found if found == 2 else -found


def _operate_maps(left: Object, right: Object, name: str) -> Object:
    if name != "|" or not isinstance(left, Map) or not isinstance(right, Map):
        raise _no_operator(name)
    merged = LinkedHashMap(left)
    merged.putAll(align_dict(left, right))
    return merged


def _no_operator(name: str) -> ClassCastException:
    return ClassCastException("unsupported operand type(s) for " + name)


def _items(value: Object) -> Collection:
    """Return the items that a loop over ``value`` gives."""
    if isinstance(value, Collection):
        return value
    made = ArrayList()
    for found in as_array(value):
        made.add(found)
    return made


def _operate_sets(left: Object, right: Object, name: str) -> Object:
    """Use a set operator. The result is a ``frozenset`` if ``left`` is one."""
    found = _operate_two_sets(left, right, name)
    return frozen(found) if isinstance(left, FrozenSet) else found


def _operate_two_sets(left: Object, right: Object, name: str) -> HashSet:
    """Use a set operator. ``d.keys()`` accepts any items on the other side.

    A Python set is a ``HashSet``, and ``d.keys()`` is another Java ``Set``.
    """
    if (isinstance(left, HashSet) and not isinstance(right, Set)) or (
        isinstance(right, HashSet) and not isinstance(left, Set)
    ):
        raise _no_operator(name)
    first = _hashed(_items(left))
    second = align_set(first, _items(right))
    if name == "|":
        return set_union(first, second)
    if name == "&":
        return set_both(first, second)
    if name == "-":
        return set_minus(first, second)
    if name == "^":
        return set_either(first, second)
    raise _no_operator(name)


def _operate_bits(left: Object, right: Object, name: str) -> Object:
    first = _whole(left)
    second = _whole(right)
    if not _is_whole(first) or not _is_whole(second):
        raise _no_operator(name)
    a = cast(Number, first).longValue()
    b = cast(Number, second).longValue()
    found = a ^ b
    if name == "|":
        found = a | b
    elif name == "&":
        found = a & b
    if isinstance(left, Boolean) and isinstance(right, Boolean):
        return found != 0
    return _small(found)


def _operate_container(left: Object, right: Object, name: str) -> Object | None:
    if isinstance(left, Set) or isinstance(right, Set):
        return _operate_sets(left, right, name)
    if isinstance(left, Map) or isinstance(right, Map):
        return _operate_maps(left, right, name)
    if name == "|" or name == "&" or name == "^":
        return _operate_bits(left, right, name)
    if _is_number(left) and _is_number(right):
        return None
    if isinstance(left, String):
        return _operate_text(left, right, name)
    if name == "+" and _is_sequence(left):
        return _sequence_sum(left, right)
    if name == "*" and (_is_sequence(right) or isinstance(right, String)):
        return _repeated(right, left)
    return _repeated(left, right) if name == "*" else None


def _sequence_sum(left: Object, right: Object) -> Object:
    """Return ``left + right`` for two lists, two tuples, or two ``bytes``."""
    alike = is_tuple(left) == is_tuple(right) and _is_bytes(left) == _is_bytes(right)
    if not alike or not _is_sequence(right):
        raise _no_operator("+")
    if _is_bytes(left):
        return bytes_concat(cast(bytes, left), cast(bytes, right))
    joined = ArrayList(_items(left))
    joined.addAll(_items(right))
    return tuple_of(joined.toArray()) if is_tuple(left) else joined


def _repeated(value: Object, count: Object) -> Object:
    """Return ``value * count`` for a ``str``, a list, a tuple, or ``bytes``."""
    times = _whole(count)
    if not _is_whole(times) or _is_number(value):
        raise _no_operator("*")
    number = to_int(times)
    if isinstance(value, String):
        return str_repeat(value, number)
    if not _is_sequence(value):
        raise _no_operator("*")
    if _is_bytes(value):
        made = b""
        while number > 0:
            made = bytes_concat(made, cast(bytes, value))
            number -= 1
        return made
    found = list_repeat(ArrayList(_items(value)), number)
    return tuple_of(found.toArray()) if is_tuple(value) else found


def _operate_text(left: String, right: Object, name: str) -> Object | None:
    if name == "*":
        return _repeated(left, right)
    if name != "+":
        return None
    if not isinstance(right, String):
        raise ClassCastException("can only concatenate str to str")
    return left.concat(right)


def operate(left: Object, right: Object, name: str) -> Object:
    """Return ``left name right`` for values that have no type at compile time."""
    special = _operate_container(left, right, name)
    if special is not None:
        return special
    left = _whole(left)
    right = _whole(right)
    if name == "**":
        return _operate_power(left, right)
    real = isinstance(left, float) or isinstance(right, float)
    if real or name == "/":
        return _operate_real(wide(left), wide(right), name)
    if not isinstance(left, Number) or not isinstance(right, Number):
        raise ClassCastException("arithmetic needs two numbers")
    return _operate_whole(left.longValue(), right.longValue(), name)


def _operate_power(left: Object, right: Object) -> Object:
    if _is_whole(left) and _is_whole(right):
        exponent = cast(Number, right).longValue()
        if exponent >= 0:
            return _small(int_pow(cast(Number, left).longValue(), exponent))
    base = wide(left)
    power = wide(right)
    if base == 0 and power < 0:
        raise ArithmeticException("0.0 cannot be raised to a negative power")
    return Math.pow(base, power)


def _small(value: long) -> Object:
    """Return an ``int`` when ``value`` fits one, or a ``long``."""
    if -2147483648 <= value <= 2147483647:
        return Integer.valueOf(Long.toString(value))
    return value


def _operate_real(left: double, right: double, name: str) -> Object:
    if name == "+":
        return left + right
    if name == "-":
        return left - right
    if name == "*":
        return left * right
    if right == 0:
        raise ArithmeticException("division by zero")
    if name == "/":
        return left / right
    if name == "//":
        return double_floordiv(left, right)
    return double_mod(left, right)


def _operate_whole(left: long, right: long, name: str) -> Object:
    found = left
    if name == "+":
        found = left + right
    elif name == "-":
        found = left - right
    elif name == "*":
        found = left * right
    elif right == 0:
        raise ArithmeticException("division by zero")
    else:
        rest = left % right
        found = (left - rest) // right if name == "//" else rest
    return _small(found)


def contains(value: Object, key: Object) -> bool:
    """Return ``key in value`` for a value that has no type at compile time."""
    if isinstance(value, Map):
        return value.containsKey(find_key(value, key))
    if isinstance(value, String):
        return value.contains(text(key))
    if isinstance(value, HashSet) or (isinstance(value, Set) and not is_tuple(key)):
        held = cast(Set, value)
        return held.contains(find_key(held, key))
    return any(same(found, key) for found in as_array(value))


def put_item(owner: Object, key: Object, value: Object) -> None:
    """Do ``owner[key] = value`` for a value with no type at compile time."""
    if isinstance(owner, Map):
        owner.put(find_key(owner, key), value)
        return
    if not isinstance(owner, ArrayList):
        raise ClassCastException("this value does not support item assignment")
    index = to_int(key)
    owner.set(index + owner.size() if index < 0 else index, value)


def size(value: Object) -> int:
    if isinstance(value, String):
        return value.length()
    if isinstance(value, Collection):
        return value.size()
    if isinstance(value, Map):
        return value.size()
    items = bare(value)
    if not is_array(items):
        raise ClassCastException("this value has no len()")
    return Array.getLength(items)


def same(left: Object, right: Object) -> bool:
    """Return ``left == right``. Python compares 1, 1.0, and True by value."""
    if left is None or right is None:
        return left is None and right is None
    if _is_number(left) and _is_number(right):
        return _number_order(left, right) == 0
    if isinstance(left, Map) and isinstance(right, Map):
        return _same_entries(left, right)
    if isinstance(left, Set) and isinstance(right, Set):
        return left.size() == right.size() and _has_all(right, left)
    if _is_sequence(left) and _is_sequence(right):
        if _is_bytes(left) != _is_bytes(right) or is_tuple(left) != is_tuple(right):
            return False
        return _same_items(as_array(left), as_array(right))
    return left.equals(right)


def _is_bytes(value: Object) -> bool:
    return value is not None and value.getClass().getComponentType() == Byte.TYPE


def _is_sequence(value: Object) -> bool:
    """Return whether ``value`` is a list, a tuple, or an item of ``d.items()``."""
    return is_array(value) or isinstance(value, List | Map.Entry)


def _same_items(left: list[Object], right: list[Object]) -> bool:
    if len(left) != len(right):
        return False
    index = 0
    while index < len(left) and same(left[index], right[index]):
        index += 1
    return index == len(left)


def _same_entries(left: Map, right: Map) -> bool:
    if left.size() != right.size():
        return False
    for key in left:
        held = find_key(right, key)
        if not right.containsKey(held) or not same(left.get(key), right.get(held)):
            return False
    return True


def text(value: Object) -> str:
    """Return ``str(value)``."""
    if isinstance(value, String):
        return value
    if isinstance(value, Throwable):
        message = value.getMessage()
        return "" if message is None else message
    return represent(value)


def _exception_name(exc: Throwable) -> str:
    full = cast(Object, exc).getClass().getName()
    if full == "java.lang.IllegalArgumentException":
        return "ValueError"
    if (
        full == "java.lang.IndexOutOfBoundsException"
        or full == "java.lang.ArrayIndexOutOfBoundsException"
        or full == "java.lang.StringIndexOutOfBoundsException"
    ):
        return "IndexError"
    if full == "java.lang.ClassCastException":
        return "TypeError"
    if full == "java.lang.ArithmeticException":
        message = str(exc)
        if message.endswith("overflow") or message.startswith("cannot convert float"):
            return "OverflowError"
        return "ZeroDivisionError"
    if full == "java.lang.UnsupportedOperationException":
        return "NotImplementedError"
    if full == "java.lang.AssertionError":
        return "AssertionError"
    if full == "java.io.IOException":
        return "OSError"
    if full == "java.io.FileNotFoundException":
        return "FileNotFoundError"
    if full == "java.lang.NullPointerException":
        return "AttributeError"
    if full == "java.util.NoSuchElementException":
        return "StopIteration"
    if full == "java.nio.charset.CharacterCodingException":
        return "UnicodeDecodeError"
    if full == "java.net.SocketException":
        return "ConnectionError"
    if full == "java.net.SocketTimeoutException":
        return "TimeoutError"
    if full == "java.lang.RuntimeException":
        return "RuntimeError"
    if full == "java.lang.Exception":
        return "Exception"
    if full == "java.lang.Throwable":
        return "BaseException"
    return cast(Object, exc).getClass().getSimpleName()


def exception_repr(exc: Object) -> str:
    if isinstance(exc, KeyError):
        return exc.__repr__()
    if not isinstance(exc, Throwable):
        return represent(exc)
    name = _exception_name(exc)
    message = exc.getMessage()
    if message is None or len(message) == 0:
        return name + "()"
    return name + "(" + fmt_repr_str(message, False) + ")"


def represent(value: Object) -> str:
    """Return ``repr(value)``."""
    if value is None:
        return "None"
    if isinstance(value, String):
        return fmt_repr_str(value, False)
    if isinstance(value, Boolean):
        return "True" if value.booleanValue() else "False"
    if isinstance(value, float):
        return _float_text(wide(value))
    if isinstance(value, Throwable):
        return exception_repr(value)
    if isinstance(value, Map):
        return _pairs_text(value)
    if isinstance(value, Set):
        return _set_text(value)
    if isinstance(value, Collection):
        return "[" + _items_text(value.toArray()) + "]"
    if isinstance(value, Map.Entry):
        items = as_array(value)
        return "(" + _items_text(items) + (",)" if len(items) == 1 else ")")
    if not is_array(value):
        return value.toString()
    if _is_bytes(value):
        return bytes_text(cast(bytes, value))
    return "[" + _items_text(as_array(value)) + "]"


def _set_text(value: Set) -> str:
    frozen_set = isinstance(value, FrozenSet)
    if value.size() == 0:
        return "frozenset()" if frozen_set else "set()"
    shown = "{" + _items_text(value.toArray()) + "}"
    return "frozenset(" + shown + ")" if frozen_set else shown


def view_text(value: Object, name: str) -> str:
    """Return the text of ``d.keys()``, ``d.values()``, or ``d.items()``."""
    return name + "([" + _items_text(_items(value).toArray()) + "])"


def float_text(value: double) -> str:
    return _float_text(value)


def _float_text(value: double) -> str:
    if Double.isNaN(value):
        return "nan"
    if Double.isInfinite(value):
        return "inf" if value > 0 else "-inf"
    mark = "-" if Double.toString(value).startsWith("-") else ""
    return mark + _format_double_repr(abs(value), False)


def _items_text(items: list[Object]) -> str:
    built = StringBuilder()
    for value in items:
        if built.length() > 0:
            built.append(", ")
        built.append(represent(value))
    return built.toString()


def _pairs_text(items: Map) -> str:
    built = StringBuilder()
    for key in items.keySet().toArray():
        if built.length() > 0:
            built.append(", ")
        built.append(represent(key)).append(": ")
        built.append(represent(items.get(key)))
    return "{" + built.toString() + "}"


def bytes_text(data: bytes) -> str:
    built = StringBuilder()
    index = 0
    while index < len(data):
        code = data[index]
        index += 1
        if code == 92 or code == 39:
            built.append("\\").append(chr(code))
        elif code == 10:
            built.append("\\n")
        elif code == 13:
            built.append("\\r")
        elif code == 9:
            built.append("\\t")
        elif code < 32 or code > 126:
            built.append("\\x")
            _append_byte(built, code)
        else:
            built.append(chr(code))
    return "b'" + built.toString() + "'"


def _append_byte(out: StringBuilder, code: int) -> None:
    if code < 16:
        out.append("0")
    out.append(Integer.toHexString(code))


def bytes_hex(data: bytes) -> str:
    built = StringBuilder()
    index = 0
    while index < len(data):
        _append_byte(built, data[index])
        index += 1
    return built.toString()


def _has_at(data: bytes, part: bytes, start: int) -> bool:
    if start < 0 or start + len(part) > len(data):
        return False
    index = 0
    while index < len(part):
        if data[start + index] != part[index]:
            return False
        index += 1
    return True


def bytes_find(data: bytes, part: bytes) -> int:
    start = 0
    while start + len(part) <= len(data):
        if _has_at(data, part, start):
            return start
        start += 1
    return -1


def bytes_startswith(data: bytes, part: bytes) -> bool:
    return _has_at(data, part, 0)


def bytes_endswith(data: bytes, part: bytes) -> bool:
    return _has_at(data, part, len(data) - len(part))


def bytes_partition(data: bytes, sep: bytes) -> list[bytes]:
    found = bytes_find(data, sep)
    if found < 0:
        return [data, b"", b""]
    return [data[:found], sep, data[found + len(sep) :]]


def bytes_concat(left: bytes, right: bytes) -> bytes:
    out = ByteArrayOutputStream()
    out.write(left, 0, len(left))
    out.write(right, 0, len(right))
    return out.toByteArray()


def round_digits(value: double, digits: int) -> double:
    """Return ``round(value, digits)``. A tie goes to the even digit."""
    if Double.isNaN(value) or Double.isInfinite(value):
        return value
    return BigDecimal(value).setScale(digits, RoundingMode.HALF_EVEN).doubleValue()


def round_whole(value: double) -> int:
    return fmt_float_to_int(round_digits(value, 0))


def str_ord(value: str) -> int:
    if value.codePointCount(0, len(value)) != 1:
        raise ClassCastException("ord() expected a character")
    return value.codePointAt(0)


def str_encode(value: str, encoding: str = "utf-8") -> bytes:
    return value.getBytes(encoding)


def str_repeat(value: str, count: int) -> str:
    built = StringBuilder()
    _append_repeat(built, value, count)
    return built.toString()


def _is_blank(code: int) -> bool:
    return Character.isWhitespace(code) or Character.isSpaceChar(code)


def str_words(value: str) -> list[str]:
    words: list[str] = []
    start = -1
    index = 0
    while index < len(value):
        if _is_blank(value.codePointAt(index)):
            if start >= 0:
                words.append(value[start:index])
            start = -1
        elif start < 0:
            start = index
        index += 1
    if start >= 0:
        words.append(value[start:])
    return words


def str_split(value: str, sep: str, most: int) -> list[str]:
    if len(sep) == 0:
        raise IllegalArgumentException("empty separator")
    parts: list[str] = []
    start = 0
    found = value.indexOf(sep)
    while found >= 0 and most != 0:
        parts.append(value[start:found])
        start = found + len(sep)
        found = value.indexOf(sep, start)
        most -= 1
    parts.append(value[start:])
    return parts


def str_lines(value: str) -> list[str]:
    parts = str_split(value.replace("\r\n", "\n").replace("\r", "\n"), "\n", -1)
    last = len(parts) - 1
    return parts[:last] if len(parts[last]) == 0 else parts


def _parted(value: str, sep: str, found: int) -> list[str]:
    return [value[:found], sep, value[found + len(sep) :]]


def str_partition(value: str, sep: str) -> list[str]:
    found = value.indexOf(sep)
    return [value, "", ""] if found < 0 else _parted(value, sep, found)


def str_rpartition(value: str, sep: str) -> list[str]:
    found = value.lastIndexOf(sep)
    return ["", "", value] if found < 0 else _parted(value, sep, found)


def _is_cut(value: str, index: int, marks: str) -> bool:
    """Return whether ``strip`` removes the character. A blank means all blanks."""
    if marks.equals(" "):
        return _is_blank(value.codePointAt(index))
    return marks.contains(value[index])


def str_lstrip(value: str, marks: str) -> str:
    start = 0
    while start < len(value) and _is_cut(value, start, marks):
        start += 1
    return value[start:]


def str_rstrip(value: str, marks: str) -> str:
    stop = len(value)
    while stop > 0 and _is_cut(value, stop - 1, marks):
        stop -= 1
    return value[:stop]


def str_strip(value: str, marks: str) -> str:
    return str_rstrip(str_lstrip(value, marks), marks)


def str_title(value: str) -> str:
    built = StringBuilder()
    inside = False
    for mark in value:
        built.append(
            mark.toLowerCase(Locale.ROOT) if inside else mark.toUpperCase(Locale.ROOT)
        )
        inside = Character.isLetter(mark.codePointAt(0))
    return built.toString()


def str_capitalize(value: str) -> str:
    return value[:1].toUpperCase(Locale.ROOT) + value[1:].toLowerCase(Locale.ROOT)


def _all_marks(value: str, kind: int) -> bool:
    for mark in value:
        code = mark.codePointAt(0)
        letter = Character.isLetter(code)
        digit = Character.isDigit(code)
        fits = letter or digit
        if kind == 0:
            fits = digit
        elif kind == 1:
            fits = letter
        elif kind == 2:
            fits = _is_blank(code)
        if not fits:
            return False
    return len(value) > 0


def str_isdigit(value: str) -> bool:
    return _all_marks(value, 0)


def str_isalpha(value: str) -> bool:
    return _all_marks(value, 1)


def str_isspace(value: str) -> bool:
    return _all_marks(value, 2)


def str_isalnum(value: str) -> bool:
    return _all_marks(value, 3)


def str_isupper(value: str) -> bool:
    upper = value.toUpperCase(Locale.ROOT)
    return value.equals(upper) and not upper.equals(value.toLowerCase(Locale.ROOT))


def str_islower(value: str) -> bool:
    lower = value.toLowerCase(Locale.ROOT)
    return value.equals(lower) and not lower.equals(value.toUpperCase(Locale.ROOT))


def str_count(value: str, part: str) -> int:
    if len(part) == 0:
        return len(value) + 1
    return len(str_split(value, part, -1)) - 1


def str_index(value: str, part: str) -> int:
    found = value.indexOf(part)
    if found < 0:
        raise IllegalArgumentException("substring not found")
    return found


def str_ljust(value: str, width: int, fill: str) -> str:
    return value + str_repeat(fill, width - len(value))


def str_rjust(value: str, width: int, fill: str) -> str:
    return str_repeat(fill, width - len(value)) + value


def str_center(value: str, width: int, fill: str) -> str:
    space = width - len(value)
    if space <= 0:
        return value
    left = space // 2 + (space & width & 1)
    return str_repeat(fill, left) + value + str_repeat(fill, space - left)


def str_zfill(value: str, width: int) -> str:
    if value.startsWith("-") or value.startsWith("+"):
        return value[:1] + str_rjust(value[1:], width - 1, "0")
    return str_rjust(value, width, "0")


def str_removeprefix(value: str, part: str) -> str:
    return value[len(part) :] if value.startsWith(part) else value


def str_removesuffix(value: str, part: str) -> str:
    if len(part) > 0 and value.endsWith(part):
        return value[: len(value) - len(part)]
    return value


def _times(left: long, right: long, exact: bool) -> long:
    if not exact:
        return left * right
    made = BigInteger.valueOf(left).multiply(BigInteger.valueOf(right))
    if made.bitLength() > 63:
        raise ArithmeticException("long overflow")
    return made.longValue()


def _power(base: long, exponent: long, exact: bool) -> long:
    if exponent < 0:
        raise IllegalArgumentException("int ** a negative int is a float in Python")
    result: long = 1
    while exponent > 0:
        if (exponent & 1) == 1:
            result = _times(result, base, exact)
        exponent = exponent >> 1
        if exponent > 0:
            base = _times(base, base, exact)
    return result


def int_pow(base: long, exponent: long) -> long:
    """Return ``base ** exponent``. A fraction does not fit an int."""
    return _power(base, exponent, False)


def exact_pow(base: long, exponent: long) -> long:
    """Return ``int_pow``, or raise ``OverflowError`` above 64 bits."""
    return _power(base, exponent, True)


def exact_shift(value: long, count: long) -> long:
    """Return ``value << count``, or raise ``OverflowError`` above 64 bits."""
    if count < 0:
        raise IllegalArgumentException("negative shift count")
    if value == 0:
        return 0
    if count > 63:
        raise ArithmeticException("long overflow")
    places = int(count)
    made = value << places
    if (made >> places) != value:
        raise ArithmeticException("long overflow")
    return made


def mod_pow(base: long, exponent: long, modulus: long) -> long:
    """Return ``pow(base, exponent, modulus)``, with the sign of ``modulus``."""
    if modulus == 0:
        raise IllegalArgumentException("pow() 3rd argument cannot be 0")
    size = BigInteger.valueOf(modulus).abs()
    if exponent < 0 and not BigInteger.valueOf(base).gcd(size).equals(BigInteger.ONE):
        raise IllegalArgumentException(
            "base is not invertible for the given modulus"
        )
    found = BigInteger.valueOf(base).modPow(BigInteger.valueOf(exponent), size)
    if modulus < 0 and found.signum() != 0:
        return found.longValue() + modulus
    return found.longValue()


def range_len(start: int, stop: int, step: int) -> int:
    """Return ``len(range(start, stop, step))``."""
    if step == 0:
        raise IllegalArgumentException("range() arg 3 must not be zero")
    first: long = start
    last: long = stop
    width: long = last - first if step > 0 else first - last
    if width <= 0:
        return 0
    size: long = step if step > 0 else -step
    return int((width - 1) // size + 1)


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


def fmt_bool(value: bool) -> str:
    if value:
        return "True"
    return "False"


def fmt_nonneg(value: int) -> int:
    if value < 0:
        raise IllegalArgumentException("format width or precision must be non-negative")
    # Same bound as FORMAT_SIZE_LIMIT in Py2APK/compiler_j/types.py.
    if value > 1000000:
        raise IllegalArgumentException("format width or precision exceeds 1000000")
    return value


def _append_repeat(out: StringBuilder, text: str, count: int) -> None:
    index = 0
    while index < count:
        out.append(text)
        index = index + 1


def _append_hex_escape(out: StringBuilder, code_point: int) -> None:
    hex_digits = Integer.toHexString(code_point)
    if code_point < 256:
        out.append("\\x")
        _append_repeat(out, "0", 2 - len(hex_digits))
        out.append(hex_digits)
        return
    if code_point < 65536:
        out.append("\\u")
        _append_repeat(out, "0", 4 - len(hex_digits))
        out.append(hex_digits)
        return
    out.append("\\U")
    _append_repeat(out, "0", 8 - len(hex_digits))
    out.append(hex_digits)


def fmt_pad(text: str, prefix: str, fill: str, align: str, width: int) -> str:
    if width < 0:
        raise IllegalArgumentException("format width must be non-negative")
    j_prefix = cast(String, prefix)
    j_text = cast(String, text)
    total = j_prefix.codePointCount(0, j_prefix.length()) + j_text.codePointCount(
        0, j_text.length()
    )
    if width <= total:
        if len(prefix) == 0:
            return text
        return prefix + text
    pad = width - total
    out = StringBuilder()
    if align == "<":
        out.append(prefix)
        out.append(text)
        _append_repeat(out, fill, pad)
        return out.toString()
    if align == "=":
        out.append(prefix)
        _append_repeat(out, fill, pad)
        out.append(text)
        return out.toString()
    if align == "^":
        left = pad // 2
        right = pad - left
        _append_repeat(out, fill, left)
        out.append(prefix)
        out.append(text)
        _append_repeat(out, fill, right)
        return out.toString()
    _append_repeat(out, fill, pad)
    out.append(prefix)
    out.append(text)
    return out.toString()


def fmt_str(
    value: str | None, fill: str, align: str, width: int, precision: int
) -> str:
    if value is None:
        raise ClassCastException(
            "unsupported format string passed to NoneType.__format__"
        )
    text = value
    if precision >= 0:
        j_text = cast(String, text)
        count = j_text.codePointCount(0, j_text.length())
        if count > precision:
            end = j_text.offsetByCodePoints(0, precision)
            text = j_text.substring(0, end)
    return fmt_pad(text, "", fill, align, width)


def _is_printable(code_point: int) -> bool:
    """Python ``str.isprintable`` for one code point, from Java's Unicode tables."""
    if code_point == 32:
        return True
    kind = Character.getType(code_point)
    # Character.getType: 0 Cn, 12 Zs, 13 Zl, 14 Zp, 15 Cc, 16 Cf, 18 Co, 19 Cs.
    if kind == 0 or kind == 18 or kind == 19:
        return False
    return kind < 12 or kind > 16


def fmt_repr_str(value: str | None, ascii_only: bool) -> str:
    if value is None:
        return "None"
    j_val = cast(String, value)
    quote = "'"
    if j_val.indexOf("'") >= 0 and j_val.indexOf('"') < 0:
        quote = '"'
    out = StringBuilder()
    out.append(quote)
    length = j_val.length()
    index = 0
    while index < length:
        cp = j_val.codePointAt(index)
        index = index + Character.charCount(cp)
        if cp == 92:
            out.append("\\\\")
        elif cp == 9:
            out.append("\\t")
        elif cp == 10:
            out.append("\\n")
        elif cp == 13:
            out.append("\\r")
        elif cp == 39 and quote == "'":
            out.append("\\'")
        elif (ascii_only and cp > 126) or not _is_printable(cp):
            _append_hex_escape(out, cp)
        else:
            out.appendCodePoint(cp)
    out.append(quote)
    return out.toString()


def fmt_char(code: int, fill: str, align: str, width: int) -> str:
    if code < 0 or code > 1114111:
        raise IllegalArgumentException("chr() arg not in range(0x110000)")
    ch = StringBuilder()
    ch.appendCodePoint(code)
    return fmt_pad(ch.toString(), "", fill, align, width)


def fmt_pct_char_str(value: str, fill: str, align: str, width: int) -> str:
    j_val = cast(String, value)
    if j_val.codePointCount(0, j_val.length()) != 1:
        raise IllegalArgumentException("%c requires int or char")
    return fmt_pad(value, "", fill, align, width)


def _group_digits(digits: str, sep: str, size: int, min_len: int) -> str:
    j_digits = cast(String, digits)
    length = j_digits.length()
    out = StringBuilder()
    first = length % size
    if first == 0:
        first = size
    index = 0
    if length > 0:
        out.append(j_digits.substring(0, first))
        index = first
    while index < length:
        out.append(sep)
        out.append(j_digits.substring(index, index + size))
        index = index + size
    grouped = out.toString()
    if min_len <= len(grouped):
        return grouped
    result = StringBuilder()
    extra_zeros = 0
    rem = min_len - len(grouped)
    lead_len = first
    while rem > 0:
        if lead_len == size:
            rem = rem - 2
            lead_len = 1
            extra_zeros = extra_zeros + 1
        else:
            rem = rem - 1
            lead_len = lead_len + 1
            extra_zeros = extra_zeros + 1
    _append_repeat(result, "0", extra_zeros)
    result.append(digits)
    return _group_digits(result.toString(), sep, size, 0)


def _int_digits(value: int, kind: str) -> str:
    if value == -2147483648:
        if kind == "b":
            return "10000000000000000000000000000000"
        if kind == "o":
            return "20000000000"
        if kind == "x" or kind == "X":
            return "80000000"
        return "2147483648"
    mag = -value if value < 0 else value
    if kind == "b":
        return Integer.toBinaryString(mag)
    if kind == "o":
        return Integer.toOctalString(mag)
    if kind == "x":
        return Integer.toHexString(mag)
    if kind == "X":
        return cast(String, Integer.toHexString(mag)).toUpperCase(Locale.ROOT)
    return Integer.toString(mag)


def _int_base_prefix(alt: bool, kind: str) -> str:
    if not alt:
        return ""
    if kind == "b":
        return "0b"
    if kind == "o":
        return "0o"
    if kind == "x":
        return "0x"
    if kind == "X":
        return "0X"
    return ""


def _fmt_sign_prefix(neg: bool, sign: str) -> str:
    if neg:
        return "-"
    if sign == "+":
        return "+"
    if sign == " ":
        return " "
    return ""


def _fmt_eff_fill(fill: str, align: str, zero_fill: bool) -> str:
    if len(align) == 0 and zero_fill:
        return "0"
    return fill


def _fmt_eff_align(align: str, zero_fill: bool) -> str:
    if len(align) > 0:
        return align
    return "=" if zero_fill else ">"


def _fmt_pad_aligned(
    body: str,
    prefix: str,
    fill: str,
    align: str,
    zero_fill: bool,
    width: int,
) -> str:
    return fmt_pad(
        body,
        prefix,
        _fmt_eff_fill(fill, align, zero_fill),
        _fmt_eff_align(align, zero_fill),
        width,
    )


def fmt_int(
    value: int,
    fill: str,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    prefix_sign = _fmt_sign_prefix(value < 0, sign)
    digits = _int_digits(value, kind)
    if precision > len(digits):
        padded = StringBuilder()
        _append_repeat(padded, "0", precision - len(digits))
        padded.append(digits)
        digits = padded.toString()
    prefix = prefix_sign + _int_base_prefix(alt, kind)
    group_size = 3 if (kind == "d" or kind == "") else 4
    if len(grouping) > 0:
        min_len = 0
        zero_fill = (zero and len(align) == 0) or (fill == "0" and align == "=")
        if zero_fill and width > 0:
            min_len = width - len(prefix)
        digits = _group_digits(digits, grouping, group_size, min_len)
    return _fmt_pad_aligned(
        digits, prefix, fill, align, zero and len(grouping) == 0, width
    )


def _strip_g_zeros(text: str) -> str:
    j_text = cast(String, text)
    exp_pos = j_text.indexOf("e")
    if exp_pos < 0:
        exp_pos = j_text.indexOf("E")
    mantissa = text if exp_pos < 0 else j_text.substring(0, exp_pos)
    exponent = "" if exp_pos < 0 else j_text.substring(exp_pos, j_text.length())
    j_man = cast(String, mantissa)
    dot_pos = j_man.indexOf(".")
    if dot_pos < 0:
        return text
    end = j_man.length()
    while end > dot_pos + 1 and j_man.codePointAt(end - 1) == 48:
        end = end - 1
    if end == dot_pos + 1:
        end = dot_pos
    return j_man.substring(0, end) + exponent


def _double_digits(raw: str) -> str:
    """Significant digits of ``Double.toString`` text, without dot or exponent."""
    j_raw = cast(String, raw)
    exp_pos = j_raw.indexOf("E")
    end = j_raw.length() if exp_pos < 0 else exp_pos
    dot = j_raw.indexOf(".")
    joined = j_raw.substring(0, dot) + j_raw.substring(dot + 1, end)
    j_all = cast(String, joined)
    start = 0
    stop = j_all.length()
    while start < stop and j_all.substring(start, start + 1) == "0":
        start = start + 1
    while stop > start and j_all.substring(stop - 1, stop) == "0":
        stop = stop - 1
    if start == stop:
        return "0"
    return j_all.substring(start, stop)


def _double_point(raw: str) -> int:
    """Decimal point position of the significant digits in ``Double.toString`` text."""
    j_raw = cast(String, raw)
    exp_pos = j_raw.indexOf("E")
    if exp_pos >= 0:
        return Integer.parseInt(j_raw.substring(exp_pos + 1, j_raw.length())) + 1
    dot = j_raw.indexOf(".")
    if not j_raw.startsWith("0."):
        return dot
    index = dot + 1
    length = j_raw.length()
    while index < length and j_raw.substring(index, index + 1) == "0":
        index = index + 1
    if index == length:
        return 1
    return dot + 1 - index


def _scientific_text(digits: str, exp10: int) -> str:
    j_digits = cast(String, digits)
    out = StringBuilder()
    out.append(j_digits.substring(0, 1))
    if j_digits.length() > 1:
        out.append(".")
        out.append(j_digits.substring(1, j_digits.length()))
    out.append("e-" if exp10 < 0 else "e+")
    mag = -exp10 if exp10 < 0 else exp10
    if mag < 10:
        out.append("0")
    out.append(Integer.toString(mag))
    return out.toString()


def _python_float_text(digits: str, point: int) -> str:
    """Python ``repr`` layout: fixed for 1e-4 <= x < 1e16, else scientific."""
    exp10 = point - 1
    if exp10 < -4 or exp10 >= 16:
        return _scientific_text(digits, exp10)
    j_digits = cast(String, digits)
    count = j_digits.length()
    out = StringBuilder()
    if point <= 0:
        out.append("0.")
        _append_repeat(out, "0", -point)
        out.append(digits)
        return out.toString()
    if point >= count:
        out.append(digits)
        _append_repeat(out, "0", point - count)
        out.append(".0")
        return out.toString()
    out.append(j_digits.substring(0, point))
    out.append(".")
    out.append(j_digits.substring(point, count))
    return out.toString()


def _format_double_default(mag: double) -> str:
    raw = Double.toString(mag)
    return _python_float_text(_double_digits(raw), _double_point(raw))


def _format_double_repr(mag: double, alt: bool) -> str:
    body = _format_double_default(mag)
    j_body = cast(String, body)
    if not alt or j_body.indexOf(".") >= 0:
        return body
    exp_pos = j_body.indexOf("e")
    if exp_pos < 0:
        return body + "."
    return j_body.substring(0, exp_pos) + "." + j_body.substring(exp_pos, len(body))


def _round_sig(mag: double, digits: int) -> BigDecimal:
    """The exact binary value rounded half to even to ``digits`` significant digits."""
    return BigDecimal(mag).round(MathContext(digits, RoundingMode.HALF_EVEN))


def _decimal_exponent(value: BigDecimal) -> int:
    if value.signum() == 0:
        return 0
    return value.precision() - value.scale() - 1


def _fixed_text(value: BigDecimal, decimals: int, alt: bool) -> str:
    """Exact decimal text, rounded half to even as CPython rounds."""
    text = value.setScale(decimals, RoundingMode.HALF_EVEN).toPlainString()
    if alt and decimals == 0:
        return text + "."
    return text


def _exp_text(value: BigDecimal, decimals: int, alt: bool) -> str:
    """Scientific text of a value already rounded to ``decimals + 1`` digits."""
    raw = value.unscaledValue().toString()
    digits = StringBuilder()
    digits.append(raw)
    _append_repeat(digits, "0", decimals + 1 - len(raw))
    text = _scientific_text(digits.toString(), _decimal_exponent(value))
    if not alt or decimals > 0:
        return text
    j_text = cast(String, text)
    return j_text.substring(0, 1) + "." + j_text.substring(1, j_text.length())


def _format_general(mag: double, precision: int, alt: bool, repr_style: bool) -> str:
    """Python ``g``; ``repr_style`` is the omitted type with a precision."""
    sig = 1 if precision == 0 else precision
    rounded = _round_sig(mag, sig)
    exp10 = _decimal_exponent(rounded)
    limit = sig - 1 if repr_style else sig
    text = ""
    if exp10 < -4 or exp10 >= limit:
        text = _exp_text(rounded, sig - 1, alt)
    else:
        text = _fixed_text(rounded, sig - 1 - exp10, alt)
    if not alt:
        text = _strip_g_zeros(text)
    j_text = cast(String, text)
    if repr_style and j_text.indexOf(".") < 0 and j_text.indexOf("e") < 0:
        return text + ".0"
    return text


def _format_double_finite(
    mag: double, alt: bool, precision: int, kind: str
) -> str:
    if len(kind) == 0:
        if precision < 0:
            return _format_double_repr(mag, alt)
        return _format_general(mag, precision, alt, True)
    eff_prec = 6 if precision < 0 else precision
    text = ""
    if kind == "g" or kind == "G":
        text = _format_general(mag, eff_prec, alt, False)
    elif kind == "e" or kind == "E":
        text = _exp_text(_round_sig(mag, eff_prec + 1), eff_prec, alt)
    else:
        text = _fixed_text(BigDecimal(mag), eff_prec, alt)
    if kind == "%":
        return text + "%"
    if kind == "E" or kind == "G":
        return cast(String, text).toUpperCase(Locale.ROOT)
    return text


def _split_float_int_end(body: str) -> int:
    j_body = cast(String, body)
    length = j_body.length()
    index = 0
    while index < length:
        ch = j_body.substring(index, index + 1)
        if ch == "." or ch == "e" or ch == "E" or ch == "%":
            return index
        index = index + 1
    return length


def _is_zero_text(body: str) -> bool:
    j_body = cast(String, body)
    length = j_body.length()
    index = 0
    while index < length:
        cp = j_body.codePointAt(index)
        if cp == 101 or cp == 69:
            return True
        if cp >= 49 and cp <= 57:
            return False
        index = index + 1
    return True


def _fmt_float_nonfinite(
    is_nan: bool,
    prefix_sign: str,
    fill: str,
    align: str,
    zero: bool,
    width: int,
    kind: str,
    upper: bool,
) -> str:
    body = ("NAN" if is_nan else "INF") if upper else ("nan" if is_nan else "inf")
    if kind == "%":
        body = body + "%"
    return _fmt_pad_aligned(body, prefix_sign, fill, align, zero, width)


def _fmt_group_float(
    body: str,
    prefix_sign: str,
    fill: str,
    align: str,
    zero: bool,
    width: int,
    grouping: str,
) -> str:
    split_at = _split_float_int_end(body)
    j_body = cast(String, body)
    int_part = j_body.substring(0, split_at)
    rest = j_body.substring(split_at, j_body.length())
    min_len = 0
    zero_fill = (zero and len(align) == 0) or (fill == "0" and align == "=")
    if zero_fill and width > 0:
        min_len = width - len(prefix_sign) - len(rest)
    return _group_digits(int_part, grouping, 3, min_len) + rest


def _fmt_float_core(
    value: double,
    fill: str,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
    coerce_z: bool,
) -> str:
    upper = kind == "E" or kind == "F" or kind == "G"
    if Double.isNaN(value):
        prefix_sign = _fmt_sign_prefix(False, sign)
        return _fmt_float_nonfinite(
            True, prefix_sign, fill, align, zero, width, kind, upper
        )
    neg = Double.compare(value, double(0)) < 0
    prefix_sign = _fmt_sign_prefix(neg, sign)
    if Double.isInfinite(value):
        return _fmt_float_nonfinite(
            False, prefix_sign, fill, align, zero, width, kind, upper
        )
    body = _format_double_finite(abs(value), alt, precision, kind)
    if coerce_z and neg and _is_zero_text(body):
        prefix_sign = _fmt_sign_prefix(False, sign)
    if len(grouping) > 0:
        body = _fmt_group_float(
            body, prefix_sign, fill, align, zero, width, grouping
        )
    return _fmt_pad_aligned(
        body, prefix_sign, fill, align, zero and len(grouping) == 0, width
    )


def fmt_float(
    value: double,
    fill: str,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    return _fmt_float_core(
        value, fill, align, sign, alt, zero, width, grouping, precision, kind, False
    )


def _long_digits(value: long, kind: str) -> str:
    if value == -9223372036854775807 - 1:
        if kind == "b":
            return "1000000000000000000000000000000000000000000000000000000000000000"
        if kind == "o":
            return "1000000000000000000000"
        if kind == "x" or kind == "X":
            return "8000000000000000"
        return "9223372036854775808"
    mag = -value if value < 0 else value
    if kind == "b":
        return Long.toBinaryString(mag)
    if kind == "o":
        return Long.toOctalString(mag)
    if kind == "x":
        return Long.toHexString(mag)
    if kind == "X":
        return cast(String, Long.toHexString(mag)).toUpperCase(Locale.ROOT)
    return Long.toString(mag)


def _fmt_long(
    value: long,
    fill: str,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    kind: str,
) -> str:
    prefix_sign = _fmt_sign_prefix(value < 0, sign)
    digits = _long_digits(value, kind)
    prefix = prefix_sign + _int_base_prefix(alt, kind)
    group_size = 3 if (kind == "d" or kind == "") else 4
    if len(grouping) > 0:
        min_len = 0
        zero_fill = (zero and len(align) == 0) or (fill == "0" and align == "=")
        if zero_fill and width > 0:
            min_len = width - len(prefix)
        digits = _group_digits(digits, grouping, group_size, min_len)
    return _fmt_pad_aligned(
        digits, prefix, fill, align, zero and len(grouping) == 0, width
    )


def _is_align_cp(cp: int) -> bool:
    return cp == 60 or cp == 62 or cp == 61 or cp == 94


def _is_float_kind(kind: str) -> bool:
    return (
        kind == "e"
        or kind == "E"
        or kind == "f"
        or kind == "F"
        or kind == "g"
        or kind == "G"
        or kind == "%"
    )


def _is_int_kind(kind: str) -> bool:
    return (
        kind == ""
        or kind == "d"
        or kind == "b"
        or kind == "o"
        or kind == "x"
        or kind == "X"
        or kind == "n"
    )


def _format_str_spec(
    value: str,
    fill: str,
    align: str,
    sign: str,
    coerce_z: bool,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    if len(kind) > 0 and kind != "s":
        raise IllegalArgumentException(
            "Unknown format code '" + kind + "' for object of type 'str'"
        )
    if align == "=" or zero:
        raise IllegalArgumentException(
            "'=' alignment not allowed in string format specifier"
        )
    if len(sign) > 0:
        raise IllegalArgumentException("Sign not allowed in string format specifier")
    if coerce_z:
        raise IllegalArgumentException(
            "Negative zero coercion (z) not allowed in string format specifier"
        )
    if alt:
        raise IllegalArgumentException(
            "Alternate form (#) not allowed in string format specifier"
        )
    if len(grouping) > 0:
        raise IllegalArgumentException("Cannot specify '" + grouping + "' with 's'")
    eff_align = align if len(align) > 0 else "<"
    return fmt_str(value, fill, eff_align, width, precision)


def _format_char_spec(
    code: int,
    fill: str,
    align: str,
    sign: str,
    coerce_z: bool,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
) -> str:
    if len(sign) > 0:
        raise IllegalArgumentException(
            "Sign not allowed with integer format specifier 'c'"
        )
    if coerce_z:
        raise IllegalArgumentException(
            "Negative zero coercion (z) not allowed in integer format specifier"
        )
    if alt:
        raise IllegalArgumentException(
            "Alternate form (#) not allowed with integer format specifier 'c'"
        )
    if len(grouping) > 0:
        raise IllegalArgumentException("Cannot specify '" + grouping + "' with 'c'")
    if precision >= 0:
        raise IllegalArgumentException(
            "Precision not allowed in integer format specifier"
        )
    if code < 0 or code > 1114111:
        raise IllegalArgumentException("%c arg not in range(0x110000)")
    return fmt_char(
        code,
        _fmt_eff_fill(fill, align, zero),
        _fmt_eff_align(align, zero),
        width,
    )


def _check_int_spec(
    coerce_z: bool, grouping: str, precision: int, kind: str, type_name: str
) -> str:
    if not _is_int_kind(kind):
        raise IllegalArgumentException(
            "Unknown format code '" + kind + "' for object of type '" + type_name + "'"
        )
    if precision >= 0:
        raise IllegalArgumentException(
            "Precision not allowed in integer format specifier"
        )
    if coerce_z:
        raise IllegalArgumentException(
            "Negative zero coercion (z) not allowed in integer format specifier"
        )
    if grouping == "," and (kind == "b" or kind == "o" or kind == "x" or kind == "X"):
        raise IllegalArgumentException("Cannot specify ',' with '" + kind + "'")
    if len(grouping) > 0 and kind == "n":
        raise IllegalArgumentException("Cannot specify '" + grouping + "' with 'n'")
    return "d" if kind == "n" else kind


def _format_float_spec(
    value: double,
    fill: str,
    align: str,
    sign: str,
    coerce_z: bool,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    if len(kind) > 0 and kind != "n" and not _is_float_kind(kind):
        raise IllegalArgumentException(
            "Unknown format code '" + kind + "' for object of type 'float'"
        )
    if len(grouping) > 0 and kind == "n":
        raise IllegalArgumentException("Cannot specify '" + grouping + "' with 'n'")
    eff_kind = "g" if kind == "n" else kind
    scaled = value * 100.0 if eff_kind == "%" else value
    return _fmt_float_core(
        scaled,
        fill,
        align,
        sign,
        alt,
        zero,
        width,
        grouping,
        precision,
        eff_kind,
        coerce_z,
    )


def _value_type_name(value: Object) -> str:
    if isinstance(value, String):
        return "str"
    if isinstance(value, Boolean):
        return "bool"
    if isinstance(value, (Integer, Long)):
        return "int"
    if isinstance(value, (Float, Double)):
        return "float"
    return ""


def _parse_spec_uint(j_spec: String, start: int, length: int, label: str) -> list[int]:
    pos = start
    num = 0
    while pos < length:
        cp = j_spec.codePointAt(pos)
        if not _is_ascii_digit(cp):
            break
        num = num * 10 + (cp - 48)
        if num > 1000000:
            raise IllegalArgumentException("Format specifier " + label + " too large")
        pos = pos + 1
    return [num, pos]


def format_value(value: Object, spec: str) -> str:
    """Runtime ``format(value, spec)`` matching CPython's format mini-language."""
    if spec is None:
        raise ClassCastException("format() argument 2 must be str, not None")
    if len(spec) == 0:
        return text(value)
    if value is None:
        raise ClassCastException(
            "unsupported format string passed to NoneType.__format__"
        )
    type_name = _value_type_name(value)
    if len(type_name) == 0:
        raise ClassCastException(
            "unsupported format string passed to "
            + value.getClass().getSimpleName()
            + ".__format__"
        )
    j_spec = cast(String, spec)
    length = j_spec.length()
    fill = " "
    align = ""
    pos = 0
    cp0 = j_spec.codePointAt(0)
    next0 = Character.charCount(cp0)
    if next0 < length and _is_align_cp(j_spec.codePointAt(next0)):
        fill = j_spec.substring(0, next0)
        align = j_spec.substring(next0, next0 + 1)
        pos = next0 + 1
    elif _is_align_cp(cp0):
        align = j_spec.substring(0, 1)
        pos = 1
    sign = ""
    if pos < length:
        sc = j_spec.codePointAt(pos)
        if sc == 43 or sc == 45 or sc == 32:
            sign = j_spec.substring(pos, pos + 1)
            pos = pos + 1
    coerce_z = False
    if pos < length and j_spec.codePointAt(pos) == 122:
        coerce_z = True
        pos = pos + 1
    alt = False
    if pos < length and j_spec.codePointAt(pos) == 35:
        alt = True
        pos = pos + 1
    zero = False
    if pos < length and j_spec.codePointAt(pos) == 48:
        zero = True
        pos = pos + 1
    w_res = _parse_spec_uint(j_spec, pos, length, "width")
    width = w_res[0]
    pos = w_res[1]
    grouping = ""
    if pos < length:
        gc = j_spec.codePointAt(pos)
        if gc == 44 or gc == 95:
            grouping = j_spec.substring(pos, pos + 1)
            pos = pos + 1
    precision = -1
    if pos < length and j_spec.codePointAt(pos) == 46:
        pos = pos + 1
        p_res = _parse_spec_uint(j_spec, pos, length, "precision")
        if p_res[1] == pos:
            raise IllegalArgumentException("Format specifier missing precision")
        precision = p_res[0]
        pos = p_res[1]
    kind = ""
    if pos < length:
        kc = j_spec.codePointAt(pos)
        k_end = pos + Character.charCount(kc)
        if k_end != length:
            raise IllegalArgumentException(
                "Invalid format specifier '"
                + spec
                + "' for object of type '"
                + type_name
                + "'"
            )
        kind = j_spec.substring(pos, k_end)
    return _dispatch_format_value(
        value,
        type_name,
        fill,
        align,
        sign,
        coerce_z,
        alt,
        zero,
        width,
        grouping,
        precision,
        kind,
    )


def _dispatch_format_value(
    value: Object,
    type_name: str,
    fill: str,
    align: str,
    sign: str,
    coerce_z: bool,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    if isinstance(value, String):
        return _format_str_spec(
            value, fill, align, sign, coerce_z, alt, zero, width, grouping, precision, kind
        )
    if isinstance(value, Float):
        return _format_float_spec(
            fmt_f2d(value.floatValue()),
            fill,
            align,
            sign,
            coerce_z,
            alt,
            zero,
            width,
            grouping,
            precision,
            kind,
        )
    if isinstance(value, Double):
        return _format_float_spec(
            value.doubleValue(),
            fill,
            align,
            sign,
            coerce_z,
            alt,
            zero,
            width,
            grouping,
            precision,
            kind,
        )
    if isinstance(value, Long):
        lval = value.longValue()
        if _is_float_kind(kind):
            return _format_float_spec(
                double(lval),
                fill,
                align,
                sign,
                coerce_z,
                alt,
                zero,
                width,
                grouping,
                precision,
                kind,
            )
        if kind == "c":
            if lval < 0 or lval > 1114111:
                raise IllegalArgumentException("%c arg not in range(0x110000)")
            return _format_char_spec(
                int(lval),
                fill,
                align,
                sign,
                coerce_z,
                alt,
                zero,
                width,
                grouping,
                precision,
            )
        eff_kind = _check_int_spec(coerce_z, grouping, precision, kind, type_name)
        return _fmt_long(lval, fill, align, sign, alt, zero, width, grouping, eff_kind)
    if isinstance(value, Boolean):
        ival = 1 if value.booleanValue() else 0
    else:
        ival = cast(Integer, value).intValue()
    if _is_float_kind(kind):
        return _format_float_spec(
            double(ival),
            fill,
            align,
            sign,
            coerce_z,
            alt,
            zero,
            width,
            grouping,
            precision,
            kind,
        )
    if kind == "c":
        return _format_char_spec(
            ival, fill, align, sign, coerce_z, alt, zero, width, grouping, precision
        )
    eff_kind = _check_int_spec(coerce_z, grouping, precision, kind, type_name)
    return fmt_int(ival, fill, align, sign, alt, zero, width, grouping, -1, eff_kind)


def fmt_float_to_int(value: double) -> int:
    return double_to_int(value)


def fmt_f2d(value: float) -> double:
    """Widen a ``float`` through its shortest decimal text, as Python reads it."""
    return Double.parseDouble(Float.toString(value))


def _ascii_text(value: Object) -> str:
    if isinstance(value, String):
        return fmt_repr_str(value, True)
    raw = cast(String, represent(value))
    out = StringBuilder()
    length = raw.length()
    pos = 0
    while pos < length:
        cp = raw.codePointAt(pos)
        pos = pos + Character.charCount(cp)
        if cp > 126:
            _append_hex_escape(out, cp)
        else:
            out.appendCodePoint(cp)
    return out.toString()


def _is_all_ascii_digits(text_val: str) -> bool:
    j_val = cast(String, text_val)
    length = j_val.length()
    if length == 0:
        return False
    pos = 0
    while pos < length:
        if not _is_ascii_digit(j_val.codePointAt(pos)):
            return False
        pos = pos + 1
    return True


def _parse_nonneg_int(text_val: str) -> int:
    j_val = cast(String, text_val)
    length = j_val.length()
    num = 0
    pos = 0
    while pos < length:
        num = num * 10 + (j_val.codePointAt(pos) - 48)
        if num > 1000000:
            raise IllegalArgumentException("Format index too large")
        pos = pos + 1
    return num


def _find_balanced(
    j_text: String,
    start: int,
    length: int,
    open_cp: int,
    close_cp: int,
    err: str,
) -> int:
    depth = 1
    pos = start
    while pos < length:
        cp = j_text.codePointAt(pos)
        if cp == open_cp:
            depth = depth + 1
        elif cp == close_cp:
            depth = depth - 1
            if depth == 0:
                return pos
        pos = pos + Character.charCount(cp)
    raise IllegalArgumentException(err)


def _find_field_delims(j_body: String, length: int) -> list[int]:
    """Return ``[bang, colon]`` positions at brace depth 0."""
    colon = -1
    bang = -1
    pos = 0
    while pos < length:
        cp = j_body.codePointAt(pos)
        if cp == 123:
            raise IllegalArgumentException("unexpected '{' in field name")
        if cp == 58:
            colon = pos
            break
        if cp == 33 and bang < 0:
            bang = pos
        pos = pos + Character.charCount(cp)
    return [bang, colon]


def _split_format_field(body: str) -> list[str]:
    """Return ``[field_name, conversion, format_spec]`` for a ``{...}`` body."""
    j_body = cast(String, body)
    length = j_body.length()
    delims = _find_field_delims(j_body, length)
    bang = delims[0]
    colon = delims[1]
    spec = "" if colon < 0 else j_body.substring(colon + 1, length)
    head_end = length if colon < 0 else colon
    if bang < 0:
        return [j_body.substring(0, head_end), "", spec]
    conv = j_body.substring(bang + 1, head_end)
    if conv != "s" and conv != "r" and conv != "a":
        raise IllegalArgumentException("Unknown conversion specifier " + conv)
    return [j_body.substring(0, bang), conv, spec]


def _split_field_root(field_name: str) -> list[str]:
    j_name = cast(String, field_name)
    length = j_name.length()
    pos = 0
    while pos < length:
        cp = j_name.codePointAt(pos)
        if cp == 46 or cp == 91:
            return [j_name.substring(0, pos), j_name.substring(pos, length)]
        pos = pos + Character.charCount(cp)
    return [field_name, ""]


def _format_getattr(obj: Object, attr: str) -> Object:
    if obj is None:
        raise NullPointerException(
            "'NoneType' object has no attribute '" + attr + "'"
        )
    try:
        method = obj.getClass().getMethod(attr, None)
        return method.invoke(obj, None)
    except InvocationTargetException as exc:
        cause = exc.getCause()
        if cause is not None:
            raise cause  # noqa: B904
        raise
    except Exception:
        raise NullPointerException(  # noqa: B904
            "'"
            + obj.getClass().getSimpleName()
            + "' object has no attribute '"
            + attr
            + "'"
        )


def _format_getitem_int(obj: Object, idx: int) -> Object:
    if isinstance(obj, Map):
        return dict_item(obj, find_key(obj, Integer.valueOf(idx)))
    if isinstance(obj, String):
        j_str = cast(String, obj)
        if idx >= j_str.length():
            raise IndexOutOfBoundsException("string index out of range")
        return j_str.substring(idx, idx + 1)
    if isinstance(obj, List):
        lst = cast(List, obj)
        if idx >= lst.size():
            raise IndexOutOfBoundsException("list index out of range")
        return lst.get(idx)
    if is_array(obj):
        arr = as_array(obj)
        if idx >= len(arr):
            raise IndexOutOfBoundsException("tuple index out of range")
        return arr[idx]
    raise ClassCastException(
        "'" + obj.getClass().getSimpleName() + "' object is not subscriptable"
    )


def _format_getitem(obj: Object, key_text: str) -> Object:
    if obj is None:
        raise ClassCastException("'NoneType' object is not subscriptable")
    if _is_all_ascii_digits(key_text):
        return _format_getitem_int(obj, _parse_nonneg_int(key_text))
    if isinstance(obj, Map):
        return dict_item(obj, key_text)
    raise ClassCastException(
        "'" + obj.getClass().getSimpleName() + "' object is not subscriptable"
    )


def _read_attr_end(j_rest: String, start: int, length: int) -> int:
    pos = start
    while pos < length:
        nc = j_rest.codePointAt(pos)
        if nc == 46 or nc == 91:
            break
        pos = pos + Character.charCount(nc)
    if pos == start:
        raise IllegalArgumentException("Empty attribute in format string")
    return pos


def _read_index_end(j_rest: String, start: int) -> int:
    close = j_rest.indexOf("]", start)
    if close < 0:
        raise IllegalArgumentException("Missing ']' in format string")
    if close == start:
        raise IllegalArgumentException("Empty attribute in format string")
    return close


def _resolve_field_rest(obj: Object, rest: str) -> Object:
    j_rest = cast(String, rest)
    length = j_rest.length()
    pos = 0
    current = obj
    while pos < length:
        cp = j_rest.codePointAt(pos)
        if cp == 46:
            end = _read_attr_end(j_rest, pos + 1, length)
            current = _format_getattr(current, j_rest.substring(pos + 1, end))
            pos = end
        elif cp == 91:
            close = _read_index_end(j_rest, pos + 1)
            current = _format_getitem(current, j_rest.substring(pos + 1, close))
            pos = close + 1
        else:
            raise IllegalArgumentException(
                "Only '.' or '[' may follow ']' in format field specifier"
            )
    return current


def _resolve_format_root(
    root: str,
    args: tuple[Object, ...],
    kwargs: Map,
    mapping_mode: bool,
    state: list[int],
) -> Object:
    if mapping_mode:
        if len(root) == 0:
            raise IllegalArgumentException("Format string contains positional fields")
        return dict_item(kwargs, root)
    if len(root) == 0:
        if state[0] == 2:
            raise IllegalArgumentException(
                "cannot switch from manual field specification to automatic field numbering"
            )
        state[0] = 1
        idx = state[1]
        state[1] = idx + 1
        if idx >= len(args):
            raise IndexOutOfBoundsException(
                "Replacement index "
                + str(idx)
                + " out of range for positional args tuple"
            )
        return args[idx]
    if _is_all_ascii_digits(root):
        if state[0] == 1:
            raise IllegalArgumentException(
                "cannot switch from automatic field numbering to manual field specification"
            )
        state[0] = 2
        idx = _parse_nonneg_int(root)
        if idx >= len(args):
            raise IndexOutOfBoundsException(
                "Replacement index " + root + " out of range for positional args tuple"
            )
        return args[idx]
    return dict_item(kwargs, root)


def _apply_format_conversion(value: Object, conv: str) -> Object:
    if len(conv) == 0:
        return value
    if conv == "s":
        return text(value)
    if conv == "r":
        return represent(value)
    return _ascii_text(value)


def _expand_nested_spec(
    spec: str,
    args: tuple[Object, ...],
    kwargs: Map,
    mapping_mode: bool,
    state: list[int],
    depth: int,
) -> str:
    j_spec = cast(String, spec)
    if j_spec.indexOf("{") < 0 and j_spec.indexOf("}") < 0:
        return spec
    spec_buf = StringBuilder()
    _format_template_into(spec, args, kwargs, mapping_mode, state, spec_buf, depth + 1)
    return spec_buf.toString()


def _emit_format_field(
    body: str,
    args: tuple[Object, ...],
    kwargs: Map,
    mapping_mode: bool,
    state: list[int],
    out: StringBuilder,
    depth: int,
) -> None:
    parts = _split_format_field(body)
    root_rest = _split_field_root(parts[0])
    val = _resolve_format_root(root_rest[0], args, kwargs, mapping_mode, state)
    if len(root_rest[1]) > 0:
        val = _resolve_field_rest(val, root_rest[1])
    val = _apply_format_conversion(val, parts[1])
    spec = _expand_nested_spec(parts[2], args, kwargs, mapping_mode, state, depth)
    out.append(format_value(val, spec))


def _format_template_into(
    template: str,
    args: tuple[Object, ...],
    kwargs: Map,
    mapping_mode: bool,
    state: list[int],
    out: StringBuilder,
    depth: int,
) -> None:
    if depth > 2:
        raise IllegalArgumentException("Max string recursion exceeded")
    j_tmpl = cast(String, template)
    length = j_tmpl.length()
    pos = 0
    while pos < length:
        cp = j_tmpl.codePointAt(pos)
        if cp == 123:
            if pos + 1 < length and j_tmpl.codePointAt(pos + 1) == 123:
                out.append("{")
                pos = pos + 2
                continue
            end = _find_balanced(
                j_tmpl, pos + 1, length, 123, 125, "Single '{' encountered in format string"
            )
            _emit_format_field(
                j_tmpl.substring(pos + 1, end), args, kwargs, mapping_mode, state, out, depth
            )
            pos = end + 1
            continue
        if cp == 125:
            if pos + 1 < length and j_tmpl.codePointAt(pos + 1) == 125:
                out.append("}")
                pos = pos + 2
                continue
            raise IllegalArgumentException("Single '}' encountered in format string")
        out.appendCodePoint(cp)
        pos = pos + Character.charCount(cp)


def str_format(template: str, /, *args: Object, **kwargs: Object) -> str:
    """Runtime ``str.format(*args, **kwargs)``."""
    out = StringBuilder()
    _format_template_into(template, args, cast(Map, kwargs), False, [0, 0], out, 0)
    return out.toString()


def str_format_map(template: str, mapping: Object) -> str:
    """Runtime ``str.format_map(mapping)``."""
    if mapping is None or not isinstance(mapping, Map):
        raise ClassCastException("format_map() argument must be a mapping")
    out = StringBuilder()
    _format_template_into(template, (), mapping, True, [0, 0], out, 0)
    return out.toString()


def _pct_next_arg(
    arg: Object, is_tup: bool, tup_items: list[Object], idx_box: list[int]
) -> Object:
    idx = idx_box[0]
    if is_tup:
        if idx >= len(tup_items):
            raise ClassCastException("not enough arguments for format string")
        idx_box[0] = idx + 1
        return tup_items[idx]
    if idx > 0:
        raise ClassCastException("not enough arguments for format string")
    idx_box[0] = 1
    return arg


def _pct_star_int(val: Object) -> int:
    if isinstance(val, Boolean):
        return 1 if val.booleanValue() else 0
    if isinstance(val, Integer):
        return val.intValue()
    if isinstance(val, Long):
        return int(val.longValue())
    raise ClassCastException("* wants int")


def _fmt_long_pct(
    value: long,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    precision: int,
    kind: str,
) -> str:
    digits = _long_digits(value, kind)
    extra = precision - len(digits)
    if extra > 0:
        padded = StringBuilder()
        _append_repeat(padded, "0", extra)
        padded.append(digits)
        digits = padded.toString()
    prefix = _fmt_sign_prefix(value < 0, sign) + _int_base_prefix(alt, kind)
    return _fmt_pad_aligned(digits, prefix, " ", align, zero, width)


def _format_pct_int(
    val: Object,
    conv: str,
    alt: bool,
    zero: bool,
    left_align: bool,
    sign: str,
    width: int,
    precision: int,
) -> str:
    eff_kind = "d" if (conv == "d" or conv == "i" or conv == "u") else conv
    eff_zero = zero and not left_align and precision < 0
    eff_align = "<" if left_align else ""
    if isinstance(val, Long):
        return _fmt_long_pct(
            val.longValue(), eff_align, sign, alt, eff_zero, width, precision, eff_kind
        )
    if isinstance(val, Boolean):
        ival = 1 if val.booleanValue() else 0
        return fmt_int(
            ival, " ", eff_align, sign, alt, eff_zero, width, "", precision, eff_kind
        )
    if isinstance(val, Integer):
        return fmt_int(
            val.intValue(),
            " ",
            eff_align,
            sign,
            alt,
            eff_zero,
            width,
            "",
            precision,
            eff_kind,
        )
    if isinstance(val, Float | Double) and eff_kind == "d":
        ival = fmt_float_to_int(wide(val))
        return fmt_int(
            ival, " ", eff_align, sign, alt, eff_zero, width, "", precision, "d"
        )
    raise ClassCastException("%" + conv + " format: an integer is required")


def _format_pct_char(val: Object, left_align: bool, width: int) -> str:
    align = "<" if left_align else ">"
    if isinstance(val, String):
        return fmt_pct_char_str(val, " ", align, width)
    if isinstance(val, Boolean):
        return fmt_char(1 if val.booleanValue() else 0, " ", align, width)
    if isinstance(val, Integer):
        return fmt_char(val.intValue(), " ", align, width)
    if isinstance(val, Long):
        lval = val.longValue()
        if lval < 0 or lval > 1114111:
            raise ArithmeticException("%c arg not in range(0x110000)")
        return fmt_char(int(lval), " ", align, width)
    raise ClassCastException("%c requires int or char")


def _format_pct_float(
    val: Object,
    conv: str,
    alt: bool,
    zero: bool,
    left_align: bool,
    sign: str,
    width: int,
    precision: int,
) -> str:
    if not isinstance(val, Number | Boolean):
        raise ClassCastException("must be real number")
    dval = (
        (1.0 if val.booleanValue() else 0.0)
        if isinstance(val, Boolean)
        else wide(val)
    )
    return fmt_float(
        dval,
        " ",
        "<" if left_align else "",
        sign,
        alt,
        zero and not left_align,
        width,
        "",
        precision,
        conv,
    )


def _format_pct_item(
    val: Object,
    conv: str,
    alt: bool,
    zero: bool,
    left_align: bool,
    sign: str,
    width: int,
    precision: int,
) -> str:
    text_align = "<" if left_align else ">"
    if conv == "s":
        return fmt_str(text(val), " ", text_align, width, precision)
    if conv == "r":
        return fmt_str(represent(val), " ", text_align, width, precision)
    if conv == "a":
        return fmt_str(_ascii_text(val), " ", text_align, width, precision)
    if conv == "c":
        return _format_pct_char(val, left_align, width)
    if len(conv) == 1 and cast(String, "diuoxX").indexOf(conv) >= 0:
        return _format_pct_int(
            val, conv, alt, zero, left_align, sign, width, precision
        )
    if len(conv) == 1 and cast(String, "eEfFgG").indexOf(conv) >= 0:
        return _format_pct_float(
            val, conv, alt, zero, left_align, sign, width, precision
        )
    raise IllegalArgumentException("unsupported format character '" + conv + "'")


def _parse_pct_flags(j_tmpl: String, pos: int, length: int) -> list[int]:
    """Return ``[new_pos, alt, zero, left_align, sign_code]``."""
    alt = 0
    zero = 0
    left = 0
    sign_code = 0
    while pos < length:
        cp = j_tmpl.codePointAt(pos)
        if cp == 35:
            alt = 1
        elif cp == 48:
            zero = 1
        elif cp == 45:
            left = 1
        elif cp == 43:
            sign_code = 2
        elif cp == 32:
            if sign_code == 0:
                sign_code = 1
        else:
            break
        pos = pos + 1
    return [pos, alt, zero, left, sign_code]


def _parse_pct_width(
    j_tmpl: String,
    pos: int,
    length: int,
    arg: Object,
    is_tup: bool,
    tup_items: list[Object],
    idx_box: list[int],
) -> list[int]:
    """Return ``[width, new_pos, force_left]``."""
    if pos < length and j_tmpl.codePointAt(pos) == 42:
        width = _pct_star_int(_pct_next_arg(arg, is_tup, tup_items, idx_box))
        if width < 0:
            return [-width, pos + 1, 1]
        return [width, pos + 1, 0]
    w_res = _parse_spec_uint(j_tmpl, pos, length, "width")
    return [w_res[0], w_res[1], 0]


def _parse_pct_precision(
    j_tmpl: String,
    pos: int,
    length: int,
    arg: Object,
    is_tup: bool,
    tup_items: list[Object],
    idx_box: list[int],
) -> list[int]:
    """Return ``[precision, new_pos]``."""
    if pos >= length or j_tmpl.codePointAt(pos) != 46:
        return [-1, pos]
    pos = pos + 1
    if pos < length and j_tmpl.codePointAt(pos) == 42:
        prec = _pct_star_int(_pct_next_arg(arg, is_tup, tup_items, idx_box))
        return [0 if prec < 0 else prec, pos + 1]
    p_res = _parse_spec_uint(j_tmpl, pos, length, "precision")
    return [p_res[0] if p_res[1] > pos else 0, p_res[1]]


def _skip_pct_length_mod(j_tmpl: String, pos: int, length: int) -> int:
    if pos >= length:
        return pos
    mod_cp = j_tmpl.codePointAt(pos)
    if mod_cp == 104 or mod_cp == 108 or mod_cp == 76:
        return pos + 1
    return pos


def _consume_pct_spec(
    j_tmpl: String,
    pos: int,
    length: int,
    arg: Object,
    is_tup: bool,
    tup_items: list[Object],
    is_map: bool,
    idx_box: list[int],
    used_map_box: list[int],
    out: StringBuilder,
) -> int:
    has_key = False
    map_key = ""
    if pos < length and j_tmpl.codePointAt(pos) == 40:
        key_end = _find_balanced(j_tmpl, pos + 1, length, 40, 41, "incomplete format key")
        map_key = j_tmpl.substring(pos + 1, key_end)
        pos = key_end + 1
        has_key = True
        used_map_box[0] = 1
        if not is_map:
            raise ClassCastException("format requires a mapping")
    flags = _parse_pct_flags(j_tmpl, pos, length)
    w_info = _parse_pct_width(j_tmpl, flags[0], length, arg, is_tup, tup_items, idx_box)
    p_info = _parse_pct_precision(j_tmpl, w_info[1], length, arg, is_tup, tup_items, idx_box)
    pos = _skip_pct_length_mod(j_tmpl, p_info[1], length)
    if pos >= length:
        raise IllegalArgumentException("incomplete format")
    conv_end = pos + Character.charCount(j_tmpl.codePointAt(pos))
    conv = j_tmpl.substring(pos, conv_end)
    val = (
        dict_item(cast(Map, arg), map_key)
        if has_key
        else _pct_next_arg(arg, is_tup, tup_items, idx_box)
    )
    sign = "+" if flags[4] == 2 else (" " if flags[4] == 1 else "")
    out.append(
        _format_pct_item(
            val,
            conv,
            flags[1] == 1,
            flags[2] == 1,
            flags[3] == 1 or w_info[2] == 1,
            sign,
            w_info[0],
            p_info[0],
        )
    )
    return conv_end


def percent_format(template: str, arg: Object) -> str:
    """Runtime ``template % arg`` matching CPython's printf-style formatting."""
    j_tmpl = cast(String, template)
    length = j_tmpl.length()
    is_tup = is_tuple(arg)
    tup_items: list[Object] = as_array(arg) if is_tup else []
    is_map = isinstance(arg, Map)
    idx_box = [0]
    used_map_box = [0]
    out = StringBuilder()
    pos = 0
    while pos < length:
        cp = j_tmpl.codePointAt(pos)
        if cp != 37:
            out.appendCodePoint(cp)
            pos = pos + Character.charCount(cp)
            continue
        if pos + 1 >= length:
            raise IllegalArgumentException("incomplete format")
        if j_tmpl.codePointAt(pos + 1) == 37:
            out.append("%")
            pos = pos + 2
            continue
        pos = _consume_pct_spec(
            j_tmpl,
            pos + 1,
            length,
            arg,
            is_tup,
            tup_items,
            is_map,
            idx_box,
            used_map_box,
            out,
        )
    if used_map_box[0] == 0:
        if is_tup and idx_box[0] < len(tup_items):
            raise ClassCastException(
                "not all arguments converted during string formatting"
            )
        if not is_tup and not is_map and idx_box[0] == 0:
            raise ClassCastException(
                "not all arguments converted during string formatting"
            )
    return out.toString()


def _bytes_map_item(items: Map, key: bytes) -> Object:
    if items.containsKey(key):
        return items.get(key)
    for held in items.keySet().toArray():
        if _is_bytes(held):
            held_bytes = cast(bytes, held)
            if len(held_bytes) == len(key) and _has_at(held_bytes, key, 0):
                return items.get(held)
    raise KeyError(key)


def _write_bytes_padded(
    out: ByteArrayOutputStream,
    data: bytes,
    left_align: bool,
    width: int,
    precision: int,
) -> None:
    take = len(data)
    if precision >= 0 and precision < take:
        take = precision
    pad = width - take
    if not left_align:
        rem = pad
        while rem > 0:
            out.write(32)
            rem = rem - 1
    if take > 0:
        out.write(data, 0, take)
    if left_align:
        rem = pad
        while rem > 0:
            out.write(32)
            rem = rem - 1


def _write_ascii_str(out: ByteArrayOutputStream, text_val: str) -> None:
    raw = str_encode(text_val, "ISO-8859-1")
    if len(raw) > 0:
        out.write(raw, 0, len(raw))


def _bpct_char_code(val: Object) -> int:
    if isinstance(val, Boolean):
        return 1 if val.booleanValue() else 0
    if isinstance(val, Integer):
        code = val.intValue()
    elif isinstance(val, Long):
        lval = val.longValue()
        if lval < 0 or lval > 255:
            raise ArithmeticException("%c arg not in range(256)")
        code = int(lval)
    else:
        raise ClassCastException(
            "%c requires an integer in range(256) or a single byte"
        )
    if code < 0 or code > 255:
        raise ArithmeticException("%c arg not in range(256)")
    return code


def _write_bpct_char(
    out: ByteArrayOutputStream, val: Object, left_align: bool, width: int
) -> None:
    if _is_bytes(val):
        raw = cast(bytes, val)
        if len(raw) != 1:
            raise ClassCastException(
                "%c requires an integer in range(256) or a single byte"
            )
        _write_bytes_padded(out, raw, left_align, width, -1)
        return
    single = ByteArrayOutputStream()
    single.write(_bpct_char_code(val))
    _write_bytes_padded(out, single.toByteArray(), left_align, width, -1)


def _write_bpct_item(
    out: ByteArrayOutputStream,
    val: Object,
    conv_code: int,
    alt: bool,
    zero: bool,
    left_align: bool,
    sign: str,
    width: int,
    precision: int,
) -> None:
    if conv_code == 98 or conv_code == 115:
        if not _is_bytes(val):
            raise ClassCastException("%b requires a bytes-like object")
        _write_bytes_padded(out, cast(bytes, val), left_align, width, precision)
        return
    if conv_code == 97 or conv_code == 114:
        raw = str_encode(_ascii_text(val), "ISO-8859-1")
        _write_bytes_padded(out, raw, left_align, width, precision)
        return
    if conv_code == 99:
        _write_bpct_char(out, val, left_align, width)
        return
    conv = chr(conv_code)
    if cast(String, "diuoxX").indexOf(conv) >= 0:
        _write_ascii_str(
            out,
            _format_pct_int(val, conv, alt, zero, left_align, sign, width, precision),
        )
        return
    if cast(String, "eEfFgG").indexOf(conv) >= 0:
        _write_ascii_str(
            out,
            _format_pct_float(
                val, conv, alt, zero, left_align, sign, width, precision
            ),
        )
        return
    raise IllegalArgumentException("unsupported format character '" + conv + "'")


def _consume_bpct_spec(
    template: bytes,
    j_tmpl: String,
    pos: int,
    length: int,
    arg: Object,
    is_tup: bool,
    tup_items: list[Object],
    is_map: bool,
    idx_box: list[int],
    used_map_box: list[int],
    out: ByteArrayOutputStream,
) -> int:
    has_key = False
    map_key = b""
    if pos < length and template[pos] == 40:
        key_end = _find_balanced(j_tmpl, pos + 1, length, 40, 41, "incomplete format key")
        map_key = template[pos + 1 : key_end]
        pos = key_end + 1
        has_key = True
        used_map_box[0] = 1
        if not is_map:
            raise ClassCastException("format requires a mapping")
    flags = _parse_pct_flags(j_tmpl, pos, length)
    w_info = _parse_pct_width(j_tmpl, flags[0], length, arg, is_tup, tup_items, idx_box)
    p_info = _parse_pct_precision(
        j_tmpl, w_info[1], length, arg, is_tup, tup_items, idx_box
    )
    pos = _skip_pct_length_mod(j_tmpl, p_info[1], length)
    if pos >= length:
        raise IllegalArgumentException("incomplete format")
    val = (
        _bytes_map_item(cast(Map, arg), map_key)
        if has_key
        else _pct_next_arg(arg, is_tup, tup_items, idx_box)
    )
    sign = "+" if flags[4] == 2 else (" " if flags[4] == 1 else "")
    _write_bpct_item(
        out,
        val,
        template[pos],
        flags[1] == 1,
        flags[2] == 1,
        flags[3] == 1 or w_info[2] == 1,
        sign,
        w_info[0],
        p_info[0],
    )
    return pos + 1


def _check_bpct_remaining(
    used_map: int, is_tup: bool, is_map: bool, idx: int, tup_len: int
) -> None:
    if used_map != 0:
        return
    if is_tup and idx < tup_len:
        raise ClassCastException(
            "not all arguments converted during bytes formatting"
        )
    if not is_tup and not is_map and idx == 0:
        raise ClassCastException(
            "not all arguments converted during bytes formatting"
        )


def bytes_percent_format(template: bytes, arg: Object) -> bytes:
    """Runtime ``bytes % arg`` matching CPython PEP 461 formatting."""
    j_tmpl = String(template, "ISO-8859-1")
    length = len(template)
    is_tup = is_tuple(arg)
    tup_items: list[Object] = as_array(arg) if is_tup else []
    is_map = isinstance(arg, Map)
    idx_box = [0]
    used_map_box = [0]
    out = ByteArrayOutputStream()
    pos = 0
    while pos < length:
        code = template[pos]
        if code != 37:
            out.write(code)
            pos = pos + 1
            continue
        if pos + 1 >= length:
            raise IllegalArgumentException("incomplete format")
        if template[pos + 1] == 37:
            out.write(37)
            pos = pos + 2
            continue
        pos = _consume_bpct_spec(
            template,
            j_tmpl,
            pos + 1,
            length,
            arg,
            is_tup,
            tup_items,
            is_map,
            idx_box,
            used_map_box,
            out,
        )
    _check_bpct_remaining(
        used_map_box[0], is_tup, is_map, idx_box[0], len(tup_items)
    )
    return out.toByteArray()


def is_ui_thread() -> bool:
    return False


def is_pool_thread() -> bool:
    return False


def pool_signal() -> None:
    """Wake each pool thread that waits in ``Promise.get``."""
    return


def pool_watch(delta: int) -> None:
    """Count the pool threads in ``Promise.get``. No signal is sent for 0."""
    _ = delta


def pool_epoch() -> int:
    """Return the number of signals. Read it before you look for work."""
    return 0


def pool_take(epoch: int) -> Runnable:
    """Wait for a signal after ``epoch``, and return ``None``.

    When all pool threads wait here, one gets a task of the queue.
    """
    _ = epoch
    return cast(Runnable, None)


def _run_helped(task: Runnable) -> None:
    if task is None:
        return
    try:
        run_task(task)
    except Throwable as error:
        report_error(error)


def schedule_delay(delay_ms: int, task: Runnable) -> Object:
    _ = delay_ms
    _ = task
    return cast(Object, None)


def cancel_delay(handle: Object) -> None:
    _ = handle


def warm_pool() -> None:
    return


def run_task(task: Runnable) -> None:
    _ = task


def report_error(error: Throwable) -> None:
    _ = error


def watch_error(
    promise: Object,
    error: Throwable,
    observed: AtomicBoolean,
    reported: AtomicBoolean,
) -> None:
    _ = promise
    _ = error
    _ = observed
    _ = reported


def check_not_ui_thread() -> None:
    if is_ui_thread():
        raise RuntimeError(
            "asyncio.run() would block the UI thread. Call the async function"
            " without waiting, and use runOnUiThread for the result"
        )


def check_run_thread() -> None:
    check_not_ui_thread()
    if is_pool_thread():
        raise RuntimeError(
            "asyncio.run() cannot be called from a running event loop"
        )


def enter_inline(task: Promise) -> Promise:
    return task


def swap_current_task(task: Promise) -> Promise:
    return task


def current_task() -> Promise:
    return cast(Promise, None)


def caller_task() -> Promise:
    me = current_task()
    if me is not None and me.caller is not None:
        return me.caller
    return me


def io_executor() -> ExecutorService:
    return executor()


def submit_io(task: Runnable) -> None:
    io_executor().execute(task)


def slot_get(key: str) -> Object | None:
    return cast(Object, None)


def slot_set(key: str, value: Object | None) -> None:
    return


def slot_lock(key: str) -> Semaphore:
    return Semaphore(1, True)


def cancel_if_promise(item: Object) -> None:
    if isinstance(item, Promise):
        item.cancel()


def cancel_all(items: ArrayList) -> None:
    i = 0
    n = items.size()
    while i < n:
        cancel_if_promise(items.get(i))
        i = i + 1


def submit(task: Runnable) -> None:
    executor().execute(task)


def anext_default(source: Promise, value: Object) -> Promise:
    result = Promise()
    task = _AnextDefaultTask(source, value, result)
    result.set_waiting(source)
    if not source.then(task):
        task.run()
    return result


def close_iterator(it: Object) -> None:
    if isinstance(it, AutoCloseable):
        it.close()


def close_implicit(it: Object) -> None:
    if not isinstance(it, AutoCloseable):
        return
    try:
        it.close()
    except Throwable as error:
        err = System.err
        err.println(error)


def aclose_promise(thing: Object) -> Promise:
    method = thing.getClass().getMethod("aclose", None)
    try:
        result = method.invoke(thing, None)
    except InvocationTargetException as error:
        cause = error.getCause()
        if cause is not None:
            raise cause  # noqa: B904
        raise
    if isinstance(result, Promise):
        return result
    return resolved(cast(Object, None))


def aclose_object(thing: Object) -> None:
    aclose_promise(thing).get()


class Slice:  # noqa: PLW1641
    """Runtime representation of a Python ``slice(start, stop, step)`` object."""

    start: int | None
    stop: int | None
    step: int | None

    def __init__(
        self, start: int | None, stop: int | None, step: int | None
    ) -> None:
        self.start = start
        self.stop = stop
        self.step = step

    def indices(self, length: int) -> tuple[int, int, int]:
        if length < 0:
            raise IllegalArgumentException("length should not be negative")
        step = 1 if self.step is None else self.step
        if step == 0:
            raise IllegalArgumentException("slice step cannot be zero")
        lo = slice_start(
            length,
            0 if self.start is None else self.start,
            step,
            0 if self.start is None else 1,
        )
        hi = slice_stop(
            length,
            0 if self.stop is None else self.stop,
            step,
            0 if self.stop is None else 1,
        )
        return (lo, hi, step)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Slice):
            return False
        return (
            same(self.start, other.start)
            and same(self.stop, other.stop)
            and same(self.step, other.step)
        )

    def __str__(self) -> str:
        return (
            "slice("
            + str(self.start)
            + ", "
            + str(self.stop)
            + ", "
            + str(self.step)
            + ")"
        )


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
