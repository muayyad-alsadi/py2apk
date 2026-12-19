from android import R
from android.app import Activity
from android.content import Intent
from android.os import Bundle
from android.provider import Settings
from android.widget import (
    ArrayAdapter,
    CalendarView,
    ScrollView,
    Spinner,
    Switch,
    TextView,
)

from .system_bars import SystemBars
from .widgets import ACCENT, MUTED, PAGE, button, column, label


class SettingsActivity(Activity):
    notice: TextView
    themes: Spinner

    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)
        self.notice = label(self, "", color=ACCENT)
        self.notice.setPadding(0, 16, 0, 16)

        digest = Switch(self)
        digest.setText("Daily digest")
        digest.setPadding(0, 24, 0, 12)
        digest.setOnCheckedChangeListener(lambda _button, on: self.set_digest(on))

        adapter = ArrayAdapter(self, R.layout.simple_spinner_item)
        for theme in ("Light", "Dark", "System"):
            adapter.add(theme)
        adapter.setDropDownViewResource(R.layout.simple_spinner_dropdown_item)
        self.themes = Spinner(self)
        self.themes.setAdapter(adapter)

        calendar = CalendarView(self)
        calendar.setOnDateChangeListener(
            lambda _view, year, month, day: self.pick_date(year, month, day)
        )

        page = column(self, color=PAGE)
        page.setPadding(24, 24, 24, 24)
        page.addView(label(self, "Settings", size=24.0))
        page.addView(self.notice)
        page.addView(digest)
        page.addView(label(self, "Theme", color=MUTED))
        page.addView(self.themes)
        page.addView(button(self, "Apply theme", self.apply_theme))
        page.addView(calendar)
        page.addView(button(self, "Open system settings", self.open_system))
        page.addView(button(self, "Attach a file", self.pick_file))

        scroll = ScrollView(self)
        scroll.addView(page)
        self.setContentView(scroll)
        SystemBars(self).apply()

    def set_digest(self, on: bool) -> None:
        self.notice.setText(f"Digest {'on' if on else 'off'}")

    def apply_theme(self) -> None:
        self.notice.setText(f"Theme: {self.themes.getSelectedItem()}")

    def pick_date(self, year: int, month: int, day: int) -> None:
        # Android counts months from 0.
        self.notice.setText(f"Date {year}-{month + 1:02d}-{day:02d}")

    def open_system(self) -> None:
        self.startActivity(Intent(Settings.ACTION_SETTINGS))

    def pick_file(self) -> None:
        intent = Intent(Intent.ACTION_GET_CONTENT)
        intent.setType("*/*")
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        self.startActivityForResult(intent, 7)

    def onActivityResult(self, request: int, result: int, data: Intent) -> None:
        if request == 7 and result == Activity.RESULT_OK and data is not None:
            self.notice.setText(f"Attached {data.getDataString()}")
