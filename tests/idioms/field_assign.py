class Item:
    text: str
    n: int
    f: float
    o: int | None
    def __init__(self) -> None:
        self.text = "a"
        self.n = 0
        self.f = 0.0
        self.o = None
class Box:
    item: Item
    def __init__(self) -> None:
        self.item = Item()
    def go(self) -> None:
        self.item.n = 4
        self.item.n += 1
def make(items: list[Item]) -> Item:
    print("made")
    return items[0]
def main(args: list[str]) -> None:
    it = Item()
    it.text = "x"
    it.f = 2.5
    it.o = 3
    it.text += "y"
    b = Box()
    b.go()
    b.item.text = "deep"
    xs = [it]
    xs[0].n = 8
    make(xs).n += 1
    print(it.text, it.f, it.o, b.item.n, b.item.text, it.n)
    it.o = None
    print(it.o is None)
