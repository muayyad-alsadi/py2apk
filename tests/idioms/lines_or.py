def main(args: list[str]) -> None:
    for text in ["", "a\nb: c\n"]:
        first, *lines = text.splitlines() or [""]
        headers = {}
        for line in lines:
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()
        print(first, lines, headers, headers.get("b", "").upper() == "C")
