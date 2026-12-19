class A:
    x: int
    def __init__(self) -> None:
        self.x = 1
class B(A):
    def get(self) -> int:
        return self.x
def main(args: list[str]) -> None:
    b = B()
    b.x = 5
    print(b.get(), b.x)
