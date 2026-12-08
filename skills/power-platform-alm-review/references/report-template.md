# Report template

Produce the final review in this exact structure. Replace the bracketed placeholders, keep the section order, and keep empty sections
with "None found." so readers can see the area was reviewed.

- Report **only verified findings**. Each one must name the file (and line when known) and quote short, redacted evidence.
- Count a finding once per section, but it can appear in several sections. For example, CR-002 is both a deployment blocker and
  Critical.
- Merge repeated occurrences of the same rule in the same component into one entry that lists the locations.
- Never print secrets: keep the scanner's redaction (`abcd…[redacted]`).
- Mark judgement-based items from the manual review checklist with **(manual review)**.

````markdown
# ALM REVIEW — [Solution display name] ([UniqueName]) v[version]

**Scope:** [path reviewed] · [XML | YAML | exported .zip] format · [n] solution(s) · pipelines: [list or "none found"] · deployment settings: [list or "none found"]
**Verdict:** [Not deployable as-is | Incomplete review | Deployable with fixes | Ready to promote] — [one-sentence justification]

| Category | Count |
|---|---|
| Critical | [n] |
| Warnings | [n] |
| Environment-specific dependencies | [n] |
| Deployment blockers | [n] |

## Deployment blockers
[Issues that will make an import fail or leave the solution non-functional in the target. Critical blockers first.]

1. **[RULE-ID] [Short title]** — [component]
   - **Where:** `path/to/file:line`
   - **Evidence:** `short quote`
   - **Impact:** [what breaks, in which stage]
   - **Fix:** [specific action]

## Critical
[Same item format. Includes security exposures and blockers.]

## Warnings
[Same item format.]

## Environment-specific dependencies
[Table of everything that differs per environment and how it should be supplied.]

| Value / component | Where | Currently | Should be supplied by |
|---|---|---|---|
| SharePoint site for Orders list | `Workflows/SyncOrders-….json:44` | Hard-coded `https://contoso.sharepoint.com/sites/dev` | Data source environment variable `cts_OrdersSite` + per-stage settings file |

## Recommended remediation
[Ordered plan. Group by owner/phase: 1) unblock deployment, 2) remove security exposure, 3) externalize configuration, 4) pipeline hardening, 5) hygiene. Each step names the rule IDs it resolves and links the Microsoft Learn reference.]

1. **Unblock deployment** — … (resolves CR-002, DEP-002)
2. **Remove secrets** — … (resolves DPL-003, SEC-001)
3. **Externalize configuration** — … (resolves URL-002, ENV-001)
4. **Harden the pipeline** — … (resolves DPL-001, DPL-002, DPL-005)
5. **Hygiene** — … (resolves LAY-006, CR-005)

## Inventory
| Item | Value |
|---|---|
| Publisher / prefix | [name] / `[prefix]` |
| Package type in source | [Unmanaged / Managed / Both] |
| Components | [n] tables, [n] cloud flows, [n] canvas apps, [n] agents, [n] custom connectors, … |
| Environment variables | [n] ([n] with committed values, [n] secret) |
| Connection references | [n] ([n] unused) |
| Connectors used (check DLP) | `shared_…`, … |
| Missing dependencies | [list of required solutions] |

## Informational
[Optional short list of Info-level findings worth knowing; omit trivial ones.]

## Scope, assumptions and limitations
- Static review of source files only. No environment was queried, so DLP policies, actual connections, installed base solutions and runtime behavior were not verified.
- [Findings dismissed as false positives during triage, with a one-line reason each.]
- [Anything not reviewed, such as plug-in source code outside the solution, or a pipeline in another repository.]
````

## Verdict guidance

Apply the first row that matches, top to bottom:

| Verdict | Use when |
|---|---|
| Not deployable as-is | Any verified, unmet deployment blocker of Critical or Warning severity (Info findings never decide the verdict; a DEP-003 deployment-order requirement counts only when nothing shows the required solution is installed or deployed first), any Critical security finding, or an unmanaged package that is the intended release artifact for Test/Production (the DPL-001 rule applies even when no pipeline imports it: check the inventory's package type) |
| Incomplete review | No verified blocker or Critical security finding, but the scan was incomplete (`complete: false`, SCN-001), no solution was found (`solutions` is empty, exit code 1: ask for a valid solution path), the scanner could not be run at all (manual review without Python), or a Critical or Warning finding could not be verified during triage (for example an archive member over the read limit): readiness cannot be stated. List what was not covered or verified and what is needed |
| Deployable with fixes | No blockers and the scan was complete, but at least one verified Warning remains: environment-specific misbehavior (hard-coded values, committed env var values, missing settings for some stages) or an ALM-practice Warning (for example LAY-002) that should be fixed before or soon after promotion |
| Ready to promote | Only Info findings remain and the scan was complete (no SCN-001) |
