import asyncio

CITIES = {"Amman": (31.95, 35.93), "Cairo": (30.04, 31.24)}


class Page:
    def __init__(self, title: str) -> None:
        self.title = title
        self.views = 0
        self.tags = []

    def add(self, tag: str):
        self.tags.append(tag)
        return self


def main(args: list[str]) -> None:
    page = Page("Home").add("news")
    page.title = "Start"
    page.views += 1
    if page.tags:
        print(page.tags[-1], page.title)
    for city, (latitude, longitude) in CITIES.items():
        print(city, latitude, longitude)
