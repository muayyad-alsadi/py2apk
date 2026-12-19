class Grid:
    def __init__(self) -> None:
        self.cells = {"a": 1}
    def __getitem__(self, key: str) -> int:
        return self.cells[key]
    def __setitem__(self, key: str, value: int) -> None:
        self.cells[key] = value
    def __contains__(self, key: str) -> bool:
        return key in self.cells
    def __len__(self) -> int:
        return len(self.cells)
def main(args: list[str]) -> None:
    g = Grid()
    g["b"] = 7
    g["b"] += 1
    print(g["a"] + g["b"], "b" in g, "z" in g, "z" not in g, len(g))
