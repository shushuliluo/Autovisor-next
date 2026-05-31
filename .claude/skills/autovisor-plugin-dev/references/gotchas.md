# Gotchas — Common pitfalls and their solutions

Every item here was encountered and fixed during real plugin development.
Read this before writing any `complete_lesson` method.

## Video / playback

### `video.duration` is NaN or null

**Symptom:** Progress polling runs but never detects completion.  Debug logs
show `duration: 0` or no progress lines at all.

**Cause:** The video source is lazy-loaded by video.js or a custom player.
The `<video>` element has `readyState === 0` (HAVE_NOTHING) and `duration`
returns NaN.  The condition `duration > 0` is always false, so progress
detection is skipped.

**Fix:** Call `video.load()` before `video.play()`:
```javascript
const v = document.querySelector('video');
if (v.readyState === 0) v.load();  // force metadata load
```

Also in the progress-polling JS, re-check `readyState` and call `load()` again
if needed.  Normalize duration: `(dur && !isNaN(dur)) ? dur : 0`.

### Strict-mode violation: locator("iframe") resolves to N elements

**Symptom:** `Locator.evaluate: Error: strict mode violation: locator("iframe")
resolved to 7 elements`.

**Cause:** The page has many iframes (`#ueditor_0`, `#reportFrame`,
`#popFrameId`, etc.).  `page.frame_locator("iframe")` matches ALL of them, and
chained `.locator("body").evaluate()` fails because Playwright's strict mode
requires a single element.

**Fix:**
1. Use a specific selector for the outermost iframe: `"#iframe"`, not `"iframe"`.
2. Chain `.first` on inner FrameLocators:
   ```python
   outer = await iframe.locate_frame("#iframe", timeout=8000)
   inner = outer.frame_locator("iframe").first
   ```
3. In background tasks, use the same pattern:
   ```python
   inner_frame = await iframe.deep_locate("#iframe", "iframe", timeout=3000)
   await iframe.click_in_frame(inner_frame.first, ".vjs-big-play-button")
   ```

### Playwright click() doesn't work through double-nested iframes

**Symptom:** `click()` on a play button inside nested iframes silently does
nothing — no error, but the video doesn't start.

**Cause:** Playwright's click targeting can fail through multiple iframe
boundaries, especially when the inner iframe uses a custom video player.

**Fix:** Use `evaluate()` to click buttons and control the video directly:
```javascript
const btns = document.querySelectorAll('button');
for (const b of btns) {
  if (b.textContent && b.textContent.includes('播放')) b.click();
}
const v = document.querySelector('video');
if (v) {
  v.muted = true;
  v.play();
  v.pause = () => {};  // block platform from pausing
}
```

### Video pauses after a few seconds (mouse-leave detection)

**Symptom:** Video plays briefly then pauses.  Console shows `mouseleave` or
`visibilitychange` event handlers firing.

**Cause:** The platform detects when the mouse leaves the video area or the
tab loses focus, and pauses the video.

**Fix:** The engine injects `ANTI_DETECTION_INIT_JS` via `page.add_init_script()`
which blocks `visibilitychange`, `blur`, `mouseleave`, `mouseout` at the
EventTarget level.  However, iframe content reloads per-lesson, so also call
`iframe.inject_anti_detection()` and `inject_anti_detection_into_frame()`
inside `complete_lesson()`.

## Catalog / lesson discovery

### Tab navigation items are mistaken for lessons

**Symptom:** The lesson list includes "目录", "讨论", "笔记" entries.

**Cause:** `find_leaf_listitems("li", "ul")` finds all leaf `<li>` elements,
including tab navigation.

**Fix:**
1. Use `container_selector` to scope to the catalog panel:
   `container_selector=".catalog_list, .chapterList"`
2. Filter by text: skip items whose text is a known tab name or ≤ 3 characters.
3. Fall back to full-page search only if the scoped search returns nothing.

### find_leaf_listitems returns empty list

**Symptom:** `共发现 0 个章节`.

**Cause:** The `container_selector` is too narrow or the DOM uses different
class names.

**Fix:** Always have a fallback without `container_selector`.  Also try
clicking the "目录" tab first (the catalog panel may not be visible by default):
```python
catalog_tab = page.locator("li:has-text('目录')").first
if await catalog_tab.count() > 0:
    await catalog_tab.click()
    await page.wait_for_timeout(1500)
```

## Page / element lifecycle

### Lesson element is stale after page navigation

**Symptom:** `Locator.click: Target page, context or browser has been closed`
when clicking a lesson element.

**Cause:** The lesson Locators were collected on page A, but the page
navigated or the iframe reloaded, invalidating the references.

**Fix:** The engine calls `get_lessons()` once before the lesson loop, and
each lesson's `.element` is a Playwright Locator.  These should auto-re-query.
If they still go stale, re-run `get_lessons()` inside the loop.

### self.page does not exist

**Symptom:** `AttributeError: 'ChaoxingPlugin' object has no attribute 'page'`.

**Cause:** Plugins don't have a `self.page` attribute — the page is passed as
a parameter to every method.

**Fix:** Always use the `page` parameter, never `self.page`.
If a helper needs page, pass it explicitly.

## Code-level issues

### NameError: name 'time' is not defined

**Symptom:** Crash in polling loop when calling `time.time()`.

**Cause:** Forgot `import time` at the top of the plugin file.

**Fix:** Always add `import time` when writing polling loops.  Also add
`import asyncio` and `import re` as needed.

### Progress polling succeeds but lesson always times out

**Symptom:** Debug shows `视频进度: 200s/951s (paused=False)` every 2s, but
after 120s the lesson times out.

**Cause:** The fixed `max_wait_seconds` (default 120) is shorter than the
remaining video duration.  A 16-minute video with 12 minutes remaining won't
finish in 2 minutes.

**Fix:** Dynamically extend the timeout on the first successful duration read:
```python
if not dynamic_timeout_set and dur > 0:
    remaining = dur - cur
    needed = remaining + 30  # 30s grace period
    if needed > max_wait:
        max_wait = needed
    dynamic_timeout_set = True
```

### Task-point indicator is not a standard HTML element

**Symptom:** `is_task_point_completed(frame_locator, "option")` never finds
the completion marker.

**Cause:** The indicator isn't an `<option>` element.  On chaoxing it's
`<div role="option" aria-label="任务点已完成">`.

**Fix:** Use the correct selector for the platform:
```python
await iframe.is_task_point_completed(
    outer_frame, "[role=option][aria-label]", timeout=2000
)
```

If `IframeBehavior.is_task_point_completed()` doesn't support the needed
selector, write a custom JS eval that reads the element's `aria-label` or
text content directly.

## Iframe / frame handling

### FrameLocator operations hang forever

**Symptom:** `complete_lesson` hangs, no timeout, no error.

**Cause:** `FrameLocator.text_content()` and similar operations have no
default timeout in some Playwright versions — they wait indefinitely.

**Fix:** Always pass an explicit `timeout` parameter to FrameLocator
operations:
```python
await frame_locator.locator(selector).text_content(timeout=3000)
await frame_locator.locator(selector).wait_for(state="visible", timeout=3000)
```

### Can't access iframe content via contentDocument

**Symptom:** In Chrome DevTools `evaluate_script`, `iframe.contentDocument`
returns null or throws.

**Cause:** Cross-origin iframes block direct JS access.  Playwright handles
this transparently via CDP, but `evaluate_script` in DevTools runs in the
page context and is subject to same-origin policy.

**Workaround:** For DevTools analysis, check if the iframe src is same-origin.
If cross-origin, you can still access it through Playwright's `FrameLocator`
in the actual plugin code — just not through `evaluate_script`.

## Configuration

### Channel "edge" causes Playwright error

**Symptom:** `Unsupported chromium channel 'edge'`.

**Cause:** Playwright expects `"msedge"`, not `"edge"`.

**Fix:** The engine already maps `"edge"` → `"msedge"` in
`engine.py:launch_browser()`.  Just use `"edge"` in config.toml.
