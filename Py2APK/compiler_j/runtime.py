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

RUNTIME_METHODS = {
    "order_with": _ORDER_WITH,
    "next_or": _NEXT_OR,
    "floor_div": _FLOOR_DIV,
    "floor_mod": _FLOOR_MOD,
    "truth": _TRUTH,
    "is_ui_thread": _IS_UI_THREAD,
}
"""The text that replaces each method of the same name in ``py2apk.py``."""
