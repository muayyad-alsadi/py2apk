"""Load the pictures in ``assets/``, and draw the icons."""

from collections.abc import Generator
from contextlib import closing, contextmanager

from android.content import Context
from android.graphics import (
    Bitmap,
    BitmapFactory,
    BitmapShader,
    Canvas,
    Color,
    Paint,
    Shader,
)
from android.widget import ImageView

from .widgets import ACCENT, INK, WHITE


def load_bitmap(context: Context, name: str) -> Bitmap:
    stream = context.getAssets().open(name)
    with closing(stream):
        return BitmapFactory.decodeStream(stream)


def photo(context: Context, name: str) -> ImageView:
    view = ImageView(context)
    view.setScaleType(ImageView.ScaleType.CENTER_CROP)
    view.setImageBitmap(load_bitmap(context, name))
    return view


def square(size: int) -> Bitmap:
    return Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)


@contextmanager
def drawing_on(view: ImageView, bitmap: Bitmap) -> Generator[Canvas]:
    """Give a canvas for ``bitmap``, and show the picture after the block."""
    yield Canvas(bitmap)
    view.setImageBitmap(bitmap)


def brush(color: str, stroke: float = 0.0) -> Paint:
    """Return a paint that fills, or that draws lines when ``stroke`` is set."""
    paint = Paint()
    paint.setAntiAlias(True)
    paint.setColor(Color.parseColor(color))
    if stroke != 0:
        paint.setStyle(Paint.Style.STROKE)
        paint.setStrokeWidth(stroke)
    return paint


def round_photo(context: Context, name: str, size: int = 128) -> ImageView:
    scaled = Bitmap.createScaledBitmap(load_bitmap(context, name), size, size, True)
    clamp = Shader.TileMode.CLAMP
    paint = brush(WHITE)
    paint.setShader(BitmapShader(scaled, clamp, clamp))

    view = ImageView(context)
    with drawing_on(view, square(size)) as canvas:
        canvas.drawCircle(size / 2, size / 2, size / 2, paint)
    return view


def menu_icon(context: Context) -> ImageView:
    view = ImageView(context)
    with drawing_on(view, square(120)) as canvas:
        for y in (36, 60, 84):
            canvas.drawLine(24, y, 96, y, brush(INK, stroke=8.0))
    return view


def plus_icon(context: Context) -> ImageView:
    view = ImageView(context)
    with drawing_on(view, square(156)) as canvas:
        canvas.drawCircle(78, 78, 72, brush(ACCENT))
        canvas.drawLine(46, 78, 110, 78, brush(WHITE, stroke=10.0))
        canvas.drawLine(78, 46, 78, 110, brush(WHITE, stroke=10.0))
    return view
