from dataclasses import dataclass, field
@dataclass
class P:
    x: int
    y: int = 0
    tags: list[str] = field(default_factory=list)
def main(args: list[str]) -> None:
    p = P(1)
    print(p == P(1), p != P(2), p)
    p.tags.append("a")
    print(len(p.tags))
