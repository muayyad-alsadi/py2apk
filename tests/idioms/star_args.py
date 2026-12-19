def show(name: str, lat: float, lon: float) -> str:
    return f"{name} {lat} {lon}"
CITIES = {"Amman": (31.95, 35.93), "Cairo": (30.04, 31.24)}
def main(args: list[str]) -> None:
    place = (1.5, 2.5)
    print(show("a", *place))
    for city, spot in CITIES.items():
        print(show(city, *spot))
    print(*[1, 2, 3])
    print(*["a", "b"], sep="-")
    print(CITIES["Cairo"][1])
