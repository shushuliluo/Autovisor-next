# encoding=utf-8
"""
Zhihuishu (智慧树) plugin for Autovisor.

Demonstrates the contract-based plugin pattern:
1. Inner classes implement ``LessonProgressContract``, ``CatalogContract``,
   ``VideoPlaybackContract``, and ``LoginContract``.
2. Plugin methods delegate to ``LessonPoller`` and ``CatalogParser``
   template methods.
"""

import asyncio
import random
import time

from playwright.async_api import Page, TimeoutError
from playwright._impl._errors import TargetClosedError

from ..core.plugin_base import BasePlugin, Lesson, LoginError
from ..core.behaviors import (
    VideoBehavior,
    NavigationBehavior,
    PopupHandler,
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
# Legacy JS snippets (used by background tasks for non-wisdom-mooc variants)
# ---------------------------------------------------------------------------

REMOVE_PAUSE_JS = "document.querySelector('video').pause = ()=>{}"
PLAY_VIDEO_JS = "const video = document.querySelector('video');video.play();"
VOLUME_NONE_JS = "document.querySelector('video').volume=0;"
SET_VOLUME_ICON_JS = 'document.querySelector(".volumeBox").classList.add("volumeNone")'
RESET_CURTIME_JS = "document.querySelector('video').currentTime=0;"
CLOSE_QUES_JS = (
    "document.dispatchEvent(new KeyboardEvent('keydown', "
    "{bubbles: true, keyCode: 27 }));"
)
POPUP_CLOSE_JS = (
    "document.getElementsByClassName('iconfont iconguanbi')[0].click();"
)
NIGHT_MODE_JS = (
    "document.getElementsByClassName('Patternbtn-div')[0].click()"
)
REVISE_SPEED_JS = "document.querySelector('video').playbackRate={speed};"
REVISE_SPEED_NAME_JS = (
    'document.querySelector(".speedBox span").innerText = "X {speed}";'
)


def _is_expected_polling_error(exc: Exception) -> bool:
    """Return True for errors that are expected during DOM polling loops."""
    if isinstance(exc, TimeoutError):
        return True
    message = str(exc)
    expected_signals = [
        "waiting for locator",
        "waiting for selector",
        "ElementHandle.press",
        "No node found for selector",
        "Execution context was destroyed",
    ]
    return any(signal in message for signal in expected_signals)


# ======================================================================
# Plugin
# ======================================================================


class ZhihuishuPlugin(BasePlugin):
    """Automation plugin for zhihuishu.com (智慧树) courses."""

    name = "zhihuishu"
    login_url = "https://passport.zhihuishu.com/login"

    def __init__(self, config: dict):
        super().__init__(config)
        self._review_mode = False

    # ==================================================================
    # Contract implementations (inner classes)
    # ==================================================================

    class _Catalog(CatalogContract):
        """Catalog discovery across all 4 zhihuishu page variants."""

        def __init__(self, page: Page, plugin: "ZhihuishuPlugin"):
            self._page = page
            self._plugin = plugin

        @property
        def _is_wisdom_mooc(self) -> bool:
            return "wisdom-mooc.zhihuishu.com" in self._page.url

        @property
        def _is_hike(self) -> bool:
            return "hike.zhihuishu.com" in self._page.url

        @property
        def _is_new_version(self) -> bool:
            return "fusioncourseh5" in self._page.url

        async def prepare(self) -> None:
            # Close initial popups, remove AI clutter, enable night mode
            try:
                try:
                    await self._page.wait_for_selector(".studytime-div", timeout=2000)
                    await self._page.evaluate(POPUP_CLOSE_JS)
                except TimeoutError:
                    pass

                if not self._is_new_version and not self._is_hike:
                    hour = time.localtime().tm_hour
                    if hour >= 18 or hour < 7:
                        try:
                            btn = self._page.locator(".Patternbtn-div").first
                            await btn.evaluate("el => el.click()", timeout=1500)
                        except Exception:
                            pass
                    for selector in (".exploreTip", ".ai-helper-Index2", ".aiMsg.once"):
                        try:
                            el = self._page.locator(selector).first
                            await el.evaluate("el => el.remove()", timeout=1500)
                        except Exception:
                            pass

                logger.info("页面优化完成!")
            except TargetClosedError:
                pass
            except Exception as e:
                logger.log_exception("页面优化失败.", e)

        async def get_items(self) -> list:
            nav = NavigationBehavior(self._page)

            if self._is_wisdom_mooc:
                return await nav.find_leaves(
                    item_selector=".chapter-item",
                    container_selector=".chapter-item",
                    expand_selector=".el-collapse-item__header",
                )

            # Legacy variants
            if self._is_hike:
                item_sel = ".file-item"
            else:
                item_sel = ".clearfix.video"

            await self._page.wait_for_selector(item_sel, state="attached")
            return await self._page.locator(item_sel).all()

        async def parse_item(self, item) -> tuple[str, bool] | None:
            nav = NavigationBehavior(self._page)

            if self._is_wisdom_mooc:
                return await self._parse_wisdom_mooc(nav, item)

            return await self._parse_legacy(nav, item)

        async def _parse_wisdom_mooc(self, nav, item) -> tuple[str, bool] | None:
            has_progress = await item.locator(".el-progress").count() > 0

            if has_progress:
                try:
                    el = item.locator(".el-progress").first
                    val = await el.get_attribute("aria-valuenow", timeout=1000)
                    is_completed = val is not None and int(val) >= 100
                except Exception:
                    is_completed = False
            else:
                is_completed = await item.locator(".finish-icon").count() > 0

            title = await nav.get_title(item, ".item-name")
            num = ""
            try:
                num_el = item.locator(".item-num").first
                if await num_el.count() > 0:
                    num = (await num_el.text_content()).strip()
            except Exception:
                pass
            title = f"{num} {title}".strip() if num else title

            return title, is_completed

        async def _parse_legacy(self, nav, item) -> tuple[str, bool] | None:
            if self._is_hike:
                is_completed = await item.locator(".icon-finish").count() > 0
            elif self._is_new_version:
                try:
                    el = item.locator(".progress-num").first
                    if await el.count() > 0:
                        text = await el.text_content()
                        is_completed = text.strip() == "100%"
                    else:
                        is_completed = False
                except Exception:
                    is_completed = False
            else:
                is_completed = await item.locator(".time_icofinish").count() > 0

            return "", is_completed  # title filled when clicked

    class _Progress(LessonProgressContract):
        """Progress detection across all zhihuishu variants."""

        def __init__(self, page: Page, plugin: "ZhihuishuPlugin", lesson_title: str):
            self._page = page
            self._plugin = plugin
            self._lesson_title = lesson_title
            self._stuck_counter = 0
            self._last_progress = -1

        @property
        def _is_wisdom_mooc(self) -> bool:
            return "wisdom-mooc.zhihuishu.com" in self._page.url

        async def get_progress(self) -> ProgressInfo | None:
            video = VideoBehavior(self._page)
            if self._is_wisdom_mooc:
                pct = await video.get_progress_percent()
                try:
                    cur = float(pct)
                except (ValueError, TypeError):
                    cur = 0.0
                return ProgressInfo(current=cur, total=100.0)

            # Legacy: percent string from DOM
            cur_str = await self._get_legacy_progress()
            try:
                cur = float(cur_str.replace("%", ""))
            except (ValueError, AttributeError):
                cur = 0.0
            return ProgressInfo(current=cur, total=100.0)

        async def is_completed(self, info: ProgressInfo) -> bool:
            if info.current is not None and info.total is not None:
                if info.current >= info.total:
                    logger.info(f"\"{self._lesson_title}\" 已完成!")
                    return True

            # Wisdom-mooc: also check auto-advance
            if self._is_wisdom_mooc:
                try:
                    current_el = self._page.locator(".chapter-item.current").first
                    if await current_el.count() > 0:
                        title_el = current_el.locator(".item-name").first
                        if await title_el.count() > 0:
                            new_title = (await title_el.text_content() or "").strip()
                            short = self._lesson_title.split(" ", 1)[-1] if " " in self._lesson_title else self._lesson_title
                            if new_title != short:
                                logger.info(f"平台自动跳转到下一节: {new_title}, 完成当前课程.")
                                return True
                except Exception:
                    pass

            return False

        async def on_stuck(self, info: ProgressInfo, stuck_seconds: float) -> bool:
            # Legacy stuck detection: click video to resume
            try:
                cp = int(info.current) if info.current else -1
                if cp == self._last_progress:
                    self._stuck_counter += 1
                else:
                    self._stuck_counter = 0
                    self._last_progress = cp
                if self._stuck_counter > 120:  # ~60s at 0.5s poll
                    await VideoBehavior(self._page).ensure_playing()
                    self._stuck_counter = 0
            except (ValueError, TypeError):
                pass
            return False

        async def _get_legacy_progress(self) -> str:
            page = self._page
            is_hike = "hike.zhihuishu.com" in page.url
            is_new = "fusioncourseh5" in page.url

            # Move mouse to video area (keeps progress updating)
            try:
                await page.wait_for_selector(".videoArea", state="attached", timeout=5000)
                elem = page.locator(".videoArea")
                await elem.hover(timeout=4000)
                pos = await elem.bounding_box()
                if pos:
                    target_x = pos["x"] + random.uniform(-10, 10)
                    target_y = pos["y"] + random.uniform(-10, 10)
                    await page.mouse.move(target_x, target_y)
            except TimeoutError:
                pass

            if is_hike:
                cur_play = await page.query_selector(".file-item.active")
                if not cur_play:
                    return "100%"
                progress = await cur_play.query_selector(".rate")
            else:
                cur_play = await page.query_selector(".current_play")
                if not cur_play:
                    return "100%"
                progress = await cur_play.query_selector(".progress-num")

            if progress:
                return await progress.text_content() or "0%"

            # Fallback: check completion icons
            if not is_hike:
                if is_new:
                    pe = await cur_play.query_selector(".progress-num")
                    if pe and await pe.text_content() == "100%":
                        return "100%"
                else:
                    if await cur_play.query_selector(".time_icofinish"):
                        return "100%"
            else:
                if await cur_play.query_selector(".icon-finish"):
                    return "100%"

            return "0%"

    class _VideoPlayback(VideoPlaybackContract):
        """Video control for zhihuishu."""

        def __init__(self, page: Page, config: dict):
            self._page = page
            self._config = config

        async def has_video(self) -> bool:
            return await VideoBehavior(self._page).count() > 0

        async def start_playback(self) -> None:
            video = VideoBehavior(self._page)
            await video.disable_pause()
            speed = float(self._config.get("limit_speed", 1.0))
            await video.apply_optimize(speed=speed, mute=True)
            await self._page.wait_for_timeout(2000)

        async def handle_non_video(self) -> None:
            popups = PopupHandler(self._page)
            await popups.dismiss([
                ".el-dialog__close", ".el-message-box__close",
                "button:has-text('确定')", "button:has-text('关闭')",
                "button:has-text('继续')", ".el-button--primary",
            ])
            await asyncio.sleep(3.5)

    class _Login(LoginContract):
        """Login for zhihuishu."""

        def __init__(self, page, login_url: str, config: dict):
            self._page = page
            self._login_url = login_url
            self._config = config

        async def is_logged_in(self) -> bool:
            return "login" not in self._page.url

        async def perform_login(self) -> bool:
            username = self._config.get("username", "")
            password = self._config.get("password", "")

            if username and password:
                await self._page.fill("#lUsername", username)
                await self._page.fill("#lPassword", password)
                await self._page.locator(".wall-sub-btn").click()
                logger.info("已自动填充账号密码并提交.")
            else:
                logger.info("未配置账号密码, 请手动登录...")
                logger.info("正在等待登录完成...")

            try:
                await self._page.wait_for_url(
                    lambda u: "login" not in u,
                    timeout=600_000,
                )
            except TimeoutError:
                raise LoginError("登录超时, 请检查账号密码或手动完成登录.")

            logger.info("登录成功!")
            return False  # performed fresh login

    # ==================================================================
    # Plugin methods
    # ==================================================================

    @staticmethod
    def match(url: str) -> bool:
        return "zhihuishu.com" in url

    async def login(self, page, context) -> bool:
        await page.goto(self.login_url, wait_until="commit")

        login_contract = self._Login(page, self.login_url, self.config)
        if await login_contract.is_logged_in():
            logger.info("已登录, 跳过登录步骤.")
            return True
        return await login_contract.perform_login()

    async def get_lessons(self, page) -> list[Lesson]:
        parser = CatalogParser(self._Catalog(page, self))
        lessons = await parser.parse()

        # Review mode: if all lessons are completed, re-activate them
        unfinished = [le for le in lessons if not le.is_completed]
        if not unfinished and lessons:
            logger.info("未发现待学课程, 进入复习模式.")
            self._review_mode = True
            for le in lessons:
                le.is_completed = False

        return lessons

    async def complete_lesson(self, page, lesson: Lesson) -> None:
        video = self._VideoPlayback(page, self.config)

        if not await video.has_video():
            logger.info(f"非视频内容, 快速通过: {lesson.title}")
            await video.handle_non_video()
            return

        await video.start_playback()

        # Fill title for legacy variants (title was empty in Lesson)
        if not lesson.title:
            nav = NavigationBehavior(page)
            current = page.locator(".current_play").first
            if await current.count() > 0:
                try:
                    order = current.locator("#lessonOrder").first
                    if await order.count() > 0:
                        lesson.title = (await order.text_content() or "").strip()
                except Exception:
                    pass

        # Review mode: reset video and let it play through
        if self._review_mode:
            video_bh = VideoBehavior(page)
            duration = await video_bh.get_attr("duration")
            if duration is not None and duration > 0:
                try:
                    await page.evaluate(RESET_CURTIME_JS)
                except TargetClosedError:
                    return
                while True:
                    cur = await video_bh.get_attr("currentTime")
                    if cur is None or cur >= duration:
                        break
                    await asyncio.sleep(0.5)
                return

        progress = self._Progress(page, self, lesson.title)
        poller = LessonPoller(
            progress,
            poll_interval=0.5,  # zhihuishu polls faster
            stale_seconds=30,
        )
        await poller.run()

    # ==================================================================
    # Background tasks
    # ==================================================================

    def get_background_tasks(self) -> list:
        return [
            self._video_optimize,
            self._play_video,
            self._skip_questions,
        ]

    async def _video_optimize(self, page: Page) -> None:
        """Periodically adjust volume and playback speed."""
        video = VideoBehavior(page)
        limit_speed = float(self.config.get("limit_speed", 1.0))

        while True:
            try:
                await asyncio.sleep(2)
                if await video.count() == 0:
                    continue

                vol = await video.get_attr("volume")
                if vol is not None and vol != 0:
                    await page.evaluate(VOLUME_NONE_JS)
                    await page.evaluate(SET_VOLUME_ICON_JS)

                rate = await video.get_attr("playbackRate")
                if rate is not None and rate != limit_speed:
                    await page.evaluate(REVISE_SPEED_JS.format(speed=limit_speed))
                    await page.evaluate(REVISE_SPEED_NAME_JS.format(speed=limit_speed))
            except TargetClosedError:
                return
            except Exception as e:
                if _is_expected_polling_error(e):
                    logger.debug(f"视频调节模块轮询未命中: {logger.summarize_exception(e)}")
                else:
                    logger.log_exception("视频调节模块执行失败.", e)

    async def _play_video(self, page: Page) -> None:
        """Ensure the video keeps playing."""
        video = VideoBehavior(page)
        while True:
            try:
                await asyncio.sleep(2)
                if await video.count() > 0:
                    await video.ensure_playing()
            except TargetClosedError:
                return
            except Exception as e:
                if _is_expected_polling_error(e):
                    logger.debug(f"视频播放模块轮询未命中: {logger.summarize_exception(e)}")
                else:
                    logger.log_exception("视频播放模块执行失败.", e)

    async def _skip_questions(self, page: Page) -> None:
        """Watch for and auto-answer pop-up quizzes (zhihuishu-specific)."""
        popups = PopupHandler(page)

        while True:
            try:
                if "hike.zhihuishu.com" in page.url:
                    logger.warn("当前课程为新版本, 不支持自动答题.", shift=True)
                    return
                await asyncio.sleep(2)

                answered = await self._answer_quiz(page)
                if not answered and "wisdom-mooc.zhihuishu.com" in page.url:
                    await popups.dismiss([".el-dialog__close", ".btn-close"])

            except TargetClosedError:
                return
            except Exception as e:
                if _is_expected_polling_error(e):
                    logger.debug(f"答题模块轮询未命中: {logger.summarize_exception(e)}")
                else:
                    logger.log_exception("答题模块执行失败.", e)
                await popups.dismiss([
                    ".el-dialog__close", ".el-message-box__headerbtn",
                ])
                await popups.press_escape()

    @staticmethod
    async def _answer_quiz(page: Page) -> bool:
        """Auto-answer a pop-up quiz. Returns True if answered."""
        try:
            wrapper = await page.wait_for_selector(
                ".el-scrollbar__view", state="attached", timeout=1000
            )
        except TimeoutError:
            return False

        questions = await wrapper.query_selector_all(".number")
        if questions:
            logger.debug(f"检测到 {len(questions)} 道题目.")

        for q in questions:
            try:
                await q.click(timeout=500)
            except Exception:
                continue
            if await page.query_selector(".answer"):
                continue
            choices = await page.query_selector_all(".topic-item")
            for each in choices[:2]:
                try:
                    await each.click(timeout=500)
                    await page.wait_for_timeout(100)
                except Exception:
                    pass

        try:
            await page.press(".el-dialog", "Escape", timeout=1000)
        except Exception:
            pass

        return True
