def main(args: list[str]) -> None:
    try:
        raise ValueError("bad")
    except ValueError as e:
        print("caught", e)
    try:
        print(int("x"))
    except ValueError:
        print("value")
    try:
        print({"a": 1}["b"])
    except KeyError:
        print("key")
    try:
        print([1][3])
    except IndexError:
        print("index")
    try:
        raise RuntimeError("r")
    except Exception as e:
        print(str(e))
    try:
        raise KeyError("missing")
    except RuntimeError:
        print("wrong-runtime")
    except KeyError as e:
        print("key-msg", str(e), repr(e))
    try:
        raise KeyError(42)
    except LookupError as e:
        print("lookup-key", isinstance(e, LookupError), str(e))
    try:
        print([1][3])
    except LookupError as e:
        print("lookup-idx", isinstance(e, LookupError))
    try:
        raise StopIteration("done")
    except StopIteration as e:
        print("stop-msg", str(e))
    try:
        raise ValueError(3)
    except ValueError as e:
        print("val-int", str(e))
    try:
        raise ValueError("oops")
    except ValueError as e:
        print("val-repr", repr(e))
