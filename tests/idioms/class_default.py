class C:
    count: int = 0
    name = "n"
    def bump(self) -> None:
        self.count += 1
def main(args: list[str]) -> None:
    c = C()
    c.bump()
    print(c.count, c.name)
