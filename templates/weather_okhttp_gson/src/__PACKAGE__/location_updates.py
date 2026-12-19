from __future__ import annotations

from collections.abc import Callable, Iterator

from android.location import Location, LocationListener, LocationManager
from android.os import Bundle


def enabled_providers(manager: LocationManager) -> Iterator[str]:
    """Yield each usable provider. One provider alone can stay silent."""
    for provider in (LocationManager.NETWORK_PROVIDER, LocationManager.GPS_PROVIDER):
        if manager.isProviderEnabled(provider):
            yield provider


class LocationUpdates(LocationListener):
    """Pass each new location to ``on_change``."""

    on_change: Callable[[Location], None]

    def __init__(self, on_change: Callable[[Location], None]) -> None:
        self.on_change = on_change

    def onLocationChanged(self, location: Location) -> None:
        self.on_change(location)

    # Android 10 and older have no default body for these three methods.
    def onProviderEnabled(self, provider: str) -> None:
        pass

    def onProviderDisabled(self, provider: str) -> None:
        pass

    def onStatusChanged(self, provider: str, status: int, extras: Bundle) -> None:
        pass
