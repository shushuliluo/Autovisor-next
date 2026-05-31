"""Unit tests for behavior modules (no browser needed)."""

import pytest
from autovisor.core.behaviors.video import VideoBehavior
from autovisor.core.behaviors.navigation import NavigationBehavior
from autovisor.core.behaviors.popups import PopupHandler
from autovisor.core.behaviors.contracts import (
    ProgressInfo,
    LessonProgressContract,
    CatalogContract,
    VideoPlaybackContract,
    LoginContract,
    LessonPoller,
    CatalogParser,
)


class TestVideoBehavior:
    def test_speed_clamping(self):
        from autovisor.core.behaviors.video import _SET_SPEED_JS
        assert "{speed}" in _SET_SPEED_JS

    def test_js_snippets_not_empty(self):
        from autovisor.core.behaviors.video import (
            _DISABLE_PAUSE_JS,
            _PLAY_JS,
            _MUTE_JS,
        )
        assert "pause" in _DISABLE_PAUSE_JS
        assert ".play()" in _PLAY_JS
        assert "volume" in _MUTE_JS


class TestPopupHandlerInit:
    def test_stores_page(self):
        ph = PopupHandler(page="fake")
        assert ph.page == "fake"


class TestNavigationBehaviorInit:
    def test_stores_page(self):
        nb = NavigationBehavior(page="fake")
        assert nb.page == "fake"


# ===================================================================
# Contracts
# ===================================================================


class TestProgressInfo:
    def test_defaults(self):
        info = ProgressInfo()
        assert info.current is None
        assert info.total is None
        assert info.paused is False
        assert info.ended is False
        assert info.raw == {}

    def test_full(self):
        info = ProgressInfo(current=42.0, total=100.0, paused=True, ended=False,
                            raw={"task_done": True})
        assert info.current == 42.0
        assert info.paused is True
        assert info.raw["task_done"] is True


class TestLessonProgressContract:
    def test_default_is_completed(self):
        """Default is_completed uses current >= total - 1."""

        class Concrete(LessonProgressContract):
            async def get_progress(self):
                return None

        contract = Concrete()

        async def _check(cur, total, expected):
            info = ProgressInfo(current=cur, total=total)
            assert await contract.is_completed(info) == expected

        import asyncio
        asyncio.run(_check(99.5, 100.0, True))   # cur >= total - 1
        asyncio.run(_check(98.0, 100.0, False))
        asyncio.run(_check(None, 100.0, False))    # None values


class TestLessonPoller:
    def test_creation(self):

        class Concrete(LessonProgressContract):
            async def get_progress(self):
                return None

        contract = Concrete()
        poller = LessonPoller(contract, stale_seconds=30, poll_interval=2.0)
        assert poller._stale_seconds == 30
        assert poller._poll_interval == 2.0
        assert poller._absolute_max == 3600


class TestCatalogParser:
    def test_creation(self):

        class Concrete(CatalogContract):
            async def get_items(self):
                return []
            async def parse_item(self, item):
                return None

        contract = Concrete()
        parser = CatalogParser(contract)
        assert parser._contract is contract
