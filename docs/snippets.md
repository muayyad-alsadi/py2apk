# Android app snippets

Write normal Python for your app. Annotate function parameters, use `lambda`
for UI events, use `async`/`await` for network and background work, and call
Android or Maven libraries directly.

This guide gives short, copy-paste patterns for common Android tasks. For the
full language and library list, see [covered.md](covered.md) and
[not-covered.md](not-covered.md).

## Which concurrency tool to pick

Never block the Android UI thread. Pick the tool that matches your work:

| Task | Use | Why |
| --- | --- | --- |
| Call an API or download an image | `aiohttp` inside `async def` | Non-blocking network I/O |
| Wait or delay in the background | `await asyncio.sleep(s)` | Uses a timer, keeps UI smooth |
| Read files or call a blocking API | `await asyncio.to_thread(fn, ...)` | Runs on a background I/O pool |
| Wait for an Android callback | `Promise[T]` + `await` | Turns a listener into `await` |
| Change a View or TextView | `self.runOnUiThread(lambda: ...)` | Required by Android UI rules |

## UI events with lambdas

Pass a `lambda` to any Android listener interface with one callback method,
or where the argument count matches one method (such as
`addTextChangedListener`).

```python
from android.app import Activity
from android.os import Bundle
from android.view import KeyEvent
from android.view.inputmethod import EditorInfo
from android.widget import Button, EditText, TextView


class MainActivity(Activity):
    status: TextView

    def onCreate(self, state: Bundle | None) -> None:
        super().onCreate(state)
        self.status = TextView(self)

        search = EditText(self)
        search.addTextChangedListener(
            lambda text: self.status.setText(f"Query: {text}")
        )
        search.setOnKeyListener(
            lambda _view, key_code, event: self.on_search_key(key_code, event)
        )
        search.setOnEditorActionListener(
            lambda _view, action_id, _event: self.on_search_submit(action_id)
        )

        refresh = Button(self)
        refresh.setText("Refresh")
        refresh.setOnClickListener(lambda _view: self.run_search())

    def on_search_key(self, key_code: int, event: KeyEvent) -> bool:
        if (
            key_code == KeyEvent.KEYCODE_ENTER
            and event.getAction() == KeyEvent.ACTION_UP
        ):
            self.run_search()
            return True
        return False

    def on_search_submit(self, action_id: int) -> bool:
        if action_id == EditorInfo.IME_ACTION_SEARCH:
            self.run_search()
            return True
        return False

    def run_search(self) -> None:
        self.status.setText("Searching...")
```

### Keep screens short with Python view builders

Use default arguments, keyword arguments, and `Callable` to avoid repeating
Android View setup code (see `templates/kitchensink`):

```python
from collections.abc import Callable

from android.content import Context
from android.graphics import Color, Typeface
from android.widget import Button, LinearLayout, TextView


def column(context: Context, color: str = "#ffffff") -> LinearLayout:
    layout = LinearLayout(context)
    layout.setOrientation(LinearLayout.VERTICAL)
    layout.setBackgroundColor(Color.parseColor(color))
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
```

## Call a JSON API and display a remote image

Use `aiohttp` inside `async def` to fetch JSON and download image bytes.
Decode the bytes with `BitmapFactory.decodeByteArray`, then update the
`ImageView` inside `self.runOnUiThread(...)`.

```python
import aiohttp
from android.graphics import Bitmap, BitmapFactory


async def fetch_profile(username: str) -> dict:
    async with aiohttp.ClientSession() as session:
        url = f"https://api.github.com/users/{username}"
        async with session.get(url) as resp:
            resp.raise_for_status()
            return await resp.json()


async def load_avatar(url: str) -> Bitmap | None:
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            resp.raise_for_status()
            raw = await resp.read()
            return BitmapFactory.decodeByteArray(raw, 0, len(raw))
```

Call an `async def` method from a button click or `onCreate`. It starts on a
background thread right away and does not block the UI thread:

```python
    async def load_profile(self, username: str) -> None:
        profile = await fetch_profile(username)
        avatar_url: str = profile["avatar_url"]
        bitmap: Bitmap | None = await load_avatar(avatar_url)
        if bitmap:
            self.runOnUiThread(lambda: self.avatar.setImageBitmap(bitmap))
```

Add `<uses-permission android:name="android.permission.INTERNET" />` to
`AndroidManifest.xml` for network access. When a `lambda` captures a local
from an `await`, add a type annotation on that local (such as
`bitmap: Bitmap | None`).

### Run multiple API calls in parallel

Share one `ClientSession` and run requests together with `asyncio.gather`:

```python
import asyncio

import aiohttp


async def fetch_json(session: aiohttp.ClientSession, url: str) -> dict:
    async with session.get(url) as resp:
        resp.raise_for_status()
        return await resp.json()


async def fetch_all(urls: list[str]) -> list[dict]:
    async with aiohttp.ClientSession() as session:
        return await asyncio.gather(*(fetch_json(session, url) for url in urls))
```

## Sleep and list files off the UI thread

Use `await asyncio.sleep(...)` for delays. Use `await asyncio.to_thread(...)`
for blocking disk calls such as `java.io.File.listFiles()` so the app never
freezes.

```python
import asyncio
from dataclasses import dataclass

from java.io import File


@dataclass
class FileItem:
    name: str
    path: str
    size: int
    is_dir: bool


def list_directory(path: str) -> object:
    entries = File(path).listFiles() or []
    items = [
        FileItem(
            f.getName(),
            f.getAbsolutePath(),
            int(f.length()),
            f.isDirectory(),
        )
        for f in entries
    ]
    items.sort(key=lambda item: (not item.is_dir, item.name.lower()))
    return items


async def load_directory(path: str) -> list[FileItem]:
    items: list[FileItem] = await asyncio.to_thread(list_directory, path)
    return items
```

From your `Activity`:

```python
    async def open_folder(self, path: str) -> None:
        await asyncio.sleep(0.2)
        items: list[FileItem] = await load_directory(path)
        self.runOnUiThread(lambda: self.render(items))
```

### Pick a user file with the Android file picker

When you only need one file chosen by the user, use `Intent.ACTION_GET_CONTENT`
instead of broad storage permissions:

```python
from android.app import Activity
from android.content import Intent
from android.widget import TextView


class PickerActivity(Activity):
    notice: TextView

    def pick_file(self) -> None:
        intent = Intent(Intent.ACTION_GET_CONTENT)
        intent.setType("*/*")
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        self.startActivityForResult(intent, 7)

    def onActivityResult(
        self, request_code: int, result_code: int, data: Intent | None
    ) -> None:
        if request_code == 7 and result_code == Activity.RESULT_OK and data:
            self.notice.setText(f"Picked: {data.getDataString()}")
```

## Open another screen with a `@dataclass`

Pass typed models between Activities using `asdict` and `json`:

```python
import json
from dataclasses import asdict, dataclass

from android.app import Activity
from android.content import Intent


@dataclass
class Letter:
    title: str
    sender: str
    body: str


def open_letter(activity: Activity, letter: Letter) -> None:
    intent = Intent("com.example.demo.OPEN_LETTER")
    intent.setPackage(activity.getPackageName())
    intent.putExtra("letter", json.dumps(asdict(letter)))
    activity.startActivity(intent)


def read_letter(intent: Intent) -> Letter | None:
    raw = intent.getStringExtra("letter")
    return Letter(**json.loads(raw)) if raw else None
```

## Wait for runtime permissions and GPS

Android permissions and GPS fixes deliver results through callbacks. Wrap the
callback in a `Promise[T]` so your `async def` code can `await` it cleanly.

### Runtime permission as `await`

```python
from android.app import Activity
from android.content.pm import PackageManager
from py2apk import Promise, resolved


class MainActivity(Activity):
    pending_permission: Promise[bool] | None

    def ask_permission(self, permission: str) -> Promise[bool]:
        if (
            self.checkSelfPermission(permission)
            == PackageManager.PERMISSION_GRANTED
        ):
            return resolved(True)
        promise: Promise[bool] = Promise()
        self.pending_permission = promise
        self.requestPermissions([permission], 101)
        return promise

    def onRequestPermissionsResult(
        self,
        request_code: int,
        permissions: list[str],
        results: list[int],
    ) -> None:
        super().onRequestPermissionsResult(request_code, permissions, results)
        promise = self.pending_permission
        if request_code == 101 and promise is not None:
            self.pending_permission = None
            granted = (
                bool(results)
                and results[0] == PackageManager.PERMISSION_GRANTED
            )
            promise.complete(granted)
```

### Wait for one GPS fix with a timeout

```python
import asyncio
from typing import cast

from android.content import Context
from android.location import Location, LocationListener, LocationManager
from android.os import Looper
from py2apk import Promise


class SingleFixListener(LocationListener):
    fix: Promise[Location]

    def __init__(self, fix: Promise[Location]) -> None:
        self.fix = fix

    def onLocationChanged(self, location: Location) -> None:
        self.fix.complete(location)
```

Inside your `Activity`:

```python
    async def get_gps_fix(self, timeout_s: float = 10.0) -> Location | None:
        ok = await self.ask_permission(
            "android.permission.ACCESS_FINE_LOCATION"
        )
        if not ok:
            return None
        manager = cast(
            LocationManager,
            self.getSystemService(Context.LOCATION_SERVICE),
        )
        fix: Promise[Location] = Promise()
        listener = SingleFixListener(fix)
        self.runOnUiThread(
            lambda: manager.requestLocationUpdates(
                LocationManager.GPS_PROVIDER,
                0,
                0.0,
                listener,
                Looper.getMainLooper(),
            )
        )
        try:
            return await asyncio.wait_for(fix, timeout=timeout_s)
        finally:
            self.runOnUiThread(lambda: manager.removeUpdates(listener))
```

Declare `<uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />`
in `AndroidManifest.xml`.

## Add a third-party package

List Maven packages in `deps.txt` at the project root using exact
`group:name:version` coordinates. Google Maven and Maven Central are searched
by default. Add `--extra-index-url` for another repository such as JitPack:

```text
com.squareup.okhttp3:okhttp:4.12.0
com.google.code.gson:gson:2.11.0
--extra-index-url https://jitpack.io
com.github.PhilJay:MPAndroidChart:v3.1.0
```

Then download the libraries and refresh the index:

```sh
py2apk fetch_jars
```

Import the Java package name from inside the library (not the Maven group):

```python
from com.github.mikephil.charting.charts import LineChart
from com.google.gson import Gson
from okhttp3 import OkHttpClient
```

See the `chart` and `weather_okhttp_gson` templates for complete apps.

## Context managers, assets, and canvas drawing

Use `with closing(stream)` to close Android streams automatically, and
`@contextmanager` to wrap Android setup/teardown such as drawing on a
`Canvas` and updating an `ImageView` (from `templates/kitchensink`):

```python
from collections.abc import Generator
from contextlib import closing, contextmanager

from android.content import Context
from android.graphics import Bitmap, BitmapFactory, Canvas, Color, Paint
from android.widget import ImageView


def load_asset_bitmap(context: Context, name: str) -> Bitmap:
    stream = context.getAssets().open(name)
    with closing(stream):
        return BitmapFactory.decodeStream(stream)


@contextmanager
def drawing_on(view: ImageView, bitmap: Bitmap) -> Generator[Canvas]:
    """Give a canvas for bitmap, then show it on view after the block."""
    yield Canvas(bitmap)
    view.setImageBitmap(bitmap)


def dot_icon(context: Context, size: int = 128) -> ImageView:
    bitmap = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
    paint = Paint()
    paint.setAntiAlias(True)
    paint.setColor(Color.parseColor("#1a73e8"))
    view = ImageView(context)
    with drawing_on(view, bitmap) as canvas:
        canvas.drawCircle(size / 2, size / 2, size / 2, paint)
    return view
```

## Everyday Python that works

Only function parameters need type annotations. Local variables, fields,
return types, `[]`, `{}`, and `None` are inferred from how you use them.
`@dataclass(order=True)`, `@property`, `match`/`case`, comprehensions, and
f-strings all work as in standard Python:

```python
from dataclasses import dataclass


@dataclass(order=True)
class Note:
    priority: int
    title: str

    @property
    def badge(self) -> str:
        match self.priority:
            case 1:
                return "urgent"
            case 2 | 3:
                return "normal"
            case _:
                return "low"


def summarize(notes: list[Note]) -> list[str]:
    return [f"{n.title} ({n.badge})" for n in sorted(notes)]
```

## Where to go next

* [Python that compiles](covered.md) — full language and standard library reference.
* [Python that does not compile](not-covered.md) — current limits and differences.
* [Why our asyncio uses threads](asyncio-threads.md) — how the background pools work.
