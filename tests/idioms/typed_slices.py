class Shelf:
    items: list[int]

    def __init__(self) -> None:
        self.items = [10, 20, 30, 40]


def main(args: list[str]) -> None:
    items = [1, 2, 3, 4]
    alias = items
    items[0:2] = [9]
    print(items, alias)
    items[1:2] = [7, 8, 9]
    print(items, alias)
    items[1:1] = [5, 6]
    print(items, alias)
    items[:2] = []
    print(items, alias)
    items[-2:] = [99]
    print(items, alias)
    items[10:20] = [50]
    print(items, alias)
    items[2:1] = [42]
    print(items, alias)

    dup = [1, 2, 3]
    dup[0:2] = dup
    print(dup)

    del items[1:3]
    print(items, alias)

    shelf = Shelf()
    shelf_alias = shelf.items
    shelf.items[1:3] = [99]
    print(shelf.items, shelf_alias)
    del shelf.items[:1]
    print(shelf.items, shelf_alias)
