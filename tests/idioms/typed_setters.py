class Counter:
    _v: int
    calls: int

    def __init__(self, start: int) -> None:
        self._v = 0
        self.calls = 0
        self.v = start

    @property
    def v(self) -> int:
        return self._v

    @v.setter
    def v(self, value: int) -> None:
        self.calls += 1
        self._v = value * 2

    def bump(self, delta: int) -> None:
        self.v = self.v + delta


class ClampedCounter(Counter):
    @property
    def v(self) -> int:
        return self._v

    @v.setter
    def v(self, value: int) -> None:
        self.calls += 1
        if value < 0:
            self._v = 0
        else:
            self._v = value


class InheritedCounter(Counter):
    pass


def pick(items: list[Counter]) -> Counter:
    print("pick")
    return items[0]


def main(args: list[str]) -> None:
    t = Counter(3)
    print(t.v, t.calls)
    t.v = 5
    print(t.v, t.calls)
    t.bump(4)
    print(t.v, t.calls)
    box = [t]
    pick(box).v += 1
    print(t.v, t.calls)
    u = Counter(1)
    t.v = u.v = 7
    print(t.v, u.v, t.calls, u.calls)
    c = ClampedCounter(-5)
    print(c.v, c.calls)
    c.v = 9
    print(c.v, c.calls)
    inh = InheritedCounter(4)
    inh.v = 6
    print(inh.v, inh.calls)
