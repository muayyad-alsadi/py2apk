"""Plain Python functions. Nothing here knows about Android."""

from collections.abc import Iterator


def split_names(text: str) -> Iterator[str]:
    """Yield each name in a comma-separated ``text``."""
    for part in text.split(","):
        name = part.strip()
        if name:
            yield name


def greet(name: str = "world", excited: bool = False) -> str:
    return f"Hello, {name}{'!' if excited else ''}"


def greet_all(text: str) -> str:
    """Greet every name in ``text``, one on each line."""
    greetings = [greet(name, excited=True) for name in split_names(text)]
    return "\n".join(greetings) if greetings else greet()
