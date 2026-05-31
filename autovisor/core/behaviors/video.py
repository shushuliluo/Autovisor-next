"""Reusable video control behaviors.

Plugin authors can instantiate ``VideoBehavior`` to control playback,
track progress, and adjust volume/speed — without writing DOM queries.
"""

import asyncio
from playwright.async_api import Page
from ...utils.logger import Logger

logger = Logger()

# JS snippets used by VideoBehavior (framework-neutral)
_DISABLE_PAUSE_JS = "document.querySelector('video').pause = ()=>{}"
_PLAY_JS = "const v = document.querySelector('video'); if(v) v.play();"
_MUTE_JS = "document.querySelector('video').volume=0;"
_SET_SPEED_JS = "document.querySelector('video').playbackRate={speed};"


class VideoBehavior:
    """Reusable operations on the page's ``<video>`` element."""

    def __init__(self, page: Page):
        self.page = page

    # ------------------------------------------------------------------
    # queries
    # ------------------------------------------------------------------

    async def count(self) -> int:
        """Return the number of ``<video>`` elements on the page."""
        return await self.page.locator("video").count()

    async def get_attr(self, attr: str):
        """Evaluate ``document.querySelector('video').{attr}``."""
        try:
            await self.page.wait_for_selector(
                "video", state="attached", timeout=3000
            )
            return await self.page.evaluate(
                f"document.querySelector('video').{attr}"
            )
        except Exception:
            return None

    async def is_paused(self) -> bool:
        """Return True if the video is currently paused."""
        try:
            return await self.page.evaluate(
                "!!document.querySelector('video')?.paused"
            )
        except Exception:
            return True

    async def get_progress_percent(self) -> str:
        """Return video playback progress as a percent string, e.g. ``"42%"``.

        Uses ``currentTime / duration``.  Returns ``"100%"`` when the video
        has ended (or if no ``<video>`` element exists).
        """
        try:
            duration = await self.page.evaluate(
                "document.querySelector('video')?.duration || 0"
            )
            current = await self.page.evaluate(
                "document.querySelector('video')?.currentTime || 0"
            )
            if duration > 0:
                pct = int(current / duration * 100)
                return f"{min(pct, 100)}%"
            return "0%"
        except Exception:
            return "0%"

    # ------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------

    async def disable_pause(self) -> None:
        """Override ``video.pause`` so the platform cannot pause playback."""
        try:
            await self.page.evaluate(_DISABLE_PAUSE_JS)
        except Exception:
            pass

    async def ensure_playing(self) -> None:
        """Resume the video if it is paused."""
        if await self.is_paused():
            logger.info("检测到视频暂停, 正在尝试播放.")
            try:
                await self.page.evaluate(_PLAY_JS)
            except Exception:
                pass

    async def mute(self) -> None:
        """Set video volume to 0."""
        try:
            await self.page.evaluate(_MUTE_JS)
        except Exception:
            pass

    async def set_speed(self, speed: float) -> None:
        """Set video ``playbackRate`` to *speed* (clamped to 0.5–1.8)."""
        speed = min(max(float(speed), 0.5), 1.8)
        try:
            await self.page.evaluate(
                _SET_SPEED_JS.format(speed=speed)
            )
        except Exception:
            pass

    # ------------------------------------------------------------------
    # compound helpers
    # ------------------------------------------------------------------

    async def apply_optimize(self, speed: float, mute: bool = True) -> None:
        """Convenience: mute + set speed in one call."""
        if mute:
            await self.mute()
        if speed != 1.0:
            await self.set_speed(speed)
