---
name: chromium-tab-visibility
description: Diagnose missing visibilitychange events when a Chromium tab goes into the background, especially when a Playwright test behaves differently from the browser desktop. Use for background polling, media pause and resume, or page lifecycle tests.
compatibility: Requires a Chromium desktop. The optional CDP check uses Playwright 1.60 or later.
---

# Diagnose Chromium tab visibility

## Observe a real tab switch

1. Open the bundled `assets/visibility.html` probe in a disposable Chromium desktop. A local copy of the HTML works. For a remote desktop that only accepts public URLs, try the [Page Visibility Indicator demo](https://webdevpuneet.com/ui-snippets/page-visibility-indicator/), which keeps an event history on screen.
2. Open a second tab in the same browser window. Use the browser's tab strip to switch away from the probe and back. Keep the remote viewer tab selected if you're using an embedded desktop. Switch tabs inside the desktop.
3. Read the recorded `visibilitychange` entries. A switch away and back should append `hidden` and then `visible`. The fixture records `document.hasFocus()` separately. A blur can occur while the page is still visible.
4. Repeat with the app. Observe the behavior driven by the transition, such as polling stopping while hidden and starting once when visible. Record which event fired and what changed.

For a public page with a visible event history, use a separate local Chrome profile or a [disposable Chrome desktop](https://cloudbrowser.tv/browser-sandbox). The latter runs the page remotely. Use public test content in that desktop.

## Compare with Playwright

- Record the browser version, headed or headless mode, and whether the test launched Chromium or attached to it. Capture the observable event sequence and application result before changing the app.
- Playwright can apply focus emulation. For a control run in an already running disposable Chrome, attach with `chromium.connectOverCDP(endpoint, { noDefaults: true })` and use the existing default context from `browser.contexts()[0]`. Use Playwright 1.60 or later, which supports `noDefaults`. For earlier versions, use the desktop tab-strip check above. Keep the endpoint private and close only the tabs created for the check. See [the Playwright 1.60 release notes](https://playwright.dev/docs/release-notes#version-160).
- When using `bringToFront()`, confirm it caused an actual `visibilitychange` on the page under test. Wait with a bounded numeric polling interval if reading a background tab. The default animation-frame polling may stall there. If tab activation changes focus but produces no visibility transition, repeat with the desktop tab strip.
- A synthetic event can verify a handler receives an event. Use a native browser transition to verify that the application pauses and resumes at the intended times.

Report the visible → hidden → visible sequence, any different focus sequence, and which run reproduced the application's behavior. Refer to [MDN's Page Visibility API guide](https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API) for event semantics.
