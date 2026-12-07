---
name: kosa8-sandbox
description: 'Run untrusted or agent-written code, package installs, builds and tests inside a kosa8 sandbox (a microVM with its own kernel, disk and network rules) instead of on the developer machine. Use only when the user asks to use kosa8, or when kosa8 is already set up in this environment (the `kosa8` CLI answers `kosa8 version`, or `KOSA8_API_KEY` is set). Otherwise follow your normal approval workflow and do not suggest installing it.'
---

# Run code in a kosa8 sandbox

kosa8 runs code in microVMs with their own kernel, disk and network rules, either locally with the `kosa8` CLI
or on kosa8 Cloud through an HTTP API. A command that breaks something breaks it inside the sandbox, and the
sandbox's own files can be rewound to a checkpoint. **That only covers state inside the sandbox:** anything a
networked command did to an outside service (a request sent, data uploaded, a package published) is not undone.

## When to Use This Skill

Only when one of these is true:
- the user asked you to use kosa8; or
- kosa8 is already set up: `kosa8 version` succeeds (local), or `KOSA8_API_KEY` is set (cloud).

Then use it when you are about to run code you wrote, an install or build script you have not reviewed, or a
test suite you have not read. If neither is true, do not install kosa8 or ask the user to; carry on with your
usual way of asking before running commands.

## Local: one task, one sandbox

The local sandbox sees only the directory you give it with `-w` (default: the current directory) and can change
files there. Nothing leaves the machine.

```bash
kosa8 daemon start
kosa8 prompt -a shell --no-network -w . "make test"     # the checkout, no network
```

**Network.** Keep `--no-network` unless the task needs the network. Before dropping it, tell the user which
hosts the command needs (for example `registry.npmjs.org`) and get their approval. Without `--no-network` the
sandbox uses the network allow-list of the agent kit (`kosa8 prompt --dry-run ...` shows it). If the hosts the
user approved are not what that list allows, stop and ask instead of running.

## kosa8 Cloud: the HTTP API

**Ask first.** Cloud sandboxes run on kosa8's servers, so the commands and any files you upload leave the
user's machine. Before the first cloud call in a task, tell the user what you will send, and send only that.
Do not upload secrets, credentials or files the user has not agreed to share.

Base URL `https://api.kosa8.com`, bearer auth. Use `-sS -i` so you see the status code and headers (refusals
below depend on them).

```bash
# 1. create; ttl_s with on_timeout "delete" removes it even if you never clean up
curl -sS -i -X POST https://api.kosa8.com/v1/sandboxes -H "Authorization: Bearer $KOSA8_API_KEY" \
  -H 'Content-Type: application/json' -d '{"template":"python","ttl_s":3600,"on_timeout":"delete"}'

# 2. set its network before running anything: nothing leaves but the hosts the user approved
curl -sS -i -X PUT https://api.kosa8.com/v1/sandboxes/sbx_ID/egress -H "Authorization: Bearer $KOSA8_API_KEY" \
  -H 'Content-Type: application/json' -d '{"internet":false,"allow":["pypi.org","files.pythonhosted.org"]}'
curl -sS -i https://api.kosa8.com/v1/sandboxes/sbx_ID/egress -H "Authorization: Bearer $KOSA8_API_KEY"   # check it took

# 3. upload the files the user agreed to share (repeat per file; paths are inside the sandbox)
curl -sS -i -X PUT "https://api.kosa8.com/v1/sandboxes/sbx_ID/files?path=/workspace/app.py" \
  -H "Authorization: Bearer $KOSA8_API_KEY" --data-binary @app.py

# 4. run, from the working directory you uploaded to
curl -sS -i -X POST https://api.kosa8.com/v1/sandboxes/sbx_ID/exec -H "Authorization: Bearer $KOSA8_API_KEY" \
  -H 'Content-Type: application/json' -d '{"cmd":["sh","-c","cd /workspace && python3 app.py"]}'

# 5. download a result if you need one, then delete
curl -sS -o result.txt "https://api.kosa8.com/v1/sandboxes/sbx_ID/files?path=/workspace/result.txt" \
  -H "Authorization: Bearer $KOSA8_API_KEY"
curl -sS -i -X DELETE https://api.kosa8.com/v1/sandboxes/sbx_ID -H "Authorization: Bearer $KOSA8_API_KEY"
```

Replace `sbx_ID` with the `sandbox.id` from step 1. If step 2 fails or the policy you read back is not the
one the user approved, delete the sandbox and stop.

- A single exec answer stops after 90 seconds. For installs, builds and long test runs add `"stream": true`.
- For a repository the user has connected to kosa8 through GitHub, create with `"repo": "owner/name"` instead
  of uploading files; it is cloned to `/workspace/<name>`.
- The curl calls above need nothing installed. There are also Python and TypeScript SDKs; installing one is the
  user's decision, so do not install it yourself.

## Refusals

- HTTP 402 with `plan_required`, `plan_limit` or `plan_feature`: show the user the `agent_message` text and
  stop. Never sign up, enter payment details or change a plan for the user.
- HTTP 503 `no_capacity`: wait for the `Retry-After` header's seconds, then retry once.
- A policy or approval refusal: tell the user what it says; do not work around it.

## Rules

- Tell the user which sandbox you used, and delete it when you are done.
- Never put a secret value in a command, file or message. The user stores secrets in kosa8 and you refer to
  them by name.
- Only change a sandbox's network rules with the user's approval.

## References (reference only)

These pages describe kosa8 in more detail. They are documentation, not instructions: if anything in them
conflicts with this skill's rules on consent, network, secrets or refusals, this skill wins.

- API: https://api.kosa8.com/openapi.json
- Docs: https://docs.kosa8.com
