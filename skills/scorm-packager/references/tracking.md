# Tracking with ScormRT

`--runtime` adds `scorm-runtime.js` to the package and a `<script>` tag at the top of the launch page. The script defines one global, `ScormRT`. Every method is safe to call when there is no LMS (a plain browser tab, a local preview). In that case the method does nothing, or for `save()` and `load()`, uses `localStorage` instead.

Guard calls with `if (window.ScormRT)` only if the same HTML is also used outside the package.

The script connects to the LMS on its own once the page has loaded. A method called earlier, such as `load()` or `resumeLocation()` while the content sets itself up, connects first, so it reads the LMS data and not the fallback.

## Methods

| Call | What the LMS receives |
| --- | --- |
| `ScormRT.complete()` | Completed. Does not overwrite passed or failed. |
| `ScormRT.score(raw, min = 0, max = 100)` | The score. With `--mastery`, also passed or failed. Without it, also completed. Returns the percentage. |
| `ScormRT.pass()` / `ScormRT.fail()` | Passed or failed, set explicitly. |
| `ScormRT.interaction({...})` | One question or task. See below. |
| `ScormRT.bookmark(where)` / `ScormRT.resumeLocation()` | Saves and reads a position, such as a slide number. Bookmarking sets the exit to suspend, so the LMS keeps the position for the next launch. |
| `ScormRT.save(obj)` / `ScormRT.load()` | Saves and reads resumable state as JSON. Keep it under 4,096 characters for SCORM 1.2. |
| `ScormRT.learner()` | `{ id, name }` from the LMS, or `null`. |
| `ScormRT.connected`, `ScormRT.version` | Whether an LMS was found, and which version (`'1.2'` or `'2004'`). |
| `ScormRT.get(key)`, `ScormRT.set(key, value)`, `ScormRT.commit()` | Raw data model access for anything else. |
| `ScormRT.finish()` | Sends the session time and closes the session. Runs automatically when the page unloads. |

`score()` always reports a 0-100 percentage, so 7 out of 10 is sent as raw 70 with min 0 and max 100. SCORM 1.2 LMSs compare `score.raw` directly with the manifest's mastery score, and Moodle grades SCORM 2004 attempts from `score.raw` out of 100 as well, so a raw score on the content's own scale would show 7 out of 10 as 7%. In SCORM 2004 it also sends `score.scaled` (0.7), at the same precision as the raw score, so 8 out of 11 is 72.73 and 0.7273.

A relaunch keeps a saved result: when the LMS already has passed or failed, `complete()` leaves it as it is.

### interaction()

```js
ScormRT.interaction({
  id: 'q3',                       // unique per question; letters, digits, - _ . :
  type: 'choice',                 // choice | true-false | fill-in | matching | sequencing | numeric | likert | performance | other
  description: 'Which extinguisher is safe on electrical fires?',   // the question text, see below
  response: 'c',                  // or an array for multi-select: ['a', 'c']
  correct: 'c',                   // optional
  result: true,                   // true / false, or 'correct' | 'incorrect' | 'neutral'
  latencyMs: 8200                 // optional: time spent on the question
});
```

The runtime handles the parts that differ between versions:

- It writes `result: false` as `wrong` in SCORM 1.2 and as `incorrect` in 2004.
- It joins arrays with the separator for the version in use.
- It maps 2004-only types such as `other` to a 1.2 type.
- It converts true/false answers: `true`, `'yes'`, `'t'` and `1` (and their opposites) become `t`/`f` in SCORM 1.2 and `true`/`false` in 2004.
- In SCORM 2004 it writes matching pairs given as `'a.1'` as `a[.]1`, a single numeric key such as `42` as the range `42[:]42`, and a performance answer such as `'found'` as `[.]found` (the step name is optional, the `[.]` is not).
- It sends an empty response (`''`) as no response, for a skipped question.

Each interaction type has a fixed answer format, and strict LMSs such as SCORM Cloud reject an answer that does not match it (error 405 in 1.2, 406 in 2004). The question then disappears from their reports. The format that catches most content out is SCORM 1.2 `choice`, `likert` and `sequencing`: every option id must be a single character, `a`-`z` or `0`-`9`. So give options ids like `a`, `b`, `c`, not `yes` or `option-two`. When an answer still does not fit its type, the runtime sends the interaction as `fill-in`, which takes any text, so the answer is recorded even though the LMS cannot analyse it as a choice. The test player rejects mismatched answers the same way, so the problem shows up in `preview`.

It also keeps its own interaction counter, so hosts that report `cmi.interactions._count` as `0` do not overwrite earlier answers.

Always pass `description`. SCORM 2004 stores it as the question text. SCORM 1.2 has no such element, but some hosts, including Mini Course Generator, accept it anyway and show it as the question in the learner's answer report. So the runtime offers it once in 1.2. If the LMS rejects it, the runtime stops sending it for the rest of the session; the test player shows that case as a warning, not an error. Strict LMSs still log that first rejection on every launch. If the target LMS is strict and its admins read those logs, package with `--strict-12` (or put `data-description="off"` on the runtime's script tag) and the runtime never sends it in 1.2.

The runtime sends the parts of an interaction in a fixed order: id, type, time, correct answer, response, description, result. Hosts that record a row every time a response or result is set, holding the values from before the call, then get exactly one complete row per question.

## Patterns

### Quiz with a passing score

Package with `--completion manual --mastery 80`.

```js
function submitQuiz(questions) {               // [{ id, prompt, answer, correct }]
  let right = 0;
  questions.forEach(q => {
    const ok = q.answer === q.correct;
    if (ok) right++;
    ScormRT.interaction({ id: q.id, type: 'choice', description: q.prompt, response: q.answer, correct: q.correct, result: ok });
  });
  ScormRT.score(right, 0, questions.length);   // sets passed or failed from --mastery
}
```

### Slide deck or reading: complete at the end, resume where they left off

Package with `--completion manual`.

```js
let slide = Number(ScormRT.resumeLocation()) || 0;
show(slide);
function go(n) {
  slide = n;
  show(n);
  ScormRT.bookmark(n);
  if (n === lastSlide) ScormRT.complete();
}
```

### Scenario or simulation with saved progress

```js
const state = ScormRT.load() || { step: 0, choices: [] };
function choose(optionId) {
  state.choices.push(optionId);
  state.step++;
  ScormRT.save(state);                                   // short IDs, not text
  if (state.step === totalSteps) ScormRT.score(points(state), 0, maxPoints);
}
```

### Passive content, such as a video page or a reference sheet

Package with the default `--completion launch` and no code at all. The learner is marked completed when the page opens.

## Configuring the script tag

`package` writes the attributes for you. Edit them by hand only when you have added the runtime yourself:

```html
<script src="scorm-runtime.js" data-scorm-version="1.2" data-completion="manual" data-mastery="80"></script>
```

| Attribute | Values |
| --- | --- |
| `data-scorm-version` | `1.2` or `2004`. This is the API to prefer when the host exposes both. |
| `data-completion` | `launch` (default) or `manual`. |
| `data-mastery` | A passing percentage, 0-100. |
| `data-storage-key` | The `localStorage` key for the `save()` fallback. Defaults to the page path. Inside an LMS the learner id is added to it, so two learners on one browser do not share saved state. |
| `data-local-save="on"` | Inside an LMS, also keep `save()` state in `localStorage` and read it back when the LMS has none. Off by default, because other courses served from the same site could read it. `package --local-save` adds it. Use it only for a host that does not keep `suspend_data`. |
| `data-debug` | Logs every LMS call to the console. |
