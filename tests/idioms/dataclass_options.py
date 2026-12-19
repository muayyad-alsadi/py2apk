from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: int
    y: int = 2


@dataclass(slots=True)
class Order:
    count: int
    total: int = 0

    def __post_init__(self) -> None:
        self.total = self.count * 10


def main(args: list[str]) -> None:
    print(Point(1), Point(1) == Point(1, 2))
    print(Order(3), Order(4).total)
