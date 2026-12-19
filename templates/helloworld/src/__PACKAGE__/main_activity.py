from android.app import Activity, AlertDialog
from android.os import Bundle
from android.view import Gravity
from android.widget import Button, EditText, LinearLayout, TextView

from .greetings import greet, greet_all


class MainActivity(Activity):
    greeting: TextView

    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)

        names = EditText(self)
        names.setHint("Names, separated by commas")
        names.setSingleLine(True)
        names.addTextChangedListener(lambda text: self.update_greeting(text.toString()))

        self.greeting = TextView(self)
        self.greeting.setText(greet())
        self.greeting.setTextSize(24)

        show = Button(self)
        show.setText("Show greeting")
        show.setOnClickListener(lambda _view: self.show_greeting())

        layout = LinearLayout(self)
        layout.setOrientation(LinearLayout.VERTICAL)
        layout.setGravity(Gravity.CENTER_VERTICAL)
        layout.setPadding(32, 32, 32, 32)
        layout.addView(names)
        layout.addView(self.greeting)
        layout.addView(show)
        self.setContentView(layout)

    def update_greeting(self, names: str) -> None:
        self.greeting.setText(greet_all(names))

    def show_greeting(self) -> None:
        dialog = AlertDialog.Builder(self)
        dialog.setTitle("Greeting")
        dialog.setMessage(self.greeting.getText())
        dialog.setPositiveButton("OK", None)
        dialog.show()
