# Behavior modules reference

Autovisor provides reusable behavior classes in `autovisor/core/behaviors/`.
Always use these instead of raw Playwright DOM queries — they handle edge
cases (timeouts, missing elements, nested containers) that you'd otherwise
rediscover the hard way.

## NavigationBehavior (`autovisor.core.behaviors.navigation`)

For finding lessons, checking completion, clicking, and tracking.

### Key methods

| Method | Purpose |
|---|---|
| `find_all(query)` | Return all lesson Locators matching a `LessonQuery` |
| `find_leaves(query, container_selector)` | Like `find_all` but excludes containers that hold nested child items |
| `find_leaf_listitems(item_sel, child_sel, container_sel)` | Find leaf `<li>` elements in nested `<ul>/<li>` catalogs — returns items with NO child `<ul>` |
| `is_completed(item, query)` | Check if a lesson is finished (per the `LessonQuery` strategy) |
| `click_lesson(item)` | Click a lesson element + wait 1s |
| `get_title(item, query)` | Extract lesson title text |
| `get_current_title(query)` | Return title of the currently-active lesson |
| `current_has_changed(title, query)` | Detect if the platform auto-advanced to a different lesson |

### LessonQuery

```python
from autovisor.core.behaviors import LessonQuery, CompletionStrategy

query = LessonQuery(
    item_selector=".chapter-item",       # CSS for lesson elements
    title_selector=".item-name",         # CSS for title (relative to item)
    completion_strategy=CompletionStrategy.PROGRESS_ATTR,
    completion_selector=".el-progress",   # CSS for the indicator
    current_selector=".chapter-item.current",  # currently-playing lesson
    expand_selector=".el-collapse-item__header",  # click to expand sections
)
```

### CompletionStrategy

| Strategy | What it checks |
|---|---|
| `PROGRESS_TEXT` | `text_content() == "100%"` |
| `PROGRESS_ATTR` | `aria-valuenow >= 100` |
| `ICON_EXISTS` | Completion icon is present (count > 0) |
| `ICON_MISSING` | Completion icon is absent (count == 0) |
| `CUSTOM` | Plugin-provided callable `(Locator) -> bool` |

### find_leaf_listitems

The workhorse for chaoxing-style nested catalogs:

```python
leaf_items = await nav.find_leaf_listitems(
    "li",          # item selector
    "ul",          # child-list selector (items with child <ul> are containers)
    container_selector=".catalog_list",  # optional: scope to a container
)
```

An `<li>` that contains a child `<ul>` is a chapter header and is excluded.
Only actual lesson items (leaf nodes) are returned.

### find_leaves

For zhihuishu-style flat catalogs where items can be nested:

```python
leaves = await nav.find_leaves(query, container_selector=".chapter-item")
```

Items that contain another `.chapter-item` inside them are containers and are
excluded.

## VideoBehavior (`autovisor.core.behaviors.video`)

For video playback control.

| Method | Purpose |
|---|---|
| `count()` | Number of `<video>` elements on the page |
| `get_progress_percent()` | Progress via `currentTime / duration * 100` |
| `is_paused()` | Whether the video is paused |
| `disable_pause()` | Override `video.pause = () => {}` |
| `ensure_playing()` | Click play button / call `video.play()` if paused |
| `mute()` | Mute + volume = 0 |
| `set_speed(speed)` | Set `playbackRate` |
| `apply_optimize(speed, mute)` | Mute + set speed in one call |

Use `count() == 0` to detect non-video lessons.

## IframeBehavior (`autovisor.core.behaviors.iframe`)

For pages that nest content in `<iframe>` elements.

| Method | Purpose |
|---|---|
| `inject_anti_detection()` | Inject anti-visibility-detection JS into main page and ALL frames |
| `inject_anti_detection_into_frame(frame_locator)` | Inject into a specific FrameLocator |
| `locate_frame(selector, timeout)` | Return FrameLocator for the first matching iframe, or None |
| `deep_locate(*selectors, timeout)` | Navigate nested iframes: `deep_locate("#iframe", "iframe")` |
| `click_in_frame(frame_locator, selector, timeout)` | Click an element inside a FrameLocator (static helper) |
| `get_text_in_frame(frame_locator, selector, timeout)` | Read text inside a FrameLocator |
| `count_in_frame(frame_locator, selector)` | Count elements inside a FrameLocator |
| `is_task_point_completed(frame_locator, selector, timeout)` | Check if task-point marker shows "已完成" |
| `wait_for_task_point(frame_locator, selector, ...)` | Poll until task point marks completion or timeout |

### FrameLocator chaining pattern

```python
iframe = IframeBehavior(page)

# Single level
f = await iframe.locate_frame("#iframe", timeout=8000)
if f is None:
    # No iframe — probably non-video content
    return

# Double nested (chaoxing pattern)
f = await iframe.locate_frame("#iframe", timeout=8000)
inner = f.frame_locator("iframe").first  # .first avoids strict-mode

# Or use the shorthand:
inner = await iframe.deep_locate("#iframe", "iframe", timeout=8000)
```

## LoginBehavior (`autovisor.core.behaviors.login`)

For login flows.

| Method | Purpose |
|---|---|
| `perform(login_url, ...)` | Full login flow: navigate → fill → wait → detect |
| `submit_form(fields)` | Fill and submit a form |
| `wait_until_hidden(sel)` | Wait for a selector to disappear |
| `is_logged_in()` | Check if currently on a logged-in page |

## PopupHandler (`autovisor.core.behaviors.popups`)

For dismissing dialogs and answering quizzes.

| Method | Purpose |
|---|---|
| `dismiss(selectors)` | Click each selector if visible, then press Escape |
| `answer_quiz(...)` | Auto-answer quiz popups |
| `press_escape()` | Press Escape key |
