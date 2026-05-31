# Autovisor Cross-Platform Refactor — Design Spec

**Date:** 2026-05-31
**Status:** Approved

## Goal

Rewrite Autovisor as a cross-platform, plugin-extensible CLI tool. Remove Windows-only dependencies and PyInstaller packaging. Introduce a plugin architecture so users can add new websites and course scripts without modifying core code. Migrate configuration from INI to TOML.

## Decisions Log

| Topic | Decision |
|---|---|
| Plugin model | Class-based: subclass `BasePlugin`, one file per site |
| GUI | CLI only — remove `GUI.py` entirely |
| CAPTCHA solver | Not in core — each plugin owns its CAPTCHA logic |
| Zhihuishu plugin | Included as built-in, slimmed down (no CAPTCHA, no window hiding) |
| Config format | TOML via `tomllib` (stdlib, 3.11+) / `tomli` fallback |
| Account config | Per-plugin `username`/`password`; blank = manual login |
| Cookie files | Per-plugin: `res/cookies_<plugin_name>.json` |
| `limit_speed` | Moved to `[plugins.zhihuishu]` — it's a zhihuishu platform constraint |

## Architecture

### File Structure

```
autovisor/
├── __init__.py
├── __main__.py              # python -m autovisor entry
├── main.py                  # CLI entry: argparse, asyncio.run()
│
├── core/
│   ├── __init__.py
│   ├── engine.py            # Browser lifecycle, plugin orchestration, task fan-out
│   ├── plugin_base.py       # BasePlugin ABC + Lesson dataclass
│   └── config.py            # TOML loader, typed accessors
│
├── plugins/
│   ├── __init__.py
│   └── zhihuishu.py         # Built-in zhihuishu.com plugin
│
├── utils/
│   ├── __init__.py
│   ├── logger.py            # Singleton logger (ported, thread-safe)
│   ├── cookies.py           # Cookie save/load/clear (pure JSON, cross-platform)
│   ├── progress.py          # Console progress bars (ported)
│   └── banner.py            # ASCII art banner (ported)
│
├── config.toml              # Default config shipped with the project
└── res/
    └── stealth.min.js       # Bot detection evasion

tests/
├── __init__.py
├── conftest.py              # pytest-asyncio + pytest-playwright fixtures
├── test_config.py
├── test_cookies.py
├── test_progress.py
├── test_plugin_base.py
└── test_zhihuishu.py        # Integration test with mocked page
```

### Removed Files (vs. Current)

| File | Reason |
|---|---|
| `GUI.py` | CLI-only per decision |
| `build.py` | No PyInstaller packaging |
| `modules/installer.py` | Windows-only runtime wheel downloads |
| `modules/slider.py` | CAPTCHA owned by plugins |
| `modules/support.py` | Donation QR, out of scope |
| `configs.ini` | Replaced by `config.toml` |
| `modules/` | Renamed to `core/` + `utils/` |
| `res/QRcode.jpg`, `res/zhs.ico` | QR code + Windows icon |
| `sv_ttk`, `pygetwindow`, `pyinstaller` | Dependencies removed |

### Plugin Interface

```python
from dataclasses import dataclass
from abc import ABC, abstractmethod
from typing import Callable, Coroutine
from playwright.async_api import Locator

class LoginError(Exception):
    """Raised when login fails (bad credentials, manual timeout, etc.)."""
    pass

@dataclass
class Lesson:
    """A single lesson/chapter in a course."""
    element: Locator         # Playwright Locator for the lesson's click target
    title: str = ""          # Display name (filled after click)
    is_completed: bool = False

class BasePlugin(ABC):
    name: str                                    # e.g. "zhihuishu"
    login_url: str                               # e.g. "https://passport.zhihuishu.com/login"

    def __init__(self, config: dict):
        """config is the plugin's subsection from config.toml, e.g.:
        {"username": "", "password": "", "limit_speed": 1.0, "enable_auto_captcha": false}
        """
        self.config = config

    @staticmethod
    @abstractmethod
    def match(url: str) -> bool:
        """Return True if this plugin handles the given course URL."""
        ...

    @abstractmethod
    async def login(self, page, context) -> bool:
        """Return True if already logged in, False after performing login
        (including manual login where the user fills credentials in-browser).
        """
        ...

    @abstractmethod
    async def get_lessons(self, page) -> list[Lesson]:
        """Discover all lessons on the current course page.
        Mark is_completed=True for already-finished ones."""
        ...

    @abstractmethod
    async def complete_lesson(self, page, lesson: Lesson) -> None:
        """Run the lesson loop — wait for video, handle popups, poll progress.
        Returns when the lesson is done or the time limit is reached."""
        ...

    def get_background_tasks(self) -> list[Callable[..., Coroutine]]:
        """Optional: return async callables to run as background tasks.
        Each receives (page, event_loop) as kwargs."""
        return []
```

### Engine Flow

```
startup
  ├─► load config.toml
  ├─► discover plugins in plugins/ dir
  ├─► for each course URL in config.course.urls:
  │     ├─► find matching plugin via Plugin.match(url)
  │     ├─► launch browser (once, reused across courses)
  │     ├─► load per-plugin cookies, call plugin.login()
  │     │     └─► if login performed, save cookies
  │     ├─► spawn background tasks from plugin.get_background_tasks()
  │     ├─► plugin.get_lessons(page)
  │     ├─► for each uncompleted lesson:
  │     │     ├─► click lesson element
  │     │     ├─► plugin.complete_lesson(page, lesson)
  │     │     └─► check time limit
  │     └─► cancel background tasks
  └─► close browser, exit
```

**What the engine handles:**
- Browser launch, context creation, stealth.js injection
- Cookie persistence (per-plugin JSON files)
- Plugin discovery (scan `plugins/` for `BasePlugin` subclasses)
- Background task lifecycle (spawn, monitor, cancel on course completion)
- Time limit enforcement (`limit_max_time` from TOML)
- Top-level error handling and logging

**What each plugin handles:**
- Site-specific selectors and DOM structure
- Login flow (auto-fill or wait for manual)
- Lesson discovery (query DOM, classify completed vs. pending)
- Lesson completion loop (video playback, popup dismissal, progress polling)
- Optional background tasks (quiz skipping, CAPTCHA monitoring, video optimization)

### TOML Config Format

```toml
[browser]
channel = "edge"              # "chrome" or "edge"
executable_path = ""          # blank = system default
headless = false

[course]
urls = [
    "https://studyvideoh5.zhihuishu.com/...",
]
limit_max_time = 30           # minutes per course, 0 = unlimited
sound_off = true

[plugins.zhihuishu]
username = ""                 # blank = manual login
password = ""
limit_speed = 1.0             # clamped to [0.5, 1.8], zhihuishu platform limit
enable_auto_captcha = false
```

- Account credentials are per-plugin, not global — different platforms need different accounts
- `limit_speed` is zhihuishu-specific, lives under `[plugins.zhihuishu]`
- Boolean fields use native TOML `true`/`false`
- `urls` is a proper TOML array, not `URL1`/`URL2`/`URLn` keys

### Error Handling

- Engine wraps the entire run in try/except; `TargetClosedError` = graceful exit
- Background task monitor catches per-task exceptions, logs them, keeps running
- Plugin methods raise standard exceptions; engine decides retry/skip/abort
- Login failure (manual timeout, wrong credentials) → plugin raises `LoginError` → engine logs and skips course

### Testing

- `pytest` + `pytest-asyncio` for async unit tests
- `pytest-playwright` for browser integration (uses bundled Chromium, works cross-platform)
- Unit tests: `Config` loader, cookie persistence, progress formatting, `BasePlugin` interface
- Integration test: zhihuishu plugin with recorded HTML fixture
- Tests in `tests/` at project root

### Dependencies

```txt
# requirements.txt (post-refactor)
playwright>=1.59.0
httpx>=0.28.1
tomli>=2.0.0; python_version < "3.11"
pytest>=8.0.0
pytest-asyncio>=0.24.0
pytest-playwright>=0.5.0
```

### Plugin Discovery

At startup, `core/engine.py` scans `plugins/` for `.py` files, imports them, and collects all `BasePlugin` subclasses. For each course URL, iterates plugins and calls `match(url)`. First match wins. If no plugin matches a URL, the engine logs a warning and skips it.
