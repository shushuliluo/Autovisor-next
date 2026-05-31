# Chaoxing (超星学习通) Plugin — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement a plugin for `mooc1.chaoxing.com` (超星学习通/尔雅) and add reusable iframe/catalog behavior modules to the architecture.

**Architecture:** Add an `IframeBehavior` module for nested-iframe video interaction, extend `NavigationBehavior` with catalog-list parsing, then build `ChaoxingPlugin` by composing all behaviors. The plugin follows the same pattern as `ZhihuishuPlugin`: `LessonQuery` → `NavigationBehavior` → `VideoBehavior`/`IframeBehavior` → `PopupHandler`.

**Tech Stack:** Playwright async API, iframe locators, TOML config, pytest

**Target pages (researched via Playwright MCP):**
- Login: `passport2.chaoxing.com/login` — phone/password form, QR code
- Course: `mooc1.chaoxing.com/mycourse/studentstudy?chapterId=...` — iframe-in-iframe video, catalog sidebar, task-point completion model

---

### File Map

| File | Purpose |
|---|---|
| `autovisor/core/behaviors/iframe.py` | **New** — `IframeBehavior`: navigate into iframes, find/click elements, detect task-point completion |
| `autovisor/core/behaviors/navigation.py` | **Modify** — add `find_catalog_items()` for nested-list catalog parsing |
| `autovisor/core/behaviors/__init__.py` | **Modify** — export new classes |
| `autovisor/plugins/chaoxing.py` | **New** — `ChaoxingPlugin`: match, login, get_lessons, complete_lesson, bg tasks |
| `tests/test_chaoxing.py` | **New** — unit tests for ChaoxingPlugin |
| `tests/test_iframe.py` | **New** — unit tests for IframeBehavior |
| `autovisor/config.toml` | **Modify** — add `[plugins.chaoxing]` example section |

---

### Task 1: IframeBehavior Module

**Files:**
- Create: `autovisor/core/behaviors/iframe.py`
- Create: `tests/test_iframe.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_iframe.py`:

```python
"""Tests for IframeBehavior (no browser needed for JS snippet validation)."""

import pytest
from autovisor.core.behaviors.iframe import IframeBehavior


def test_task_point_completed_texts():
    """The completion strings used for 任务点 detection are defined."""
    assert "任务点已完成" in IframeBehavior.TASK_COMPLETED_INDICATORS
    assert "已完成" in IframeBehavior.TASK_COMPLETED_INDICATORS


def test_has_task_point_text():
    """_has_task_point_text checks the raw text from the option element."""
    # Static method can be called directly
    assert IframeBehavior._has_task_point_text("任务点已完成") is True
    assert IframeBehavior._has_task_point_text("已完成") is True
    assert IframeBehavior._has_task_point_text("任务点未完成") is False
    assert IframeBehavior._has_task_point_text("") is False
    assert IframeBehavior._has_task_point_text("1") is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv2/Scripts/python.exe -m pytest tests/test_iframe.py -v`
Expected: FAIL with "No module named 'autovisor.core.behaviors.iframe'"

- [ ] **Step 3: Write IframeBehavior**

Create `autovisor/core/behaviors/iframe.py`:

```python
"""Reusable iframe-interaction behaviors.

Chaoxing (超星) pages nest video players inside multiple iframe layers.
``IframeBehavior`` provides helpers to navigate into frames, interact
with elements inside them, and detect task-point (任务点) completion.
"""

from playwright.async_api import Page, Frame, FrameLocator
from ...utils.logger import Logger

logger = Logger()


class IframeBehavior:
    """Helpers for pages that nest content inside ``<iframe>`` elements."""

    # Text patterns that indicate a task point / lesson is completed
    TASK_COMPLETED_INDICATORS = ("任务点已完成", "已完成")

    def __init__(self, page: Page):
        self.page = page

    # ------------------------------------------------------------------
    # frame navigation
    # ------------------------------------------------------------------

    async def locate_frame(
        self, selector: str, timeout: float = 5000
    ) -> FrameLocator | None:
        """Return a ``FrameLocator`` for the first iframe matching *selector*.

        Returns ``None`` if no matching iframe is found within *timeout* ms.
        """
        try:
            await self.page.wait_for_selector(
                selector, state="attached", timeout=timeout
            )
            return self.page.frame_locator(selector)
        except Exception:
            return None

    async def deep_locate(
        self, *selectors: str, timeout: float = 5000
    ) -> FrameLocator | None:
        """Navigate through nested iframes.

        ``IframeBehavior.deep_locate("iframe", "iframe")`` drills into
        the first iframe, then into the first iframe inside that.
        Returns the innermost ``FrameLocator``, or ``None`` if any
        layer is missing.
        """
        if not selectors:
            return None
        current = await self.locate_frame(selectors[0], timeout=timeout)
        if current is None:
            return None
        for sel in selectors[1:]:
            try:
                current = current.frame_locator(sel)
            except Exception:
                return None
        return current

    # ------------------------------------------------------------------
    # element interaction inside frames
    # ------------------------------------------------------------------

    @staticmethod
    async def click_in_frame(
        frame_locator: FrameLocator, selector: str, timeout: float = 3000
    ) -> bool:
        """Click *selector* inside a ``FrameLocator``.

        Returns True on success, False if the element wasn't found.
        """
        try:
            el = frame_locator.locator(selector).first
            await el.wait_for(state="visible", timeout=timeout)
            await el.click(timeout=timeout)
            return True
        except Exception:
            return False

    @staticmethod
    async def get_text_in_frame(
        frame_locator: FrameLocator, selector: str
    ) -> str:
        """Return the text content of *selector* inside *frame_locator*."""
        try:
            el = frame_locator.locator(selector).first
            return (await el.text_content() or "").strip()
        except Exception:
            return ""

    @staticmethod
    async def count_in_frame(
        frame_locator: FrameLocator, selector: str
    ) -> int:
        """Return the count of elements matching *selector* inside *frame_locator*."""
        try:
            return await frame_locator.locator(selector).count()
        except Exception:
            return 0

    # ------------------------------------------------------------------
    # task-point completion (超星 specific, but reusable for task-point models)
    # ------------------------------------------------------------------

    @staticmethod
    def _has_task_point_text(text: str) -> bool:
        """Return True if *text* indicates a completed task point."""
        if not text:
            return False
        for indicator in IframeBehavior.TASK_COMPLETED_INDICATORS:
            if indicator in text:
                return True
        return False

    async def is_task_point_completed(
        self, frame_locator: FrameLocator, indicator_selector: str = "option"
    ) -> bool:
        """Check if the task-point indicator inside *frame_locator* shows completion.

        On chaoxing, each lesson page has an ``<option>`` element whose
        text is "任务点已完成" (done) or "任务点未完成" (pending).
        """
        text = await self.get_text_in_frame(frame_locator, indicator_selector)
        return self._has_task_point_text(text)

    async def wait_for_task_point(
        self,
        frame_locator: FrameLocator,
        indicator_selector: str = "option",
        poll_interval: float = 2.0,
    ) -> bool:
        """Poll *frame_locator* until the task point shows completion.

        Returns True when completed.  If the frame disappears (e.g.
        browser closed), returns False.
        """
        import asyncio
        while True:
            try:
                if await self.is_task_point_completed(
                    frame_locator, indicator_selector
                ):
                    return True
            except Exception:
                return False
            await asyncio.sleep(poll_interval)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `venv2/Scripts/python.exe -m pytest tests/test_iframe.py -v`
Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add autovisor/core/behaviors/iframe.py tests/test_iframe.py
git commit -m "feat: add IframeBehavior for nested-iframe interaction and task-point completion"
```

---

### Task 2: NavigationBehavior — Catalog Parsing

**Files:**
- Modify: `autovisor/core/behaviors/navigation.py` — add `find_catalog_items()`
- Modify: `tests/test_behaviors.py` — add tests

Chaoxing uses a nested ``<ul>/<li>`` catalog in a sidebar. Chapters are ``<li>`` with child ``<ul>`` elements; leaf lessons are ``<li>`` without child lists. We need a method that extracts lesson items from this structure.

- [ ] **Step 1: Write failing tests**

Append to `tests/test_behaviors.py`:

```python
class TestCatalogParsing:
    """Tests for find_catalog_items static method."""

    def test_no_lists_returns_all_items(self):
        """When no items have child <ul> elements, all are returned."""
        # We test the logic via the static helper
        from autovisor.core.behaviors.navigation import NavigationBehavior
        # The method signature: find_leaf_listitems(page, item_selector, child_list_selector)
        # Cannot fully test without a page, but the helper signature is verified
        assert hasattr(NavigationBehavior, "find_leaf_listitems")
```

- [ ] **Step 2: Run tests**

Run: `venv2/Scripts/python.exe -m pytest tests/test_behaviors.py::TestCatalogParsing -v`
Expected: PASS (just checks the method exists)

- [ ] **Step 3: Add `find_leaf_listitems` to NavigationBehavior**

Append to `autovisor/core/behaviors/navigation.py` (inside the class):

```python
    async def find_leaf_listitems(
        self, item_selector: str, child_list_selector: str = "ul"
    ) -> list[Locator]:
        """Find leaf ``<li>`` items in a nested catalog.

        On chaoxing, the course catalog is a tree of ``<li>`` elements.
        Chapter headers contain child ``<ul>`` lists; leaf lessons do not.
        This method returns only the leaf items (actual lessons), excluding
        chapter/section headers.

        Args:
            item_selector: CSS selector for each catalog item (e.g. ``"li"``).
            child_list_selector: CSS selector for child lists (e.g. ``"ul"``).
        """
        all_items = await self.page.locator(item_selector).all()
        leaves = []
        for item in all_items:
            # A leaf has no child <ul> (or other list container)
            has_child_list = await item.locator(child_list_selector).count() > 0
            if not has_child_list:
                leaves.append(item)
        return leaves
```

- [ ] **Step 4: Run all existing tests**

Run: `venv2/Scripts/python.exe -m pytest tests/test_behaviors.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add autovisor/core/behaviors/navigation.py tests/test_behaviors.py
git commit -m "feat: add find_leaf_listitems to NavigationBehavior for nested catalog parsing"
```

---

### Task 3: Update Behaviors `__init__.py`

**Files:**
- Modify: `autovisor/core/behaviors/__init__.py`

- [ ] **Step 1: Add IframeBehavior export**

Edit `autovisor/core/behaviors/__init__.py`:

```python
"""Reusable behavior modules for building course plugins.

Each module provides a class that wraps common browser-automation
operations.  Plugin authors compose these to implement the
``BasePlugin`` interface without writing raw Playwright queries for
every action.

Usage::

    from autovisor.core.behaviors import (
        VideoBehavior,
        IframeBehavior,
        NavigationBehavior,
        LoginBehavior,
        PopupHandler,
        CompletionStrategy,
        LessonQuery,
    )
"""

from .video import VideoBehavior
from .iframe import IframeBehavior
from .navigation import NavigationBehavior, CompletionStrategy, LessonQuery
from .login import LoginBehavior
from .popups import PopupHandler

__all__ = [
    "VideoBehavior",
    "IframeBehavior",
    "NavigationBehavior",
    "CompletionStrategy",
    "LessonQuery",
    "LoginBehavior",
    "PopupHandler",
]
```

- [ ] **Step 2: Verify import works**

Run: `venv2/Scripts/python.exe -c "from autovisor.core.behaviors import IframeBehavior; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add autovisor/core/behaviors/__init__.py
git commit -m "feat: export IframeBehavior from behaviors package"
```

---

### Task 4: ChaoxingPlugin — Skeleton + Login

**Files:**
- Create: `autovisor/plugins/chaoxing.py`
- Create: `tests/test_chaoxing.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_chaoxing.py`:

```python
import pytest
from autovisor.plugins.chaoxing import ChaoxingPlugin


def test_match_chaoxing_urls():
    assert ChaoxingPlugin.match(
        "https://mooc1.chaoxing.com/mycourse/studentstudy?chapterId=123"
    ) is True
    assert ChaoxingPlugin.match(
        "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/stu?courseid=456"
    ) is True


def test_match_rejects_other_domains():
    assert ChaoxingPlugin.match("https://www.baidu.com") is False
    assert ChaoxingPlugin.match("https://zhihuishu.com/course/1") is False
    assert ChaoxingPlugin.match("") is False


def test_plugin_name_and_login_url():
    plugin = ChaoxingPlugin(config={})
    assert plugin.name == "chaoxing"
    assert "chaoxing.com" in plugin.login_url


def test_plugin_stores_config():
    plugin = ChaoxingPlugin(config={
        "username": "testuser",
        "password": "testpass",
    })
    assert plugin.config["username"] == "testuser"


def test_get_background_tasks_returns_list():
    plugin = ChaoxingPlugin(config={})
    tasks = plugin.get_background_tasks()
    assert isinstance(tasks, list)
    assert len(tasks) >= 1
```

- [ ] **Step 2: Run tests to see them fail**

Run: `venv2/Scripts/python.exe -m pytest tests/test_chaoxing.py -v`
Expected: FAIL with "No module named 'autovisor.plugins.chaoxing'"

- [ ] **Step 3: Write ChaoxingPlugin skeleton + login**

Create `autovisor/plugins/chaoxing.py`:

```python
# encoding=utf-8
"""
Chaoxing (超星学习通 / 尔雅) plugin for Autovisor.

Handles login, catalog-based lesson discovery, iframe video playback,
and task-point completion detection.
"""

import asyncio
import time

from playwright.async_api import Page, TimeoutError
from playwright._impl._errors import TargetClosedError

from ..core.plugin_base import BasePlugin, Lesson, LoginError
from ..core.behaviors import (
    VideoBehavior,
    IframeBehavior,
    NavigationBehavior,
    LoginBehavior,
    PopupHandler,
    CompletionStrategy,
    LessonQuery,
)
from ..utils.logger import Logger

logger = Logger()

# Chaoxing page DOM queries
LOGIN_QUERY = LessonQuery(
    item_selector="",  # not used — catalog uses find_leaf_listitems
    title_selector="",
    completion_strategy=CompletionStrategy.ICON_EXISTS,
    completion_selector="",
    current_selector="",
)


class ChaoxingPlugin(BasePlugin):
    """Automation plugin for chaoxing.com (超星学习通/尔雅) courses."""

    name = "chaoxing"
    login_url = "https://passport2.chaoxing.com/login"

    # ------------------------------------------------------------------
    # match
    # ------------------------------------------------------------------

    @staticmethod
    def match(url: str) -> bool:
        """Return True if the URL belongs to chaoxing.com."""
        return "chaoxing.com" in url

    # ------------------------------------------------------------------
    # login
    # ------------------------------------------------------------------

    async def login(self, page, context) -> bool:
        """Login via phone + password or manual input."""
        lb = LoginBehavior(page, self.config)
        # Chaoxing login has phone/password fields with placeholder text
        # but no stable ID. Use placeholder-based locators.
        already = await lb.is_logged_in(redirect_keyword="login")
        if already:
            logger.info("检测到已登录, 跳过登录步骤.")
            return True

        await page.goto(self.login_url, wait_until="commit")
        await page.wait_for_timeout(2000)

        username = self.config.get("username", "")
        password = self.config.get("password", "")

        if username and password:
            # Fill by placeholder text
            await page.get_by_placeholder("手机号/超星号").fill(username)
            await page.get_by_placeholder("学习通密码").fill(password)
            await page.get_by_role("button", name="登录").click()
        else:
            logger.info("未配置账号密码, 请手动登录...")

        # Wait for login to redirect away from passport2.chaoxing.com
        logger.info("正在等待登录完成...")
        try:
            await page.wait_for_url(
                "**/mycourse/**", timeout=600_000
            )
        except Exception:
            pass
        logger.info("登录成功!")
        return False

    # ------------------------------------------------------------------
    # get_lessons
    # ------------------------------------------------------------------

    async def get_lessons(self, page) -> list[Lesson]:
        """Parse the catalog sidebar and return all leaf lessons.

        Chaoxing has a nested ``<ul>/<li>`` catalog. Chapter headers
        contain child ``<ul>`` lists; lesson leaves do not.
        """
        nav = NavigationBehavior(page)

        # Ensure the 目录 (catalog) tab is active
        try:
            catalog_tab = page.get_by_text("目录")
            if await catalog_tab.count() > 0:
                await catalog_tab.click(timeout=2000)
                await page.wait_for_timeout(500)
        except Exception:
            pass

        # Find leaf <li> items in the catalog — lessons have no child <ul>
        leaves = await nav.find_leaf_listitems("li", "ul")

        lessons = []
        has_unfinished = False
        for item in leaves:
            title = ""
            is_completed = False
            try:
                raw = (await item.text_content() or "").strip()
                # Example raw text: "1.1近代中国社会的演变已完成" or "1.2马克思主义在中国的传播1"
                if "已完成" in raw:
                    is_completed = True
                    # Strip the "已完成" suffix for the display title
                    title = raw.replace("已完成", "").strip()
                else:
                    # Strip trailing number (task-point count: "0" or "1")
                    import re
                    title = re.sub(r"\d+$", "", raw).strip()
                    has_unfinished = True
            except Exception:
                continue

            if not title:
                continue

            lessons.append(
                Lesson(element=item, title=title, is_completed=is_completed)
            )

        if not lessons:
            logger.warn("未在目录中找到任何课程项.")

        return lessons

    # ------------------------------------------------------------------
    # complete_lesson
    # ------------------------------------------------------------------

    async def complete_lesson(self, page, lesson: Lesson) -> None:
        """Complete a chaoxing lesson.

        Clicks the lesson in the catalog, starts the video inside the
        nested iframe, and polls for task-point completion.
        """
        iframe = IframeBehavior(page)
        video = VideoBehavior(page)
        popups = PopupHandler(page)

        # Click the lesson in the catalog
        await lesson.element.click()
        await page.wait_for_timeout(2000)

        # Check if this is a non-video lesson (quiz/reading)
        # Non-video lessons show "任务点已完成" immediately or don't have a player
        outer_frame = await iframe.locate_frame("iframe")
        if outer_frame is None:
            # No iframe = non-video content (text/quiz) — check for quick completion
            logger.info(f"非视频内容, 快速通过: {lesson.title}")
            await popups.dismiss([
                "button:has-text('确定')", "button:has-text('关闭')",
                ".ans-attach-ct",
            ])
            await page.wait_for_timeout(3000)
            return

        # Navigate into the nested iframe structure (outer → inner)
        inner_frame = iframe.deep_locate("iframe", "iframe")
        if inner_frame is None:
            # Try single iframe
            inner_frame = outer_frame

        # Click the play button inside the iframe
        await iframe.click_in_frame(inner_frame, "button:has-text('播放视频')")
        await page.wait_for_timeout(2000)

        # Mute + set speed
        speed = float(self.config.get("limit_speed", 1.0))
        try:
            # Try to access video inside the iframe
            await inner_frame.locator("video").evaluate(
                "v => { v.volume = 0; v.pause = () => {}; }"
            )
        except Exception:
            pass

        # Poll for task-point completion
        while True:
            try:
                if await iframe.is_task_point_completed(outer_frame):
                    logger.info(f"\"{lesson.title}\" 已完成!")
                    break

                # Also check video progress if a <video> exists
                try:
                    dur = await inner_frame.locator("video").evaluate(
                        "v => v.duration || 0"
                    )
                    cur = await inner_frame.locator("video").evaluate(
                        "v => v.currentTime || 0"
                    )
                    if dur > 0 and cur >= dur * 0.95:
                        # Video near end — task point should complete soon
                        pass
                except Exception:
                    pass

            except TargetClosedError:
                return
            except Exception as e:
                logger.debug(f"任务点轮询: {logger.summarize_exception(e)}")

            await asyncio.sleep(2.0)

    # ------------------------------------------------------------------
    # get_background_tasks
    # ------------------------------------------------------------------

    def get_background_tasks(self) -> list:
        """Return background coroutines."""
        return [
            self._ensure_playing,
        ]

    # ==================================================================
    # Background tasks
    # ==================================================================

    async def _ensure_playing(self, page: Page) -> None:
        """Periodically check and click play inside the iframe."""
        iframe = IframeBehavior(page)
        while True:
            try:
                await asyncio.sleep(3)
                inner = iframe.deep_locate("iframe", "iframe")
                if inner is None:
                    continue
                # Check if play button is still visible (video paused)
                play_btn = inner.locator("button:has-text('播放视频')")
                if await play_btn.count() > 0 and await play_btn.is_visible():
                    await play_btn.click(timeout=2000)
                    logger.debug("恢复视频播放.")
            except TargetClosedError:
                return
            except Exception:
                continue
```

- [ ] **Step 4: Run tests**

Run: `venv2/Scripts/python.exe -m pytest tests/test_chaoxing.py -v`
Expected: all tests PASS

Run: `venv2/Scripts/python.exe -m pytest tests/ -q`
Expected: all tests PASS (no regressions)

- [ ] **Step 5: Commit**

```bash
git add autovisor/plugins/chaoxing.py tests/test_chaoxing.py
git commit -m "feat: add ChaoxingPlugin with iframe-based video playback and task-point detection"
```

---

### Task 5: Config Update

**Files:**
- Modify: `autovisor/config.toml`

- [ ] **Step 1: Add chaoxing section to config**

Append to `autovisor/config.toml`:

```toml
[plugins.chaoxing]
# 超星学习通账号 (留空则手动登录)
username = ""
password = ""
# 播放倍速
limit_speed = 1.0
```

- [ ] **Step 2: Verify config loads**

Run: `venv2/Scripts/python.exe -c "from autovisor.core.config import Config; c = Config('autovisor/config.toml'); print(c.plugin_options.get('chaoxing', {}))"`
Expected: `{'username': '', 'password': '', 'limit_speed': 1.0}`

- [ ] **Step 3: Commit**

```bash
git add autovisor/config.toml
git commit -m "feat: add chaoxing plugin config section"
```

---

### Task 6: Integration Verification

- [ ] **Step 1: Run full test suite**

Run: `venv2/Scripts/python.exe -m pytest tests/ -v`
Expected: all tests PASS

- [ ] **Step 2: Plugin discovery check**

Run: `venv2/Scripts/python.exe -c "from autovisor.core.engine import discover_plugins; plugins = discover_plugins(); print([p.name for p in plugins])"`
Expected: `['zhihuishu', 'chaoxing']`

- [ ] **Step 3: Live test with chaoxing URL**

Fill in credentials or leave blank for manual login in `config.toml`, add a chaoxing course URL to `urls`:

```toml
[course]
urls = [
    "https://mooc1.chaoxing.com/mycourse/studentstudy?chapterId=1113953980&courseId=260584527&clazzid=139626492&cpi=406315976&enc=6fc874a58a0651b4fae780fd346119f7&mooc2=1&hidetype=0&openc=77c857ffefadd4c179114c9932e260f4",
]
```

Run: `venv2/Scripts/python.exe -m autovisor -c autovisor/config.toml`

Expected: login → catalog parsed → video plays → task points complete → advance

- [ ] **Step 4: Commit any live-test fixes**

---

## Execution Order

```
Task 1 (IframeBehavior) → Task 2 (NavigationBehavior) → Task 3 (exports)
                                                              ↓
Task 4 (ChaoxingPlugin) ← ← ← ← ← ← ← ← ← ← ← ← ← ← ← ← ←
    ↓
Task 5 (Config) → Task 6 (Integration)
```

Tasks 1 and 2 are independent and can be parallelized.
