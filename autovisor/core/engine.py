import asyncio
import importlib
import os
import pkgutil
import time

from playwright.async_api import async_playwright, Page, BrowserContext

from .plugin_base import BasePlugin, LoginError
from ..utils.logger import Logger
from ..utils.cookies import load_cookies, save_cookies, clear_cookies, get_cookie_path

ANTI_DETECTION_INIT_JS = """
(function() {
  ['mouseleave', 'mouseout'].forEach(function(evt) {
    document.addEventListener(evt, function(e) { e.stopImmediatePropagation(); e.preventDefault(); }, true);
    window.addEventListener(evt, function(e) { e.stopImmediatePropagation(); e.preventDefault(); }, true);
  });
  Object.defineProperty(document, 'hidden', { get: function() { return false; }, configurable: false });
  Object.defineProperty(document, 'visibilityState', { get: function() { return 'visible'; }, configurable: false });
  document.addEventListener('visibilitychange', function(e) { e.stopImmediatePropagation(); }, true);
  window.addEventListener('blur', function(e) { e.stopImmediatePropagation(); }, true);
  var _ael = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function(type, listener, options) {
    var blocked = ['visibilitychange', 'blur', 'mouseleave', 'mouseout'];
    if (blocked.indexOf(type) >= 0) return;
    return _ael.call(this, type, listener, options);
  };
})();
"""

logger = Logger()


def discover_plugins() -> list[type[BasePlugin]]:
    """Scan autovisor/plugins/ for BasePlugin subclasses and return them."""
    import autovisor.plugins as pkg

    plugins = []
    plugins_path = pkg.__path__

    for _, name, _ in pkgutil.iter_modules(plugins_path):
        module = importlib.import_module(f"autovisor.plugins.{name}")
        for attr_name in dir(module):
            obj = getattr(module, attr_name)
            if (
                isinstance(obj, type)
                and issubclass(obj, BasePlugin)
                and obj is not BasePlugin
                and getattr(obj, "name", "") != ""
            ):
                plugins.append(obj)

    return plugins


def match_plugin(url: str, plugins: list[type[BasePlugin]]) -> type[BasePlugin] | None:
    """Return the first plugin whose match() returns True for the URL."""
    for plugin_cls in plugins:
        try:
            if plugin_cls.match(url):
                return plugin_cls
        except Exception:
            continue
    return None


async def launch_browser(config) -> tuple:
    """Launch a Chromium-based browser via Playwright.

    Returns:
        (playwright, browser, context, page)
    """
    browser_config = config.browser
    channel = browser_config.get("channel", "edge")
    # Map user-friendly names to Playwright channel names
    if channel == "edge":
        channel = "msedge"
    exe_path = browser_config.get("executable_path", "")
    headless = browser_config.get("headless", False)

    p = await async_playwright().start()

    launch_kwargs = {
        "channel": channel,
        "headless": headless,
        "args": [
            "--window-size=1600,900",
            "--window-position=100,100",
        ],
    }
    if exe_path:
        launch_kwargs["executable_path"] = exe_path

    logger.info(f"正在启动 {channel} 浏览器...")
    browser = await p.chromium.launch(**launch_kwargs)
    context = await browser.new_context()
    page = await context.new_page()

    # Inject stealth.js
    stealth_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "res",
        "stealth.min.js",
    )
    try:
        with open(stealth_path, "r", encoding="utf-8") as f:
            js = f.read()
        await page.add_init_script(js)
        logger.debug("stealth.js 注入完成.")
    except FileNotFoundError:
        logger.warn("stealth.min.js 未找到, 跳过反检测注入.")

    # Inject anti-visibility-detection JS (prevents pause-on-leave for chaoxing etc.)
    await page.add_init_script(ANTI_DETECTION_INIT_JS)
    logger.debug("反检测脚本注入完成.")

    page.set_default_timeout(24 * 3600 * 1000)
    logger.debug(f"{channel} 浏览器启动完成.")

    return p, browser, context, page


async def monitor_tasks(tasks: list) -> None:
    """Watch background tasks for exceptions. Logs and continues on failure."""
    checked = set()
    logger.info("任务监控已启动.")
    while any(not t.done() for t in tasks):
        for task in tasks:
            if task.done() and task not in checked:
                checked.add(task)
                exc = task.exception()
                if exc is not None:
                    func_name = getattr(task, "_name", task.get_coro().__qualname__)
                    logger.log_exception(f"后台任务 {func_name} 出现异常.", exc, shift=True)
        await asyncio.sleep(1)
    logger.info("任务监控已退出.", shift=True)


async def run_course(
    page: Page,
    context: BrowserContext,
    plugin_cls: type[BasePlugin],
    plugin_config: dict,
    course_config: dict,
    course_url: str,
) -> None:
    """Run a single course from login through all lessons."""
    plugin = plugin_cls(plugin_config)
    cookie_path = get_cookie_path(plugin.name)

    # --- Login phase ---
    cookies = load_cookies(cookie_path)
    if cookies:
        await context.add_cookies(cookies)
        logger.info(f"已加载 {plugin.name} 的 Cookies")

    await page.goto(plugin.login_url, wait_until="commit")
    await page.wait_for_timeout(1500)

    if cookies and "login" not in page.url:
        logger.info("Cookies 登录状态有效, 跳过登录.")
        logged_in = True
    else:
        try:
            logged_in = await plugin.login(page, context)
        except LoginError as e:
            logger.error(f"登录失败: {e}")
            return

    if not logged_in:
        new_cookies = await context.cookies()
        save_cookies(new_cookies, cookie_path)
        logger.info(f"已保存 {plugin.name} 的登录凭证到: {cookie_path}")

    # --- Navigate to course ---
    logger.info("正在加载播放页...")
    await page.goto(course_url, wait_until="commit")
    await page.wait_for_timeout(1500)

    if "login" in page.url:
        logger.warn("播放页跳转到登录页, Cookies 已失效, 正在重新登录.")
        clear_cookies(cookie_path)
        await page.goto(plugin.login_url, wait_until="commit")
        try:
            await plugin.login(page, context)
        except LoginError as e:
            logger.error(f"重新登录失败: {e}")
            return
        new_cookies = await context.cookies()
        save_cookies(new_cookies, cookie_path)
        await page.goto(course_url, wait_until="commit")
        await page.wait_for_timeout(1500)

    # --- Spawn background tasks ---
    bg_task_defs = plugin.get_background_tasks()
    bg_tasks = []
    for task_fn in bg_task_defs:
        t = asyncio.create_task(task_fn(page))
        bg_tasks.append(t)

    monitor = asyncio.create_task(monitor_tasks(bg_tasks))

    # --- Lesson iteration ---
    lessons = await plugin.get_lessons(page)
    start_time = time.time()
    paused_time = 0.0

    for i, lesson in enumerate(lessons):
        if lesson.is_completed:
            continue

        await lesson.element.click()
        await page.wait_for_timeout(1000)
        logger.info(f"正在学习: {lesson.title}")

        try:
            await plugin.complete_lesson(page, lesson)
        except Exception as e:
            logger.log_exception(f"学习 {lesson.title} 时出错.", e)

        elapsed = (time.time() - start_time - paused_time) / 60
        limit = float(course_config.get("limit_max_time", 0))
        if 0 < limit <= elapsed:
            logger.info(f"当前课程已达时限: {limit} min, 进入下一门课程.")
            break

    # --- Cleanup ---
    for t in bg_tasks:
        t.cancel()
    await asyncio.gather(*bg_tasks, return_exceptions=True)
    await monitor


async def run(config) -> None:
    """Main entry point: discover plugins, iterate course URLs, manage browser."""
    plugins = discover_plugins()
    logger.info(f"已发现 {len(plugins)} 个插件: {[p.name for p in plugins]}")

    if not config.urls:
        logger.error("未检测到有效网址, 请检查配置文件!")
        return

    p, browser, context, page = await launch_browser(config)

    try:
        for course_url in config.urls:
            plugin_cls = match_plugin(course_url, plugins)
            if plugin_cls is None:
                logger.warn(f"未找到处理此 URL 的插件, 跳过: {course_url}")
                continue

            plugin_config = config.plugin_options.get(plugin_cls.name, {})
            logger.info(f"使用插件 '{plugin_cls.name}' 处理: {course_url}")

            await run_course(
                page=page,
                context=context,
                plugin_cls=plugin_cls,
                plugin_config=plugin_config,
                course_config=config.course,
                course_url=course_url,
            )

        logger.info("所有课程已学习完毕!")
    finally:
        await browser.close()
        await p.stop()
