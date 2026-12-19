"""Text filling. ``shorten`` keeps the first ``width`` characters."""


def shorten(text: str, width: int) -> str:
    return text[:width]
