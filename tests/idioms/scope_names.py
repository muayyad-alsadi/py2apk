"""Names that a program takes from the builtins, in one scope only."""


def local_import(name: str) -> bool:
    from fnmatch import fnmatch as pow

    return pow(name, "*.py")


def renamed_print(items: list[int], x: int) -> int:
    from bisect import bisect_left as print

    values = (items, x, 0, len(items))
    return print(*values)


def comprehension_target(items: list[int]) -> int:
    total = sum([pow * 2 for pow in items])
    return total + pow(2, 3)


def nested_name(x: int) -> int:
    def inner() -> int:
        pow = 5
        return pow + x

    return inner() + pow(2, 4)


def main(args: list[str]) -> None:
    print(local_import("a.py"))
    print(renamed_print([1, 2, 3], 2))
    print(comprehension_target([1, 2, 3]))
    print(nested_name(1))
    print(*[1, 2, 3], sep="-")
