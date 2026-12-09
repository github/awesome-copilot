---
name: product-tour
description: Build an interactive, click-through product tour (a software simulation, like Navattic, Arcade, Storylane or WalkMe demos) from screenshots and ship it as a SCORM 1.2 or 2004 package with completion, score, and per-step tracking. Learners follow highlighted steps in a guided mode, or test themselves without highlights and get scored on what they found on the first try. Use when the user wants a product demo, click-through tutorial, interactive walkthrough, software simulation, "show me how" training, customer onboarding tour, or system training for an LMS, or wants to recreate a tour from another tool as SCORM.
license: MIT
---

# product-tour

Turn a series of screenshots into a click-through tour that looks and moves like a modern interactive demo, then package it as SCORM so any LMS can track it.

The learner sees the real screen. A tooltip tells them what to do, a ring and a pulsing beacon mark where, and they click the actual spot to move on. A test mode hides the highlights and scores how many steps they find on the first try.

Everything runs through one standard-library Python script:

```bash
python3 scripts/tour.py build   tour.json [--version 2004] [--mastery 80] [--jpeg] [--web]
python3 scripts/tour.py sheet   tour.json [--grid 50]       # proof sheet: every step with its box drawn
python3 scripts/tour.py grid    screens/02.png --step 50    # measure coordinates on one screen
python3 scripts/tour.py preview dist/<name>-scorm12.zip     # local test LMS that logs every SCORM call
```

Paths in this file are relative to the skill folder. The tour file format is in [`references/tour-format.md`](references/tour-format.md).

## 1. Decide before building

Settle these with the user. Use the defaults when they have no preference, and say which you chose.

| Decision | Default | Ask or change when |
| --- | --- | --- |
| The task | one task, 4-12 steps | The user describes a whole product. Split it into one tour per task ("Send an invoice", "Refund a payment"). Short tours get finished. |
| Where the screens come from | the user's screenshots | The app runs locally or on a staging site you can open: capture the screens yourself (section 2). |
| Modes | guided + test | The tour is a pure demo with nothing to practice: set `"test": false`. |
| SCORM version | `1.2` | The LMS asks for 2004, or answer reports must show the step text. |
| Passing score | none | Learners must prove the skill. `--mastery 80` makes test mode record passed or failed. Finishing only the guided mode then counts as completed, not passed. |
| Look | neutral theme | The user names a brand. Set `ink` (text, buttons), `accent` (progress bar, beacon, links), `ring`, a logo, and a font file. |
| Language | English | The learners use another language. Write the step text in it and translate `labels`. |

## 2. Get the screens

One screenshot per state the learner sees. The next screenshot shows the result of the previous click.

- **Same size for every screen.** Capture all of them in one window size (1440x900 works well). The build refuses mixed sizes, because boxes would not line up.
- **Demo data only.** No real customer names, emails, health or payment data. Blur or replace anything personal before it goes into a package that will be shared.
- **Clean frames.** No cursor, no half-open menus, no loading spinners, no notifications. Open the dropdown or modal you want to teach *before* capturing.
- **Name them in order:** `screens/01-dashboard.png`, `screens/02-invoices.png`.
- **If you can drive a browser,** open the app at a fixed viewport, perform each action, and screenshot after each one. Typing steps: capture the field already filled in, and make the step "Type the customer name, then click Next".
- **Recreating a tour from another tool:** use the user's own screenshots and texts. Keep their wording unless they ask you to rewrite it.

Large PNGs make heavy packages. `build --jpeg` converts them (needs Pillow); otherwise keep each screen under about 300 KB.

## 3. Write the steps

Write `tour.json` next to the `screens/` folder. Use [`references/tour-format.md`](references/tour-format.md) and the example in `examples/acme-invoice`.

- **One action per click step.** Start with the verb in bold and the exact label on screen: `<b>Click Save and send</b>`. Add at most one short sentence on why. Keep it under about 200 characters.
- **Read steps (`"info": true`) explain** what the learner is looking at. Give them a `focus` box to spotlight an area, or none to dim the whole screen. Use them sparingly: two click steps for every read step is a good rhythm.
- **An intro and an outro.** The intro says what they will be able to do and how long it takes. The outro says what they did and what to try next; a `cta` button can open the real app.
- **No zoom, no camera moves.** The screen stays still and fills the frame. This is on purpose: zooming in and out between steps disorients learners and makes the screen look less like the real app.

## 4. Mark the targets

A `target` is the clickable area of a click step: `[x1, y1, x2, y2]` in the screen image's own pixels (top-left to bottom-right). A `focus` box spotlights an area on a read step.

1. **Measure on the image, never by guessing.** Run `tour.py grid screens/02-invoices.png --step 50` and open the page it writes. Read the box off the grid. For small controls, re-run with `--step 20` and check a candidate with `--box x1,y1,x2,y2`.
2. **Cover the whole control** (the full button, the whole menu row), not only its text. A few pixels of margin is fine; the player adds a little padding to the highlight on its own.
3. **Never copy coordinates from another tool's export** (CSS selectors, beacon positions, percentages). They are measured against a different page size and rarely match the screenshot.
4. **Check every box at once:** run `tour.py sheet tour.json` and open `tour-sheet.html`. Each step shows its screen, its text, and its box in red (target) or green (focus). Every red box must sit exactly on the control the text names. Fix and re-run until they all do.

If the tooltip covers something important, set `"side"` (`right`, `left`, `top`, `bottom`) on that step. Read steps sit beside their `focus` box on their own; `"at"` overrides that (`center`, `top-right`, `bottom`, ... or `[x%, y%]`).

## 5. Build and verify

```bash
python3 scripts/tour.py build tour.json [--version 2004] [--mastery 80] [--jpeg]
python3 scripts/tour.py preview dist/<name>-scorm12.zip
```

`build` validates the tour (missing images, mixed sizes, boxes outside the screen, click steps without targets, very long texts), writes `dist/<name>/` and `dist/<name>-scorm12.zip`, and lists every file in the manifest. It refuses to build while there are errors.

`preview` serves the package in a local test LMS. Walk through it the way a learner would:

- **Guided mode:** every step's ring sits on the right control, and clicking it moves on. A click elsewhere does nothing.
- **Test mode:** no highlight. A wrong click shakes the card and says "Not there". After two misses, or on "Show me", the answer appears and that step counts as missed.
- **Transitions:** the screen changes at once with no flash or blank frame, and the card slides in toward its target.
- **The outro** shows the score in test mode and the CTA if there is one.
- **In the test LMS panel:** status `completed` (or `passed`/`failed` with a mastery score), a score in test mode, one `step-N` interaction per click step, and no rows marked as errors. In SCORM 1.2 a rejected `description` row is expected and harmless; for a strict LMS whose admins read its logs, build with `--strict-12` so it is never sent.
- **Narrow embed:** resize the window to about 700 px wide. Cards and text scale down and nothing is cut off.
- **Full screen:** the button in the top-right corner. Where the host blocks full screen (an LMS iframe without `allowfullscreen`), a tracked tour stays in place and says so, because a new tab could not report to the LMS. The web build opens in a new tab instead.
- **Keyboard:** Tab to the screen, move the round pointer with the arrow keys and press Enter on the target. Test mode scores this like a mouse click.

From a browser tool, `window.__scormPlayer.store` holds the data model and `window.__scormCalls` every call. In the tour frame, `start(true)` starts test mode and `go(n)` jumps to a step.

`build --web` makes a plain web version without SCORM, for a help center or a website.

## 6. Hand-off

Give the user:

- The zip path, SCORM version, number of steps (click and read), file size, completion rule, and passing score.
- The proof sheet, so a subject-matter expert can review the text and targets without opening an LMS.
- What you verified, and what only their LMS can confirm (its reports and completion rules). Recommend a test upload to [SCORM Cloud](https://cloud.scorm.com) (free) when the LMS is strict or unknown.

## Rules

- Never declare globals named `API` or `API_1484_11` in the player or anything you add to it. The LMS may inject its own object there.
- Keep the package self-contained: no CDN fonts, scripts or images. Bundle the font file through `theme.fontFile`.
- Do not fade or dim the screen between steps, and do not zoom. Swap the screen in place once the next image is decoded; animate only the card.
- In guided mode, a click outside the target does nothing. Feedback for wrong clicks belongs to test mode.
- Score only click steps. Read steps never count.
- Do not put personal or customer data in screens, alt text or step text.
