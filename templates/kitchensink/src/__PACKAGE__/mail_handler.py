from __future__ import annotations

from collections.abc import Callable

from android.os import Bundle, Handler, Looper, Message


class MailHandler(Handler):
    """Bring a text from a worker thread to ``on_notice`` on the UI thread."""

    on_notice: Callable[[str], None]

    def __init__(self, on_notice: Callable[[str], None]) -> None:
        super().__init__(Looper.getMainLooper())
        self.on_notice = on_notice

    def post_notice(self, text: str) -> None:
        payload = Bundle()
        payload.putString("notice", text)
        message = self.obtainMessage()
        message.setData(payload)
        self.sendMessage(message)

    def handleMessage(self, message: Message) -> None:
        notice = message.getData().getString("notice")
        if notice is not None:
            self.on_notice(notice)
