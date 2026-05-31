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
