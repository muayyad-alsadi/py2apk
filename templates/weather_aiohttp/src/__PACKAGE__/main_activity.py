"""Weather app using aiohttp, asyncio.gather, and Promise-based GPS permission."""

from android.app import Activity
from android.content.pm import PackageManager
from android.graphics import Bitmap, Canvas, Color, Paint, Typeface
from android.graphics.drawable import GradientDrawable
from android.os import Bundle
from android.view import Gravity
from android.widget import Button, ImageView, LinearLayout, ScrollView, TextView
from py2apk import Promise, resolved

from .location_fix import wait_for_location
from .weather import Weather, fetch_all


class MainActivity(Activity):
    status: TextView
    cards: LinearLayout
    refresh: Button
    pending_permission: Promise[bool] | None

    def onCreate(self, state: Bundle | None) -> None:
        super().onCreate(state)
        self.pending_permission = None

        root = LinearLayout(self)
        root.setOrientation(LinearLayout.VERTICAL)
        root.setBackgroundColor(Color.parseColor("#f4f6fa"))
        root.setPadding(36, 64, 36, 36)

        title = TextView(self)
        title.setText("Weather (aiohttp + GPS)")
        title.setTextSize(22.0)
        title.setTextColor(Color.parseColor("#111827"))
        title.setTypeface(Typeface.DEFAULT_BOLD)
        root.addView(title)

        self.status = TextView(self)
        self.status.setTextSize(14.0)
        self.status.setTextColor(Color.parseColor("#4b5563"))
        self.status.setPadding(0, 8, 0, 20)
        root.addView(self.status)

        self.refresh = Button(self)
        self.refresh.setText("Refresh")
        self.refresh.setOnClickListener(lambda _view: self.load())
        root.addView(self.refresh)

        self.cards = LinearLayout(self)
        self.cards.setOrientation(LinearLayout.VERTICAL)
        self.cards.setPadding(0, 20, 0, 0)

        scroll = ScrollView(self)
        scroll.addView(self.cards)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1.0))

        self.setContentView(root)
        self.load()

    def ask_location_permission(self) -> Promise[bool]:
        coarse = "android.permission.ACCESS_COARSE_LOCATION"
        if self.checkSelfPermission(coarse) == PackageManager.PERMISSION_GRANTED:
            return resolved(True)
        promise: Promise[bool] = Promise()
        self.pending_permission = promise
        self.requestPermissions(
            [coarse, "android.permission.ACCESS_FINE_LOCATION"], 101
        )
        return promise

    def onRequestPermissionsResult(
        self, request_code: int, permissions: list[str], results: list[int]
    ) -> None:
        super().onRequestPermissionsResult(request_code, permissions, results)
        promise = self.pending_permission
        if request_code == 101 and promise is not None:
            self.pending_permission = None
            granted = bool(results) and results[0] == PackageManager.PERMISSION_GRANTED
            promise.complete(granted)

    def load(self) -> None:
        self.status.setText("Checking GPS and loading weather...")
        self.refresh.setEnabled(False)
        self.show_weather()

    async def show_weather(self) -> None:
        here: tuple[float, float] | None = None
        if await self.ask_location_permission():
            loc = await wait_for_location(self, timeout_s=4.0)
            if loc is not None:
                here = (float(loc.getLatitude()), float(loc.getLongitude()))
        try:
            items: list[Weather] = await fetch_all(here)
            note = (
                "Includes current GPS location"
                if here is not None
                else "GPS unavailable — showing fixed cities"
            )
            self.runOnUiThread(lambda: self.render(items, note))
        except Exception as error:
            msg = f"Weather request failed: {error}"
            self.runOnUiThread(lambda: self.show_error(msg))

    def show_error(self, message: str) -> None:
        self.status.setText(message)
        self.refresh.setEnabled(True)

    def render(self, items: list[Weather], note: str) -> None:
        self.status.setText(note)
        self.refresh.setEnabled(True)
        self.cards.removeAllViews()
        for item in items:
            self.cards.addView(self.build_card(item))

    def weather_icon(self, sky: str) -> ImageView:
        size = 96
        bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        canvas = Canvas(bmp)
        paint = Paint()
        paint.setAntiAlias(True)

        if sky == "clear":
            paint.setColor(Color.parseColor("#f59e0b"))
            canvas.drawCircle(48.0, 48.0, 26.0, paint)
        elif sky == "cloudy":
            paint.setColor(Color.parseColor("#f59e0b"))
            canvas.drawCircle(60.0, 34.0, 16.0, paint)
            paint.setColor(Color.parseColor("#94a3b8"))
            canvas.drawCircle(38.0, 56.0, 18.0, paint)
            canvas.drawCircle(58.0, 58.0, 16.0, paint)
            canvas.drawRect(36.0, 56.0, 60.0, 74.0, paint)
        elif sky == "fog":
            paint.setColor(Color.parseColor("#64748b"))
            paint.setStrokeWidth(7.0)
            for y in (32.0, 48.0, 64.0):
                canvas.drawLine(18.0, y, 78.0, y, paint)
        else:
            paint.setColor(Color.parseColor("#475569"))
            canvas.drawCircle(38.0, 44.0, 18.0, paint)
            canvas.drawCircle(58.0, 46.0, 16.0, paint)
            paint.setColor(Color.parseColor("#0284c7"))
            paint.setStrokeWidth(6.0)
            for x in (34.0, 48.0, 62.0):
                canvas.drawLine(x, 66.0, x - 4.0, 82.0, paint)

        view = ImageView(self)
        view.setImageBitmap(bmp)
        return view

    def build_card(self, item: Weather) -> LinearLayout:
        card = LinearLayout(self)
        card.setOrientation(LinearLayout.HORIZONTAL)
        card.setGravity(Gravity.CENTER_VERTICAL)
        card.setPadding(28, 24, 28, 24)
        bg = GradientDrawable()
        bg.setColor(Color.WHITE)
        bg.setCornerRadius(20.0)
        bg.setStroke(2, Color.parseColor("#e5e7eb"))
        card.setBackground(bg)

        lp = LinearLayout.LayoutParams(-1, -2)
        lp.setMargins(0, 0, 0, 20)
        card.setLayoutParams(lp)

        icon_lp = LinearLayout.LayoutParams(96, 96)
        icon_lp.setMargins(0, 0, 24, 0)
        card.addView(self.weather_icon(item.sky), icon_lp)

        info = LinearLayout(self)
        info.setOrientation(LinearLayout.VERTICAL)

        heading = TextView(self)
        heading.setText(f"{item.city} — {item.temperature:.1f} °C")
        heading.setTextSize(18.0)
        heading.setTextColor(Color.parseColor("#111827"))
        heading.setTypeface(Typeface.DEFAULT_BOLD)
        info.addView(heading)

        sub = TextView(self)
        sub.setText(item.detail())
        sub.setTextSize(14.0)
        sub.setTextColor(Color.parseColor("#4b5563"))
        sub.setPadding(0, 6, 0, 0)
        info.addView(sub)

        card.addView(info, LinearLayout.LayoutParams(0, -2, 1.0))
        return card
