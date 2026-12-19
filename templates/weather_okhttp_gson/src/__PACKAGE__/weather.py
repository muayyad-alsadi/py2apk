"""Open-Meteo client. OkHttp sends the request, and Gson reads the reply."""

from contextlib import closing
from dataclasses import dataclass

from com.google.gson import JsonParser
from java.io import IOException
from okhttp3 import OkHttpClient, Request

double = float

API_URL: str = "https://api.open-meteo.com/v1/forecast"


@dataclass
class Weather:
    temperature: float
    wind: float

    def summary(self) -> str:
        return f"{self.temperature:.1f} °C, wind {self.wind:.1f} km/h"


def parse_weather(text: str) -> Weather:
    reply = JsonParser.parseString(text).getAsJsonObject()
    current = reply.getAsJsonObject("current")
    return Weather(
        temperature=current.get("temperature_2m").getAsFloat(),
        wind=current.get("wind_speed_10m").getAsFloat(),
    )


async def fetch_weather(
    client: OkHttpClient, latitude: double, longitude: double
) -> Weather:
    """Fetch the current weather. An ``async def`` runs on a worker thread."""
    url = (
        f"{API_URL}?latitude={latitude}&longitude={longitude}"
        "&current=temperature_2m,wind_speed_10m"
    )
    request = Request.Builder().url(url).build()
    response = client.newCall(request).execute()
    with closing(response):
        body = response.body()
        if body is None or not response.isSuccessful():
            raise IOException(f"HTTP {response.code()}")
        return parse_weather(body.string())
