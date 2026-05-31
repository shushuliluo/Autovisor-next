# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

Autovisor is a cross-platform CLI tool that uses Playwright to drive a browser through online courses (e.g., zhihuishu.com). It simulates human behavior — logging in, clicking through lessons, auto-answering pop-up quizzes, and managing playback speed/volume.

The project was rewritten from a Windows-only PyInstaller-packaged monolith into a **plugin-based architecture**: each website is a `BasePlugin` subclass dropped into `plugins/`. The engine handles browser lifecycle, cookie persistence, background task management, and error handling.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt
playwright install chromium

# Run the CLI
python -m autovisor                          # uses ./config.toml (cwd)
python -m autovisor -c autovisor/config.toml # explicit config path
python -m autovisor -c path/to/my.toml       # custom config

# Run tests (all 63)
python -m pytest tests/ -v

# Run a single test file
python -m pytest tests/test_engine.py -v

# Run a single test
python -m pytest tests/test_engine.py::test_discover_plugins_finds_fake_plugin -v
```

## Architecture

```
autovisor/
  main.py              # CLI entry — argparse, asyncio.run(), top-level error handling
  __main__.py          # python -m autovisor entry
  core/
    engine.py          # Browser lifecycle, plugin discovery, course orchestration, bg task management
    plugin_base.py     # BasePlugin ABC, Lesson dataclass, LoginError exception
    config.py          # TOML loader — tomllib (3.11+) with tomli fallback, typed accessors
    behaviors/         # Reusable DOM-interaction modules (see "Behavior modules" below)
      video.py         #   VideoBehavior — mute, speed, play/pause, progress tracking
      navigation.py    #   NavigationBehavior — find lessons, check completion, detect auto-advance
      login.py         #   LoginBehavior — auto-fill, manual wait, cookie detection
      popups.py        #   PopupHandler — dismiss dialogs, auto-answer quizzes
  plugins/
    zhihuishu.py       # Built-in zhihuishu.com plugin (reference implementation)
  utils/
    logger.py          # Singleton Logger
    cookies.py         # JSON cookie persistence
    progress.py        # Console progress bars
    banner.py          # ASCII art banner
  config.toml
res/                   # stealth.min.js, per-plugin cookie files
tests/
```

**Engine flow:**

```
startup → discover plugins in plugins/ → for each course URL:
  1. match plugin → 2. launch browser (once) → 3. load cookies, plugin.login()
     → 4. spawn bg tasks → 5. plugin.get_lessons() → 6. for each lesson:
       click → plugin.complete_lesson() → check time limit
     → 7. cancel bg tasks → close browser
```

**What the engine owns:** browser launch/close, stealth.js injection, cookie persistence, plugin discovery, background task spawn/cancel/monitor, time limit enforcement, top-level error handling.

**What plugins implement:** URL matching (`match()`), login flow (`login()`), lesson discovery (`get_lessons()`), lesson completion loop (`complete_lesson()`), and optionally background tasks (`get_background_tasks()`).

## Plugin interface

Every plugin subclasses `BasePlugin` (`autovisor/core/plugin_base.py`):

| Member | Type | Description |
|---|---|---|
| `name` | `str` (class attr) | Unique plugin identifier, e.g. `"zhihuishu"` |
| `login_url` | `str` (class attr) | Login page URL |
| `match(url)` | `@staticmethod` | Return `True` if this plugin handles the URL |
| `login(page, context)` | `async` | Return `True` if already logged in, `False` after fresh login. Raise `LoginError` on failure. |
| `get_lessons(page)` | `async` | Return `list[Lesson]`; mark finished ones with `is_completed=True` |
| `complete_lesson(page, lesson)` | `async` | Run the lesson until done or time limit |
| `get_background_tasks()` | sync | Return `list[Callable]` of async functions receiving `(page, events)`. Default: `[]` |

To add a new site: create a `.py` file in `plugins/` with a `BasePlugin` subclass. The engine auto-discovers it.

## Behavior modules

`autovisor/core/behaviors/` provides reusable building blocks so plugin authors don't write raw DOM queries. Each class takes a Playwright `Page` at construction time.

| Module | Class | Key methods |
|---|---|---|
| `video.py` | `VideoBehavior` | `count()`, `get_progress_percent()`, `disable_pause()`, `ensure_playing()`, `mute()`, `set_speed(speed)`, `apply_optimize(speed, mute)` |
| `navigation.py` | `NavigationBehavior` | `find_all(query)`, `find_leaves(query, container_sel)`, `is_completed(item, query)`, `click_lesson(item)`, `get_title(item, query)`, `current_has_changed(title, query)` |
| `login.py` | `LoginBehavior` | `perform(login_url, ...)` — full login flow; `submit_form(...)`, `wait_until_hidden(sel)`, `is_logged_in()` |
| `popups.py` | `PopupHandler` | `dismiss(selectors)`, `answer_quiz(...)`, `press_escape()` |

**`LessonQuery`** (in `navigation.py`) describes a page's DOM so `NavigationBehavior` can work without page-specific code:

```python
from autovisor.core.behaviors import LessonQuery, CompletionStrategy

query = LessonQuery(
    item_selector=".chapter-item",           # CSS for lesson elements
    title_selector=".item-name",             # CSS for title (relative to item)
    completion_strategy=CompletionStrategy.PROGRESS_ATTR,  # how to detect "done"
    completion_selector=".el-progress",       # CSS for the completion indicator
    current_selector=".chapter-item.current", # CSS for the currently-playing lesson
    expand_selector=".el-collapse-item__header",  # optional: click to expand sections
)
```

`CompletionStrategy` options: `PROGRESS_TEXT` (text == "100%"), `PROGRESS_ATTR` (`aria-valuenow >= 100`), `ICON_EXISTS` (completion icon present), `ICON_MISSING` (icon absent = not done), `CUSTOM` (callable).

**`find_leaves()`** filters out container elements that hold nested child items — essential for Vue/Element-Plus pages where `.chapter-item` elements nest.

The built-in zhihuishu plugin demonstrates composition: 350 lines, all DOM queries delegated to behaviors.

## Configuration (TOML)

```toml
[browser]
channel = "edge"           # "chrome" or "edge" (mapped to "msedge" for Playwright)
executable_path = ""       # blank = system default
headless = false

[course]
urls = ["https://..."]     # list of course URLs
limit_max_time = 30        # minutes per course, 0 = unlimited
sound_off = true

[plugins.<name>]           # per-plugin section, passed to plugin.__init__(config)
# e.g. [plugins.zhihuishu]: username, password, limit_speed, enable_auto_captcha
```

Account credentials live under the plugin section, not globally — different platforms have different accounts. Blank credentials = manual login (plugin waits for user to complete login in-browser).

## Key patterns and constraints

- **Channel mapping:** User config uses `"edge"`/`"chrome"`. The engine maps `"edge"` → `"msedge"` for Playwright. The config should stay user-friendly; the mapping happens in `engine.py:launch_browser()`.
- **Cookie files:** Per-plugin at `res/cookies_<plugin_name>.json`. The engine handles save/load; plugins never touch cookie files directly.
- **Log files:** Sequential `logs/Log1.txt`, `Log2.txt`, … at project root. Each run creates a new file. The `test_logger.py` fixture cleans up after itself.
- **Playwright browser:** Uses system-installed Chrome or Edge via `channel`, NOT bundled Chromium. `playwright install chromium` is only needed for Chromium (not Chrome/Edge), but installing it ensures the driver is available.
- **`tomli`** is a conditional dependency: standard library `tomllib` on Python 3.11+, `tomli` fallback on older versions.
- **`limit_speed` is zhihuishu-specific** — it lives under `[plugins.zhihuishu]`, not `[course]`. Only the zhihuishu plugin reads it.
- **Zhihuishu course variants:** The plugin handles four DOM variants: standard (`studyvideoh5`), new version (`fusioncourseh5`), hike class (`hike.zhihuishu.com`), and wisdom-mooc (`wisdom-mooc.zhihuishu.com` — Element Plus / Vue.js). Wisdom-mooc uses video `currentTime/duration` for progress tracking (not `aria-valuenow`), `.finish-icon` for non-video completion, and `find_leaves()` to skip nested `.chapter-item` containers.
- **Non-video lessons** (quizzes, readings, live sessions): detected by `VideoBehavior.count() == 0`, handled with `PopupHandler.dismiss()` and a short sleep.
- **No GUI, no PyInstaller, no Windows-specific code** — `pygetwindow`, `ctypes.windll`, `os.add_dll_directory` are all removed.
- **Tests use `pytest` + `pytest-asyncio`.** Test fixtures that need Playwright integration use `pytest-playwright`.
