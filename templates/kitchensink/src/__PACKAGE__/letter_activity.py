import json

from android.app import Activity
from android.os import Bundle
from android.widget import LinearLayout

from .letters import Letter
from .pictures import photo
from .system_bars import SystemBars
from .widgets import MATCH, column, label


class LetterActivity(Activity):
    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)
        data = self.getIntent().getStringExtra("letter")
        if data is None:
            self.finish()
            return
        letter = Letter(**json.loads(data))

        text = column(self)
        text.setPadding(32, 24, 32, 32)
        text.addView(label(self, letter.title, size=24.0))
        text.addView(label(self, f"From {letter.sender}", color="#1a73e8"))
        body = label(self, letter.body, size=16.0, color="#3c4043")
        body.setPadding(0, 16, 0, 0)
        text.addView(body)

        page = column(self)
        page.addView(photo(self, letter.image), LinearLayout.LayoutParams(MATCH, 640))
        page.addView(text)
        self.setContentView(page)
        SystemBars(self).apply()
