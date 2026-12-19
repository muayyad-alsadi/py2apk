class A:
    x: int
    def __init__(self) -> None:
        self.x = 1
class B(A):
    def __init__(self) -> None:
        super().__init__()
def main(args: list[str]) -> None:
    a: A = B()
    print(isinstance(a, B), isinstance(a, A))
