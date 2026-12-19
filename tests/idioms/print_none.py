"""``None`` prints as ``None`` for each type."""


class Item:
    def __str__(self) -> str:
        return "item"


def find(name: str) -> str | None:
    return name if len(name) > 1 else None


def make(ready: bool) -> Item | None:
    return Item() if ready else None


def main(args: list[str]) -> None:
    print(find("a"), find("ab"), make(True), make(False))
    print(find("a"))
    print(make(False))
    print(f"{find('a')} {make(False)} {make(True)}")
    print(str(find("a")) + "!", [find("a"), "b"])
