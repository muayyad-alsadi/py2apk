def sky(code: int) -> str:
    match code:
        case 0:
            return "clear"
        case 1 | 2 | 3:
            return "cloudy"
        case c if c >= 95:
            return f"storm {c}"
    return "rain"
def main(args: list[str]) -> None:
    print(sky(0), sky(2), sky(96), sky(60))
