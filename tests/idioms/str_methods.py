def main(args: list[str]) -> None:
    s = " Hi There "
    print(s.strip(), s.upper(), s.strip().lower(), s.replace("i", "o"))
    print("a,b".split(",")[1], "hi".startswith("h"), "hi".endswith("i"), "hi".find("i"))
    print("a b  c".split()[2], "-".join(["a", "b"]), "ab" * 2, "x".isdigit(), "5".isdigit())
    for c in "ab":
        print(c)
    print("abc"[1:], "abc"[::-1], "Title me".title(), "cap".capitalize(), "a".center(3) + "|")
