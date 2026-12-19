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
