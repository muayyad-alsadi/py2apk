def show(value: object) -> str:
    if isinstance(value, str):
        return value.upper()
    return str(value)
def main(args: list[str]) -> None:
    print(show("a"), show(1), show([1, None]))
