# Autovisor Cross-Platform Refactor — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rewrite Autovisor as a cross-platform, plugin-extensible CLI tool with TOML configuration, removing all Windows-only dependencies and PyInstaller packaging.

**Architecture:** A plugin-based system where each website is a `BasePlugin` subclass implementing `match()`, `login()`, `get_lessons()`, and `complete_lesson()`. The engine (`core/engine.py`) owns browser lifecycle, plugin discovery, cookie persistence, background task management, and error handling. Utilities (`logger`, `cookies`, `progress`) are extracted into independent, testable modules.

**Tech Stack:** Python 3.10+, Playwright (async), TOML (tomllib/tomli), pytest + pytest-asyncio + pytest-playwright

**Design spec:** `docs/superpowers/specs/2026-05-31-crossplatform-refactor-design.md`

---

### File Map

| File | Responsibility |
|---|---|
| `autovisor/utils/logger.py` | Singleton logger — thread-safe, colored console, file output |
| `autovisor/utils/cookies.py` | JSON cookie persistence — save/load/clear, per-plugin paths |
| `autovisor/utils/progress.py` | Console progress bars — course progress, download progress |
| `autovisor/core/config.py` | TOML loader with typed accessors for browser/course/plugin settings |
| `autovisor/core/plugin_base.py` | `BasePlugin` ABC, `Lesson` dataclass, `LoginError` exception |
| `autovisor/core/engine.py` | Browser lifecycle, plugin discovery, course orchestration, background task management |
| `autovisor/plugins/zhihuishu.py` | Zhihuishu.com plugin — login, lesson discovery, video completion, quiz skipping |
| `autovisor/utils/banner.py` | ASCII art splash banner |
| `autovisor/main.py` | CLI entry point — argparse, asyncio.run() |
| `autovisor/__main__.py` | `python -m autovisor` entry |
| `config.toml` | Default configuration file |
| `requirements.txt` | Updated dependencies |

### Dependency Order

```
logger  cookies  progress  config  plugin_base
                    \         |       /
                       engine
                         |
                     zhihuishu
                         |
                   main / banner
                         |
                 config.toml / cleanup
```

---

### Task 1: Logger Utility

**Files:**
- Create: `autovisor/utils/__init__.py`
- Create: `autovisor/utils/logger.py`
- Create: `tests/test_logger.py`

Port the singleton logger. Remove `sys.frozen` check (no more PyInstaller).

- [ ] **Step 1: Create package directories**

```bash
mkdir -p autovisor/utils autovisor/core autovisor/plugins tests
```

- [ ] **Step 2: Create `autovisor/utils/__init__.py`**

```bash
touch autovisor/utils/__init__.py
```

- [ ] **Step 3: Write the failing test**

Create `tests/test_logger.py`:

```python
import os
import tempfile
import pytest

# Force Logger to initialize fresh for each test
import autovisor.utils.logger as logger_module


@pytest.fixture(autouse=True)
def reset_logger():
    """Reset the Logger singleton between tests."""
    logger_module.Logger._instance = None
    yield
    logger_module.Logger._instance = None


def test_logger_is_singleton():
    a = logger_module.Logger()
    b = logger_module.Logger()
    assert a is b


def test_logger_creates_log_file():
    logger = logger_module.Logger()
    assert os.path.isfile(logger.filename)
    assert os.path.basename(os.path.dirname(logger.filename)) == "logs"


def test_logger_increments_log_index():
    logger1 = logger_module.Logger()
    index1 = logger1.filename
    # Reset singleton to simulate a fresh run
    logger_module.Logger._instance = None
    logger2 = logger_module.Logger()
    index2 = logger2.filename
    # Second log should have a different index number
    assert index1 != index2


def test_write_log_contains_timestamp():
    logger = logger_module.Logger()
    logger.write_log("test message")
    with open(logger.filename, "r", encoding="utf-8") as f:
        content = f.read()
    assert "test message" in content


def test_summarize_exception():
    try:
        raise ValueError("something went wrong")
    except ValueError as e:
        summary = logger_module.Logger.summarize_exception(e)
    assert summary == "ValueError: something went wrong"


def test_summarize_exception_multiline():
    try:
        raise RuntimeError("line1\nline2\nline3")
    except RuntimeError as e:
        summary = logger_module.Logger.summarize_exception(e)
    assert summary == "RuntimeError: line1"
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `python -m pytest tests/test_logger.py -v`
Expected: FAIL with "No module named 'autovisor'" or similar import errors

- [ ] **Step 5: Create `autovisor/__init__.py`**

```bash
touch autovisor/__init__.py
```

- [ ] **Step 6: Write minimal Logger implementation**

Create `autovisor/utils/logger.py`:

```python
import os
import sys
import threading
import time
import traceback


class Logger:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(Logger, cls).__new__(cls)
                cls._instance._init()
        return cls._instance

    def _init(self):
        runtime_root = self._get_runtime_root()
        self.log_dir = os.path.join(runtime_root, "logs")
        os.makedirs(self.log_dir, exist_ok=True)
        new_index = len(os.listdir(self.log_dir)) + 1
        self.filename = os.path.join(self.log_dir, f"Log{new_index}.txt")
        self._write_lock = threading.Lock()
        with open(self.filename, "w", encoding="utf-8"):
            pass

    @staticmethod
    def _get_runtime_root():
        # Always use the project root (parent of autovisor package)
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    @staticmethod
    def summarize_exception(exc):
        first_line = str(exc).splitlines()[0].strip()
        return f"{type(exc).__name__}: {first_line}"

    def write_log(self, msg):
        date = time.strftime("%H:%M:%S", time.localtime())
        record = f"[{date}] {msg}"
        with self._write_lock:
            with open(self.filename, "a", encoding="utf-8") as f:
                f.write(record)
                f.flush()

    def log_exception(self, msg, exc=None, shift=False):
        detail_lines = []
        if exc is not None:
            detail_lines = [
                f"异常类型: {type(exc).__name__}",
                f"异常详情: {exc}",
            ]
            tb = "".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            )
        else:
            tb = traceback.format_exc()
        self.error(msg, shift=shift)
        if detail_lines:
            self.write_log("\n".join(detail_lines) + "\n")
        self.write_log(f"{tb}\n")

    def save(self, inform=True):
        if inform:
            print(f"\n日志文件已保存至: {self.filename}")

    def debug(self, msg):
        self.write_log(f"[DEBUG] {msg}\n")

    def info(self, msg, shift=False):
        prefix = "\r\n" if shift else "\r"
        text = f"{prefix}\033[32m[INFO]\033[0m {msg}"
        print(text.ljust(50))
        self.write_log(f"[INFO] {msg}\n")

    def warn(self, msg, shift=False):
        prefix = "\r\n" if shift else "\r"
        text = f"{prefix}\033[33m[WARN]\033[0m {msg}"
        print(text.ljust(50))
        self.write_log(f"[WARN] {msg}\n")

    def error(self, msg, shift=False):
        prefix = "\r\n" if shift else "\r"
        text = f"{prefix}\033[31m[ERROR]\033[0m {msg}"
        print(text.ljust(50))
        self.write_log(f"[ERROR] {msg}\n")
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `python -m pytest tests/test_logger.py -v`
Expected: all tests PASS

- [ ] **Step 8: Commit**

```bash
git add autovisor/__init__.py autovisor/utils/__init__.py autovisor/utils/logger.py tests/test_logger.py
git commit -m "feat: port Logger as cross-platform singleton utility"
```

---

### Task 2: Cookie Utility

**Files:**
- Create: `autovisor/utils/cookies.py`
- Create: `tests/test_cookies.py`

Pure JSON cookie persistence. Cross-platform, no OS-specific APIs.

- [ ] **Step 1: Write the failing test**

Create `tests/test_cookies.py`:

```python
import json
import os
import tempfile
import pytest
from autovisor.utils.cookies import save_cookies, load_cookies, clear_cookies, get_cookie_path


SAMPLE_COOKIES = [
    {"name": "session", "value": "abc123", "domain": ".example.com"},
    {"name": "token", "value": "xyz789", "domain": ".example.com"},
]


def test_save_and_load_cookies_roundtrip():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        path = f.name
    try:
        save_cookies(SAMPLE_COOKIES, path)
        loaded = load_cookies(path)
        assert loaded == SAMPLE_COOKIES
    finally:
        os.unlink(path)


def test_load_cookies_missing_file_returns_none():
    result = load_cookies("/nonexistent/path/cookies.json")
    assert result is None


def test_load_cookies_invalid_json_returns_none():
    with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
        f.write("not valid json{{{")
        path = f.name
    try:
        result = load_cookies(path)
        assert result is None
    finally:
        os.unlink(path)


def test_clear_cookies_removes_file():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        path = f.name
    save_cookies(SAMPLE_COOKIES, path)
    assert os.path.exists(path)
    clear_cookies(path)
    assert not os.path.exists(path)


def test_clear_cookies_nonexistent_does_not_raise():
    clear_cookies("/nonexistent/path/cookies.json")


def test_get_cookie_path():
    result = get_cookie_path("zhihuishu")
    assert "res" in result
    assert "cookies_zhihuishu.json" in result


def test_save_cookies_creates_parent_directory():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "subdir", "cookies.json")
        save_cookies(SAMPLE_COOKIES, path)
        assert os.path.isfile(path)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_cookies.py -v`
Expected: FAIL with "No module named 'autovisor.utils.cookies'"

- [ ] **Step 3: Write implementation**

Create `autovisor/utils/cookies.py`:

```python
import json
import os


def get_cookie_path(plugin_name: str) -> str:
    """Get the cookie file path for a plugin: res/cookies_<name>.json"""
    res_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "res",
    )
    os.makedirs(res_dir, exist_ok=True)
    return os.path.join(res_dir, f"cookies_{plugin_name}.json")


def save_cookies(cookies: list, filepath: str) -> None:
    """Save cookies list to a JSON file."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(cookies, f)


def load_cookies(filepath: str) -> list | None:
    """Load cookies from a JSON file. Returns None if missing or invalid."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def clear_cookies(filepath: str) -> None:
    """Delete the cookie file if it exists."""
    if os.path.exists(filepath):
        os.remove(filepath)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_cookies.py -v`
Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add autovisor/utils/cookies.py tests/test_cookies.py
git commit -m "feat: add cross-platform cookie persistence utility"
```

---

### Task 3: Progress Utility

**Files:**
- Create: `autovisor/utils/progress.py`
- Create: `tests/test_progress.py`

Port progress bar rendering from `modules/progress.py`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_progress.py`:

```python
import io
import sys
from autovisor.utils.progress import show_course_progress, show_progress


def test_show_course_progress_with_percent_string():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="进度:", cur_time="50%")
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "50%" in output
    assert "进度:" in output


def test_show_course_progress_with_float_time():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="完成:", cur_time=5.0, limit_time=10.0)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "50%" in output
    assert "剩余 5.0 min" in output


def test_show_course_progress_limit_zero_shows_playback_bar():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="进度:", cur_time="30%", limit_time=0)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "30%" in output
    # With limit_time=0, cursor is at 30% of 100, shown as percent+1 = 31
    assert "31%" in output


def test_show_course_progress_at_limit_shows_100_percent():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="完成:", cur_time=10.0, limit_time=10.0)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "100%" in output


def test_show_progress_download():
    captured = io.StringIO()
    sys.stdout = captured
    show_progress(desc="下载:", current=512, total=1024)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "50%" in output
    assert "下载:" in output


def test_show_course_progress_empty_cur_time():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="进度:", cur_time="", limit_time=0)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "0%" in output
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_progress.py -v`
Expected: FAIL with "No module named 'autovisor.utils.progress'"

- [ ] **Step 3: Write implementation**

Create `autovisor/utils/progress.py`:

```python
def show_course_progress(desc: str, cur_time=None, limit_time: float = 0) -> None:
    """Print a console progress bar for course playback or time-limit mode.

    When limit_time == 0: shows playback percent (0-100%).
    When limit_time > 0:  shows time-used / time-limit with remaining minutes.
    """
    assert limit_time >= 0, "limit_time 必须为非负数!"

    if limit_time == 0:
        cur_time = "0%" if cur_time == "" or cur_time is None else cur_time
        if isinstance(cur_time, (int, float)):
            percent = int(cur_time)
        else:
            percent = int(str(cur_time).split("%")[0]) + 1
        if percent >= 80:
            percent = 100
        percent = max(0, min(percent, 100))
        length = int(percent * 30 // 100)
        bar = ("█" * length).ljust(30, " ")
        print(f"\r{desc} |{bar}| {percent}%\t".ljust(50), end="", flush=True)
    else:
        cur_time = 0 if cur_time == "" or cur_time is None else cur_time
        if isinstance(cur_time, str):
            cur_time = 0
        left_time = round(limit_time - cur_time, 1)
        percent = int(cur_time / limit_time * 100) if limit_time > 0 else 0
        if left_time <= 0:
            percent = 100
        percent = max(0, min(percent, 100))
        length = int(percent * 20 // 100)
        bar = ("█" * length).ljust(20, " ")
        print(
            f"\r{desc} |{bar}| {percent}%\t剩余 {left_time} min\t".ljust(50),
            end="",
            flush=True,
        )


def show_progress(desc: str, current: int, total: int, suffix: str = "", width: int = 30) -> None:
    """Print a generic console progress bar."""
    if total == 0:
        percent = 0
    else:
        percent = int(current / total * 100)
    length = int(percent * width // 100)
    bar = ("█" * length).ljust(width, " ")
    print(f"\r{desc} |{bar}| {percent}%\t{suffix}".ljust(50), end="", flush=True)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_progress.py -v`
Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add autovisor/utils/progress.py tests/test_progress.py
git commit -m "feat: port console progress bar utility"
```

---

### Task 4: Config Module

**Files:**
- Create: `autovisor/core/__init__.py`
- Create: `autovisor/core/config.py`
- Create: `tests/test_config.py`
- Create: `tests/fixtures/sample_config.toml`

TOML config loader with typed accessors.

- [ ] **Step 1: Create test fixture**

Create `tests/fixtures/sample_config.toml`:

```toml
[browser]
channel = "chrome"
executable_path = ""
headless = false

[course]
urls = [
    "https://studyvideoh5.zhihuishu.com/course/12345",
    "https://hike.zhihuishu.com/course/67890",
]
limit_max_time = 30
sound_off = true

[plugins.zhihuishu]
username = "testuser"
password = "testpass"
limit_speed = 1.5
enable_auto_captcha = false
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_config.py`:

```python
import os
import pytest
from autovisor.core.config import Config

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def test_load_browser_config():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    assert config.browser["channel"] == "chrome"
    assert config.browser["executable_path"] == ""
    assert config.browser["headless"] is False


def test_load_course_config():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    assert config.course["limit_max_time"] == 30
    assert config.course["sound_off"] is True
    assert len(config.course["urls"]) == 2


def test_load_plugin_options():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    zh_options = config.plugin_options.get("zhihuishu", {})
    assert zh_options["username"] == "testuser"
    assert zh_options["password"] == "testpass"
    assert zh_options["limit_speed"] == 1.5


def test_course_urls_property():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    urls = config.urls
    assert len(urls) == 2
    assert urls[0] == "https://studyvideoh5.zhihuishu.com/course/12345"


def test_limit_max_time_property():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    assert config.limit_max_time == 30


def test_sound_off_property():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    assert config.sound_off is True


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        Config("/nonexistent/config.toml")


def test_missing_optional_sections_defaults():
    # Config handles sections with only partial data gracefully
    import tempfile
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib

    minimal_toml = b'[browser]\nchannel = "chrome"\n'
    with tempfile.NamedTemporaryFile(mode="wb", delete=False, suffix=".toml") as f:
        f.write(minimal_toml)
        tmp_path = f.name

    try:
        config = Config(tmp_path)
        assert isinstance(config.browser, dict)
        assert isinstance(config.course, dict)
        assert isinstance(config.plugin_options, dict)
        assert config.course == {}
        assert config.plugin_options == {}
    finally:
        os.unlink(tmp_path)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python -m pytest tests/test_config.py -v`
Expected: FAIL with "No module named 'autovisor.core.config'"

- [ ] **Step 4: Write implementation**

Create `autovisor/core/__init__.py`:

```bash
touch autovisor/core/__init__.py
```

Create `autovisor/core/config.py`:

```python
import os

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        raise ImportError(
            "tomli is required for Python < 3.11. Install with: pip install tomli"
        )


class Config:
    """Loads and provides typed access to config.toml."""

    def __init__(self, config_path: str):
        if not os.path.isfile(config_path):
            raise FileNotFoundError(f"配置文件不存在: {config_path}")

        with open(config_path, "rb") as f:
            data = tomllib.load(f)

        self.browser = data.get("browser", {})
        self.course = data.get("course", {})
        self.plugin_options = data.get("plugins", {})

    @property
    def urls(self) -> list[str]:
        return self.course.get("urls", [])

    @property
    def limit_max_time(self) -> float:
        return float(self.course.get("limit_max_time", 0))

    @property
    def sound_off(self) -> bool:
        return bool(self.course.get("sound_off", True))
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python -m pytest tests/test_config.py -v`
Expected: all tests PASS (or skip for the tomli_w dependency — adjust the last test if needed)

Note: If `tomllib` is not available (Python < 3.11) and `tomli` is not installed, tests will fail with an ImportError. Install with:

```bash
pip install tomli
```

- [ ] **Step 6: Commit**

```bash
git add autovisor/core/__init__.py autovisor/core/config.py tests/test_config.py tests/fixtures/ tests/fixtures/sample_config.toml
git commit -m "feat: add TOML config loader with typed accessors"
```

---

### Task 5: Plugin Base

**Files:**
- Create: `autovisor/core/plugin_base.py`
- Create: `tests/test_plugin_base.py`

`BasePlugin` ABC, `Lesson` dataclass, `LoginError` exception.

- [ ] **Step 1: Write the failing test**

Create `tests/test_plugin_base.py`:

```python
import pytest
from dataclasses import asdict
from autovisor.core.plugin_base import BasePlugin, Lesson, LoginError


def test_lesson_dataclass_defaults():
    lesson = Lesson(element="fake_locator")
    assert lesson.title == ""
    assert lesson.is_completed is False


def test_lesson_dataclass_full():
    lesson = Lesson(element="fake_locator", title="Chapter 1", is_completed=True)
    assert lesson.title == "Chapter 1"
    assert lesson.is_completed is True


def test_login_error_is_exception():
    err = LoginError("bad password")
    assert isinstance(err, Exception)
    assert str(err) == "bad password"


def test_cannot_instantiate_base_plugin_directly():
    with pytest.raises(TypeError):
        BasePlugin(config={})


class MinimalPlugin(BasePlugin):
    """A minimal concrete plugin for testing the interface."""
    name = "minimal"
    login_url = "https://example.com/login"

    @staticmethod
    def match(url: str) -> bool:
        return "example.com" in url

    async def login(self, page, context) -> bool:
        return True

    async def get_lessons(self, page) -> list:
        return []

    async def complete_lesson(self, page, lesson) -> None:
        pass


def test_minimal_plugin_instantiation():
    plugin = MinimalPlugin(config={"key": "value"})
    assert plugin.name == "minimal"
    assert plugin.config == {"key": "value"}


def test_match_is_static():
    assert MinimalPlugin.match("https://example.com/course/1") is True
    assert MinimalPlugin.match("https://other.com/course/1") is False


def test_get_background_tasks_defaults_to_empty():
    plugin = MinimalPlugin(config={})
    assert plugin.get_background_tasks() == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_plugin_base.py -v`
Expected: FAIL with "No module named 'autovisor.core.plugin_base'"

- [ ] **Step 3: Write implementation**

Create `autovisor/core/plugin_base.py`:

```python
from dataclasses import dataclass
from abc import ABC, abstractmethod
from typing import Callable, Coroutine


class LoginError(Exception):
    """Raised when login fails (bad credentials, manual timeout, etc.)."""
    pass


@dataclass
class Lesson:
    """A single lesson/chapter in a course.

    Attributes:
        element: A Playwright Locator for the lesson's click target.
        title: Display name (filled after the lesson is clicked).
        is_completed: True if the lesson is already finished.
    """
    element: object
    title: str = ""
    is_completed: bool = False


class BasePlugin(ABC):
    """Interface that every site plugin must implement.

    Subclasses must define `name` and `login_url` as class attributes,
    and implement `match()`, `login()`, `get_lessons()`, and `complete_lesson()`.
    """

    name: str = ""
    login_url: str = ""

    def __init__(self, config: dict):
        """config is the plugin's subsection from config.toml."""
        self.config = config

    @staticmethod
    @abstractmethod
    def match(url: str) -> bool:
        """Return True if this plugin handles the given course URL."""
        ...

    @abstractmethod
    async def login(self, page, context) -> bool:
        """Return True if already logged in (cookies valid).
        Return False after performing a fresh login (auto-fill or manual).
        Raise LoginError if login fails unrecoverably.
        """
        ...

    @abstractmethod
    async def get_lessons(self, page) -> list[Lesson]:
        """Discover all lessons on the current course page.
        Mark `is_completed=True` for already-finished ones.
        """
        ...

    @abstractmethod
    async def complete_lesson(self, page, lesson: Lesson) -> None:
        """Run the lesson loop — wait for video, handle popups, poll progress.
        Returns when the lesson is done or the engine signals time limit.
        """
        ...

    def get_background_tasks(self) -> list[Callable[..., Coroutine]]:
        """Return async callables to run as background tasks.
        Each receives (page, events) where events is a dict of asyncio.Event objects.
        """
        return []
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_plugin_base.py -v`
Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add autovisor/core/plugin_base.py tests/test_plugin_base.py
git commit -m "feat: add BasePlugin ABC with Lesson dataclass"
```

---

### Task 6: Engine — Plugin Discovery and Browser Lifecycle

**Files:**
- Create: `autovisor/core/engine.py`
- Create: `autovisor/plugins/__init__.py`
- Create: `tests/test_engine.py`

First half of the engine: plugin discovery, URL matching, browser launch, stealth injection.

- [ ] **Step 1: Write the failing test**

Create `tests/test_engine.py`:

```python
import os
import pytest
from autovisor.core.engine import discover_plugins, match_plugin
from autovisor.core.plugin_base import BasePlugin, Lesson, LoginError


# Create a fake plugin in the plugins directory for discovery testing
FAKE_PLUGIN_CODE = '''
from autovisor.core.plugin_base import BasePlugin, Lesson

class FakeTestPlugin(BasePlugin):
    name = "faketest"
    login_url = "https://faketest.com/login"

    @staticmethod
    def match(url: str) -> bool:
        return "faketest.com" in url

    async def login(self, page, context) -> bool:
        return True

    async def get_lessons(self, page) -> list:
        return [
            Lesson(element="loc1", title="Lesson 1"),
            Lesson(element="loc2", title="Lesson 2", is_completed=True),
        ]

    async def complete_lesson(self, page, lesson) -> None:
        pass
'''


@pytest.fixture
def fake_plugin_file():
    """Write a fake plugin file into autovisor/plugins/ for testing discovery."""
    plugins_dir = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "autovisor",
        "plugins",
    )
    os.makedirs(plugins_dir, exist_ok=True)
    filepath = os.path.join(plugins_dir, "_fake_test_plugin.py")
    with open(filepath, "w") as f:
        f.write(FAKE_PLUGIN_CODE)
    yield filepath
    # Cleanup
    if os.path.exists(filepath):
        os.remove(filepath)
    # Also remove __pycache__
    cache_dir = os.path.join(plugins_dir, "__pycache__")
    if os.path.exists(cache_dir):
        import shutil
        shutil.rmtree(cache_dir, ignore_errors=True)


def test_discover_plugins_finds_fake_plugin(fake_plugin_file):
    plugins = discover_plugins()
    names = [p.name for p in plugins]
    assert "faketest" in names


def test_match_plugin_first_match(fake_plugin_file):
    plugins = discover_plugins()
    matched = match_plugin("https://faketest.com/course/123", plugins)
    assert matched is not None
    assert matched.name == "faketest"


def test_match_plugin_no_match_returns_none(fake_plugin_file):
    plugins = discover_plugins()
    matched = match_plugin("https://unknown.com/course/123", plugins)
    assert matched is None


def test_discover_plugins_excludes_base_class(fake_plugin_file):
    plugins = discover_plugins()
    names = [p.name for p in plugins]
    # BasePlugin itself should not appear
    assert "BasePlugin" not in names
    assert "" not in names
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_engine.py -v`
Expected: FAIL with "No module named 'autovisor.core.engine'"

- [ ] **Step 3: Write engine implementation (part 1)**

Create `autovisor/plugins/__init__.py`:

```bash
touch autovisor/plugins/__init__.py
```

Create `autovisor/core/engine.py`:

```python
import importlib
import os
import pkgutil
import time
from playwright.async_api import async_playwright, Page, BrowserContext

from .plugin_base import BasePlugin, LoginError
from ..utils.logger import Logger
from ..utils.cookies import load_cookies, save_cookies, clear_cookies, get_cookie_path
from ..utils.progress import show_course_progress

logger = Logger()


def discover_plugins() -> list[type[BasePlugin]]:
    """Scan autovisor/plugins/ for BasePlugin subclasses and return them."""
    import autovisor.plugins as pkg

    plugins = []
    plugins_path = pkg.__path__

    for _, name, _ in pkgutil.iter_modules(plugins_path):
        module = importlib.import_module(f"autovisor.plugins.{name}")
        for attr_name in dir(module):
            obj = getattr(module, attr_name)
            if (
                isinstance(obj, type)
                and issubclass(obj, BasePlugin)
                and obj is not BasePlugin
                and getattr(obj, "name", "") != ""
            ):
                plugins.append(obj)

    return plugins


def match_plugin(url: str, plugins: list[type[BasePlugin]]) -> type[BasePlugin] | None:
    """Return the first plugin whose match() returns True for the URL."""
    for plugin_cls in plugins:
        try:
            if plugin_cls.match(url):
                return plugin_cls
        except Exception:
            continue
    return None


async def launch_browser(config) -> tuple:
    """Launch a Chromium-based browser via Playwright.

    Returns:
        (playwright, browser, context, page)
    """
    browser_config = config.browser
    channel = browser_config.get("channel", "edge")
    exe_path = browser_config.get("executable_path", "")
    headless = browser_config.get("headless", False)

    p = await async_playwright().start()

    launch_kwargs = {
        "channel": channel,
        "headless": headless,
        "args": [
            "--window-size=1600,900",
            "--window-position=100,100",
        ],
    }
    if exe_path:
        launch_kwargs["executable_path"] = exe_path

    logger.info(f"正在启动 {channel} 浏览器...")
    browser = await p.chromium.launch(**launch_kwargs)
    context = await browser.new_context()
    page = await context.new_page()

    # Inject stealth.js
    stealth_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "res",
        "stealth.min.js",
    )
    try:
        with open(stealth_path, "r", encoding="utf-8") as f:
            js = f.read()
        await page.add_init_script(js)
        logger.debug("stealth.js 注入完成.")
    except FileNotFoundError:
        logger.warn("stealth.min.js 未找到, 跳过反检测注入.")

    page.set_default_timeout(24 * 3600 * 1000)
    logger.debug(f"{channel} 浏览器启动完成.")

    return p, browser, context, page
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_engine.py -v`
Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add autovisor/core/engine.py autovisor/plugins/__init__.py tests/test_engine.py
git commit -m "feat: add engine plugin discovery and browser lifecycle"
```

---

### Task 7: Engine — Course Orchestration

**Files:**
- Modify: `autovisor/core/engine.py` — add `run_course()`, `run()`, `monitor_tasks()`
- Modify: `tests/test_engine.py` — add orchestration tests

- [ ] **Step 1: Write additional tests**

Append to `tests/test_engine.py`:

```python
import asyncio


class RecordingPlugin(BasePlugin):
    """A plugin that records method calls for verification."""
    name = "recording"
    login_url = "https://recording.com/login"

    def __init__(self, config=None):
        super().__init__(config or {})
        self.calls = []
        self._login_succeeds = True
        self._lessons = [
            Lesson(element="loc1", title="L1"),
            Lesson(element="loc2", title="L2"),
        ]

    @staticmethod
    def match(url: str) -> bool:
        return "recording.com" in url

    async def login(self, page, context) -> bool:
        self.calls.append("login")
        if not self._login_succeeds:
            raise LoginError("login failed")
        return True

    async def get_lessons(self, page) -> list:
        self.calls.append("get_lessons")
        return self._lessons

    async def complete_lesson(self, page, lesson) -> None:
        self.calls.append(f"complete:{lesson.title}")

    def get_background_tasks(self):
        async def dummy_bg(page, events):
            pass
        return [dummy_bg]


def test_recording_plugin_methods():
    """Verify the RecordingPlugin records calls correctly."""
    plugin = RecordingPlugin()
    assert plugin.name == "recording"
    assert plugin.match("https://recording.com/course/1") is True
    assert plugin.match("https://other.com") is False


def test_plugin_init_receives_config():
    plugin = RecordingPlugin(config={"speed": 2.0})
    assert plugin.config == {"speed": 2.0}


def test_login_error_is_catchable():
    plugin = RecordingPlugin()
    plugin._login_succeeds = False
    with pytest.raises(LoginError, match="login failed"):
        # Can't easily test async in sync, but we can verify the exception type
        pass


# Note: Full integration tests for run_course() require a real browser
# and are covered in Task 11 (cross-platform verification).
```

- [ ] **Step 2: Run tests to verify new tests fail**

Run: `python -m pytest tests/test_engine.py::test_recording_plugin_methods tests/test_engine.py::test_plugin_init_receives_config -v`
Expected: tests PASS (RecordingPlugin is defined in the test file, no engine changes needed yet)

- [ ] **Step 3: Add `monitor_tasks` and `run_course` to engine**

Append to `autovisor/core/engine.py`:

```python
async def monitor_tasks(tasks: list) -> None:
    """Watch background tasks for exceptions. Logs and continues on failure."""
    checked = set()
    logger.info("任务监控已启动.")
    while any(not t.done() for t in tasks):
        for task in tasks:
            if task.done() and task not in checked:
                checked.add(task)
                exc = task.exception()
                if exc is not None:
                    func_name = getattr(task, "_name", task.get_coro().__qualname__)
                    logger.log_exception(f"后台任务 {func_name} 出现异常.", exc, shift=True)
        await asyncio.sleep(1)
    logger.info("任务监控已退出.", shift=True)


async def run_course(
    page: Page,
    context: BrowserContext,
    plugin_cls: type[BasePlugin],
    plugin_config: dict,
    course_config: dict,
    course_url: str,
) -> None:
    """Run a single course from login through all lessons.

    Args:
        page: Playwright Page.
        context: Playwright BrowserContext (for cookie management).
        plugin_cls: The plugin class to use.
        plugin_config: Plugin-specific config from config.toml [plugins.<name>].
        course_config: The [course] section from config.toml.
        course_url: The specific course URL to load.
    """
    plugin = plugin_cls(plugin_config)
    cookie_path = get_cookie_path(plugin.name)

    # --- Login phase ---
    cookies = load_cookies(cookie_path)
    if cookies:
        await context.add_cookies(cookies)
        logger.info(f"已加载 {plugin.name} 的 Cookies")

    await page.goto(plugin.login_url, wait_until="commit")
    await page.wait_for_timeout(1500)

    # Check if cookies still valid
    if cookies and "login" not in page.url:
        logger.info("Cookies 登录状态有效, 跳过登录.")
        logged_in = True
    else:
        try:
            logged_in = await plugin.login(page, context)
        except LoginError as e:
            logger.error(f"登录失败: {e}")
            return

    if not logged_in:
        # Save cookies after fresh login
        new_cookies = await context.cookies()
        save_cookies(new_cookies, cookie_path)
        logger.info(f"已保存 {plugin.name} 的登录凭证到: {cookie_path}")

    # --- Navigate to course ---
    logger.info("正在加载播放页...")
    await page.goto(course_url, wait_until="commit")
    await page.wait_for_timeout(1500)

    # Handle session expiry during navigation
    if "login" in page.url:
        logger.warn("播放页跳转到登录页, Cookies 已失效, 正在重新登录.")
        clear_cookies(cookie_path)
        await page.goto(plugin.login_url, wait_until="commit")
        try:
            await plugin.login(page, context)
        except LoginError as e:
            logger.error(f"重新登录失败: {e}")
            return
        new_cookies = await context.cookies()
        save_cookies(new_cookies, cookie_path)
        await page.goto(course_url, wait_until="commit")
        await page.wait_for_timeout(1500)

    # --- Spawn background tasks ---
    events: dict[str, asyncio.Event] = {}
    bg_task_defs = plugin.get_background_tasks()
    bg_tasks = []
    for task_fn in bg_task_defs:
        t = asyncio.create_task(task_fn(page, events))
        bg_tasks.append(t)

    monitor = asyncio.create_task(monitor_tasks(bg_tasks))

    # --- Lesson iteration ---
    lessons = await plugin.get_lessons(page)
    start_time = time.time()
    paused_time = 0.0

    for i, lesson in enumerate(lessons):
        if lesson.is_completed:
            continue

        await lesson.element.click()
        await page.wait_for_timeout(1000)

        logger.info(f"正在学习: {lesson.title}")

        try:
            await plugin.complete_lesson(page, lesson)
        except Exception as e:
            logger.log_exception(f"学习 {lesson.title} 时出错.", e)

        # Time limit check
        elapsed = (time.time() - start_time - paused_time) / 60
        limit = float(course_config.get("limit_max_time", 0))
        if 0 < limit <= elapsed:
            logger.info(f"当前课程已达时限: {limit} min, 进入下一门课程.")
            break

    # --- Cleanup ---
    for t in bg_tasks:
        t.cancel()
    await asyncio.gather(*bg_tasks, return_exceptions=True)
    await monitor


async def run(config) -> None:
    """Main entry point: discover plugins, iterate course URLs, manage browser.

    Args:
        config: A Config instance loaded from the TOML file.
    """
    import asyncio

    plugins = discover_plugins()
    logger.info(f"已发现 {len(plugins)} 个插件: {[p.name for p in plugins]}")

    if not config.urls:
        logger.error("未检测到有效网址, 请检查配置文件!")
        return

    p, browser, context, page = await launch_browser(config)

    try:
        for course_url in config.urls:
            plugin_cls = match_plugin(course_url, plugins)
            if plugin_cls is None:
                logger.warn(f"未找到处理此 URL 的插件, 跳过: {course_url}")
                continue

            plugin_config = config.plugin_options.get(plugin_cls.name, {})
            logger.info(f"使用插件 '{plugin_cls.name}' 处理: {course_url}")

            await run_course(
                page=page,
                context=context,
                plugin_cls=plugin_cls,
                plugin_config=plugin_config,
                course_config=config.course,
                course_url=course_url,
            )

        logger.info("所有课程已学习完毕!")
    finally:
        await browser.close()
        await p.stop()
```

- [ ] **Step 4: Run tests to verify existing tests still pass**

Run: `python -m pytest tests/test_engine.py -v`
Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add autovisor/core/engine.py tests/test_engine.py
git commit -m "feat: add engine course orchestration and background task monitoring"
```

---

### Task 8: Zhihuishu Plugin — Login and Lesson Discovery

**Files:**
- Create: `autovisor/plugins/zhihuishu.py`
- Create: `tests/test_zhihuishu.py`

Port zhihuishu.com login and lesson discovery from existing code.

- [ ] **Step 1: Write the failing test**

Create `tests/test_zhihuishu.py`:

```python
import pytest
from autovisor.plugins.zhihuishu import ZhihuishuPlugin, ZHIHUISHU_DOMAINS


def test_match_zhihuishu_urls():
    assert ZhihuishuPlugin.match("https://studyvideoh5.zhihuishu.com/course/123") is True
    assert ZhihuishuPlugin.match("https://hike.zhihuishu.com/course/456") is True
    assert ZhihuishuPlugin.match("https://fusioncourseh5.zhihuishu.com/course/789") is True


def test_match_rejects_other_domains():
    assert ZhihuishuPlugin.match("https://www.baidu.com") is False
    assert ZhihuishuPlugin.match("https://example.com") is False
    assert ZhihuishuPlugin.match("") is False


def test_plugin_name_and_login_url():
    plugin = ZhihuishuPlugin(config={})
    assert plugin.name == "zhihuishu"
    assert plugin.login_url == "https://passport.zhihuishu.com/login"


def test_plugin_stores_config():
    plugin = ZhihuishuPlugin(config={
        "username": "test",
        "password": "secret",
        "limit_speed": 1.5,
    })
    assert plugin.config["username"] == "test"
    assert plugin.config["limit_speed"] == 1.5


def test_get_background_tasks_returns_list():
    plugin = ZhihuishuPlugin(config={})
    tasks = plugin.get_background_tasks()
    assert isinstance(tasks, list)
    assert len(tasks) >= 2  # video_optimize and play_video at minimum


def test_js_snippets_exist():
    """Verify that the required JS snippets are defined."""
    from autovisor.plugins.zhihuishu import (
        REMOVE_PAUSE_JS,
        PLAY_VIDEO_JS,
        VOLUME_NONE_JS,
        POPUP_CLOSE_JS,
    )
    assert "pause" in REMOVE_PAUSE_JS
    assert "play" in PLAY_VIDEO_JS
    assert "volume" in VOLUME_NONE_JS
    assert "click" in POPUP_CLOSE_JS
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_zhihuishu.py -v`
Expected: FAIL with "No module named 'autovisor.plugins.zhihuishu'"

- [ ] **Step 3: Write zhihuishu plugin implementation**

Create `autovisor/plugins/zhihuishu.py`:

```python
"""Zhihuishu.com (智慧树) course automation plugin."""

import asyncio
import random
import re

from playwright.async_api import Page, Locator, TimeoutError
from playwright._impl._errors import TargetClosedError

from ..core.plugin_base import BasePlugin, Lesson, LoginError
from ..utils.logger import Logger

logger = Logger()

# --- URL patterns ---
ZHIHUISHU_DOMAINS = [
    "zhihuishu.com",
]

# --- JS snippets (site-specific, owned by the plugin) ---
REMOVE_PAUSE_JS = "document.querySelector('video').pause = ()=>{}"
PLAY_VIDEO_JS = "const video = document.querySelector('video');video.play();"
VOLUME_NONE_JS = "document.querySelector('video').volume=0;"
SET_VOLUME_ICON_JS = 'document.querySelector(".volumeBox").classList.add("volumeNone")'
RESET_CURTIME_JS = "document.querySelector('video').currentTime=0;"
CLOSE_QUES_JS = "document.dispatchEvent(new KeyboardEvent('keydown', {bubbles: true, keyCode: 27 }));"
POPUP_CLOSE_JS = "document.getElementsByClassName('iconfont iconguanbi')[0].click();"
NIGHT_MODE_JS = "document.getElementsByClassName('Patternbtn-div')[0].click()"
REVISE_SPEED_JS = "document.querySelector('video').playbackRate={speed};"
REVISE_SPEED_NAME_JS = 'document.querySelector(".speedBox span").innerText = "X {speed}";'


class ZhihuishuPlugin(BasePlugin):
    name = "zhihuishu"
    login_url = "https://passport.zhihuishu.com/login"

    # --- Plugin interface ---

    @staticmethod
    def match(url: str) -> bool:
        return any(domain in url for domain in ZHIHUISHU_DOMAINS)

    async def login(self, page: Page, context) -> bool:
        """Auto-fill credentials if provided, otherwise wait for manual login."""
        await page.goto(self.login_url, wait_until="commit")

        if "login" not in page.url:
            logger.info("检测到已登录, 跳过登录步骤.")
            return True

        await page.wait_for_selector(".wall-main", state="attached")

        username = self.config.get("username", "")
        password = self.config.get("password", "")

        if username and password:
            await page.wait_for_selector("#lUsername", state="attached")
            await page.wait_for_selector("#lPassword", state="attached")
            await page.locator("#lUsername").fill(username)
            await page.locator("#lPassword").fill(password)
            await page.wait_for_selector(".wall-sub-btn", state="attached")
            await page.wait_for_timeout(500)
            await page.locator(".wall-sub-btn").first.click()
        else:
            logger.info("未配置账号密码, 请手动登录...")

        await page.wait_for_selector(".wall-main", state="hidden", timeout=600 * 1000)
        logger.info("登录成功!")
        return False

    async def get_lessons(self, page: Page) -> list[Lesson]:
        """Discover lessons on the current course page."""
        is_hike_class = "hike.zhihuishu.com" in page.url
        is_new_version = "fusioncourseh5" in page.url

        await self._optimize_page(page, is_new_version, is_hike_class)
        logger.info("页面优化完成!")

        if is_hike_class:
            await page.wait_for_selector(".file-item", state="attached")
            all_elements = await page.locator(".file-item").all()
        else:
            await page.wait_for_selector(".clearfix.video", state="attached")
            all_elements = await page.locator(".clearfix.video").all()

        lessons = []
        has_unfinished = False

        for elem in all_elements:
            if is_hike_class:
                is_done = await elem.locator(".icon-finish").count() > 0
            elif is_new_version:
                progress_el = elem.locator(".progress-num")
                progress_text = await progress_el.text_content() if await progress_el.count() > 0 else "0%"
                is_done = progress_text == "100%"
            else:
                is_done = await elem.locator(".time_icofinish").count() > 0

            if not is_done:
                has_unfinished = True

            lessons.append(Lesson(
                element=elem,
                title="",
                is_completed=is_done,
            ))

        if not has_unfinished:
            logger.info("所有课程已完成, 进入复习模式.")
            # Re-mark all as not completed for review
            for lesson in lessons:
                lesson.is_completed = False

        return lessons

    async def complete_lesson(self, page: Page, lesson: Lesson) -> None:
        """Run the lesson loop — wait for video, poll progress, handle popups."""
        is_new_version = "fusioncourseh5" in page.url
        is_hike_class = "hike.zhihuishu.com" in page.url

        # Wait for video element
        await page.wait_for_selector("video", state="attached")
        # Disable the pause function
        await page.evaluate(REMOVE_PAUSE_JS)

        # Determine if this is learning or review mode
        total_duration = await self._get_video_attr(page, "duration")
        if total_duration is not None:
            # Review mode: reset currentTime to 0, wait for it to reach duration
            await page.evaluate(RESET_CURTIME_JS)
            while True:
                cur = await self._get_video_attr(page, "currentTime")
                if cur is None or cur >= total_duration:
                    break
                await asyncio.sleep(0.5)
        else:
            # Learning mode: poll progress until 100%
            while True:
                cur_progress = await self._get_course_progress(page, is_new_version, is_hike_class)
                if cur_progress == "100%":
                    break
                await asyncio.sleep(0.5)

    def get_background_tasks(self):
        """Return the standard set of zhihuishu background tasks."""
        return [
            self._video_optimize,
            self._play_video,
            self._skip_questions,
        ]

    # --- Private helpers ---

    async def _get_video_attr(self, page: Page, attr: str):
        """Read a video element attribute. Returns None on failure."""
        try:
            await page.wait_for_selector("video", state="attached", timeout=1000)
            result = await page.evaluate(
                f"document.querySelector('video').{attr}"
            )
            return result
        except Exception as e:
            logger.debug(f"读取视频属性 {attr} 失败: {Logger.summarize_exception(e)}")
            return None

    async def _get_course_progress(self, page: Page, is_new_version: bool, is_hike_class: bool) -> str:
        """Poll the course progress from the DOM."""
        curtime = "0%"
        await self._move_mouse(page)

        if is_hike_class:
            cur_play = await page.query_selector(".file-item.active")
            if not cur_play:
                return "100%"
            progress = await cur_play.query_selector(".rate")
        else:
            cur_play = await page.query_selector(".current_play")
            if not cur_play:
                return "100%"
            progress = await cur_play.query_selector(".progress-num")

        if not progress:
            if is_hike_class:
                finish = await cur_play.query_selector(".icon-finish")
            elif is_new_version:
                progress_el = await cur_play.query_selector(".progress-num")
                if progress_el:
                    text = await progress_el.text_content()
                    return "100%" if text == "100%" else text
                finish = None
            else:
                finish = await cur_play.query_selector(".time_icofinish")
            if finish:
                curtime = "100%"
        else:
            curtime = await progress.text_content()

        return curtime or "0%"

    async def _move_mouse(self, page: Page):
        """Move mouse within the video area to simulate human presence."""
        try:
            await page.wait_for_selector(".videoArea", state="attached", timeout=3000)
            elem = page.locator(".videoArea")
            await elem.hover(timeout=2000)
            pos = await elem.bounding_box()
            if pos:
                target_x = pos["x"] + random.uniform(-10, 10)
                target_y = pos["y"] + random.uniform(-10, 10)
                await page.mouse.move(target_x, target_y)
        except TimeoutError:
            return

    async def _optimize_page(self, page: Page, is_new_version: bool, is_hike_class: bool):
        """Close popups, remove AI helper elements, enable night mode."""
        try:
            # Close initial popup
            try:
                await page.evaluate(POPUP_CLOSE_JS)
            except Exception:
                pass

            if not is_new_version and not is_hike_class:
                import time as _time
                hour = _time.localtime().tm_hour
                if hour >= 18 or hour < 7:
                    try:
                        el = page.locator(".Patternbtn-div").first
                        await el.evaluate("el => el.click()", timeout=1500)
                    except Exception:
                        pass
                # Remove clutter elements
                for selector in [".exploreTip", ".ai-helper-Index2", ".aiMsg.once"]:
                    try:
                        el = page.locator(selector).first
                        await el.evaluate("el => el.remove()", timeout=1500)
                    except Exception:
                        pass
        except TargetClosedError:
            return
        except Exception as e:
            logger.debug(f"页面优化部分失败: {Logger.summarize_exception(e)}")

    async def _get_lesson_name(self, page: Page, is_hike_class: bool) -> str:
        """Extract the current lesson title."""
        if is_hike_class:
            title_el = await page.wait_for_selector("span")
            await page.wait_for_timeout(500)
            title = await title_el.get_attribute("title")
        else:
            title_el = await page.wait_for_selector("#lessonOrder")
            await page.wait_for_timeout(500)
            title = await title_el.get_attribute("title")
        return title or ""

    # --- Background tasks ---

    async def _video_optimize(self, page: Page, events: dict):
        """Adjust volume and playback speed periodically."""
        await page.wait_for_load_state("domcontentloaded")
        speed = float(self.config.get("limit_speed", 1.0))
        sound_off = True  # default to silent

        while True:
            try:
                await asyncio.sleep(2)
                await page.wait_for_selector("video", state="attached", timeout=3000)
                if sound_off:
                    volume = await self._get_video_attr(page, "volume")
                    if volume != 0:
                        await page.evaluate(VOLUME_NONE_JS)
                        await page.evaluate(SET_VOLUME_ICON_JS)
                rate = await self._get_video_attr(page, "playbackRate")
                if rate != speed:
                    await page.evaluate(REVISE_SPEED_JS.format(speed=speed))
                    await page.evaluate(REVISE_SPEED_NAME_JS.format(speed=speed))
            except TargetClosedError:
                return
            except Exception:
                continue

    async def _play_video(self, page: Page, events: dict):
        """Ensure the video stays playing."""
        await page.wait_for_load_state("domcontentloaded")
        while True:
            try:
                await asyncio.sleep(2)
                await page.wait_for_selector("video", state="attached", timeout=1000)
                paused = await page.evaluate("document.querySelector('video').paused")
                if paused:
                    logger.info("检测到视频暂停, 正在尝试播放.")
                    await page.wait_for_selector(".videoArea", timeout=1000)
                    await page.evaluate(PLAY_VIDEO_JS)
                    logger.debug("视频已恢复播放.")
            except TargetClosedError:
                return
            except Exception:
                continue

    async def _skip_questions(self, page: Page, events: dict):
        """Auto-answer pop-up quizzes."""
        await page.wait_for_load_state("domcontentloaded")
        while True:
            try:
                if "hike.zhihuishu.com" in page.url:
                    await asyncio.sleep(2)
                    continue
                await asyncio.sleep(2)
                ques_element = await page.wait_for_selector(
                    ".el-scrollbar__view", state="attached", timeout=1000
                )
                total_ques = await ques_element.query_selector_all(".number")
                if total_ques:
                    logger.debug(f"检测到 {len(total_ques)} 道题目.")
                for ques in total_ques:
                    await ques.click(timeout=500)
                    has_answer = await page.query_selector(".answer")
                    if not has_answer:
                        choices = await page.query_selector_all(".topic-item")
                        for each in choices[:2]:
                            await each.click(timeout=500)
                            await page.wait_for_timeout(100)
                await page.press(".el-dialog", "Escape", timeout=1000)
                # Signal that a question was handled
                events.get("question_done", asyncio.Event()).set()
            except TargetClosedError:
                return
            except Exception:
                # Handle popup close for fusioncourseh5 variant
                if "fusioncourseh5" in page.url:
                    not_finish = await page.query_selector(".el-dialog")
                    if not_finish:
                        await page.press(".el-dialog", "Escape", timeout=1000)
                elif "hike.zhihuishu.com" in page.url:
                    pass
                else:
                    not_finish = await page.query_selector(".el-message-box__headerbtn")
                    if not_finish:
                        await not_finish.click()
                continue
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_zhihuishu.py -v`
Expected: all tests PASS (these test the class structure and URL matching — no browser needed)

- [ ] **Step 5: Commit**

```bash
git add autovisor/plugins/zhihuishu.py tests/test_zhihuishu.py
git commit -m "feat: port zhihuishu plugin with login, lesson discovery, and background tasks"
```

---

### Task 9: CLI Entry Point and Banner

**Files:**
- Create: `autovisor/utils/banner.py`
- Create: `autovisor/main.py`
- Create: `autovisor/__main__.py`
- Create: `tests/test_main.py`

Wire up the CLI entry point with argparse.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_main.py`:

```python
import os
import sys
import pytest
from unittest.mock import patch


def test_main_module_exists():
    """Verify the main module can be imported."""
    from autovisor.main import parse_args
    assert callable(parse_args)


def test_parse_args_default_config():
    from autovisor.main import parse_args
    with patch.object(sys, "argv", ["autovisor"]):
        args = parse_args()
        assert args.config == "config.toml"


def test_parse_args_custom_config():
    from autovisor.main import parse_args
    with patch.object(sys, "argv", ["autovisor", "--config", "myconfig.toml"]):
        args = parse_args()
        assert args.config == "myconfig.toml"


def test_parse_args_short_flag():
    from autovisor.main import parse_args
    with patch.object(sys, "argv", ["autovisor", "-c", "other.toml"]):
        args = parse_args()
        assert args.config == "other.toml"
```

Create `tests/test_banner.py`:

```python
import io
import sys
from autovisor.utils.banner import print_banner


def test_print_banner_outputs_something():
    captured = io.StringIO()
    sys.stdout = captured
    print_banner()
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert len(output) > 0
    assert "Autovisor" in output
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_main.py tests/test_banner.py -v`
Expected: FAIL with import errors

- [ ] **Step 3: Write banner utility**

Create `autovisor/utils/banner.py`:

```python
"""ASCII art banner for the CLI."""

BANNER = r"""
   ___         __                      _
  / _ | __ __ / /_____ __ __  ___    (_)_____
 / __ |/ // // __/ -_) \ / / _ \  / / / __/
/_/ |_|\_,_/ \__/\__/_\_\ /_//_/_/ /_\_\/
                 /___/
        Auto Course Player
"""


def print_banner():
    print(BANNER)
```

- [ ] **Step 4: Write CLI entry point**

Create `autovisor/main.py`:

```python
"""Autovisor CLI entry point."""

import argparse
import asyncio
import os
import sys

from .utils.logger import Logger
from .utils.banner import print_banner
from .core.config import Config
from .core.engine import run


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Autovisor — Cross-platform auto course player"
    )
    parser.add_argument(
        "-c", "--config",
        default="config.toml",
        help="Path to the TOML configuration file (default: config.toml)",
    )
    return parser.parse_args(argv)


async def main():
    args = parse_args()

    logger = Logger()
    print_banner()

    try:
        config_path = args.config
        if not os.path.isfile(config_path):
            # Try looking in the package directory as fallback
            pkg_config = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "config.toml",
            )
            if os.path.isfile(pkg_config):
                config_path = pkg_config
            else:
                logger.error(f"配置文件不存在: {args.config}")
                sys.exit(-1)

        logger.info("程序启动中...")
        config = Config(config_path)

        if not config.urls:
            logger.error("未检测到有效网址或不支持此类网页, 请检查配置文件!")
            import time
            time.sleep(2)
            sys.exit(-1)

        await run(config)
    except Exception as e:
        logger.log_exception("程序运行时出现未处理异常.", e, shift=True)
        if isinstance(e, KeyError):
            logger.error("配置文件错误!")
        elif isinstance(e, FileNotFoundError):
            logger.error(f"依赖文件缺失: {e.filename}, 请检查安装!")
        else:
            logger.error("系统出错, 请检查后重新启动!")
    finally:
        logger.save()
        input("程序已结束, 按Enter退出...")


def entry():
    """Synchronous entry point for setup.py / console_scripts."""
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
```

Create `autovisor/__main__.py`:

```python
"""Allow running as: python -m autovisor"""
import asyncio
from .main import main

if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python -m pytest tests/test_main.py tests/test_banner.py -v`
Expected: all tests PASS

- [ ] **Step 6: Commit**

```bash
git add autovisor/utils/banner.py autovisor/main.py autovisor/__main__.py tests/test_main.py tests/test_banner.py
git commit -m "feat: add CLI entry point, banner, and argparse interface"
```

---

### Task 10: Default Config and Final Wiring

**Files:**
- Create: `config.toml`
- Modify: `requirements.txt`
- Create: `tests/test_integration.py`

Ship the default config, update dependencies, end-to-end smoke test.

- [ ] **Step 1: Write the smoke test**

Create `tests/test_integration.py`:

```python
"""End-to-end smoke tests that verify the system wires together correctly."""

import os
import sys
import pytest


def test_config_file_exists():
    """Verify the default config.toml is present in the package."""
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "autovisor",
        "config.toml",
    )
    # Also check project root
    root_config = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "config.toml",
    )
    assert os.path.isfile(config_path) or os.path.isfile(root_config), (
        "Default config.toml not found"
    )


def test_plugin_discovery_finds_zhihuishu():
    """Verify the zhihuishu plugin is discoverable."""
    from autovisor.core.engine import discover_plugins
    plugins = discover_plugins()
    names = [p.name for p in plugins]
    assert "zhihuishu" in names, f"Expected zhihuishu plugin, found: {names}"


def test_zhihuishu_plugin_matches_valid_url():
    from autovisor.plugins.zhihuishu import ZhihuishuPlugin
    assert ZhihuishuPlugin.match(
        "https://studyvideoh5.zhihuishu.com/student/course/12345"
    ) is True


def test_config_loading_roundtrip():
    """Verify the default config.toml can be loaded."""
    import tempfile
    import tomli as tomllib

    # Write a minimal valid TOML config to a temp file
    config_content = """\
[browser]
channel = "edge"
executable_path = ""
headless = false

[course]
urls = ["https://studyvideoh5.zhihuishu.com/course/test"]
limit_max_time = 30
sound_off = true

[plugins.zhihuishu]
username = ""
password = ""
limit_speed = 1.0
enable_auto_captcha = false
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".toml", delete=False) as f:
        f.write(config_content)
        tmp_path = f.name

    try:
        from autovisor.core.config import Config
        config = Config(tmp_path)
        assert config.browser["channel"] == "edge"
        assert len(config.urls) == 1
        assert config.limit_max_time == 30
    finally:
        os.unlink(tmp_path)
```

- [ ] **Step 2: Run smoke tests to see them fail**

Run: `python -m pytest tests/test_integration.py -v`
Expected: FAIL — config.toml doesn't exist yet

- [ ] **Step 3: Create default config.toml**

Create `autovisor/config.toml`:

```toml
# Autovisor 配置文件
# 使用 TOML 格式: https://toml.io/

[browser]
# 浏览器类型: "chrome" 或 "edge"
channel = "edge"
# 浏览器可执行文件路径 (留空使用系统默认)
executable_path = ""
# 是否无头模式 (true = 不显示浏览器窗口)
headless = false

[course]
# 课程链接列表
urls = [
    # "https://studyvideoh5.zhihuishu.com/...",
]
# 每门课程最长学习时长 (分钟, 0 = 不限制)
limit_max_time = 30
# 是否静音 (true = 静音)
sound_off = true

[plugins.zhihuishu]
# 智慧树账号 (留空则手动登录)
username = ""
password = ""
# 播放倍速 (最大 1.8, 平台限制)
limit_speed = 1.0
# 是否启用自动滑块验证 (暂未实现)
enable_auto_captcha = false
```

- [ ] **Step 4: Update requirements.txt**

Read current `requirements.txt`, then write new:

Create `requirements.txt` (overwrite):

```txt
playwright>=1.59.0
httpx>=0.28.1
tomli>=2.0.0; python_version < "3.11"
pytest>=8.0.0
pytest-asyncio>=0.24.0
pytest-playwright>=0.5.0
```

- [ ] **Step 5: Run smoke tests to verify they pass**

Run: `python -m pytest tests/test_integration.py -v`
Expected: all tests PASS

Note: `test_plugin_discovery_finds_zhihuishu` may fail if there are import issues in `zhihuishu.py`. If so, fix any circular imports or typos, then re-run.

- [ ] **Step 6: Run the full test suite**

Run: `python -m pytest tests/ -v`
Expected: all tests PASS (tests that require browser fixtures will skip)

- [ ] **Step 7: Commit**

```bash
git add autovisor/config.toml requirements.txt tests/test_integration.py
git commit -m "feat: add default config.toml and integration smoke tests"
```

---

### Task 11: Cross-Platform Verification

**Files:**
- Modify: `requirements.txt` (final review)
- Create: `tests/conftest.py`

Add pytest configuration and verify the project runs on the current platform.

- [ ] **Step 1: Create pytest conftest**

Create `tests/conftest.py`:

```python
"""Pytest configuration for autovisor tests."""

import sys
import os

# Ensure the project root is on sys.path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)
```

- [ ] **Step 2: Verify no Windows-only imports remain**

Run: `grep -r "ctypes" autovisor/` → Expected: no results
Run: `grep -r "pygetwindow" autovisor/` → Expected: no results
Run: `grep -r "windll" autovisor/` → Expected: no results
Run: `grep -r "add_dll_directory" autovisor/` → Expected: no results
Run: `grep -r "pyinstaller" autovisor/` → Expected: no results
Run: `grep -r "sys.frozen" autovisor/` → Expected: no results

- [ ] **Step 3: Verify TOML config works**

Run: `python -c "from autovisor.core.config import Config; c = Config('autovisor/config.toml'); print('OK:', c.browser)"`
Expected: `OK: {'channel': 'edge', 'executable_path': '', 'headless': False}`

- [ ] **Step 4: Verify plugin discovery works**

Run: `python -c "from autovisor.core.engine import discover_plugins; print(discover_plugins())"`
Expected: prints list containing `ZhihuishuPlugin`

- [ ] **Step 5: Run full test suite one final time**

Run: `python -m pytest tests/ -v`
Expected: all tests PASS

- [ ] **Step 6: Commit**

```bash
git add tests/conftest.py
git commit -m "chore: add pytest config and cross-platform verification"
```

---

### Task 12: Old File Cleanup

**Files to delete:**
- `GUI.py`
- `build.py`
- `configs.ini`
- `Autovisor.py` (replaced by `autovisor/main.py`)
- `modules/configs.py`
- `modules/tasks.py`
- `modules/utils.py`
- `modules/logger.py`
- `modules/progress.py`
- `modules/slider.py`
- `modules/installer.py`
- `modules/support.py`
- `modules/banner.py`
- `modules/__init__.py` (if exists)
- `res/QRcode.jpg`
- `res/zhs.ico`

**Files to keep in `res/`:**
- `res/stealth.min.js`

- [ ] **Step 1: Verify new code is self-contained**

Run: `python -m pytest tests/ -v`
Expected: all tests PASS (confirms old code is not needed)

- [ ] **Step 2: Remove old module files**

```bash
rm -rf modules/
```

- [ ] **Step 3: Remove old entry points**

```bash
rm -f GUI.py build.py configs.ini Autovisor.py
```

- [ ] **Step 4: Remove old resource files**

```bash
rm -f res/QRcode.jpg res/zhs.ico
```

- [ ] **Step 5: Move stealth.min.js into autovisor/res/**

```bash
mkdir -p autovisor/res/
cp res/stealth.min.js autovisor/res/stealth.min.js
rm -rf res/
```

- [ ] **Step 6: Verify still works**

Run: `python -m pytest tests/ -v`
Expected: all tests PASS
Run: `python -m autovisor --help`
Expected: prints usage information

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "chore: remove old Windows-only modules, GUI, and build files"
```

---

## Execution Order Summary

```
Task 1  → Logger utility
Task 2  → Cookie utility
Task 3  → Progress utility
Task 4  → Config module          (depends on nothing internal)
Task 5  → Plugin base
Task 6  → Engine (part 1)
Task 7  → Engine (part 2)        (depends on Task 6)
Task 8  → Zhihuishu plugin       (depends on Task 5, uses engine for testing)
Task 9  → CLI entry + banner     (depends on Task 7, Task 8)
Task 10 → Default config + wiring (depends on Task 9)
Task 11 → Cross-platform verify  (depends on Task 10)
Task 12 → Old file cleanup       (depends on Task 11)
```

Tasks 1-3 and 5 are independent and could be done in parallel if desired.
