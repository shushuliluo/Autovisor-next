---
name: autovisor-plugin-dev
description: >
  Use when the user wants to develop or debug an Autovisor plugin for a new
  online-course platform (e.g. 超星, 智慧树, 中国大学MOOC).  Covers the full
  workflow: DOM analysis via Chrome DevTools MCP, implementing BasePlugin
  subclasses, handling nested iframes, anti-detection JS, video progress
  polling, catalog parsing, and common pitfalls.  Also use when an existing
  plugin breaks due to site DOM changes, or when the user asks "帮我写一个
  插件", "add support for this course site", "analyze this course page".
---

# Autovisor Plugin Development

This skill guides you through developing a new `BasePlugin` subclass for the
Autovisor course-automation framework.  It encodes every pattern and pitfall
discovered while building the zhihuishu and chaoxing plugins.

## Overview

Autovisor is a Playwright-based CLI tool that automates online course playback.
Each website is a **plugin** — a Python file in `autovisor/plugins/` that
subclasses `BasePlugin`.  The engine handles browser lifecycle, cookie
persistence, background-task monitoring, and top-level error handling.

Read `references/plugin-interface.md` for the full BasePlugin API.
Read `references/behaviors.md` for the reusable DOM-interaction modules.
Read `references/gotchas.md` for the definitive list of pitfalls.

## Development workflow

### Phase 1: Reconnaissance (Chrome DevTools MCP)

**Never guess the DOM.**  Use the Chrome DevTools MCP to inspect every page
state before writing code.

1.  **Open the target course page** with `navigate_page`.  If the site
    redirects to a login page, pause and ask the user to log in manually
    (`wait_for` with a long timeout).

2.  **Map the login flow:**
    - Is the login page at a different subdomain (e.g. `passport2.chaoxing.com`)?
    - Are form fields identified by `id`, `name`, `placeholder`, or something else?
    - Does a successful login redirect away from the login URL?
    - Can you detect "already logged in" by URL alone?

3.  **Map the catalog / lesson list:**
    - Take a snapshot (`take_snapshot`), then drill in with `evaluate_script`.
    - Is the catalog a nested `<ul>/<li>` tree?  A flat list of `<div>` cards?
    - How are completed lessons marked — text like "已完成", an icon, a progress bar?
    - Are there tab-navigation elements that look like lessons but aren't?
    - Use `evaluate_script` to count items and dump text content.

4.  **Map the video player:**
    - Is the video in `<iframe>` elements?  How many levels deep?
    - Use `evaluate_script` to walk iframe contentDocuments — find the `<video>` element.
    - Check `readyState`, `duration`, `paused`, `currentTime` — is the source
      lazy-loaded (readyState === 0, duration NaN)?
    - Look for the play button — is it a `<button>`, a video.js `.vjs-big-play-button`, or something custom?
    - Find the completion indicator: a task-point `<div role="option">`, an `<option>` element, aria-label text?
    - Does the page detect `mouseleave` / `visibilitychange` and pause the video?

5.  **Test JS snippets live** before embedding them in the plugin:
    ```
    evaluate_script: async () => { ... your detection / play / progress logic ... }
    ```
    Verify that every piece of injected JavaScript works on the real page
    before writing any Python code.  This saves hours of debugging.

### Phase 2: Implement the plugin

Create `autovisor/plugins/<site_name>.py` with this skeleton:

```python
import asyncio, re, time
from playwright.async_api import Page, TimeoutError
from ..core.plugin_base import BasePlugin, Lesson, LoginError
from ..core.behaviors import NavigationBehavior, LoginBehavior, VideoBehavior, PopupHandler, IframeBehavior
from ..utils.logger import Logger

logger = Logger()

class MyPlugin(BasePlugin):
    name = "mysite"
    login_url = "https://example.com/login"

    @staticmethod
    def match(url: str) -> bool: ...
    async def login(self, page, context) -> bool: ...
    async def get_lessons(self, page) -> list[Lesson]: ...
    async def complete_lesson(self, page, lesson: Lesson) -> None: ...
    def get_background_tasks(self) -> list: ...
```

Implement each method following the patterns below.

#### `match(url)`
Simple domain check. Usually one line:
```python
@staticmethod
def match(url: str) -> bool:
    return "target-domain.com" in url
```

#### `login(page, context)`
The engine calls `page.goto(login_url)` before `login()`, and handles cookie
save/load.  Your job is to fill the form or wait for manual login.

**Pattern — auto-fill form:**
```python
async def login(self, page, context) -> bool:
    await page.goto(self.login_url, wait_until="commit")
    # Already logged in?
    if "login" not in page.url and "passport" not in page.url:
        logger.info("已登录, 跳过登录.")
        return True
    username = self.config.get("username", "")
    password = self.config.get("password", "")
    if username and password:
        # Use placeholder or ID — whichever the site uses
        await page.get_by_placeholder("手机号").fill(username)
        await page.get_by_placeholder("密码").fill(password)
        await page.locator("button:has-text('登录')").first.click()
    else:
        logger.info("未配置账号密码, 请手动登录...")
    # Wait for redirect away from login page
    try:
        await page.wait_for_url(
            lambda u: "login" not in u and "passport" not in u,
            timeout=600_000,
        )
    except TimeoutError:
        raise LoginError("登录超时.")
    logger.info("登录成功!")
    return False  # False = performed fresh login
```

Key points:
- Return `True` if cookies were valid (no login needed).
- Return `False` after a fresh login.
- Raise `LoginError` on unrecoverable failure.
- Use a generous timeout (600s) for manual login.

#### `get_lessons(page)`
Discover the catalog.  Use `NavigationBehavior`.

**For nested `<ul>/<li>` catalogs** (most common):
```python
nav = NavigationBehavior(page)
leaf_items = await nav.find_leaf_listitems(
    "li", "ul",
    container_selector=".catalog_list, .chapterList",
)
# Fallback: if no items with scoped selector, search whole page
if not leaf_items:
    leaf_items = await nav.find_leaf_listitems("li", "ul")
```

**Filter aggressively.**  Tab navigation, empty items, and chapter headers
often match `li` selectors but are not lessons:
```python
_tab_names = {"目录", "讨论", "笔记", "搜索"}

for item in leaf_items:
    text = (await item.text_content() or "").strip()
    if not text or len(text) <= 3 or text in _tab_names:
        continue
    is_completed = "已完成" in text
    title = re.sub(r"\s*\d+个?待?完?成?任?务?点?\s*$", "", text).strip()
    lessons.append(Lesson(element=item, title=title, is_completed=is_completed))
```

**For flat item-selector catalogs** (zhihuishu style), use
`NavigationBehavior.find_leaves()` with a `LessonQuery`.

#### `complete_lesson(page, lesson)`
This is the most complex method.  Follow this structure:

1. **Detect video vs. non-video** — if there's no `<video>` element or play
   button, treat as quiz/reading and dismiss popups + short sleep.

2. **Anti-detection** — inject JS into main page and all iframes BEFORE
   interacting.  The engine already injects `ANTI_DETECTION_INIT_JS` via
   `add_init_script`, but per-lesson injection into iframes is still needed
   because iframe content reloads.

3. **Locate iframes** — use **specific selectors** (ID, class), never bare
   `"iframe"` (the page may have 7+ iframes, causing strict-mode violations).
   Chain with `.first` to narrow single matches:
   ```python
   outer = await iframe.locate_frame("#iframe", timeout=8000)
   inner = outer.frame_locator("iframe").first
   ```

4. **Start playback** — click play + start video via `evaluate()` inside the
   inner frame.  JS eval is more reliable than Playwright `click()` through
   double-nested iframes:
   ```javascript
   const v = document.querySelector('video');
   if (v.readyState === 0) v.load();  // lazy-loaded sources!
   v.muted = true;
   v.play();
   v.pause = () => {};  // block platform pause
   ```

5. **Poll for completion** — loop every 2s checking:
   - Video progress: `currentTime >= duration - 1`
   - Platform-specific indicator: task-point aria-label, option text, etc.
   - Resume playback if paused.
   - **Dynamic timeout**: on first successful duration read, extend max_wait
     to `remaining_seconds + 30` so long videos don't time out.

6. **After completion** — `await asyncio.sleep(3)` before returning, to let
   the platform register the completed state.

#### `get_background_tasks()`
Return a list of async callables.  Each receives `(page)` and runs in a
background asyncio task.  Common use: keep video playing.

```python
def get_background_tasks(self) -> list:
    return [self._ensure_playing]

async def _ensure_playing(self, page: Page) -> None:
    while True:
        await asyncio.sleep(3)
        # click play overlays, resume paused videos, etc.
```

### Phase 3: Test and iterate

1. Run `python -m pytest tests/ -v` after every change.  Keep the test suite
   green.

2. Run the full tool: `uv run python -m autovisor`.  Watch the logs for:
   - `JS play click failed` → selector or iframe chain is wrong.
   - `等待超时` without progress debug lines → progress detection is silently
     failing (check `readyState`, `duration NaN`).
   - `TargetClosedError` → browser was closed manually (not a code bug).

3. When something doesn't work, go back to Chrome DevTools MCP and test
   the failing JS snippet live on the page.  Compare the live DOM state
   against what the plugin expects.

## The single most important rule

**Test every piece of injected JavaScript in Chrome DevTools first.**
Open the target page, run your `evaluate_script` snippets, check the return
values.  If the JS doesn't work in DevTools, it won't work in the plugin.
