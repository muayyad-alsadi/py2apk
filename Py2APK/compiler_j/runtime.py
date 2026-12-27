"""Jasmin text of the ``py2apk`` methods that the subset cannot write."""

from __future__ import annotations

# The next item of an iterator, or the second argument at the end.
_NEXT_OR = """\
.method public static next_or(Ljava/util/Iterator;Ljava/lang/Object;)Ljava/lang/Object;
    .limit stack 2
    .limit locals 2
.catch java/util/NoSuchElementException from L_next to L_got using L_end
L_next:
    aload_0
    invokeinterface java/util/Iterator/next()Ljava/lang/Object; 1
L_got:
    areturn
L_end:
    pop
    aload_1
    areturn
.end method
"""

# Python rounds a quotient down, and the remainder has the divisor sign.
_FLOOR_DIV = """\
.method public static floor_div(II)I
    .limit stack 2
    .limit locals 2
    iload_0
    iload_1
    invokestatic py2apk/floor_mod(II)I
    iload_0
    swap
    isub
    iload_1
    idiv
    ireturn
.end method

.method public static floor_div(JJ)J
    .limit stack 6
    .limit locals 4
    lload_0
    lload_0
    lload_2
    invokestatic py2apk/floor_mod(JJ)J
    lsub
    lload_2
    ldiv
    lreturn
.end method
"""

_FLOOR_MOD = """\
.method public static floor_mod(II)I
    .limit stack 2
    .limit locals 3
    iload_0
    iload_1
    irem
    istore_2
    iload_2
    ifeq L_done
    iload_2
    iload_1
    ixor
    ifge L_done
    iload_2
    iload_1
    iadd
    ireturn
L_done:
    iload_2
    ireturn
.end method

.method public static floor_mod(JJ)J
    .limit stack 4
    .limit locals 6
    lload_0
    lload_2
    lrem
    lstore 4
    lload 4
    lconst_0
    lcmp
    ifeq L_done
    lload 4
    lload_2
    lxor
    lconst_0
    lcmp
    ifge L_done
    lload 4
    lload_2
    ladd
    lreturn
L_done:
    lload 4
    lreturn
.end method
"""

# The truth of a value that has the type ``Object``.
_TRUTH = """\
.method public static truth(Ljava/lang/Object;)Z
    .limit stack 4
    .limit locals 1
    aload_0
    ifnull L_false
    aload_0
    instanceof java/lang/Boolean
    ifeq L_number
    aload_0
    checkcast java/lang/Boolean
    invokevirtual java/lang/Boolean/booleanValue()Z
    ireturn
L_number:
    aload_0
    instanceof java/lang/Number
    ifeq L_text
    aload_0
    checkcast java/lang/Number
    invokevirtual java/lang/Number/doubleValue()D
    dconst_0
    dcmpl
    ifeq L_false
    goto L_true
L_text:
    aload_0
    instanceof java/lang/CharSequence
    ifeq L_list
    aload_0
    checkcast java/lang/CharSequence
    invokeinterface java/lang/CharSequence/length()I 1
    ifeq L_false
    goto L_true
L_list:
    aload_0
    instanceof java/util/Collection
    ifeq L_map
    aload_0
    checkcast java/util/Collection
    invokeinterface java/util/Collection/size()I 1
    ifeq L_false
    goto L_true
L_map:
    aload_0
    instanceof java/util/Map
    ifeq L_array
    aload_0
    checkcast java/util/Map
    invokeinterface java/util/Map/size()I 1
    ifeq L_false
    goto L_true
L_array:
    aload_0
    invokestatic py2apk/bare(Ljava/lang/Object;)Ljava/lang/Object;
    astore_0
    aload_0
    invokevirtual java/lang/Object/getClass()Ljava/lang/Class;
    invokevirtual java/lang/Class/isArray()Z
    ifeq L_true
    aload_0
    invokestatic java/lang/reflect/Array/getLength(Ljava/lang/Object;)I
    ifeq L_false
L_true:
    iconst_1
    ireturn
L_false:
    iconst_0
    ireturn
.end method
"""

# ``left < right`` with the methods of the class of ``left``: 1 is true, 0 is
# false, 2 is NotImplemented, and 3 shows that the class has no such method.
_ORDER_WITH = """\
.method public static order_with(Ljava/lang/Object;Ljava/lang/Object;I)I
    .limit stack 3
    .limit locals 3
    aload_0
    instanceof py2apk/Ordered
    ifne L_ordered
    iconst_3
    ireturn
L_ordered:
    aload_0
    checkcast py2apk/Ordered
    iload_2
    aload_1
    invokeinterface py2apk/Ordered/order_with(ILjava/lang/Object;)I 3
    ireturn
.end method
"""

_IS_UI_THREAD = """.method public static is_ui_thread()Z
    .limit stack 1
    .limit locals 0
    invokestatic py2apk$LooperHolder/isUiThread()Z
    ireturn
.end method
"""

_IS_POOL_THREAD = """.method public static is_pool_thread()Z
    .limit stack 1
    .limit locals 0
    invokestatic java/lang/Thread/currentThread()Ljava/lang/Thread;
    instanceof py2apk$PoolThread
    ireturn
.end method
"""

_POOL_SIGNAL = """.method public static pool_signal()V
    .limit stack 0
    .limit locals 0
    invokestatic py2apk$PoolHelp/signal()V
    return
.end method
"""

_POOL_WATCH = """.method public static pool_watch(I)V
    .limit stack 2
    .limit locals 1
    getstatic py2apk$PoolHelp/WATCHERS Ljava/util/concurrent/atomic/AtomicInteger;
    iload_0
    invokevirtual java/util/concurrent/atomic/AtomicInteger/addAndGet(I)I
    pop
    return
.end method
"""

_POOL_EPOCH = """.method public static pool_epoch()I
    .limit stack 1
    .limit locals 0
    getstatic py2apk$PoolHelp/epoch I
    ireturn
.end method
"""

_POOL_TAKE = """.method public static pool_take(I)Ljava/lang/Runnable;
    .limit stack 1
    .limit locals 1
    iload_0
    invokestatic py2apk$PoolHelp/take(I)Ljava/lang/Runnable;
    areturn
.end method
"""

_SCHEDULE_DELAY = """.method public static schedule_delay(ILjava/lang/Runnable;)Ljava/lang/Object;
    .limit stack 5
    .limit locals 2
    getstatic py2apk$TimerHolder/TIMER Ljava/util/concurrent/ScheduledThreadPoolExecutor;
    aload_1
    iload_0
    i2l
    getstatic java/util/concurrent/TimeUnit/MILLISECONDS Ljava/util/concurrent/TimeUnit;
    invokevirtual java/util/concurrent/ScheduledThreadPoolExecutor/schedule(Ljava/lang/Runnable;JLjava/util/concurrent/TimeUnit;)Ljava/util/concurrent/ScheduledFuture;
    areturn
.end method
"""

_CANCEL_DELAY = """.method public static cancel_delay(Ljava/lang/Object;)V
    .limit stack 2
    .limit locals 1
    aload_0
    ifnull L_cancel_delay_done
    aload_0
    checkcast java/util/concurrent/Future
    iconst_0
    invokeinterface java/util/concurrent/Future/cancel(Z)Z 2
    pop
L_cancel_delay_done:
    return
.end method
"""

_WARM_POOL = """.method public static warm_pool()V
    .limit stack 0
    .limit locals 0
    invokestatic py2apk$ExecutorHolder/warmUp()V
    return
.end method
"""

_REPORT_ERROR = """.method public static report_error(Ljava/lang/Throwable;)V
    .limit stack 2
    .limit locals 1
    aload_0
    getstatic java/lang/System/err Ljava/io/PrintStream;
    invokevirtual java/lang/Throwable/printStackTrace(Ljava/io/PrintStream;)V
    return
.end method
"""

_WATCH_ERROR = """.method public static watch_error(Ljava/lang/Object;Ljava/lang/Throwable;Ljava/util/concurrent/atomic/AtomicBoolean;Ljava/util/concurrent/atomic/AtomicBoolean;)V
    .limit stack 4
    .limit locals 4
    aload_0
    aload_1
    aload_2
    aload_3
    invokestatic py2apk$ErrorReaper/watch(Ljava/lang/Object;Ljava/lang/Throwable;Ljava/util/concurrent/atomic/AtomicBoolean;Ljava/util/concurrent/atomic/AtomicBoolean;)V
    return
.end method
"""

_RUN_TASK = """.method public static run_task(Ljava/lang/Runnable;)V
    .limit stack 1
    .limit locals 1
    aload_0
    invokeinterface java/lang/Runnable/run()V 1
    return
.end method
"""

_ENTER_INLINE = """.method public static enter_inline(Lpy2apk/Promise;)Lpy2apk/Promise;
    .limit stack 3
    .limit locals 3
    invokestatic java/lang/Thread/currentThread()Ljava/lang/Thread;
    astore_1
    aload_1
    instanceof py2apk$PoolThread
    ifeq L_not_pool
    aload_1
    checkcast py2apk$PoolThread
    dup
    getfield py2apk$PoolThread/current_task Lpy2apk/Promise;
    astore_2
    aload_0
    aload_2
    putfield py2apk/Promise/caller Lpy2apk/Promise;
    aload_0
    putfield py2apk$PoolThread/current_task Lpy2apk/Promise;
    aload_2
    areturn
L_not_pool:
    aconst_null
    areturn
.end method
"""

_SWAP_CURRENT_TASK = """.method public static swap_current_task(Lpy2apk/Promise;)Lpy2apk/Promise;
    .limit stack 3
    .limit locals 3
    invokestatic java/lang/Thread/currentThread()Ljava/lang/Thread;
    astore_1
    aload_1
    instanceof py2apk$PoolThread
    ifeq L_not_pool
    aload_1
    checkcast py2apk$PoolThread
    dup
    getfield py2apk$PoolThread/current_task Lpy2apk/Promise;
    astore_2
    aload_0
    putfield py2apk$PoolThread/current_task Lpy2apk/Promise;
    aload_2
    areturn
L_not_pool:
    aconst_null
    areturn
.end method
"""

_CURRENT_TASK = """.method public static current_task()Lpy2apk/Promise;
    .limit stack 2
    .limit locals 1
    invokestatic java/lang/Thread/currentThread()Ljava/lang/Thread;
    astore_0
    aload_0
    instanceof py2apk$PoolThread
    ifeq L_not_pool
    aload_0
    checkcast py2apk$PoolThread
    getfield py2apk$PoolThread/current_task Lpy2apk/Promise;
    areturn
L_not_pool:
    aconst_null
    areturn
.end method
"""

_IO_EXECUTOR = """.method public static io_executor()Ljava/util/concurrent/ExecutorService;
    .limit stack 1
    .limit locals 0
    getstatic py2apk$IoExecutorHolder/instance Ljava/util/concurrent/ExecutorService;
    areturn
.end method
"""


def _submit_method(name: str, holder: str) -> str:
    """Return a method that gives its task to the pool of ``holder``."""
    return f""".method public static {name}(Ljava/lang/Runnable;)V
    .limit stack 2
    .limit locals 1
    getstatic py2apk${holder}/instance Ljava/util/concurrent/ExecutorService;
    aload_0
    invokeinterface java/util/concurrent/ExecutorService/execute(Ljava/lang/Runnable;)V 2
    return
.end method
"""


RUNTIME_METHODS = {
    "order_with": _ORDER_WITH,
    "next_or": _NEXT_OR,
    "floor_div": _FLOOR_DIV,
    "floor_mod": _FLOOR_MOD,
    "truth": _TRUTH,
    "is_ui_thread": _IS_UI_THREAD,
    "is_pool_thread": _IS_POOL_THREAD,
    "pool_signal": _POOL_SIGNAL,
    "pool_watch": _POOL_WATCH,
    "pool_epoch": _POOL_EPOCH,
    "pool_take": _POOL_TAKE,
    "schedule_delay": _SCHEDULE_DELAY,
    "cancel_delay": _CANCEL_DELAY,
    "warm_pool": _WARM_POOL,
    "report_error": _REPORT_ERROR,
    "watch_error": _WATCH_ERROR,
    "run_task": _RUN_TASK,
    "enter_inline": _ENTER_INLINE,
    "swap_current_task": _SWAP_CURRENT_TASK,
    "current_task": _CURRENT_TASK,
    "io_executor": _IO_EXECUTOR,
    "submit_io": _submit_method("submit_io", "IoExecutorHolder"),
    "slot_get": """.method public static slot_get(Ljava/lang/String;)Ljava/lang/Object;
    .limit stack 1
    .limit locals 1
    aload_0
    invokestatic py2apk$Slots/get(Ljava/lang/String;)Ljava/lang/Object;
    areturn
.end method
""",
    "slot_set": """.method public static slot_set(Ljava/lang/String;Ljava/lang/Object;)V
    .limit stack 2
    .limit locals 2
    aload_0
    aload_1
    invokestatic py2apk$Slots/set(Ljava/lang/String;Ljava/lang/Object;)V
    return
.end method
""",
    "slot_lock": """.method public static slot_lock(Ljava/lang/String;)Ljava/util/concurrent/Semaphore;
    .limit stack 1
    .limit locals 1
    aload_0
    invokestatic py2apk$Slots/lock(Ljava/lang/String;)Ljava/util/concurrent/Semaphore;
    areturn
.end method
""",
}
"""The text that replaces each method of the same name in ``py2apk.py``."""
