class P:
    def __init__(self, name: str, n: int = 2):
        self.name = name
        self.n = n
        self.tags = ["a"]
        self.count = 0
        self.ratio = 1.5
        self.on = True
        self.label = f"{name}!"
    def bump(self):
        self.count += 1
class Q:
    def __init__(self):
        self.p = P("q")
        self.extra: str | None = None
def main(args: list[str]) -> None:
    p = P("a")
    p.bump()
    q = Q()
    q.p.count = 5
    print(p.name, p.n, p.count, p.ratio, p.on, p.label, q.p.name, q.p.count, q.extra is None, p.tags[0])
