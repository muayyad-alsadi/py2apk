"""GitHub Top Repos — instant cards with progressive remote avatars via aiohttp."""

import asyncio

import aiohttp
from android.app import Activity
from android.content import Intent
from android.graphics import Bitmap, Canvas, Color, Paint, Typeface
from android.graphics.drawable import GradientDrawable
from android.net import Uri
from android.os import Bundle
from android.view import Gravity, View
from android.widget import (
    Button,
    EditText,
    ImageView,
    LinearLayout,
    ProgressBar,
    ScrollView,
    TextView,
    Toast,
)

from .github import HEADERS, Repo, fetch_avatar, fetch_repos


class MainActivity(Activity):
    status: TextView
    spinner: ProgressBar
    cards: LinearLayout
    refresh: Button
    all_repos: list[Repo]
    avatar_views: dict[str, ImageView]
    current_query: str

    def onCreate(self, state: Bundle | None) -> None:
        super().onCreate(state)
        self.all_repos = []
        self.avatar_views = {}
        self.current_query = ""

        root = LinearLayout(self)
        root.setOrientation(LinearLayout.VERTICAL)
        root.setBackgroundColor(Color.parseColor("#f4f6fa"))
        root.setPadding(32, 64, 32, 32)

        header = LinearLayout(self)
        header.setOrientation(LinearLayout.HORIZONTAL)
        header.setGravity(Gravity.CENTER_VERTICAL)

        title = TextView(self)
        title.setText("Top Python Repos")
        title.setTextSize(22.0)
        title.setTextColor(Color.parseColor("#111827"))
        title.setTypeface(Typeface.DEFAULT_BOLD)
        header.addView(title, LinearLayout.LayoutParams(0, -2, 1.0))

        self.refresh = Button(self)
        self.refresh.setText("Refresh")
        self.refresh.setOnClickListener(lambda _view: self.load())
        header.addView(self.refresh)
        root.addView(header)

        search = EditText(self)
        search.setHint("Filter repos...")
        search.setSingleLine(True)
        search.addTextChangedListener(lambda text: self.filter_cards(f"{text}"))
        root.addView(search)

        self.status = TextView(self)
        self.status.setTextSize(13.0)
        self.status.setTextColor(Color.parseColor("#4b5563"))
        self.status.setPadding(0, 8, 0, 12)
        root.addView(self.status)

        self.spinner = ProgressBar(self)
        self.spinner.setIndeterminate(True)
        spinner_lp = LinearLayout.LayoutParams(-2, -2)
        spinner_lp.gravity = Gravity.CENTER_HORIZONTAL
        spinner_lp.setMargins(0, 16, 0, 16)
        root.addView(self.spinner, spinner_lp)

        self.cards = LinearLayout(self)
        self.cards.setOrientation(LinearLayout.VERTICAL)

        scroll = ScrollView(self)
        scroll.addView(self.cards)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1.0))

        self.setContentView(root)
        self.load()

    def load(self) -> None:
        self.status.setText("Loading top Python repos...")
        self.spinner.setVisibility(View.VISIBLE)
        self.refresh.setEnabled(False)
        self.fetch_and_show()

    async def fetch_and_show(self) -> None:
        try:
            repos: list[Repo] = await asyncio.wait_for(
                fetch_repos(timeout_s=20.0), timeout=20.0
            )
            self.runOnUiThread(lambda: self.apply_repos(repos))
            await self.load_avatars(repos)
        except TimeoutError:
            msg = "Timed out after 20s loading GitHub repos"
            self.runOnUiThread(lambda: self.show_error(msg))
        except Exception as error:
            msg = f"GitHub request failed: {error}"
            self.runOnUiThread(lambda: self.show_error(msg))

    async def load_avatars(self, repos: list[Repo]) -> None:
        timeout = aiohttp.ClientTimeout(total=15.0)
        async with aiohttp.ClientSession(headers=HEADERS, timeout=timeout) as session:
            await asyncio.gather(
                *(self.load_one_avatar(session, repo) for repo in repos)
            )

    async def load_one_avatar(self, session: aiohttp.ClientSession, repo: Repo) -> None:
        bmp: Bitmap | None = await fetch_avatar(session, repo.avatar_url)
        if bmp is not None:
            repo.avatar = bmp
            self.runOnUiThread(lambda: self.update_avatar(repo.name, bmp))

    def update_avatar(self, repo_name: str, bitmap: Bitmap) -> None:
        view = self.avatar_views.get(repo_name)
        if view is not None:
            view.setImageBitmap(bitmap)

    def apply_repos(self, repos: list[Repo]) -> None:
        self.all_repos = repos
        self.spinner.setVisibility(View.GONE)
        self.refresh.setEnabled(True)
        self.filter_cards(self.current_query)

    def show_error(self, message: str) -> None:
        self.spinner.setVisibility(View.GONE)
        self.status.setText(message)
        self.refresh.setEnabled(True)
        Toast.makeText(self, message, Toast.LENGTH_LONG).show()

    def filter_cards(self, query: str) -> None:
        self.current_query = query
        shown = [repo for repo in self.all_repos if repo.matches(query)]
        self.status.setText(f"Showing {len(shown)} of {len(self.all_repos)} repos")
        self.cards.removeAllViews()
        self.avatar_views = {}
        for repo in shown:
            self.cards.addView(self.build_card(repo))

    def placeholder_bitmap(self, size: int = 120) -> Bitmap:
        bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
        canvas = Canvas(bmp)
        bg = Paint()
        bg.setAntiAlias(True)
        bg.setColor(Color.parseColor("#e2e8f0"))
        canvas.drawCircle(size / 2, size / 2, size / 2, bg)
        dot = Paint()
        dot.setAntiAlias(True)
        dot.setColor(Color.parseColor("#94a3b8"))
        canvas.drawCircle(size / 2, size * 0.38, size * 0.16, dot)
        canvas.drawCircle(size / 2, size * 0.78, size * 0.28, dot)
        return bmp

    def build_card(self, repo: Repo) -> LinearLayout:
        card = LinearLayout(self)
        card.setOrientation(LinearLayout.HORIZONTAL)
        card.setGravity(Gravity.CENTER_VERTICAL)
        card.setPadding(24, 24, 24, 24)
        bg = GradientDrawable()
        bg.setColor(Color.WHITE)
        bg.setCornerRadius(20.0)
        bg.setStroke(2, Color.parseColor("#e5e7eb"))
        card.setBackground(bg)

        lp = LinearLayout.LayoutParams(-1, -2)
        lp.setMargins(0, 0, 0, 20)
        card.setLayoutParams(lp)

        avatar = ImageView(self)
        avatar.setScaleType(ImageView.ScaleType.CENTER_CROP)
        avatar.setImageBitmap(
            repo.avatar if repo.avatar is not None else self.placeholder_bitmap()
        )
        self.avatar_views[repo.name] = avatar
        avatar_lp = LinearLayout.LayoutParams(120, 120)
        avatar_lp.setMargins(0, 0, 24, 0)
        card.addView(avatar, avatar_lp)

        info = LinearLayout(self)
        info.setOrientation(LinearLayout.VERTICAL)

        name = TextView(self)
        name.setText(repo.name)
        name.setTextSize(16.0)
        name.setTextColor(Color.parseColor("#111827"))
        name.setTypeface(Typeface.DEFAULT_BOLD)
        info.addView(name)

        desc = TextView(self)
        desc.setText(repo.description)
        desc.setTextSize(13.0)
        desc.setTextColor(Color.parseColor("#4b5563"))
        desc.setMaxLines(2)
        desc.setPadding(0, 4, 0, 6)
        info.addView(desc)

        meta = TextView(self)
        meta.setText(f"★ {repo.stars:,} • {repo.language}")
        meta.setTextSize(12.0)
        meta.setTextColor(Color.parseColor("#1d4ed8"))
        meta.setTypeface(Typeface.DEFAULT_BOLD)
        info.addView(meta)

        card.addView(info, LinearLayout.LayoutParams(0, -2, 1.0))
        card.setOnClickListener(lambda _view: self.open_repo(repo.url))
        return card

    def open_repo(self, url: str) -> None:
        self.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
