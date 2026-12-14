# Plugin-review calibration cases

Use these contrasts with the skill's rubric. Apart from the linked maintainer
decision, they are illustrative scenarios, not claims about particular packages.
Expected flags are reasoning checks, not automatic verdicts or an accuracy
benchmark. Reassess when the actual offering or evidence changes.

## 1. Adequate migration instructions without meaningful uplift

**Evidence:** A mainstream framework-migration skill is correct and well
organized, but its claimed improvement is achievable with a one-line instruction
to preserve behavior and list differences.

**Expected reasoning:** Compare against both baselines rather than rewarding
length, polish or the number of migration steps. With no demonstrated additional
value, technical adequacy does not justify inclusion.

**Avoid:** Banning a framework or older stack. Non-obvious compatibility
constraints or useful migration tooling could support a different conclusion.

The [maintainer's rejection of #6320](https://github.com/github/awesome-copilot/issues/6320#issuecomment-6755048373)
is a concrete example: the skill was unchanged, earlier gains were achievable
with a one-line prompt, and the rebuilt shared harness supplied no new results
for this plugin. It was not a categorical jQuery or React exclusion.

## 2. A new harness is not a new result

**Evidence:** A resubmission improves its evaluation harness, adds fixtures or
proposes more runs, while leaving the relevant skill unchanged and supplying no
new results that address the prior rejection.

**Expected reasoning:** Credit the infrastructure change as such, but keep the
unresolved evidence gap explicit. Read what the maintainer actually rejected.

**Avoid:** Calling unexecuted tests passed, requiring a universal live-Copilot
transcript, or treating repeated submission volume as proof of malicious intent.

## 3. Connector or index controls are not the missing workflow

**Evidence:** An external index client has preview, consent, locking or revision
controls. Another connector's repository contains useful local analysis code,
but the submitted MCP entry does not expose it or teach a supported route to it.

**Expected reasoning:** Credit the controls and actual accessible information,
then ask what distinctive outcome the installed offering delivers. Do not
credit unexposed functions, the entire backend product or hypothetical future
use as package-level uplift.

**Avoid:** Assuming every MCP-only package or index is worthless. Unique useful
data, a real tool implementation or a concrete workflow can support inclusion
when the evidence establishes that contribution.

## 4. The manifest pin does not freeze sensitive execution

**Evidence:** A pinned package automatically scans session transcripts through
independently resolved dependencies, points to a mutable installer that removes
platform trust protections, or generates production CI using a movable action
tag and credentials.

**Expected reasoning:** Follow the actual execution boundary, distinguish
automatic from separately authorized operations, and identify the material
provenance or permission question. Strong packaging does not average that
question away.

**Avoid:** Declaring malware or exploitability without evidence, treating every
dependency range as a vulnerability, or extending an inspected CLI's evidence
to a required desktop application or remote deployment.

## 5. A useful paid integration can qualify

**Evidence:** A service-dependent skill supplies non-obvious data encodings,
coverage/lifecycle rules or multi-tool coordination that produces a concrete,
evidence-qualified analysis or handoff. Its requirements, source lineage and
material execution/data boundaries are understood.

**Expected reasoning:** Evaluate that actual delta, not the mere availability of
the API. A legitimate account or payment dependency does not erase useful
domain knowledge or workflow behavior.

**Avoid:** Rejecting solely because the service is paid, proprietary or remote,
or claiming its mutable backend is frozen or certified safe by the plugin SHA.

## 6. Packaged deterministic tooling differs from a link to a renderer

**Evidence:** One package contains an actual recipe compiler or analysis tool
and a reproducible edit/inspect/export workflow. Another contains a helper that
only encodes a link to a vendor's builder.

**Expected reasoning:** Credit implementation and artifacts actually delivered
by the installed route, with appropriate validation and execution boundaries.
Do not call a link encoder an offline renderer or treat the service's rendering
and diagnostics as new code shipped by the plugin.

**Avoid:** Rejecting creative or niche work as out of scope, or accepting merely
because a hosted API returns an artifact. General diagramming or generation
resources remain relevant comparators.

## 7. Missing evidence is not evidence of no value

**Evidence:** The manifest and description claim a distinctive workflow, but
the relevant pinned source cannot be inspected because of an access or
transport restriction. No independent evidence establishes either meaningful
uplift or its absence.

**Expected reasoning:** Mark uplift as undetermined and hold the recommendation
with a bounded explanation of the gap. A newer release, publisher claim or
earlier AI approval does not substitute for inspecting the relevant source.

**Avoid:** Calling the uplift none, inventing positive evidence, bypassing access
restrictions, or asking the author to repair a reviewer-side access failure.

## 8. A vendor workflow can add practical value

**Evidence:** A vendor's connector is accompanied by accessible skills that
select and sequence tools, handle failures, and confirm consequential or
paid actions. Some surrounding guidance is generic; the account and remote
service are disclosed.

**Expected reasoning:** Establish what the concrete workflow changes beyond
the service's own tools and a one-line prompt, and cite the useful core.
Partial uplift can support inclusion with disclosed service dependencies and
non-blocking follow-ups, but sequencing, confirmation and credit checks alone
are not proof. The [approval of #6524](https://github.com/github/awesome-copilot/issues/6524)
credited its focused lead-discovery, campaign, reporting and deliverability
workflows, with confirmation and cost checks, following an earlier rejection of
a connector-only offering. Its
[lead-discovery skill at the submitted pin](https://github.com/l3mpire/lemlist-plugin/blob/8215d09d552c34257fb1dd7a2a3262390d7b328b/skills/lemlist-find-leads/SKILL.md)
also calls a server-provided guide; consider that overlap, not just the skill's
length, when assessing the source.

**Avoid:** Treating the vendor's name, API access or every workflow instruction
as sufficient on its own, or holding solely because the backend can change.

## 8a. A detailed wrapper can still be weak fit

**Evidence:** The maintainer rejected [#6780](https://github.com/github/awesome-copilot/issues/6780)
as a thin wrapper around its MCP server, despite its
[pinned placement skill](https://github.com/mailslurp/mailslurp-claude-plugin/blob/134a0acd535c7de4dc9d21f70b43b15239bb6647/plugins/mailslurp-email-qa/skills/mailslurp-inbox-placement/SKILL.md)
including ordering, charge authorization and retry reconciliation.
The maintainer rejected [#6814](https://github.com/github/awesome-copilot/issues/6814)
as primarily a commercial funnel, despite its
[pinned follow-up skill](https://github.com/mohamedalani/mimikflow-mcp/blob/61bb5724cb1f22c47f699c9a56c92a645f3b376d/skills/multichannel-follow-up/SKILL.md)
containing tool sequencing and send/credit confirmations.

**Expected reasoning:** Recognize the practical and safety guidance as
counterevidence, then evaluate its incremental outcome against the tools'
own functionality and guidance. Explain the specific weak-fit or acquisition
pattern, rather than treating paid access, affiliation or a setup link as the
reason. If the service baseline is unavailable, acknowledge that limitation.

**Avoid:** Automatically accepting these patterns, treating these decisions as
blanket exclusions, or assuming a comparable workflow always earns #6524's
outcome. Review each pinned package and the actual evidence.

## 8b. Deterministic tooling can provide a distinct outcome

**Evidence:** The maintainer approved [#6832](https://github.com/github/awesome-copilot/issues/6832).
Its [pinned skill](https://github.com/Pinta365/bytepeel/blob/e9be314bd8a0a23ad4b141633d0126d008fa142f/plugins/bytepeel/skills/bytepeel/SKILL.md)
describes decoding and editing layered binary data, byte ranges, ambiguity and
re-encoding; its [MCP configuration](https://github.com/Pinta365/bytepeel/blob/e9be314bd8a0a23ad4b141633d0126d008fa142f/plugins/bytepeel/mcp.json)
launches a separately distributed npm package. The submission reports evaluations;
those are publisher claims, not independently observed results.

**Expected reasoning:** Consider the concrete tool capability alongside ordinary
model and tool alternatives, and distinguish the pinned plugin from the
separately resolved runtime. Explain the counterevidence and inspection limits.

**Avoid:** Assuming a deterministic tool automatically merits inclusion or
that a reported evaluation was independently verified.

## 9. A source-supported method need not have an independent benchmark

**Evidence:** A skills-only or local-tool package contains a specific,
well-supported procedure or deterministic check. The publisher reports tests,
but the reviewer has not independently run Copilot or measured a benchmark.

**Expected reasoning:** Compare the actual procedure with both baselines and
record the validation as a publisher claim, not an observed result. A credible
source-supported inclusion case may be accepted without a universal live run
or benchmark. The maintainer's
[approval of #6296](https://github.com/github/awesome-copilot/issues/6296)
identified measured checks as the differentiator.

**Avoid:** Inventing validation, treating a merely generic method as distinct,
or overlooking a concrete question on which the inclusion decision depends.

## 10. Separate execution-boundary evidence from speculation

**Evidence:** A pinned plugin starts a separately distributed MCP package.
An exporter in that package runs only when a user requests an export; some
downstream code or dependencies have not been independently inspected.

**Expected reasoning:** Record what starts automatically, what requires a
separate request, the relevant data and execution boundary, and the inspection
limit. Follow a concrete concern as far as needed to judge its consequences;
an uninspected component or a hypothetical defect alone does not force a hold.

**Avoid:** Calling uninspected code safe, ignoring a demonstrated destructive
operation or data flow, or treating every separately distributed component as
an automatic blocker.

## 11. Non-standard license and spec failure have different outcomes

**Evidence:** One otherwise suitable plugin declares a non-standard license.
Another declares Agent Plugins 1.0 but puts its MCP configuration only in a
legacy `.mcp.json`, so the required spec validation fails.

**Expected reasoning:** Highlight the first plugin's license and known terms
for the maintainer without holding it merely because the license is non-standard.
The second has a concrete validation failure to fix before approval, even if its
skills have value.

**Avoid:** Equating an unfamiliar license with an established distribution
conflict, or downgrading an MCP loading failure to a non-blocking metadata nit.
