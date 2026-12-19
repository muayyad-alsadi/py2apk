class A:
    LIMIT: int = 3
    @staticmethod
    def twice(n: int) -> int:
        return n * 2
    @property
    def name(self) -> str:
        return "nm"
def main(args: list[str]) -> None:
    print(A.twice(2), A.LIMIT, A().name)
