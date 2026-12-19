import json
import time
from collections.abc import Callable

from android.app import Activity, AlertDialog
from android.content import Context, IntentFilter
from android.graphics import Color
from android.os import Bundle
from android.view import Gravity, Surface, View
from android.widget import (
    EditText,
    FrameLayout,
    LinearLayout,
    ScrollView,
    TextView,
)

from .actions import MAIL_SENT, OPEN_LETTER, OPEN_SETTINGS, own_intent
from .letters import Letter, inbox, search, sent_mail
from .mail_handler import MailHandler
from .mail_receiver import MailReceiver
from .pictures import menu_icon, photo, plus_icon, round_photo
from .system_bars import SystemBars
from .widgets import (
    ACCENT,
    INK,
    MATCH,
    MUTED,
    PAGE,
    button,
    column,
    label,
    row,
    stretch,
)


class MainActivity(Activity):
    heading: TextView
    notice: TextView
    preview: TextView
    letters: LinearLayout
    compose: LinearLayout
    drawer: LinearLayout
    scrim: View
    subject: EditText
    inbox_tab: TextView
    sent_tab: TextView
    handler: MailHandler
    receiver: MailReceiver
    wide: bool

    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)
        self.handler = MailHandler(self.show_notice)
        self.receiver = MailReceiver(self.show_notice)
        self.registerReceiver(
            self.receiver, IntentFilter(MAIL_SENT), Context.RECEIVER_NOT_EXPORTED
        )
        rotation = self.getWindowManager().getDefaultDisplay().getRotation()
        self.wide = rotation == Surface.ROTATION_90 or rotation == Surface.ROTATION_270

        self.build_drawer()
        stage = FrameLayout(self)
        stage.addView(self.build_mailbox())
        stage.addView(self.scrim)
        stage.addView(self.drawer)
        self.add_compose_button(stage)

        root = column(self, color=PAGE)
        root.addView(stage, stretch(width=MATCH, height=0))
        root.addView(self.build_tabs())
        self.setContentView(root)
        SystemBars(self).apply()
        self.show_inbox()

    def onDestroy(self) -> None:
        self.unregisterReceiver(self.receiver)
        super().onDestroy()

    # Building the screen

    def build_mailbox(self) -> LinearLayout:
        """Return the top bar with the letters below it."""
        self.heading = label(self, "", size=22.0, bold=True)
        self.heading.setPadding(28, 20, 28, 8)
        self.notice = label(self, "", color=ACCENT)
        self.notice.setPadding(28, 0, 28, 8)
        self.build_compose()
        self.letters = column(self, color=PAGE)

        page = column(self, color=PAGE)
        page.setPadding(0, 0, 0, 200)
        page.addView(self.heading)
        page.addView(self.notice)
        page.addView(self.compose)
        page.addView(self.letters)
        scroll = ScrollView(self)
        scroll.addView(page)

        self.preview = label(self, "Select a letter", size=16.0)
        self.preview.setPadding(32, 32, 32, 32)

        body = row(self)
        body.addView(scroll, stretch(height=MATCH))
        if self.wide:
            body.addView(self.preview, stretch(height=MATCH))

        mailbox = column(self, color=PAGE)
        mailbox.addView(self.build_bar())
        mailbox.addView(body, stretch(width=MATCH, height=0))
        return mailbox

    def build_bar(self) -> LinearLayout:
        menu = menu_icon(self)
        menu.setOnClickListener(lambda _view: self.open_drawer())

        query = EditText(self)
        query.setHint("Search in mail")
        query.setSingleLine(True)
        query.setBackgroundColor(Color.TRANSPARENT)
        query.addTextChangedListener(lambda text: self.show_matches(text.toString()))

        face = round_photo(self, "random-person.jpeg")
        face.setOnClickListener(lambda _view: self.show_profile())

        bar = row(self, elevation=6.0)
        bar.setPadding(12, 16, 16, 16)
        bar.addView(menu, LinearLayout.LayoutParams(120, 120))
        bar.addView(query, stretch())
        bar.addView(face, LinearLayout.LayoutParams(112, 112))
        return bar

    def build_compose(self) -> None:
        receiver = EditText(self)
        receiver.setHint("To")
        receiver.setSingleLine(True)
        self.subject = EditText(self)
        self.subject.setHint("Subject")
        self.subject.setSingleLine(True)

        self.compose = column(self)
        self.compose.setPadding(20, 8, 20, 8)
        self.compose.addView(receiver)
        self.compose.addView(self.subject)
        self.compose.addView(button(self, "Send", self.send_mail))

    def build_drawer(self) -> None:
        self.scrim = View(self)
        self.scrim.setBackgroundColor(Color.parseColor("#66000000"))
        self.scrim.setOnClickListener(lambda _view: self.close_drawer())

        name = label(self, "John R. H.", size=18.0)
        name.setPadding(20, 0, 0, 0)
        header = row(self)
        header.setPadding(0, 12, 0, 28)
        header.addView(round_photo(self, "random-person.jpeg"))
        header.addView(name)

        self.drawer = column(self)
        self.drawer.setPadding(28, 36, 28, 24)
        self.drawer.setElevation(16)
        self.drawer.setClickable(True)
        self.drawer.setLayoutParams(FrameLayout.LayoutParams(820, MATCH, Gravity.START))
        self.drawer.addView(header)
        self.drawer.addView(self.menu_item("Inbox", self.show_inbox))
        self.drawer.addView(self.menu_item("Sent", self.show_sent))
        self.drawer.addView(self.menu_item("Settings", self.open_settings))

    def build_tabs(self) -> LinearLayout:
        self.inbox_tab = self.menu_item("Inbox", self.show_inbox)
        self.sent_tab = self.menu_item("Sent", self.show_sent)
        bar = row(self, elevation=12.0)
        bar.addView(self.inbox_tab, stretch())
        bar.addView(self.sent_tab, stretch())
        bar.addView(self.menu_item("Settings", self.open_settings), stretch())
        return bar

    def menu_item(self, text: str, on_click: Callable[[], None]) -> TextView:
        item = label(self, text, size=16.0, color=INK)
        item.setGravity(Gravity.CENTER_HORIZONTAL)
        item.setPadding(8, 28, 8, 28)
        item.setOnClickListener(lambda _view: on_click())
        return item

    def add_compose_button(self, stage: FrameLayout) -> None:
        plus = plus_icon(self)
        plus.setOnClickListener(lambda _view: self.show_compose())
        corner = FrameLayout.LayoutParams(156, 156, Gravity.BOTTOM + Gravity.END)
        corner.setMargins(0, 0, 36, 36)
        stage.addView(plus, corner)

    def letter_card(self, letter: Letter) -> LinearLayout:
        text = column(self)
        text.setPadding(20, 0, 0, 0)
        text.addView(label(self, letter.title, size=17.0, bold=True))
        text.addView(label(self, letter.sender, color=ACCENT))
        text.addView(label(self, letter.body, color=MUTED))

        card = row(self)
        card.setPadding(20, 16, 20, 16)
        card.addView(photo(self, letter.image), LinearLayout.LayoutParams(168, 168))
        card.addView(text, stretch())
        card.setOnClickListener(lambda _view: self.open_letter(letter))
        return card

    # Showing the mail

    def show_letters(self, letters: list[Letter], query: str = "") -> int:
        """Show the letters that match ``query``, and return their number."""
        self.letters.removeAllViews()
        for letter in search(letters, query):
            self.letters.addView(self.letter_card(letter))
        return self.letters.getChildCount()

    def show_mailbox(self, name: str, letters: list[Letter]) -> None:
        count = self.show_letters(letters)
        self.heading.setText(f"{name} ({count})")
        self.notice.setText("")
        self.compose.setVisibility(View.GONE)
        self.close_drawer()

    def show_inbox(self) -> None:
        self.show_mailbox("Inbox", inbox())
        self.select_tab(self.inbox_tab)

    def show_sent(self) -> None:
        self.show_mailbox("Sent", sent_mail())
        self.select_tab(self.sent_tab)

    def show_matches(self, query: str) -> None:
        self.show_inbox()
        if query.strip():
            count = self.show_letters(inbox(), query)
            self.notice.setText(f"{count} found" if count > 0 else "No match")

    def select_tab(self, selected: TextView) -> None:
        for tab in (self.inbox_tab, self.sent_tab):
            tab.setTextColor(Color.parseColor(ACCENT if tab is selected else MUTED))

    def open_letter(self, letter: Letter) -> None:
        if self.wide:
            self.preview.setText(f"{letter.title}\n\n{letter.body}")
            return
        intent = own_intent(self, OPEN_LETTER)
        intent.putExtra("letter", json.dumps(letter))
        self.startActivity(intent)

    # The drawer and the menus

    def open_drawer(self) -> None:
        self.scrim.setVisibility(View.VISIBLE)
        self.drawer.setVisibility(View.VISIBLE)

    def close_drawer(self) -> None:
        self.scrim.setVisibility(View.GONE)
        self.drawer.setVisibility(View.GONE)

    def open_settings(self) -> None:
        self.close_drawer()
        self.startActivity(own_intent(self, OPEN_SETTINGS))

    def show_profile(self) -> None:
        dialog = AlertDialog.Builder(self)
        dialog.setTitle("John R. H.")
        dialog.setMessage("Signed in.")
        dialog.setPositiveButton("OK", None)
        dialog.show()

    # Sending mail

    def show_compose(self) -> None:
        self.heading.setText("Compose")
        self.compose.setVisibility(View.VISIBLE)
        self.close_drawer()

    def send_mail(self) -> None:
        subject = self.subject.getText().toString().strip()
        if not subject:
            self.show_notice("Write a subject first")
            return
        self.show_notice(f"Sending {subject}")
        self.deliver(subject)

    async def deliver(self, subject: str) -> None:
        """Pretend to send. An ``async def`` runs on a worker thread."""
        time.sleep(1)  # noqa: ASYNC251 - not an event loop
        self.handler.post_notice(f"Delivered {subject}")
        time.sleep(1)  # noqa: ASYNC251 - not an event loop
        intent = own_intent(self, MAIL_SENT)
        intent.putExtra("subject", subject)
        self.sendBroadcast(intent)

    def show_notice(self, text: str) -> None:
        self.notice.setText(text)
