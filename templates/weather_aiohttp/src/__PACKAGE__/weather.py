"""Fetch Open-Meteo weather concurrently with aiohttp for GPS + fixed cities."""

import asyncio
from dataclasses import dataclass
from urllib.parse import urlencode

import aiohttp

API_URL = "https://api.open-meteo.com/v1/forecast"
CITIES = {
    "Amman": (31.95, 35.93),
    "Cairo": (30.04, 31.24),
    "London": (51.51, -0.13),
    "Tokyo": (35.68, 139.69),
}


@dataclass
class Weather:
    city: str
    temperature: float
    wind: float
    code: int
    highs: list[float]
    note: str = ""

    @property
    def sky(self) -> str:
        match self.code:
            case 0:
                return "clear"
            case 1 | 2 | 3:
                return "cloudy"
            case 45 | 48:
                return "fog"
            case code if code >= 95:
                return "storm"
        return "rain or snow"

    @property
    def trend(self) -> str:
        change = self.highs[-1] - self.highs[0]
        if abs(change) < 1:
            return "steady"
        return "warmer" if change > 0 else "cooler"

    def detail(self) -> str:
        base = f"{self.sky}, {self.trend}, wind {self.wind:.1f} km/h"
        return f"{base} • {self.note}" if self.note else base


async def fetch_weather(
    session: aiohttp.ClientSession,
    city: str,
    latitude: float,
    longitude: float,
) -> Weather:
    query = urlencode(
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,wind_speed_10m,weather_code",
            "daily": "temperature_2m_max",
            "timezone": "auto",
        }
    )
    async with session.get(f"{API_URL}?{query}") as resp:
        resp.raise_for_status()
        data = await resp.json()
        now = data["current"]
        return Weather(
            city=city,
            temperature=now["temperature_2m"],
            wind=now["wind_speed_10m"],
            code=now["weather_code"],
            highs=data["daily"]["temperature_2m_max"],
        )


async def fetch_all(
    here: tuple[float, float] | None = None,
) -> list[Weather]:
    """Fetch current GPS location (when available) plus fixed cities together."""
    targets: list[tuple[str, float, float]] = []
    if here is not None:
        targets.append(("Current location", here[0], here[1]))
    for city, (lat, lon) in CITIES.items():
        targets.append((city, lat, lon))

    async with aiohttp.ClientSession() as session:
        found = await asyncio.gather(
            *(fetch_weather(session, name, lat, lon) for name, lat, lon in targets)
        )
        found.sort(key=lambda item: item.temperature, reverse=True)
        if len(found) > 1:
            found[0].note = "warmest"
            found[-1].note = "coldest"
        return found
