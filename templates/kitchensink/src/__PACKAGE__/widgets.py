"""Small view builders. Defaults and keywords keep each screen short."""

from collections.abc import Callable

from android.content import Context
from android.graphics import Color, Typeface
from android.view import Gravity
from android.widget import Button, LinearLayout, TextView

ACCENT: str = "#1a73e8"
INK: str = "#202124"
MUTED: str = "#5f6368"
PAGE: str = "#f6f8fc"
WHITE: str = "#ffffff"

# The values of ViewGroup.LayoutParams.MATCH_PARENT and WRAP_CONTENT.
MATCH: int = -1
WRAP: int = -2


def column(context: Context, color: str = "#ffffff") -> LinearLayout:
    layout = LinearLayout(context)
    layout.setOrientation(LinearLayout.VERTICAL)
    layout.setBackgroundColor(Color.parseColor(color))
    return layout


def row(context: Context, elevation: float = 0.0) -> LinearLayout:
    layout = LinearLayout(context)
    layout.setOrientation(LinearLayout.HORIZONTAL)
    layout.setGravity(Gravity.CENTER_VERTICAL)
    layout.setBackgroundColor(Color.parseColor(WHITE))
    layout.setElevation(elevation)
    return layout


def label(
    context: Context,
    text: str,
    size: float = 14.0,
    color: str = "#202124",
    bold: bool = False,
) -> TextView:
    view = TextView(context)
    view.setText(text)
    view.setTextSize(size)
    view.setTextColor(Color.parseColor(color))
    if bold:
        view.setTypeface(Typeface.DEFAULT_BOLD)
    return view


def button(context: Context, text: str, on_click: Callable[[], None]) -> Button:
    view = Button(context)
    view.setText(text)
    view.setAllCaps(False)
    view.setOnClickListener(lambda _view: on_click())
    return view


def stretch(width: int = 0, height: int = -2) -> LinearLayout.LayoutParams:
    """Return parameters for a view that takes the free space of its parent."""
    return LinearLayout.LayoutParams(width, height, 1)
