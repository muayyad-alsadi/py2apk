from collections.abc import Iterator
class Bag:
    def __init__(self, items: list[int]) -> None:
        self.items = items
    def __iter__(self) -> Iterator[int]:
        yield from self.items
def main(args: list[str]) -> None:
    b = Bag([3, 1, 2])
    for x in b:
        print(x)
    print(sorted(b), [x * 2 for x in b], sum(b), list(b))
