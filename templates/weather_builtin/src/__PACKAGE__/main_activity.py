from android.app import Activity
from android.os import Bundle
from android.view import Gravity
from android.widget import Button, LinearLayout, TextView

from .weather import fetch_all


class MainActivity(Activity):
    status: TextView
    refresh: Button

    def onCreate(self, state: Bundle | None) -> None:
        super().onCreate(state)
        self.status = TextView(self)
        self.status.setTextSize(20)

        self.refresh = Button(self)
        self.refresh.setText("Refresh weather")
        self.refresh.setOnClickListener(lambda _view: self.load())

        layout = LinearLayout(self)
        layout.setOrientation(LinearLayout.VERTICAL)
        layout.setGravity(Gravity.CENTER_VERTICAL)
        layout.setPadding(48, 48, 48, 48)
        layout.addView(self.status)
        layout.addView(self.refresh)
        self.setContentView(layout)
        self.load()

    def load(self) -> None:
        self.status.setText("Loading weather")
        self.refresh.setEnabled(False)
        self.show_weather()

    async def show_weather(self) -> None:
        """Run on a worker thread. The call in ``load`` does not wait."""
        try:
            message = "\n\n".join(str(item) for item in await fetch_all())
        except OSError as error:
            message = f"Weather request failed: {error}"
        self.runOnUiThread(lambda: self.show(message))

    def show(self, message: str) -> None:
        """Show ``message``. Only the UI thread may change a view."""
        self.status.setText(message)
        self.refresh.setEnabled(True)
