import pytest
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
