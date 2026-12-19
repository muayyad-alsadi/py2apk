def main(args: list[str]) -> None:
    joined = b""
    body = b"5\r\nhello\r\n0\r\n"
    while body:
        size, _, rest = body.partition(b"\r\n")
        count = int(size.decode(), 16)
        if not count:
            break
        joined += rest[:count]
        body = rest[count + 2:]
    print(joined, len(joined))
