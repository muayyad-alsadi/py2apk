"""Fetch top Python repositories and owner avatars progressively with aiohttp."""

from dataclasses import dataclass
from urllib.parse import urlencode

import aiohttp
from android.graphics import Bitmap, BitmapFactory

SEARCH_URL = "https://api.github.com/search/repositories"
HEADERS = {"User-Agent": "Py2APK-GitHubTop"}


@dataclass
class Repo:
    name: str
    description: str
    stars: int
    language: str
    url: str
    avatar_url: str
    avatar: Bitmap | None = None

    def matches(self, query: str) -> bool:
        needle = query.strip().lower()
        if not needle:
            return True
        haystack = f"{self.name} {self.description} {self.language}".lower()
        return needle in haystack


async def fetch_repos(
    query: str = "language:python stars:>50000",
    limit: int = 10,
    timeout_s: float = 20.0,
) -> list[Repo]:
    """Fetch top repositories in one fast request so cards can render at once."""
    params = urlencode(
        {
            "q": query,
            "sort": "stars",
            "order": "desc",
            "per_page": limit,
        }
    )
    timeout = aiohttp.ClientTimeout(total=timeout_s)
    async with (
        aiohttp.ClientSession(headers=HEADERS, timeout=timeout) as session,
        session.get(f"{SEARCH_URL}?{params}") as resp,
    ):
        if resp.status in (403, 429):
            raise RuntimeError(
                f"GitHub rate limit reached (HTTP {resp.status}) — try again soon"
            )
        resp.raise_for_status()
        payload = await resp.json()
        repos: list[Repo] = []
        for raw_item in payload["items"]:
            owner = raw_item["owner"]
            desc = raw_item.get("description") or "No description"
            lang = raw_item.get("language") or "Python"
            repos.append(
                Repo(
                    name=raw_item["full_name"],
                    description=desc,
                    stars=int(raw_item["stargazers_count"]),
                    language=lang,
                    url=raw_item["html_url"],
                    avatar_url=owner["avatar_url"],
                )
            )
        return repos


async def fetch_avatar(session: aiohttp.ClientSession, url: str) -> Bitmap | None:
    if not url:
        return None
    sep = "&" if "?" in url else "?"
    try:
        async with session.get(f"{url}{sep}s=128") as resp:
            if not resp.ok:
                return None
            raw = await resp.read()
            return BitmapFactory.decodeByteArray(raw, 0, len(raw))
    except Exception:
        return None
