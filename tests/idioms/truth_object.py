class N:
    x: int
    def __init__(self, x: int) -> None:
        self.x = x
def find(n: int) -> N | None:
    return N(n) if n > 0 else None
def main(args: list[str]) -> None:
    a = find(1)
    if a:
        print(a.x)
    if not find(0):
        print("none")
    if a and a.x == 1:
        print("one")
