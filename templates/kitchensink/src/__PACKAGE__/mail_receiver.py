from __future__ import annotations

from collections.abc import Callable

from android.content import BroadcastReceiver, Context, Intent

from .actions import MAIL_SENT


class MailReceiver(BroadcastReceiver):
    on_notice: Callable[[str], None]

    def __init__(self, on_notice: Callable[[str], None]) -> None:
        self.on_notice = on_notice

    def onReceive(self, _context: Context, intent: Intent) -> None:
        if intent.getAction() == MAIL_SENT:
            self.on_notice(f"Sent: {intent.getStringExtra('subject')}")
