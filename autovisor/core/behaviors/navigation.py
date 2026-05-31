"""Reusable course-navigation DOM helpers.

These are low-level building blocks — they find elements, click them,
and extract text.  They do **not** decide completion or parse catalogs;
that logic lives in ``CatalogContract`` implementations inside plugins.
"""

from playwright.async_api import Page, Locator
from ...utils.logger import Logger

logger = Logger()


class NavigationBehavior:
    """Find, click, and extract text from lesson elements."""

    def __init__(self, page: Page):
        self.page = page

    # ------------------------------------------------------------------
    # discovery
    # ------------------------------------------------------------------

    async def find_leaves(
        self,
        item_selector: str,
        container_selector: str = "",
        expand_selector: str = "",
        expand_attribute: str = "aria-expanded",
        expand_value: str = "true",
    ) -> list[Locator]:
        """Return lesson ``Locator``\\s, excluding containers that hold
        nested child items.

        When *container_selector* is given, any element that *also
        contains* a match for *container_selector* (count > 1, because
        the element itself matches once) is treated as a chapter header
        and excluded.

        If *expand_selector* is given, collapsed sections are expanded
        first so all items are visible.
        """
        # Expand collapsed sections
        if expand_selector:
            headers = await self.page.locator(expand_selector).all()
            for h in headers:
                try:
                    val = await h.get_attribute(expand_attribute)
                    if val != expand_value:
                        await h.click(timeout=500)
                        await self.page.wait_for_timeout(300)
                except Exception:
                    pass

        await self.page.wait_for_selector(item_selector, state="attached")
        all_items = await self.page.locator(item_selector).all()

        if not container_selector:
            return all_items

        leaves: list[Locator] = []
        for item in all_items:
            try:
                nested = await item.locator(container_selector).count()
                if nested <= 1:
                    leaves.append(item)
            except Exception:
                leaves.append(item)
        return leaves

    async def find_leaf_listitems(
        self,
        item_selector: str,
        child_list_selector: str = "ul",
        container_selector: str = "",
    ) -> list[Locator]:
        """Find leaf ``<li>`` items in a nested catalog.

        Items that contain a child ``<ul>`` (or *child_list_selector*)
        are chapter headers and are excluded.  Only actual lesson items
        (leaf nodes) are returned.

        *container_selector* optionally scopes the search to a specific
        container (e.g. the catalog sidebar).
        """
        scope = self.page
        if container_selector:
            scope = self.page.locator(container_selector).first

        all_items = await scope.locator(item_selector).all()
        leaves = []
        for item in all_items:
            has_child_list = await item.locator(child_list_selector).count() > 0
            if not has_child_list:
                leaves.append(item)
        return leaves

    # ------------------------------------------------------------------
    # interaction
    # ------------------------------------------------------------------

    async def click_lesson(self, item: Locator) -> None:
        """Click a lesson element and wait for the page to react."""
        await item.click()
        await self.page.wait_for_timeout(1000)

    # ------------------------------------------------------------------
    # text extraction
    # ------------------------------------------------------------------

    async def get_title(self, item: Locator, title_selector: str = "") -> str:
        """Extract the lesson title from *item*.

        If *title_selector* is empty, ``text_content()`` of the item
        itself is returned.
        """
        if not title_selector:
            try:
                return (await item.text_content() or "").strip()
            except Exception:
                return ""
        try:
            el = item.locator(title_selector).first
            if await el.count() > 0:
                return (await el.text_content() or "").strip()
        except Exception:
            return ""
        return ""
