from android.app import Activity
from android.os import Bundle
from android.view import Gravity
from android.widget import TextView


class MainActivity(Activity):
    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)

        welcome = TextView(self)
        welcome.setText("Welcome to my first app")
        welcome.setTextSize(24)
        welcome.setGravity(Gravity.CENTER)
        self.setContentView(welcome)
