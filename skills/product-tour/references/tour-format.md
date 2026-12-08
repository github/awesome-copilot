# tour.json

One JSON file describes a tour. Paths are relative to the file, and every image, logo and font must be inside its folder: `build` copies them into the package and refuses files from anywhere else. A complete example is in `examples/acme-invoice/tour.json`.

```json
{
  "title": "Send your first invoice",
  "description": "Optional. Written to the SCORM 2004 manifest.",
  "language": "en",
  "theme": { "ink": "#1f2a44", "accent": "#2f6fed", "ring": "#9cc0ff", "radius": 18,
             "fontFile": "brand/Inter.woff2", "fontFamily": "Inter" },
  "logo": "brand/logo.png",
  "intro": { "title": "Welcome! 👋", "html": "<p>What they will learn, and how long it takes.</p>", "image": "screens/01.png" },
  "steps": [
    { "image": "screens/01.png", "target": [12, 144, 208, 184], "html": "<p><b>Click Invoices</b> in the left menu.</p>" },
    { "image": "screens/03.png", "info": true, "focus": [272, 270, 990, 648],
      "html": "<p>Add <b>one line per product</b>. The total adds up on its own.</p>" }
  ],
  "outro": { "title": "🎉 Done!", "html": "<p>What to try next.</p>", "image": "screens/04.png",
             "cta": { "text": "Open the app", "url": "https://app.example.com" } },
  "test": true,
  "scorm": { "version": "1.2", "mastery": 80 },
  "labels": { "start": "Get started" }
}
```

## Top level

| Field | Required | Meaning |
| --- | --- | --- |
| `title` | yes | Tour and course title. Also names the output files. |
| `description` | no | Short description for the SCORM 2004 manifest. |
| `language` | no | `lang` of the page, such as `en` or `de`. Default `en`. |
| `theme` | no | Colors, corner radius and font. See below. |
| `logo` | no | Image shown at the top of the intro card. |
| `intro` | no | `title`, `html`, `image`. The image is the screen behind the card; default is the first step's screen. |
| `steps` | yes | The steps, in order. See below. |
| `outro` | no | `title`, `html`, `image`, and an optional `cta` button `{ "text", "url" }` that opens in a new tab. |
| `test` | no | `false` turns off the test mode. Default `true` when there is at least one click step. |
| `scorm` | no | `version` (`"1.2"` or `"2004"`) and `mastery` (0-100). The `build` options override them. |
| `labels` | no | Replaces the player's interface text. See below. |

## Steps

| Field | Meaning |
| --- | --- |
| `image` | The screen. PNG, JPEG, GIF, WebP or SVG. Every screen in a tour must have the same pixel size. |
| `html` | The card text. Simple HTML: `<p>`, `<b>`, `<i>`, `<ul>`, `<li>`, `<a>`. |
| `target` | Click steps: the clickable area, `[x1, y1, x2, y2]` in the image's pixels. Required unless `info` is true. |
| `info` | `true` makes a read step: the card has a Next button and nothing to click on the screen. |
| `focus` | Read steps: an area to spotlight, `[x1, y1, x2, y2]`. Without it the whole screen is dimmed. |
| `at` | Read steps: where the card sits. By default it goes beside the `focus` box (like a click step), or in the center when there is no focus box. Or set `center`, `top`, `bottom`, `left`, `right`, `top-left`, `top-right`, `bottom-left`, `bottom-right`, or `[x%, y%]` for its top-left corner. |
| `side` | Click steps: force the card to the `right`, `left`, `top` or `bottom` of the target. By default it goes right, then left, then below, then above, wherever it fits. |
| `alt` | Alternative text for the screen, read by screen readers. |

Coordinates are in the image's own pixels, so a screenshot taken on a high-density display (2880x1800 for a 1440x900 window) is measured in 2880x1800. Use `tour.py grid` to read them.

Two steps can share a screen. For example, a read step that explains a form and then a click step on its submit button.

## Theme

| Field | Default | Used for |
| --- | --- | --- |
| `ink` | `#172033` | Text, primary buttons, toasts. |
| `accent` | `#5b5bd6` | Progress bar, beacon, Back button, links, step counter, score. |
| `ring` | `#9db8ff` | The ring around a click target. |
| `track` | `#e9edf7` | The empty part of the progress bar. |
| `shade` | `rgba(0, 0, 0, .35)` | The dimmed page around a highlight. |
| `muted` | `#5b6b82` | Secondary text. |
| `radius` | `20` | Corner radius of cards, in pixels. |
| `font` | system UI fonts | CSS font stack. |
| `fontFile` | none | A `.woff2` (or `.woff`, `.ttf`) to bundle. With `fontFamily` as its name; it is put first in the font stack. |

Keep the accent dark enough to read as text on white (contrast 3:1 at least); it is also used for the Back button label and links.

## Labels

Every piece of interface text can be replaced, for translation or tone. `{n}` and `{total}` are filled in.

| Key | Default |
| --- | --- |
| `start` | Get started |
| `test` | Or test yourself, without highlights |
| `next` / `back` | Next / Back |
| `showMe` | Show me |
| `findIt` | Find it on the screen |
| `stepOf` | Step {n} of {total} |
| `notThere` | Not there. Try once more. |
| `hereItIs` | Here it is. Click the highlighted spot. |
| `clickSpot` | Click the highlighted spot. |
| `score` | You found `<b>{n} of {total}</b>` steps on the first try, without highlights. |
| `restart` | Restart |
| `guideAgain` | Go through it with guidance |
| `testAgain` | Test yourself, without highlights |
| `fullScreen` / `exitFullScreen` | Full screen / Exit full screen |
| `noFullScreen` | Full screen is not available here |
| `pointer` | Screen. To click with the keyboard, move the pointer with the arrow keys (hold Shift for bigger steps) and press Enter. |

## What the LMS receives

The package uses the `ScormRT` runtime from [scorm-packager](https://github.com/minicoursegenerator/scorm-packager), which works with SCORM 1.2 and 2004, never declares a global `API`, and renders the tour before talking to the LMS.

| When | What is sent |
| --- | --- |
| Launch | `incomplete` |
| Each click step in test mode | An interaction `step-N` of type `performance`: response `found` (first try, correct) or `shown` (missed or revealed, incorrect), the time spent, and the step text as its description. |
| End of either mode | `completed` |
| End of test mode | The score as a percentage of click steps found on the first try. With a mastery score, also `passed` or `failed`. |

The guided mode sends no interactions and no score, so practice runs do not lower anyone's result.
