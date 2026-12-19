"""A whitespace splitter. Quotes are not special."""


def split(text: str) -> str:
    result = ""
    for mark in text:
        if mark != " ":
            result += mark
        elif result and result[-1] != " ":
            result += " "
    return result
