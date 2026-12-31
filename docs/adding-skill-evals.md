# Adding skill evals

A skill eval checks what Copilot actually does with a skill, not just whether `SKILL.md` is well formed. It gives Copilot a realistic task with the skill installed, then grades the result, such as the files it wrote and whether it invoked the skill.

Evals in this repository use [Vally](https://aka.ms/vally). This guide covers the conventions for this repository. Vally's own documentation is the reference for the spec format and graders.

> [!NOTE]
> Skill evals are a pilot. They are optional, and the eval check is advisory: a failing eval doesn't block a PR. We expect to require an eval for new and changed skills in the future.

## Where evals live

Each skill has at most one eval spec, mirroring the `skills/` folder:

```text
skills/<skill-name>/SKILL.md
evals/skills/<skill-name>/eval.yaml
evals/skills/<skill-name>/fixtures/...   # optional input files
```

The root [`.vally.yaml`](../.vally.yaml) configures eval discovery and the `smoke` and `full` suites. You don't need to edit it, or any workflow, to add an eval.

## Write the eval

Start from an existing eval, such as [`evals/skills/editorconfig/eval.yaml`](../evals/skills/editorconfig/eval.yaml). A minimal spec looks like this:

```yaml
name: my-skill
description: Checks that my-skill produces X from Y.
version: "1.0"
type: capability

defaults:
  runs: 1
  timeout: 2m
  executor: copilot-sdk
  model: claude-sonnet-5.5

agent_environment:
  skills:
    - ../../../skills/my-skill
  files:
    - src: fixtures/input.md
      dest: input.md

stimuli:
  - name: describe-the-task
    prompt: |
      Use the my-skill skill to ...
    tags:
      assets: skill:my-skill
      control: positive
      suite: smoke
    graders:
      - type: completed
      - type: skill-invocation
        config:
          required: [my-skill]
      - type: file-matches
        config:
          path: output.md
          pattern: '(?m)^# Expected heading\s*$'
      - type: diff-not-contains
        config:
          pattern: '(?m)^diff --git a/input\.md '
```

Follow these conventions:

- **Name:** `name` matches the skill folder name.
- **Defaults:** keep `executor: copilot-sdk` and pin `model: claude-sonnet-5.5`, so results are comparable across skills and runs.
- **Skill path:** `agent_environment.skills` points at the skill under test with `../../../skills/<skill-name>`. CI swaps in the base branch version of that folder to compare before and after.
- **Fixtures:** put input files in `fixtures/` and copy them in with `agent_environment.files`. Keep them small and synthetic, with no real secrets or personal data.
- **Tags:** every stimulus sets `assets: skill:<skill-name>`, `control: positive` and `suite: smoke`. The `smoke` suite should have one representative case per skill.
- **Required graders:** every stimulus includes `completed` and `skill-invocation` (with `required: [<skill-name>]`), plus graders that check the output.
- **Scoring:** don't add a `scoring` block. Every grader must pass for the eval to pass. Vally 0.23 deprecates `scoring.threshold`, and strict lint rejects it.

## Choose graders

Prefer deterministic graders that check the result the skill should produce. The evals here use these built-in graders:

| Grader | Use it to check |
| --- | --- |
| `completed` | The session finished without errors. |
| `skill-invocation` | Copilot invoked the skill. |
| `file-exists` | An expected output file was created. |
| `file-matches` / `file-not-matches` | An output file does or doesn't contain a regex match. |
| `diff-not-contains` | Files that must stay unchanged weren't edited. |

See Vally's [graders reference](https://microsoft.github.io/vally/reference/graders/) and [choosing graders guide](https://microsoft.github.io/vally/guides/choosing-graders/) for the full list, including LLM-judged graders.

Tips for useful graders:

- **Check behaviour, not wording.** Test the structure and facts the skill should produce, and accept reasonable variations such as code fence labels or indentation.
- **Scope regexes tightly.** For example, require a setting inside its section, or table rows inside the right heading. Use inline flags such as `(?m)` and `(?s)`.
- **Test the patterns both ways.** Before committing, confirm each regex matches a correct output and rejects a plausibly wrong one. A grader that can't fail tests nothing.
- **Don't give the answer away.** The prompt should describe a realistic request. If it spells out every detail the graders check, the eval measures the prompt, not the skill. Keep instructions the eval needs to be reliable, such as an exact output filename, and confirm the eval still passes consistently.

## Validate locally

You need Node.js 22.15 or later. Lint the spec first, the same way CI does:

```bash
npx --yes @microsoft/vally-cli lint --eval-spec evals/skills/<skill-name>/eval.yaml --strict
```

Running the eval needs a GitHub account with Copilot and uses your own Copilot requests. Set up authentication with Vally's [runtime setup](https://microsoft.github.io/vally/get-started/runtime-setup/), then run it several times to check that it passes reliably:

```bash
npx --yes @microsoft/vally-cli eval \
  --eval-spec evals/skills/<skill-name>/eval.yaml \
  --runs 3 \
  --output-dir evals/results
```

`evals/results/` is ignored by Git. Each run saves the workspace diff and session events there, which help you work out why a grader failed. See Vally's [debugging evals guide](https://microsoft.github.io/vally/guides/debugging-evals/) for more.

A trial that errors, for example with "Session disconnected", isn't a grader failure. Rerun it rather than changing the spec.

## What happens on your pull request

- **Lint, all PRs:** the skill validation workflow strictly lints the eval specs for changed skills and evals, including on fork PRs.
- **Eval run, same-repository PRs only:** for each changed skill or eval with a matching `eval.yaml`, the skill eval workflow runs the eval against the base branch skill and against your version. It then posts one comment comparing the two.
- **Fork PRs:** the eval run is skipped. Running evals spends the repository's Copilot requests, so they don't run automatically on fork PRs. Validate your eval locally and include the results in your PR description.

Maintainers can find the CI details in [Submission gate](maintainers/submission-gate.md).

## Learn more

- [Vally documentation](https://aka.ms/vally)
- [Writing eval specs](https://microsoft.github.io/vally/guides/writing-eval-specs/)
- [Eval spec reference](https://microsoft.github.io/vally/reference/eval-spec/)
- [`.vally.yaml` reference](https://microsoft.github.io/vally/reference/vally-yaml/)
