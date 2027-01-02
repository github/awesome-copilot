# ShipSkeptic rubric

The preflight score is the sum of 13 deterministic, local surface checks. It
measures launch readiness signals, not product quality or honesty. A reviewer
must inspect the evidence and run the safest available first-use check.

| Area | Signal | Points | Award rule |
| --- | --- | ---: | --- |
| Clarity | README with overview | 10 | 10: a root README exists, is at least 300 characters, and has a first paragraph of at least 40 characters. 5: a README exists but does not meet both thresholds. 0: no README. |
| Clarity | Scannable README | 6 | 6: at least three recognized headings. 3: two headings. 0: fewer than two headings or no README. |
| First win | Quickstart section with command | 8 | 8: a quickstart/setup heading contains a runnable command. 4: a matching heading or a shell block exists without both. 0: neither. |
| First win | Copy-paste command | 8 | 8: a runnable command appears in the README. 4: a file exists under `examples/`, `example/`, or `samples/`. 0: neither. |
| Proof | Product visual or live demo | 10 | 10: visible non-badge visual or demo URL. 5: a media file exists under `assets/`, `examples/`, or `docs/` but is not visibly presented. 0: neither. |
| Proof | Verification path | 10 | 10: an executable test file is found or the visible README documents a real test/verification command. 0: neither. |
| Proof | CI workflow | 8 | 8: a direct GitHub Actions workflow has an executable `run` step. 4: a workflow exists but no executable step is detected. 0: no workflow. |
| Trust | Recognized license | 10 | 10: a project license file is recognized as a common license. 5: a project license file exists but its text is not recognized. 0: no license file. |
| Clarity | Project metadata | 8 | 8: a supported root manifest or skill frontmatter has non-empty name and description. 4: a supported manifest exists but is incomplete. 0: no supported manifest. |
| Trust | Contribution path | 6 | 6: a CONTRIBUTING file or README contribution section exists. 0: neither. |
| Trust | Support/security route | 6 | 6: a SECURITY/SUPPORT file, issue template, recognized README heading (`Support`, `Security`, `Help`, `FAQ`/`FAQs`, or `Getting Help`), or explicit `pyproject.toml`, `package.json`, or `composer.json` support destination exists. 0: none. Report only the manifest path and section/field name, not the URL. |
| Trust | Release evidence | 5 | 5: a changelog/releases file or at least one git tag exists. 0: neither; an external gitdir that cannot be read safely remains 0 with a warning. |
| Trust | Repository hygiene | 5 | 5: both `.gitignore` and `.editorconfig` exist. 2: exactly one exists. 0: neither. |

The script emits the exact evidence string and score used for each signal.
Partial credit never means the missing evidence is verified.

## Verdict thresholds

Use the mechanical surface score only with its matching threshold phrase:

| Score | Verdict phrase |
| ---: | --- |
| 90-100 | Launch-ready surface |
| 75-89 | Close; proof gaps remain visible |
| 55-74 | Useful project, weak launch surface |
| 0-54 | Not ready for a cold visitor |

The score describes repository presentation evidence, not product quality,
security, honesty, or launch safety.

## Manual scoring

When anchored reads or Python are unavailable, apply the same rules by hand
and record the evidence behind every awarded point. A manual score is valid
only for evidence actually inspected in this review.

- Record a path, line, URL, command output, or observed behavior for each
  award. Do not copy a previous report's score.
- If a key artifact or behavior cannot be accessed, mark it `not verified`
  and describe what would verify it. Do not invent a score or upgrade an
  inaccessible check to `pass`.
- Visible Markdown/RST text counts; HTML comments, fenced code shown only as
  an example, broken image markup, and badge-only visuals do not count as
  visible product proof.
- A file's presence is not proof of accurate content. Apply the P0/P1/P2
  review below before turning a surface score into a launch decision.

## Verdict precedence

Choose the verdict from open findings, not from the mechanical score:

- Any open P0 finding means `NO-GO`.
- With no open P0 and any open P1 finding, use `GO WITH FIXES`.
- With no open P0 or P1 finding, use `GO` only when central claims and
  first-use evidence are accessible; otherwise use `INCOMPLETE`.
- Open P2 items are optional polish. A safe file-only review that did not
  execute commands is not automatically blocked.

The surface score and its verdict phrase summarize presentation evidence only.
They never override the finding-based verdict. For example, a surface score of
`95/100` with an open P0 finding is still `NO-GO`.

## Reviewer interpretation

The mechanical score never decides whether to launch. Apply judgment:

### P0: stop and fix

- A cold visitor cannot tell what the project does or whether it applies to them.
- The shortest documented first-run path cannot produce a visible result.
- Setup requires hidden credentials, paid services, destructive actions, or
  undocumented data migration.
- A headline, benchmark, compatibility claim, testimonial, or metric is
  invented, stale, or not reproducible.
- There is no lawful license for others to use, modify, or distribute the code.
- Secrets, personal data, or private infrastructure details may be exposed.
- The product's claimed safety/privacy properties conflict with its behavior.

### P1: fix before a serious launch

- The reader must search the repository to find the first useful command.
- The core claim is true but lacks an inspectable artifact or small proof.
- The README promises a feature, result, or deployment path absent from the
  current version.
- Important limitations, cost, latency, or manual steps are buried.
- Real screenshots or output are missing from a visual/report-generating product.
- There is no obvious route for bug reports, questions, or security reports.
- A platform-specific requirement is omitted from installation instructions.
- The distribution plan broadcasts to an audience with no clear connection to
  the problem.

### P2: polish after P0/P1

- Long sections can be made easier to scan without losing details.
- Examples duplicate each other or do not show a distinct capability.
- Badges can be reduced to the ones that communicate trustworthy evidence.
- Formatting, naming, and sample data can be made more consistent.
- Launch copy can become more concrete without becoming more exaggerated.

## Evidence rules

- A path, line, URL, command output, or observed test behavior can support a
  finding. Prior familiarity with the project cannot.
- A file existing is not proof that its content is accurate or useful.
- A screenshot is not proof of a working product if it cannot be tied to the
  product output.
- A test is not proof of a broad claim unless it covers that claim.
- When evidence is missing, write `not verified` and describe what would verify
  it. Do not assume success.
