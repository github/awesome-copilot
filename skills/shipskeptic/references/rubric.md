# ShipSkeptic rubric

The preflight score is the sum of 13 deterministic, local surface checks. It
measures launch readiness signals, not product quality or honesty. A reviewer
must inspect the evidence and run the safest available first-use check.

| Area | Signal | Points | Full-credit evidence |
| --- | --- | ---: | --- |
| Clarity | README with overview | 10 | Root README has a substantive opening paragraph explaining what the project is and does. |
| Clarity | Scannable README | 6 | At least three descriptive Markdown headings. |
| First win | Quickstart section with command | 8 | A clearly titled setup/start section plus a shell code block. |
| First win | Copy-paste command | 8 | At least one safe, runnable command appears directly in the README. |
| Proof | Product visual or live demo | 10 | A non-badge screenshot/GIF/video or a demo/playground URL. |
| Proof | Verification path | 10 | Tests exist or the README documents a real test/verification command. |
| Proof | CI workflow | 8 | A GitHub Actions workflow contains an executable `run` step. |
| Trust | Recognized license | 10 | A recognized common OSI-approved license text is present and identified. |
| Clarity | Project metadata | 8 | A standard manifest or skill frontmatter includes a name and description. |
| Trust | Contribution path | 6 | CONTRIBUTING file or a README contribution section. |
| Trust | Support/security route | 6 | SECURITY/SUPPORT file, issue template, or README support/security section. |
| Trust | Release evidence | 5 | Changelog/releases file or at least one git tag. |
| Trust | Repository hygiene | 5 | Both `.gitignore` and `.editorconfig` exist. |

Partial credit is awarded for some weak or incomplete signals. Missing evidence
gets zero. The script emits the exact evidence string used for each result.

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
