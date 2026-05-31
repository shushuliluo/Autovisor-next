# BasePlugin API reference

## Module: `autovisor.core.plugin_base`

### `LoginError`

```python
class LoginError(Exception):
    """Raised when login fails unrecoverably."""
```

### `Lesson`

```python
@dataclass
class Lesson:
    element: object       # Playwright Locator — the lesson's click target
    title: str = ""       # Display name (populated after clicking)
    is_completed: bool = False  # True if already finished
```

### `BasePlugin`

Every plugin must subclass `BasePlugin` and implement all abstract methods.

```python
class BasePlugin(ABC):
    name: str = ""        # Unique plugin ID, e.g. "zhihuishu"
    login_url: str = ""   # Login page URL

    def __init__(self, config: dict): ...
    # config is the plugin's subsection from config.toml, e.g.:
    #   [plugins.chaoxing]
    #   username = ""
    #   password = ""
    #   max_wait_seconds = 120
    # These are all available as self.config.get("key", default)

    @staticmethod
    @abstractmethod
    def match(url: str) -> bool: ...

    @abstractmethod
    async def login(self, page, context) -> bool: ...

    @abstractmethod
    async def get_lessons(self, page) -> list[Lesson]: ...

    @abstractmethod
    async def complete_lesson(self, page, lesson: Lesson) -> None: ...

    def get_background_tasks(self) -> list[Callable[..., Coroutine]]: ...
```

### Method contracts

#### `match(url) -> bool`

Called once per course URL during startup to pick the right plugin.
Return `True` if this plugin handles the URL.

```python
@staticmethod
def match(url: str) -> bool:
    return "zhihuishu.com" in url
```

#### `login(page, context) -> bool`

Called after the engine navigates to `login_url` and loads cookies.

| Return value | Meaning |
|---|---|
| `True` | Cookies were valid — already logged in, skip login |
| `False` | Performed fresh login (auto-fill or manual) |
| `raise LoginError(...)` | Unrecoverable failure |

The engine saves cookies after a fresh login (`False` return).

#### `get_lessons(page) -> list[Lesson]`

Discover all lessons on the course page.  Mark already-finished ones with
`is_completed=True`; the engine skips them.

The catalog MUST be visible on the current page — click tabs (e.g. "目录")
if needed.

#### `complete_lesson(page, lesson) -> None`

Execute the lesson until it finishes.  The lesson has already been clicked by
the engine; the plugin's job is to:
- Wait for iframes/video to load
- Start playback
- Handle popups/quizzes
- Poll for completion
- Return when done (or let the engine's time limit enforce a cap)

Do NOT implement multi-lesson looping here — the engine handles that.

#### `get_background_tasks() -> list[Callable[..., Coroutine]]`

Return async callables (not coroutines — callables that return coroutines).
Each is spawned as an `asyncio.Task` and runs concurrently with the lesson
loop.  The engine cancels them when the course finishes.

```python
def get_background_tasks(self) -> list:
    return [self._keep_alive, self._monitor_popups]
```

## Engine flow (what the engine does)

```
for each course URL:
  1. match_plugin(url) → pick plugin class
  2. launch_browser() → playwright, context, page
  3. load cookies (if exist)
  4. page.goto(login_url)
  5. plugin.login(page, context) → True/False
  6. save cookies (if fresh login)
  7. page.goto(course_url)
  8. spawn bg tasks: asyncio.create_task(fn(page))
  9. spawn monitor: monitor_tasks(bg_tasks)
  10. lessons = plugin.get_lessons(page)
  11. for lesson in lessons:
        if lesson.is_completed: skip
        lesson.element.click()
        plugin.complete_lesson(page, lesson)
        check time limit
  12. cancel bg tasks
  13. close browser
```

## config.toml convention

```toml
[plugins.<plugin_name>]
username = ""
password = ""
# ... plugin-specific settings
```

The engine passes `config.plugin_options[plugin.name]` (a dict) to
`plugin.__init__(config)`.  Access as `self.config.get("key", default)`.
