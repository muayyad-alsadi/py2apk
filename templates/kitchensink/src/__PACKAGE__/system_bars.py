from android import R
from android.app import Activity
from android.graphics import Color
from android.view import View


class SystemBars(View.OnLayoutChangeListener):
    """Keep the content clear of the status bar and the navigation bar."""

    activity: Activity

    def __init__(self, activity: Activity) -> None:
        self.activity = activity

    def apply(self) -> None:
        self.activity.getWindow().getDecorView().addOnLayoutChangeListener(self)

    def onLayoutChange(
        self,
        view: View,
        _left: int,
        _top: int,
        _right: int,
        _bottom: int,
        _old_left: int,
        _old_top: int,
        _old_right: int,
        _old_bottom: int,
    ) -> None:
        insets = view.getRootWindowInsets()
        left = insets.getSystemWindowInsetLeft()
        top = insets.getSystemWindowInsetTop()
        right = insets.getSystemWindowInsetRight()
        bottom = insets.getSystemWindowInsetBottom()

        content = self.activity.findViewById(R.id.content)
        if (
            content.getPaddingLeft() == left
            and content.getPaddingTop() == top
            and content.getPaddingRight() == right
            and content.getPaddingBottom() == bottom
        ):
            return
        content.setBackgroundColor(Color.parseColor("#f6f8fc"))
        content.setPadding(left, top, right, bottom)
