class Bag:
    n: int
    def __init__(self, n: int) -> None:
        self.n = n
    def __len__(self) -> int:
        return self.n
def main(args: list[str]) -> None:
    print("full" if Bag(1) else "empty", "full" if Bag(0) else "empty", len(Bag(3)))
