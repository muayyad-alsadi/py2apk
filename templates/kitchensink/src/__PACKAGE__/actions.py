"""The intent actions, the same names as in AndroidManifest.xml."""

from android.content import Context, Intent

MAIL_SENT: str = "__PACKAGE__.MAIL_SENT"
OPEN_LETTER: str = "__PACKAGE__.OPEN_LETTER"
OPEN_SETTINGS: str = "__PACKAGE__.OPEN_SETTINGS"


def own_intent(context: Context, action: str) -> Intent:
    """Return an intent that only this app can receive."""
    intent = Intent(action)
    intent.setPackage(context.getPackageName())
    return intent
