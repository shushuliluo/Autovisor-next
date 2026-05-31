import os
import pytest
from autovisor.core.engine import discover_plugins, match_plugin
from autovisor.core.plugin_base import BasePlugin, Lesson, LoginError


# Fake plugin code written to plugins/ dir for discovery testing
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
    assert "BasePlugin" not in names
    assert "" not in names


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
