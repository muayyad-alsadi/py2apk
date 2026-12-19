def f(x: str | None) -> str:
    if x == "a":
        return "A"
    if "b" == x:
        return "B"
    if x != "c":
        return "not c"
    return "C"
def main(args: list[str]) -> None:
    print(f("a"), f("b"), f("c"), f(None))
