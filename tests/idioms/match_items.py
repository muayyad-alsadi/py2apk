import re
def main(args: list[str]) -> None:
    if not (m := re.match(r"(?P<y>\d+)-(\d+)", "2024-05")):
        return
    print(m["y"], m[2], int(m["y"]) + 1, m.group("y"))
