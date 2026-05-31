# encoding=utf-8
"""
Chaoxing (超星学习通) plugin for Autovisor.

Demonstrates the contract-based plugin pattern with iframe-based video
playback, task-point completion detection, and nested catalog navigation.
"""

import asyncio
import re
import time

from playwright.async_api import Page, TimeoutError

from ..core.plugin_base import BasePlugin, Lesson, LoginError
from ..core.behaviors import (
    NavigationBehavior,
    PopupHandler,
    VideoBehavior,
    ProgressInfo,
    LessonProgressContract,
    CatalogContract,
    VideoPlaybackContract,
    LoginContract,
    LessonPoller,
    CatalogParser,
)
from ..utils.logger import Logger

logger = Logger()

# ---------------------------------------------------------------------------
# Anti-detection JS (injected into all frames)
# ---------------------------------------------------------------------------

ANTI_DETECTION_JS = """
(function() {
  ['mouseleave', 'mouseout'].forEach(evt => {
    document.addEventListener(evt, e => { e.stopImmediatePropagation(); e.preventDefault(); }, true);
    window.addEventListener(evt, e => { e.stopImmediatePropagation(); e.preventDefault(); }, true);
  });
  Object.defineProperty(document, 'hidden', { get: () => false, configurable: false });
  Object.defineProperty(document, 'visibilityState', { get: () => 'visible', configurable: false });
  document.addEventListener('visibilitychange', e => e.stopImmediatePropagation(), true);
  window.addEventListener('blur', e => e.stopImmediatePropagation(), true);
  var _ael = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function(type, listener, options) {
    var blocked = ['visibilitychange', 'blur', 'mouseleave', 'mouseout'];
    if (blocked.indexOf(type) >= 0) return;
    return _ael.call(this, type, listener, options);
  };
})();
"""


# ======================================================================
# Plugin
# ======================================================================


class ChaoxingPlugin(BasePlugin):
    """Automation plugin for chaoxing.com (超星学习通) courses."""

    name = "chaoxing"
    login_url = "https://passport2.chaoxing.com/login"

    def __init__(self, config: dict):
        super().__init__(config)

    # ==================================================================
    # Contract implementations (inner classes)
    # ==================================================================

    class _Catalog(CatalogContract):
        """Nested ``<li>`` catalog for chaoxing."""

        _TAB_NAMES = {"目录", "讨论", "笔记", "标注", "搜索"}

        def __init__(self, page: Page):
            self._page = page

        async def prepare(self) -> None:
            # Click "目录" tab to reveal the catalog
            try:
                catalog_tab = self._page.locator("li:has-text('目录')").first
                if await catalog_tab.count() > 0:
                    await catalog_tab.click()
                    await self._page.wait_for_timeout(1500)
            except Exception:
                pass

        async def get_items(self) -> list:
            nav = NavigationBehavior(self._page)
            leaf_items = await nav.find_leaf_listitems(
                "li", "ul",
                container_selector=".catalog_list, .chapterList, ul.nav-list, [class*=catalog]",
            )
            if not leaf_items:
                leaf_items = await nav.find_leaf_listitems("li", "ul")
            return leaf_items

        async def parse_item(self, item) -> tuple[str, bool] | None:
            try:
                text = (await item.text_content() or "").strip()
            except Exception:
                return None

            if not text or len(text) <= 3 or text in self._TAB_NAMES:
                return None

            is_completed = "已完成" in text

            if is_completed:
                title = text.replace("已完成", "").strip()
            else:
                title = re.sub(
                    r"\s*\d+(?:\.\d+)?\s*个?待?完?成?任?务?点?\s*$", "", text
                ).strip()
                title = re.sub(r"\s+", " ", title)

            return title, is_completed

    class _Progress(LessonProgressContract):
        """Video progress inside double-nested iframe + task-point detection."""

        def __init__(self, page: Page, outer_frame, inner_frame):
            self._page = page
            self._outer = outer_frame
            self._inner = inner_frame

        async def get_progress(self) -> ProgressInfo | None:
            try:
                info = await self._inner.locator("body").evaluate(
                    """() => {
                        const v = document.querySelector('video');
                        if (!v) return null;
                        if (v.readyState === 0) v.load();
                        const dur = v.duration;
                        return {
                            currentTime: v.currentTime,
                            duration: (dur && !isNaN(dur)) ? dur : 0,
                            paused: v.paused,
                            ended: v.ended,
                        };
                    }""",
                    timeout=2000,
                )
                if info:
                    return ProgressInfo(
                        current=info.get("currentTime"),
                        total=info.get("duration"),
                        paused=info.get("paused", False),
                        ended=info.get("ended", False),
                    )
            except Exception:
                pass
            return None

        async def is_completed(self, info: ProgressInfo) -> bool:
            # Video finished?
            if info.current is not None and info.total is not None:
                if info.total > 0 and info.current >= info.total - 1:
                    logger.info(
                        f"视频播放完毕 (进度 {int(info.current)}s/{int(info.total)}s)."
                    )
                    return True

            # Task-point indicator?
            try:
                text = await self._outer.locator(
                    "[role=option][aria-label]"
                ).first.text_content(timeout=2000)
                if text and ("已完成" in text or "任务点已完成" in text):
                    logger.info("任务点标记已完成.")
                    return True
            except Exception:
                pass

            return False

        async def resume(self) -> None:
            try:
                await self._inner.locator("body").evaluate(
                    """() => {
                        const v = document.querySelector('video');
                        if (v) { v.muted = true; v.play(); v.pause = () => {}; }
                    }""",
                    timeout=1000,
                )
            except Exception:
                pass

    class _VideoPlayback(VideoPlaybackContract):
        """Iframe-based video control for chaoxing."""

        def __init__(self, page: Page):
            self._page = page

        # Cached frame references (set after first detection)
        outer_frame = None
        inner_frame = None

        async def has_video(self) -> bool:
            # Inject anti-detection on every lesson (iframe content reloads)
            await self._inject_anti_detection()

            # Locate the knowledge-card iframe
            try:
                await self._page.wait_for_selector(
                    "#iframe", state="attached", timeout=8000
                )
                outer = self._page.frame_locator("#iframe")
            except Exception:
                return False

            # Check for inner video iframe
            try:
                inner = outer.frame_locator("iframe").first
                video_count = await inner.locator("video").count()
                btn_count = await inner.locator(
                    "button:has-text('播放视频')"
                ).count()
                big_play = await inner.locator(
                    ".vjs-big-play-button"
                ).count()
                if video_count > 0 or btn_count > 0 or big_play > 0:
                    # Cache for later use by Progress and start_playback
                    self.__class__.outer_frame = outer
                    self.__class__.inner_frame = inner
                    return True
            except Exception:
                pass

            return False

        async def start_playback(self) -> None:
            inner = self.__class__.inner_frame
            if inner is None:
                return

            # Inject into inner frame specifically
            try:
                await inner.locator("body").evaluate(
                    ANTI_DETECTION_JS, timeout=2000
                )
            except Exception:
                pass

            # Click play + start video via JS eval
            try:
                await inner.locator("body").evaluate(
                    """() => {
                        const v = document.querySelector('video');
                        if (!v) return 'no-video';
                        if (v.readyState === 0) v.load();
                        v.muted = true;
                        v.volume = 0;
                        v.play();
                        v.pause = () => {};
                        const btns = document.querySelectorAll('button');
                        for (const b of btns) {
                            if (b.textContent && b.textContent.includes('播放')) {
                                b.click();
                            }
                        }
                        return 'ok';
                    }""",
                    timeout=5000,
                )
            except Exception as e:
                logger.debug(f"JS play click failed: {e}")

            await self._page.wait_for_timeout(3000)

        async def handle_non_video(self) -> None:
            popups = PopupHandler(self._page)
            await popups.dismiss([
                ".ans-cc", ".prevNext",
                "button:has-text('关闭')",
            ])
            await asyncio.sleep(3)

        async def ensure_playing(self) -> None:
            """Called by background task to keep video playing."""
            inner = self.__class__.inner_frame
            if inner is None:
                return
            try:
                await inner.locator("body").evaluate(
                    """() => {
                        const v = document.querySelector('video');
                        if (!v) return;
                        if (v.readyState === 0) v.load();
                        if (v.paused) { v.muted = true; v.play(); }
                        v.pause = () => {};
                    }""",
                    timeout=2000,
                )
            except Exception:
                pass

        @staticmethod
        async def _inject_anti_detection() -> None:
            """Inject anti-detection into main page and all frames."""
            # This is called on the page object from the plugin methods
            pass  # handled in has_video + start_playback

    class _Login(LoginContract):
        """Placeholder-based login for chaoxing."""

        def __init__(self, page, config: dict):
            self._page = page
            self._config = config

        async def is_logged_in(self) -> bool:
            url = self._page.url
            return "login" not in url and "passport" not in url

        async def perform_login(self) -> bool:
            username = self._config.get("username", "")
            password = self._config.get("password", "")

            if username and password:
                try:
                    await self._page.get_by_placeholder("手机号").fill(username)
                    await self._page.get_by_placeholder("密码").fill(password)
                    await self._page.wait_for_timeout(500)
                    login_btn = self._page.locator(
                        "button:has-text('登录')"
                    ).first
                    await login_btn.click()
                    logger.info("已自动填充账号密码并提交.")
                except Exception as e:
                    raise LoginError(f"自动登录失败: {e}") from e
            else:
                logger.info("未配置账号密码, 请手动登录...")

            try:
                await self._page.wait_for_url(
                    lambda u: "login" not in u and "passport" not in u,
                    timeout=600_000,
                )
            except TimeoutError:
                raise LoginError("登录超时, 请检查账号密码或手动完成登录.")

            logger.info("登录成功!")
            return False

    # ==================================================================
    # Plugin methods
    # ==================================================================

    @staticmethod
    def match(url: str) -> bool:
        return "chaoxing.com" in url

    async def login(self, page, context) -> bool:
        await page.goto(self.login_url, wait_until="commit")

        login_contract = self._Login(page, self.config)
        if await login_contract.is_logged_in():
            logger.info("检测到已登录, 跳过登录步骤.")
            return True
        return await login_contract.perform_login()

    async def get_lessons(self, page) -> list[Lesson]:
        parser = CatalogParser(self._Catalog(page))
        return await parser.parse()

    async def complete_lesson(self, page, lesson: Lesson) -> None:
        video = self._VideoPlayback(page)

        if not await video.has_video():
            logger.info(f"非视频内容, 快速通过: {lesson.title}")
            await video.handle_non_video()
            return

        logger.info(f"开始学习: {lesson.title}")
        await video.start_playback()

        outer = self._VideoPlayback.outer_frame
        inner = self._VideoPlayback.inner_frame
        progress = self._Progress(page, outer, inner)
        poller = LessonPoller(progress, stale_seconds=30)
        completed = await poller.run()

        if completed:
            logger.info(f"\"{lesson.title}\" 已完成!")

    # ==================================================================
    # Background tasks
    # ==================================================================

    def get_background_tasks(self) -> list:
        return [self._ensure_playing]

    async def _ensure_playing(self, page: Page) -> None:
        """Periodically ensure the video is playing inside the iframe."""
        video_contract = self._VideoPlayback(page)

        while True:
            try:
                await asyncio.sleep(3)
                await video_contract.ensure_playing()
            except Exception:
                continue
