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
