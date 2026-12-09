---
name: scorm-packager
description: Package HTML learning content as a SCORM 1.2 or SCORM 2004 zip that uploads cleanly to an LMS, with optional completion, score, and answer tracking. Also checks and repairs existing SCORM packages and previews them in a local test LMS. Use when the user wants to turn an HTML lesson, quiz, simulation, game, or interactive activity into SCORM, upload content to an LMS (Moodle, Canvas, Cornerstone, Docebo, TalentLMS, SAP SuccessFactors, Mini Course Generator, and others), add score or completion reporting to HTML, or find out why a SCORM package fails to import, shows a blank screen, or does not report completion.
license: MIT
---

# scorm-packager

Turn a folder of HTML content into a SCORM zip an LMS accepts, make it report what the learner did, and prove it works before anyone uploads it.

Everything runs through one standard-library Python script, so it works anywhere Python 3.8+ is available:

```bash
python3 scripts/scorm.py check   <folder-or-zip>
python3 scripts/scorm.py package <folder-or-html> [options]
python3 scripts/scorm.py preview <zip-or-folder>
```

Paths in this file are relative to the skill folder.

## 1. Decide before building

Settle these with the user. Use the defaults when they have no preference, and say which you chose.

| Decision | Default | Ask or change when |
| --- | --- | --- |
| SCORM version | `1.2` | The LMS or client asks for 2004, or answer-level reports must include question text (2004 has `description`; 1.2 does not). |
| Tracking | add the runtime (`--runtime`) | The content already talks to a SCORM API (exports from Rise, Storyline, Captivate, iSpring, HeyGen). Never add a second wrapper to those. |
| Completion rule | `launch`: completed when opened | The content has a clear end (quiz submitted, last slide, task done). Use `--completion manual` and call `ScormRT.complete()` or `ScormRT.score()` there. |
| Passing score | none | The activity is graded. `--mastery 80` makes the LMS record passed or failed. |
| Title | the entry page's `<title>` | The `<title>` is missing or generic. |

## 2. Workflow

### Building from HTML

1. **Collect the content in one folder.** The launch page should be `index.html` at the top of the folder (or pass `--entry`). If you are writing the activity yourself, write it into that folder.
2. **Make it self-contained.** Download every CDN script, stylesheet, font, and image into the folder and reference it with a relative path. LMSs often run behind firewalls, in offline apps, or with strict content security policies, so assets that load from the internet are the most common reason a package works on your machine and not in the LMS.
3. **Check the content:** `python3 scripts/scorm.py check <folder>`. Fix every ERROR. The usual fixes:
   - A path starting with `/` must become relative, because LMSs host packages under a sub-path.
   - A reference whose letter case differs from the file name breaks on LMS servers, which are case-sensitive.
   - Rename any global named `API` or `API_1484_11`. A host that injects its own SCORM API object breaks when content declares a global with that name.
   - Move or remove anything outside the folder.
4. **Wire tracking** if the content has something to report. See [`references/tracking.md`](references/tracking.md) for the `ScormRT` calls and copy-ready patterns for quizzes, slide decks, and scenarios.
5. **Package:**
   ```bash
   python3 scripts/scorm.py package <folder> --runtime --title "Course title" [--version 2004] [--completion manual] [--mastery 80] --out <name>.zip
   ```
   The script copies the folder to a staging area, so it never modifies your source. It then injects `scorm-runtime.js` and writes `imsmanifest.xml` listing every file. The identifier comes from the title, and stays the same on every rebuild so an LMS can treat a new upload as an update. Two different courses with the same title would share it, so give them different `--id` values. Finally it zips everything with the files at the zip root and checks the result. It refuses to package while the content check finds errors, unless you pass `--force`.
6. **Preview and verify** (section 3). Only then hand the zip to the user.

### Checking or repairing an existing package

1. Run `python3 scripts/scorm.py check <package>.zip`.
2. Fix each problem the check reports:
   - **Manifest inside a folder:** unzip the package and zip the folder's contents, not the folder itself.
   - **Template identifiers** (`com.scorm.golfsamples...`): give the manifest a unique identifier.
   - **Missing files:** restore them or remove them from the manifest.
   - **No `sco` resource:** the package launches but nothing gets tracked.
3. If the content has no manifest at all, package it as in "Building from HTML".
4. If the user reports a blank screen or missing completion, check the problems in [`references/lms-notes.md`](references/lms-notes.md) one by one.

## 3. Verify before handing over

Run the local test LMS. It reads the manifest, exposes the matching SCORM API to the content in an iframe, and logs every call with its result and error code:

```bash
python3 scripts/scorm.py preview <package>.zip          # serves http://127.0.0.1:8765/index.html
python3 scripts/scorm.py preview <package>.zip --both   # also expose the other API version, like some hosts do
python3 scripts/scorm.py preview <package>.zip --dir <folder> --no-serve   # stage only, serve it with your own tool
```

Walk through the activity the way a learner would, then confirm in the side panel or from the page:

- The content renders.
- The status follows your completion rule:
  - `incomplete` at launch, then `completed`, `passed`, or `failed`, for the manual rule.
  - `completed` right away, for the launch rule.
- The score and interactions arrive as expected. Each question has its answer and correct answer; an answer missing from the store means its format did not match the interaction type.
- There are no rows marked as errors.
- **Relaunch** keeps a finished status and resumes saved state.
- **Reset** starts the learner fresh.

From a browser tool, `window.__scormPlayer.store` holds the data model and `window.__scormCalls` holds every call.

Tell the user what you verified, and what only their LMS can confirm, such as reporting screens and the LMS's own completion rules.

## 4. Hand-off

Give the user:

- The zip path.
- Its SCORM version, file count, size, completion rule, and passing score.
- The steps to upload it. Recommend a test upload to [SCORM Cloud](https://cloud.scorm.com) (free) when the target LMS is strict or unknown.

Mention any warnings you left in place and why.

## Rules

- Never add `scorm-runtime.js` to content that already has its own SCORM wrapper. `check` and `package --runtime` detect existing SCORM code and say so.
- Never declare globals named `API` or `API_1484_11` in content you write. Inside `ScormRT` callbacks, use `ScormRT`.
- Render the activity before any LMS call. The runtime starts after `load` on purpose, so the content works even when the LMS handshake fails.
- Keep `suspend_data` small. The limit is 4,096 characters in SCORM 1.2 and 64,000 in 2004. Store indexes and IDs, not text.
- Do not report a score for content that has no right answers. Use completion only.
- One package is one SCO. For multi-module courses, package each module separately unless the user specifically needs a single multi-SCO package.
