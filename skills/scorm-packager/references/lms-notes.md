# LMS notes and troubleshooting

## Symptoms and causes

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Upload rejected with a generic error, such as "File upload failed" | The LMS does not accept that SCORM version. TalentLMS, for example, only takes SCORM 1.2. | Package as 1.2 (the default). |
| "Invalid package", "manifest not found" | `imsmanifest.xml` is in a folder inside the zip. | Zip the folder's contents, not the folder. `check` reports this. |
| Upload works, launch shows 404 or a blank frame | The launch file in the manifest does not exist, or its case differs from the real file name. | Run `check` and fix the reported path. |
| Blank screen, but it works when opened locally | One of: an asset loaded from a CDN that the LMS network blocks; a root-absolute path (`/css/x.css`); a script that throws before rendering; a global `API` variable that replaced the host's API object. | Bundle assets locally and use relative paths. Render before talking to the LMS. Rename the global. |
| Content shows a loading state forever, nothing visible | The stage is sized with a `height: 100%` chain, and the host iframe or injected CSS forces `height: auto`. | Give the stage an explicit height, such as `min-height: 100vh` or a fixed pixel height. Do not rely on `html, body { height: 100% }` alone. |
| Never marked complete | One of: no `sco` resource; content never sets a status; with the manual rule, the end-of-activity call is never reached; the session is never closed. | Use `--runtime`. Check that `complete()` or `score()` runs. Confirm in `preview`. |
| Marked failed even with a perfect score, or a tiny grade such as 1% | The score was reported on its own scale, such as 9 of 10, while the LMS reads `score.raw` as a 0-100 value (SCORM 1.2 mastery scores, and Moodle grades in both versions). | `ScormRT.score()` already reports a percentage. If you write `score.raw` by hand, send 0-100 with min 0 and max 100. |
| Some questions are missing from the LMS report, others are there | The answers do not match the interaction type's format, so the LMS rejected them (405 or 406). The usual case is SCORM 1.2 `choice` answers that are words, like `yes`, instead of single characters. | Use single-character option ids. `ScormRT.interaction()` converts true/false answers and sends anything else that does not fit as `fill-in`. |
| Answers overwrite each other in reports | The content indexes interactions by `cmi.interactions._count`, and the host always returns 0. | Use `ScormRT.interaction()`. It keeps its own counter. |
| Progress is lost between visits | The host does not persist `suspend_data`, or the data is over the 4,096-character SCORM 1.2 limit. | Keep state small. If the host never keeps `suspend_data`, package with `--local-save` so `save()` also writes to `localStorage` and resume works on the same device. Other courses on that site can read that copy. |
| Two different courses overwrite each other in the LMS | Both manifests use the same identifier, often one copied from a template. | Repackage. `package` creates a unique identifier from the title. |

## Version choice

- **SCORM 1.2** is accepted by virtually every LMS. Use it unless there is a reason not to.
- **SCORM 2004 (4th Edition)** adds separate completion and success status, scaled scores, interaction descriptions, and a larger `suspend_data` limit. Some LMSs only partly support it, and some (TalentLMS) do not accept it at all.
- If a client says "SCORM" without a version, ship 1.2.

## Platform notes

- **SCORM Cloud** (free tier at cloud.scorm.com) is the reference player. If a package works there, the remaining problems are LMS-specific. Use it as the final check for strict clients.
  - The free tier holds 3 courses. "Overwrite Course Files" replaces a build in place, but the browser can keep running the cached old files. To be sure you test the new build, delete the course and import it again: it then gets a new address.
  - It launches content in a new window by default, which popup blockers stop. To keep it in the tab, set Course Properties > Launch Behavior > SCO Launch Type to "Frameset".
  - Its launch history (View Launch History > Detailed Activity report) lists every answer it accepted. A question missing there was rejected.
  - In SCORM 1.2 a failed learner shows completion "incomplete", because 1.2 has a single status field and `failed` takes the place of `completed`.
- **Moodle:** upload through the SCORM package activity. Status display follows the activity's "Grading method" and "Completion" settings, which can override what the package reports.
  - The grade is `score.raw` read as a percentage, in SCORM 2004 too. That is why `ScormRT.score()` always sends 0-100.
  - The per-learner Interactions report only lists SCORM 1.2 interactions. For SCORM 2004 the answers are stored, and you see them under Track details (`cmi.interactions.N.*`).
  - Moodle rejects `cmi.interactions.N.description` in SCORM 1.2 (error 201); the runtime then stops sending it.
- **TalentLMS:** accepts SCORM 1.2 only, not SCORM 2004 or multi-SCO packages. A 2004 zip fails at upload with a bare "File upload failed". A 1.2 package with a mastery score shows "Not passed" and the percentage in the learner's progress. An administrator who is the course's instructor has no tracked progress, so enroll a learner (or switch your course role to Learner) to test.
- **Canvas:** SCORM import depends on the institution's SCORM tool. It often creates an assignment, so set the points to match the passing score.
- **Mini Course Generator:**
  - SCORM packages go into a lesson as a SCORM block, and each learner's interaction answers appear in the learner's answer sheet.
  - The player exposes the 1.2 and 2004 APIs at the same time, which is why the runtime prefers the version in `data-scorm-version`.
  - The player resizes the iframe from `postMessage({ type: 'scorm-height', height }, '*')` messages sent to `window.top`, so short activities can avoid empty space by posting their content height.
  - Each launch starts with a fresh SCORM data model, so use `save()` and `load()` for resume.
  - The learner answer report shows each `ScormRT.interaction()` as one row, with the question text taken from `description` (in SCORM 1.2 too), the answer, the correct answer, and right or wrong. Interactions without `description` appear without question text. Answers appear as sent, so a SCORM 1.2 true/false answer shows as `t` or `f`; package as 2004 if you want `true` and `false`.
  - Hosted package files are cached for about 5 minutes, so after replacing a package, an already-open browser can keep running the old files for a while.
- **Large media:** many LMSs cap uploads at 100-500 MB. Host long videos on a streaming platform and embed them, instead of putting MP4s in the zip.

## Manual zip, if you cannot run the script

```bash
cd course-folder && zip -r -X ../course.zip . -x ".*" -x "__MACOSX/*"
```

The manifest must already be at the top of `course-folder`. On macOS, do not use Finder's "Compress": it adds `__MACOSX` entries and zips the folder itself.
