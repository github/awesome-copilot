---
name: kosa8-sandbox
description: 'Run untrusted or agent-written code, package installs, builds and tests inside a kosa8 sandbox (a microVM with its own kernel, disk and network rules) instead of on the developer machine. Use when you are about to execute code you generated, install dependencies from an unfamiliar repository, run a test suite you have not reviewed, or need several identical copies of an environment at once.'
---

# Run code in a kosa8 sandbox

kosa8 runs code in microVMs with their own kernel, disk and network rules. It works locally with the
`kosa8` CLI (Apple-silicon Mac, x86-64 Linux, Windows 11 through WSL2) or on kosa8 Cloud through an HTTP API.
Anything that goes wrong inside the sandbox stays there and can be rewound to a checkpoint.

## When to Use This Skill

- You wrote code and are about to run it for the first time
- A task needs `npm install`, `pip install` or a build script from a repository you have not reviewed
- A command needs the network but should only reach a few named hosts
- You need the same prepared environment several times (parallel tests, evals)

## Prerequisites

- Local: the kosa8 CLI. Check with `kosa8 version`. If it is missing, tell the user it installs with
  `curl -fsSL https://kosa8.com/install | sh`. Do not install it yourself.
- Cloud: an API key in the `KOSA8_API_KEY` environment variable, created by the user at https://app.kosa8.com.
  Never ask the user to paste the key into the chat.

## Local: one task, one sandbox

```bash
kosa8 daemon start
kosa8 prompt -a shell --no-network "make test"     # a plain command in a fresh sandbox, no network
```

Drop `--no-network` only when the task needs the network.

## kosa8 Cloud: the API

Base URL `https://api.kosa8.com`, bearer auth, OpenAPI at `https://api.kosa8.com/openapi.json`.

```bash
# create (ttl_s with on_timeout delete removes it even if you never clean up)
curl -s -X POST https://api.kosa8.com/v1/sandboxes -H "Authorization: Bearer $KOSA8_API_KEY" \
  -H 'Content-Type: application/json' -d '{"template":"python","ttl_s":3600,"on_timeout":"delete"}'

# run a command in it (replace sbx_ID with the id from the create answer)
curl -s -X POST https://api.kosa8.com/v1/sandboxes/sbx_ID/exec -H "Authorization: Bearer $KOSA8_API_KEY" \
  -H 'Content-Type: application/json' -d '{"cmd":["python3","-c","print(6*7)"]}'

# delete it when done
curl -s -X DELETE https://api.kosa8.com/v1/sandboxes/sbx_ID -H "Authorization: Bearer $KOSA8_API_KEY"
```

- A single exec answer stops after 90 seconds. For installs, builds and long test runs add `"stream": true`.
- Copies of a prepared sandbox: `POST /v1/sandboxes/{id}/fork` with `{"n": N}`.
- Python SDK: `pip install kosa8`, then `from kosa8 import Kosa8Cloud`.

## Refusals

- HTTP 402 with `plan_required`, `plan_limit` or `plan_feature`: show the user the `agent_message` text
  and stop. Never sign up, enter payment details or change a plan for the user.
- HTTP 503 `no_capacity`: wait for the `Retry-After` seconds, then retry.
- A policy or approval refusal: tell the user what it says; do not work around it.

## Rules

- Tell the user which sandbox you used, and delete it when you are done.
- Never put a secret value in a command or file. The user stores secrets in kosa8 and you refer to them by name.
- Only change a sandbox's network rules when the user asked for it.

## References

- Agent guide: https://kosa8.com/AGENTS.md
- Docs as Markdown: https://docs.kosa8.com/llms.txt
