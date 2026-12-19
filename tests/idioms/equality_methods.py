class P:
    def __init__(self, n: int) -> None:
        self.n = n
    def __eq__(self, other: object) -> bool:
        return isinstance(other, P) and other.n == self.n
    def __hash__(self) -> int:
        return self.n
    def __repr__(self) -> str:
        return f"P({self.n})"
def main(args: list[str]) -> None:
    print(P(1) == P(1), P(1) != P(2), [P(1)], len({P(1), P(1)}), (1, 2) == (1, 2), {"a": [1]} == {"a": [1]}, {1, 2} == {2, 1})
    print({"a": [1]} == {"a": [2]}, {"a": {"b": [1, 2]}} == {"a": {"b": [1, 2]}}, {"a": 1} != {"b": 1})
