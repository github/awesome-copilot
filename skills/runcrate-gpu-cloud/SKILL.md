---
name: runcrate-gpu-cloud
description: Provision, manage, run jobs on, and terminate on-demand cloud GPU instances via the Runcrate CLI and remote MCP server. Use when the user asks to check live GPU stock or hourly rates, launch a GPU VM or container for training, fine-tuning, RL, or vLLM/SGLang serving, run auto-stopping GPU jobs, attach persistent volumes, or connect an AI coding agent to Runcrate over MCP.
metadata:
  author: runcrateai
  version: "1.0"
---

# Runcrate GPU Cloud

Practical workflow for launching and managing cloud GPU workloads on Runcrate using the open-source CLI (`runcrateai/runcrate-cli`) or remote Streamable HTTP MCP server (`runcrateai/runcrate-mcp`).

## Requirements and Billing Constraints

- **Prepaid usage-based billing:** Runcrate has no free tier; instances and jobs bill against a prepaid workspace credit balance.
- **Rotating live inventory:** On-demand GPU availability and hourly prices change continuously across regions. Always query live availability before choosing a GPU type or region.
- **Stop billing explicitly:** Running instances bill until terminated. Always set `--max-runtime` and `--idle-stop` for unattended runs, or use `runcrate run` for jobs that terminate automatically on exit.
- **Persistent storage:** Ephemeral root disks are deleted on instance termination. Attach a storage volume (`--volume <id>`, mounted at `/workspace`) to keep datasets and checkpoints between runs. Note that volumes apply to supported VM configurations and are not universal across every GPU SKU.

## Setup

### CLI Installation

Install via Homebrew (macOS / Linux):

```bash
brew install runcrateai/tap/runcrate
```

Prebuilt binaries for Linux, macOS, and Windows are published on the [runcrate-cli releases page](https://github.com/runcrateai/runcrate-cli/releases).

Authenticate via browser login:

```bash
runcrate login
```

### Remote MCP Server (Streamable HTTP + OAuth)

Connect an MCP-compatible coding client (no static API key required; authenticates via OAuth in the browser):

```bash
runcrate mcp install
```

Or configure the remote Streamable HTTP endpoint directly:

- Endpoint: `https://mcp.runcrate.ai/mcp`
- Docs: [Runcrate MCP Setup](https://www.runcrate.ai/docs/mcp/setup)

## Core Workflows

### 1. Check Live GPU Stock and Prices

Inspect live on-demand pricing and available GPU counts before launching:

```bash
runcrate instances types
runcrate instances types --gpu H100 --json
runcrate instances types --gpu H200 --json
runcrate instances types --gpu RTXPro6000 --json
```

Public unauthenticated pricing feed (useful for scripts and cost estimation):

```bash
curl -sS https://www.runcrate.ai/api/gpu-pricing
```

### 2. Run One-Shot Auto-Stopping GPU Jobs (Recommended for Batch Training / Eval)

`runcrate run` provisions a GPU, syncs local code or clones a git repo into `/workspace/code`, runs the command, streams logs, and terminates the instance as soon as the command finishes:

```bash
# Quick smoke test
runcrate run --gpu A4000 -- nvidia-smi

# Fine-tuning or RL job with persistent volume and hard runtime cap
runcrate run --gpu H200 --volume <volume-id> --max-runtime 4h --env HF_TOKEN -- \
  'python train.py --output-dir /workspace/outputs'

# Upload a reviewed staging directory (never pass a repo root containing .env, keys, or private datasets)
runcrate run --gpu H100,A100-80GB --code ./eval_src --retries 2 --max-runtime 2h -- \
  'python eval.py'

# Detached run + log streaming
runcrate run --gpu L40S -d --max-runtime 3h -- 'python sweep.py'
runcrate jobs logs <job-id> -f
runcrate jobs cancel <job-id>
```

### 3. Launch Interactive GPU Instances with Guardrails

Use `instances create` for interactive debugging, vLLM/SGLang serving, or notebooks, and always include `--max-runtime` and `--idle-stop`:

```bash
# Check available OS templates and volumes first
runcrate templates
runcrate volumes list

# Launch with automatic idle-stop and max-runtime guardrails
runcrate instances create \
  --name dev-h100 \
  --gpu H100 \
  --volume <volume-id> \
  --max-runtime 6h \
  --idle-stop 30m

# Inspect status, SSH in, and copy files
runcrate instances status dev-h100
runcrate ssh dev-h100
runcrate ssh dev-h100 -- nvidia-smi
runcrate cp ./dataset.jsonl dev-h100:/workspace/dataset.jsonl

# Terminate when finished to stop billing
runcrate instances delete dev-h100
```

### 4. Multi-GPU Nodes and Multi-Node Clusters

Request multi-GPU nodes with colon syntax (`--gpu H100:8`, `--gpu B300:8`, `--gpu MI355X:8`) or provision multi-node clusters:

```bash
# Single 8-GPU node
runcrate instances types --gpu H200 --json
runcrate instances create --name node-8x --gpu H200:8 --max-runtime 8h --idle-stop 30m

# Multi-node cluster workflow (run inside a script or subshell so cleanup deletes only the cluster ID created by this run on exit or interrupt)
runcrate clusters offers --gpu H100:8 --nodes 4
(
  set -euo pipefail
  command -v jq >/dev/null || { echo "jq is required to capture the cluster ID" >&2; exit 1; }
  CLUSTER_ID=""
  cleanup() {
    if [ -n "${CLUSTER_ID}" ] && [ "${CLUSTER_ID}" != "null" ]; then
      runcrate clusters delete "${CLUSTER_ID}" --yes
    fi
  }
  trap cleanup EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  CLUSTER_ID="$(runcrate clusters create --name train-cluster --offer <offer-id> --nodes 4 --stack slurm --json | jq -er '.id')"
  runcrate clusters test "${CLUSTER_ID}"
)
```

### 5. Monitor Spend and Guardrails

Check balance and burn rate before starting large multi-GPU runs:

```bash
runcrate billing balance
runcrate billing usage
runcrate ps
```

## Troubleshooting

- **GPU out of stock in preferred region:** Re-run `runcrate instances types --gpu <model>` without a region filter, or pass fallback GPUs to `runcrate run --gpu H100,H200,A100-80GB`.
- **Lost files after auto-stop:** `--idle-stop` and `--max-runtime` terminate instances by default. Always create a volume (`runcrate volumes create --name data --size 100`) and write outputs under `/workspace`.
- **Unattended cost overrun:** Prefer `runcrate run` over `runcrate instances create` whenever a job has a clear exit condition, and always pass `--max-runtime`.

## References

- [CLI Instances Documentation](https://www.runcrate.ai/docs/cli/instances)
- [Instance Guardrails Documentation](https://www.runcrate.ai/docs/instances/guardrails)
- [Managing Instances](https://www.runcrate.ai/docs/instances/managing)
- [Persistent Storage Volumes](https://www.runcrate.ai/docs/storage/overview)
- [Billing and Pricing Docs](https://www.runcrate.ai/docs/billing/pricing)
- [CLI Source Repository](https://github.com/runcrateai/runcrate-cli)
- [MCP Server Repository](https://github.com/runcrateai/runcrate-mcp)
