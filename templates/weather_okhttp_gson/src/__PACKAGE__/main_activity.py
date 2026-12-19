from android.app import Activity
from android.content import Context
from android.content.pm import PackageManager
from android.location import Location, LocationManager
from android.os import Bundle
from android.view import Gravity
from android.widget import Button, LinearLayout, TextView
from java.io import IOException
from okhttp3 import OkHttpClient

from .location_updates import LocationUpdates, enabled_providers
from .weather import fetch_weather


class MainActivity(Activity):
    status: TextView
    client: OkHttpClient
    updates: LocationUpdates

    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)
        self.client = OkHttpClient()
        self.updates = LocationUpdates(self.load_weather)

        self.status = TextView(self)
        self.status.setText("Waiting for location")
        self.status.setTextSize(24)

        refresh = Button(self)
        refresh.setText("Refresh weather")
        refresh.setOnClickListener(lambda _view: self.request_location())

        layout = LinearLayout(self)
        layout.setOrientation(LinearLayout.VERTICAL)
        layout.setGravity(Gravity.CENTER_VERTICAL)
        layout.setPadding(32, 32, 32, 32)
        layout.addView(self.status)
        layout.addView(refresh)
        self.setContentView(layout)
        self.request_location()

    def onDestroy(self) -> None:
        self.location_manager().removeUpdates(self.updates)
        super().onDestroy()

    def may_locate(self) -> bool:
        # A user who allows the precise location also allows this one.
        granted = self.checkSelfPermission("android.permission.ACCESS_COARSE_LOCATION")
        return granted == PackageManager.PERMISSION_GRANTED

    def request_location(self) -> None:
        if self.may_locate():
            self.watch_location()
            return
        # Android 11 and older need the fine permission for GPS.
        self.requestPermissions(
            [
                "android.permission.ACCESS_COARSE_LOCATION",
                "android.permission.ACCESS_FINE_LOCATION",
            ],
            1,
        )

    def onRequestPermissionsResult(
        self, _request: int, _permissions: list[str], _results: list[int]
    ) -> None:
        if self.may_locate():
            self.watch_location()
        else:
            self.status.setText("Weather needs your location")

    def location_manager(self) -> LocationManager:
        manager: LocationManager = self.getSystemService(Context.LOCATION_SERVICE)
        return manager

    def watch_location(self) -> None:
        """Use the last known location now, and then each new one."""
        self.status.setText("Waiting for location. Is it turned on?")
        manager = self.location_manager()
        for provider in enabled_providers(manager):
            manager.requestLocationUpdates(provider, 600_000, 1000, self.updates)
            known = manager.getLastKnownLocation(provider)
            if known is not None:
                self.load_weather(known)

    def load_weather(self, location: Location) -> None:
        self.status.setText("Loading weather")
        self.show_weather(location)

    async def show_weather(self, location: Location) -> None:
        try:
            weather = await fetch_weather(
                self.client, location.getLatitude(), location.getLongitude()
            )
            self.show_status(weather.summary())
        except IOException as error:
            self.show_status(f"Weather request failed: {error.getMessage()}")

    def show_status(self, message: str) -> None:
        """Show ``message``. Only the UI thread may change a view."""
        self.runOnUiThread(lambda: self.status.setText(message))
