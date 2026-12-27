"""Wait for one GPS/network location fix using Promise and asyncio.wait_for."""

import asyncio
from typing import cast

from android.app import Activity
from android.content import Context
from android.location import Location, LocationListener, LocationManager
from android.os import Bundle, Looper
from py2apk import Promise


class SingleFixListener(LocationListener):
    """Complete ``fix`` on the first location update."""

    fix: Promise[Location]

    def __init__(self, fix: Promise[Location]) -> None:
        self.fix = fix

    def onLocationChanged(self, location: Location) -> None:
        self.fix.complete(location)

    # Android 10 and older require these three methods.
    def onProviderEnabled(self, provider: str) -> None:
        pass

    def onProviderDisabled(self, provider: str) -> None:
        pass

    def onStatusChanged(self, provider: str, status: int, extras: Bundle) -> None:
        pass


async def wait_for_location(
    activity: Activity, timeout_s: float = 5.0
) -> Location | None:
    """Return a cached location immediately, or wait up to ``timeout_s`` seconds."""
    manager = cast(LocationManager, activity.getSystemService(Context.LOCATION_SERVICE))
    providers = [
        provider
        for provider in (LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
        if manager.isProviderEnabled(provider)
    ]
    for provider in providers:
        known = manager.getLastKnownLocation(provider)
        if known is not None:
            return known
    if not providers:
        return None

    fix: Promise[Location] = Promise()
    listener = SingleFixListener(fix)
    primary = providers[0]
    activity.runOnUiThread(
        lambda: manager.requestLocationUpdates(
            primary, 0, 0.0, listener, Looper.getMainLooper()
        )
    )
    try:
        return await asyncio.wait_for(fix, timeout=timeout_s)
    except TimeoutError:
        return None
    finally:
        activity.runOnUiThread(lambda: manager.removeUpdates(listener))
