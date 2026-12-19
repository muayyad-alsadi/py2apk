def name(n: int) -> str:
    match n:
        case 1:
            return "one"
        case 2 | 3:
            return "few"
        case _:
            return "many"
def main(args: list[str]) -> None:
    print(name(1), name(3), name(9))
