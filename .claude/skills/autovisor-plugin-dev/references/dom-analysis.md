# DOM analysis workflow with Chrome DevTools MCP

Use the `chrome-devtools-mcp` MCP server for all DOM reconnaissance.  Never
guess at page structure — inspect it live.

## Step 1: Navigate and wait

```
navigate_page → target course URL
wait_for → ["课程", "目录", "章节"] (or any text likely on the course page)
take_snapshot → get the a11y tree with element uids
```

If redirected to login, tell the user to log in manually in the browser window.

## Step 2: Map the catalog

```javascript
// Count and dump catalog items
() => {
  const items = document.querySelectorAll('li');  // or '.chapter-item' etc.
  return Array.from(items).slice(0, 60).map(el => ({
    text: (el.textContent || '').trim().substring(0, 80),
    hasChildUl: el.querySelectorAll('ul').length > 0,
    className: el.className,
  }));
}
```

Look for:
- Nested `<ul>` inside `<li>` (chapter headers vs. actual lessons)
- Completion markers in text ("已完成") or icons (".finish-icon")
- Task-point numbers ("1个待完成任务点")

## Step 3: Map the iframe chain (for video lessons)

```javascript
() => {
  const result = { mainIframes: [] };
  document.querySelectorAll('iframe').forEach((f, i) => {
    result.mainIframes.push({
      index: i,
      id: f.id,
      src: f.src ? f.src.substring(0, 120) : '',
    });
  });
  // Walk into the knowledge-card iframe
  const kf = document.querySelector('#iframe');
  if (kf && kf.contentDocument) {
    const innerIframes = kf.contentDocument.querySelectorAll('iframe');
    result.innerIframeCount = innerIframes.length;
    result.innerIframes = [];
    innerIframes.forEach((f, i) => {
      const hasVideo = f.contentDocument
        ? f.contentDocument.querySelectorAll('video').length
        : 'cross-origin';
      result.innerIframes.push({
        index: i,
        id: f.id,
        src: f.src ? f.src.substring(0, 120) : '',
        className: f.className,
        hasVideo: hasVideo,
      });
    });
  }
  return result;
}
```

This tells you:
- How many iframes on the main page (pick a specific selector if > 1)
- How many iframes inside the knowledge-card iframe
- Which inner iframe contains the `<video>` element
- Whether the iframe is cross-origin (may limit DevTools `evaluate_script`)

## Step 4: Test video control JS

```javascript
async () => {
  const kf = document.querySelector('#iframe');
  const vf = kf.contentDocument.querySelector('iframe');
  const video = vf.contentDocument.querySelector('video');

  // Check state before
  const before = {
    readyState: video.readyState,
    duration: video.duration,
    paused: video.paused,
    currentTime: video.currentTime,
  };

  // Load if needed, then play
  if (video.readyState === 0) video.load();
  video.muted = true;
  await video.play();
  await new Promise(r => setTimeout(r, 2000));

  const after = {
    readyState: video.readyState,
    duration: video.duration,
    paused: video.paused,
    currentTime: video.currentTime,
  };

  return { before, after };
}
```

If `duration` is NaN after load, the video source might be broken or the
src attribute is set dynamically by the player.  Check `video.currentSrc`.

## Step 5: Test progress polling JS

```javascript
() => {
  const kf = document.querySelector('#iframe');
  const vf = kf.contentDocument.querySelector('iframe');
  const v = vf.contentDocument.querySelector('video');
  if (!v) return null;
  if (v.readyState === 0) v.load();
  const dur = v.duration;
  return {
    currentTime: v.currentTime,
    duration: (dur && !isNaN(dur)) ? dur : 0,
    paused: v.paused,
    ended: v.ended,
  };
}
```

## Step 6: Find the completion indicator

```javascript
() => {
  const kf = document.querySelector('#iframe');
  const doc = kf.contentDocument;

  // Check for task-point elements
  const options = doc.querySelectorAll('[role=option]');
  const result = [];
  options.forEach(o => {
    result.push({
      tag: o.tagName,
      role: o.getAttribute('role'),
      ariaLabel: o.getAttribute('aria-label'),
      text: (o.textContent || '').trim(),
    });
  });

  // Also check standard <option> elements
  const stdOptions = doc.querySelectorAll('option');
  stdOptions.forEach(o => {
    result.push({
      tag: o.tagName,
      text: (o.textContent || '').trim(),
    });
  });

  return result;
}
```

## General tips

- **Always check `readyState`** before trusting `duration`.  `readyState < 2`
  means metadata hasn't loaded.
- **`contentDocument` is null for cross-origin iframes** in DevTools JS.
  Playwright FrameLocator handles cross-origin transparently, so the plugin
  code will work even if DevTools can't inspect.
- **Click a video lesson** before inspecting — the iframe may not load until
  the lesson is active.
- **Take screenshots** of key states for reference.
- **Save successful JS snippets** — they go directly into the plugin's
  `evaluate()` calls.
