"""Reusable popup and dialog dismissal."""

from playwright.async_api import Page
from ...utils.logger import Logger

logger = Logger()


class PopupHandler:
    """Dismiss dialogs, close notifications, press Escape."""

    def __init__(self, page: Page):
        self.page = page

    async def dismiss(self, selectors: list[str]) -> None:
        """Try to close popups matching each CSS selector.

        Only clicks visible elements.  Failures are silently ignored —
        the selectors are best-effort.
        """
        for sel in selectors:
            try:
                el = self.page.locator(sel).first
                if await el.count() > 0 and await el.is_visible():
                    await el.click(timeout=500)
                    await self.page.wait_for_timeout(500)
            except Exception:
                pass

    async def press_escape(self) -> None:
        """Send an Escape key to the page."""
        try:
            await self.page.keyboard.press("Escape", timeout=500)
        except Exception:
            pass
