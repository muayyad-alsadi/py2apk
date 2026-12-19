class W:
    def __init__(self) -> None:
        self.code = 1
    @property
    def sky(self) -> str:
        return "rain"
    def show(self) -> str:
        return f"{self.sky}" + self.sky
def main(args: list[str]) -> None:
    print(W().show())
