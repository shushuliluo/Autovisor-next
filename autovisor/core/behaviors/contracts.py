"""Abstract contracts and template methods for plugin behaviors.

These define **what** a plugin must do without prescribing **how**.
Plugins implement the contracts; the template methods provide
ready-made polling loops that eliminate boilerplate.

Contracts (ABCs — plugin authors implement these):
  - ``LessonProgressContract`` — fetch progress, detect completion
  - ``CatalogContract``       — discover and parse lesson items
  - ``VideoPlaybackContract`` — control video playback
  - ``LoginContract``         — detect and perform login

Template methods (concrete — call these from your plugin):
  - ``LessonPoller`` — runs the progress→stale→resume loop
  - ``CatalogParser`` — runs the find→parse→filter loop
"""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ...utils.logger import Logger

logger = Logger()


# ======================================================================
# Data class
# ======================================================================


@dataclass
class ProgressInfo:
    """Normalised progress snapshot returned by ``get_progress()``.

    Plugins populate the fields they can; the poller only relies on
    ``current`` and ``paused``.  ``total`` enables completion detection
    via ``current >= total - 1`` when the contract doesn't override
    ``is_completed()``.
    """

    current: float | None = None   # currentTime / percent / ...
    total: float | None = None     # duration / 100 / ...
    paused: bool = False
    ended: bool = False
    raw: dict[str, Any] = field(default_factory=dict)  # platform-specific extras


# ======================================================================
# Contracts (ABCs)
# ======================================================================


class LessonProgressContract(ABC):
    """Contract for fetching lesson progress and deciding completion.

    Implement this per-platform to feed a ``LessonPoller``.
    """

    @abstractmethod
    async def get_progress(self) -> ProgressInfo | None:
        """Return the current progress snapshot, or None on transient failure.

        This is called every *poll_interval* seconds by the poller.
        A return of None is treated as a transient read failure —
        the poller will retry unless staleness exceeds the threshold.
        """
        ...

    async def is_completed(self, info: ProgressInfo) -> bool:
        """Return True when the lesson is finished.

        Default: ``current >= total - 1`` when both are non-None.
        Override for platform-specific logic (task-point indicators,
        percent strings, auto-advance detection, etc.).
        """
        if info.current is not None and info.total is not None:
            return info.current >= info.total - 1
        return False

    async def resume(self) -> None:
        """Optional hook: resume playback when paused.

        Called by the poller when ``ProgressInfo.paused`` is True.
        """
        pass

    async def on_stuck(self, info: ProgressInfo, stuck_seconds: float) -> bool:
        """Optional hook: fired when progress hasn't changed.

        Return ``True`` to abort the polling loop immediately.
        Return ``False`` (default) to let the poller continue.
        """
        return False

    async def cleanup(self) -> None:
        """Optional hook: called after the polling loop exits."""
        pass


class CatalogContract(ABC):
    """Contract for discovering and parsing lesson items on a page."""

    @abstractmethod
    async def get_items(self) -> list[Any]:
        """Return raw lesson elements / locators from the page."""
        ...

    @abstractmethod
    async def parse_item(self, item: Any) -> tuple[str, bool] | None:
        """Extract *(title, is_completed)* from a raw item.

        Return ``None`` to skip this item (e.g. tab navigation, empty node).
        """
        ...

    async def prepare(self) -> None:
        """Optional hook: click tabs, expand sections, etc. before discovery."""
        pass


class VideoPlaybackContract(ABC):
    """Contract for controlling video playback."""

    @abstractmethod
    async def has_video(self) -> bool:
        """Return True if the current page contains a playable video."""
        ...

    @abstractmethod
    async def start_playback(self) -> None:
        """Start / unmute / play the video.

        Called once when a video lesson begins.  Inject anti-detection,
        click overlays, force-load lazy sources — whatever the platform needs.
        """
        ...

    async def ensure_playing(self) -> None:
        """Optional: make sure the video is still playing.

        Called periodically by background tasks.  Default is no-op;
        platforms with pause-on-idle behaviour should override.
        """
        pass

    async def handle_non_video(self) -> None:
        """Optional: handle a non-video lesson (quiz, reading, ...).

        Default is no-op.  Override to dismiss dialogs, click close buttons,
        or sleep briefly.
        """
        pass


class LoginContract(ABC):
    """Contract for login detection and execution."""

    @abstractmethod
    async def is_logged_in(self) -> bool:
        """Return True if the current page is already authenticated."""
        ...

    @abstractmethod
    async def perform_login(self) -> bool:
        """Execute login flow.

        Return True if already logged in (cookies valid),
        False after a fresh login, or raise ``LoginError``.
        """
        ...


# ======================================================================
# Template methods (concrete)
# ======================================================================


class LessonPoller:
    """Polling loop that drives progress → stale → resume → complete.

    Uses a ``LessonProgressContract`` to abstract away *how* progress
    is measured and completion is decided.  Plugins that implement the
    contract can replace 40-60 lines of polling boilerplate with::

        poller = LessonPoller(MyProgressContract(page, lesson))
        completed = await poller.run()

    Parameters:
        progress: A ``LessonProgressContract`` implementation.
        stale_seconds: Max seconds without progress change before abort.
        poll_interval: Seconds between ``get_progress()`` calls.
        absolute_max: Hard timeout in seconds (safety net).
    """

    def __init__(
        self,
        progress: LessonProgressContract,
        *,
        stale_seconds: float = 30,
        poll_interval: float = 2.0,
        absolute_max: float = 3600,
    ):
        self._progress = progress
        self._stale_seconds = stale_seconds
        self._poll_interval = poll_interval
        self._absolute_max = absolute_max

    async def run(self) -> bool:
        """Execute the polling loop.

        Returns:
            True  — lesson completed.
            False — timed out (stale or absolute).
        """
        start = time.time()
        last_value: float | None = None
        last_change = time.time()

        while (time.time() - start) < self._absolute_max:
            # ── fetch progress ──────────────────────────────────
            try:
                info = await self._progress.get_progress()
            except Exception as e:
                logger.debug(f"Polling get_progress failed: {e}")
                if (time.time() - last_change) > self._stale_seconds:
                    logger.info(f"进度检测持续失败超过 {self._stale_seconds}s, 进入下一节.")
                    await self._progress.cleanup()
                    return False
                await asyncio.sleep(self._poll_interval)
                continue

            if info is None:
                await asyncio.sleep(self._poll_interval)
                continue

            # ── staleness tracking ──────────────────────────────
            cur = info.current
            if cur is not None and cur != last_value:
                if last_value is None:
                    total_str = f"/{info.total:.0f}s" if info.total else ""
                    logger.debug(
                        f"视频进度: {cur:.0f}s{total_str} "
                        f"(paused={info.paused})"
                    )
                last_value = cur
                last_change = time.time()
            elif (time.time() - last_change) > self._stale_seconds:
                logger.info(
                    f"视频进度超过 {self._stale_seconds}s 未变化 "
                    f"(当前 {cur:.0f}s/{info.total or 0:.0f}s), 进入下一节."
                )
                await self._progress.cleanup()
                return False

            # ── completion check ────────────────────────────────
            if await self._progress.is_completed(info):
                logger.info("课程已完成!")
                await asyncio.sleep(3)  # let platform register
                await self._progress.cleanup()
                return True

            # ── stuck hook (platform-specific) ──────────────────
            stuck_for = time.time() - last_change
            if await self._progress.on_stuck(info, stuck_for):
                await self._progress.cleanup()
                return False

            # ── resume if paused ────────────────────────────────
            if info.paused:
                try:
                    await self._progress.resume()
                except Exception:
                    pass

            await asyncio.sleep(self._poll_interval)

        logger.info(f"绝对超时 ({int(self._absolute_max)}s), 进入下一节.")
        await self._progress.cleanup()
        return False


class CatalogParser:
    """Drive catalog discovery using a ``CatalogContract``.

    Replaces the manual ``find_leaf_listitems()`` → filter → parse loop
    with a single call::

        parser = CatalogParser(MyCatalogContract(page))
        lessons = await parser.parse()
    """

    def __init__(self, contract: CatalogContract):
        self._contract = contract

    async def parse(self) -> list[Any]:
        """Return a list of ``Lesson`` objects.

        Calls ``prepare()`` once, then ``get_items()``, then
        ``parse_item()`` for each item, filtering out None results.
        """
        from ..plugin_base import Lesson

        await self._contract.prepare()

        items = await self._contract.get_items()
        lessons: list[Lesson] = []
        for item in items:
            try:
                result = await self._contract.parse_item(item)
            except Exception:
                continue
            if result is None:
                continue
            title, is_completed = result
            lessons.append(
                Lesson(element=item, title=title, is_completed=is_completed)
            )

        completed_count = sum(1 for le in lessons if le.is_completed)
        logger.info(
            f"共发现 {len(lessons)} 个章节, 其中 {completed_count} 个已完成."
        )
        return lessons
