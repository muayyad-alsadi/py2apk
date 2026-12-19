from dataclasses import dataclass
@dataclass
class W:
    code: int
    highs: list[float]
    @property
    def sky(self) -> str:
        match self.code:
            case 0:
                return "clear"
        return "rain"
    @property
    def trend(self) -> str:
        change = self.highs[-1] - self.highs[0]
        return "up" if change > 0 else "down"
    def __str__(self) -> str:
        text = f"{self.sky}, {self.trend}"
        return text
def main(args: list[str]) -> None:
    print(W(0, [1.5, 2.5]), W(3, [2.5, 1.5]).sky)
