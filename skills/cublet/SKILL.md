---
name: cublet
description: Diagnose macOS disk space and growth (System Data, Xcode, Docker, AI tools, Downloads), reclaim verified rebuildable caches, compare APFS allocation and free space, review app uninstall, or configure Cublet Cleaner MCP. Skip Mac-wide work for exact project-local generated paths and for non-macOS disks, RAM, Git history, or database maintenance.
metadata:
  managed_by: "cublet-app"
---

# Cublet

## Route by intent

- **Goal-driven recovery** ("没空间了，帮我清理 50G", "clean caches to free 30 GiB"): confirm the affected volume and goal, then start **one** bounded `scan` on Home or the target volume. Read `scan_poll` and `scan_view` before any additional subpath scans. When the user explicitly asks to clean/free space, advance continuously through verified idle L1 rebuildable dev caches (and verified redundant L2 build artifacts if still short) without asking per category; if the user only reports a symptom ("build failed for lack of space") without asking to delete, scan first and confirm deletion scope before mutating. Recheck observed available space after each cleanup and stop as soon as the goal is met.
- **Read-only diagnosis or growth**: use the same bounded scan and inspection sequence. Measure and report only. **Vague cleanup** ("clean whatever junk") is read-only until one focused question resolves the target/scope. Connection alone never authorizes deletion.
- **Exact project-local generated directories**: handle only the named paths and verify. Skip Mac-wide scanning and Cublet MCP unless asked. For targeted Rust/Go cache recovery, use the native guards below and stay within the authorized scope.
- **App uninstall** is a separate two-turn review. Discover and list every copy by exact absolute path with `search_applications`. Use `get_cleanup_disposition` and preview only the intended copy with `preview_app_uninstall`. Show mode, default-checked items, and **every unchecked app-name-only Application Support path, size, and shared-data risk**. Wait for explicit confirmation of exact paths, impact, and selections. Only then execute with matching `mode`, exact approved `selectedIds`, and `confirmed: true`.

## Goal-driven cleanup tiers

- **L1 · Pure rebuildable dev caches.** Use Cublet's guarded `cleanup_preview` → `cleanup_execute` or `reclaim_space` for idle Rust `target/` and Go `go-build`. Include verified idle custom Cargo targets (e.g. `.cargo-target*`); for a name the native provider does not support, verify owner and build users/locks independently before using scoped `cargo clean`. If a native guard retains an active, locked, or unknown target, record the reason and immediately move to the next safe item.
- **More L1.** Verify actual use, rebuild cost, active processes and locks, then use cache-specific native steps for idle Xcode `DerivedData`, unavailable simulators (`xcrun simctl delete unavailable`), npm/pnpm/bun/uv/pip/Homebrew/CocoaPods/Gradle/Cargo caches, and reproducible idle `node_modules` or `.venv`. Cublet has no native cleaner for these. Protect dependency sources, lockfiles, and unique data. Quit the relevant app/build before cleaning its cache.
- **L2 · Old outputs and installers.** Enter only if L1 falls short. Verify expired local build artifacts/test bundles (old `.apk`, `.ipa`, `.dmg`, release staging, retired worktree build outputs) and already-installed `.dmg`/`.xip` in Downloads. Prove they are redundant, not merely old by mtime. Never touch Xcode `Archives`, source files, signing certificates, or whole Git worktrees with source or uncommitted work.
- **L3 · Hands off.** Never delete personal files, WeChat/chat media, Photos, installed apps, or stateful stores automatically. Do not interrupt recovery to propose personal media or documents while L1/L2 remain. **Never raw `rm -rf`** `Docker.raw`, running Cursor `state.vscdb`, Ollama `blobs/`, WeChat `Containers`, or Hugging Face weights. If separately requested, use Docker Desktop reclaim/compact (image prune alone may not shrink the host image), Cursor's own GC after quitting, `ollama list`/`ollama rm`, WeChat Settings → General → Storage Management, or inventory HF models and explain re-download cost.
- **Guard retention is not permission to bypass.** Never work around active-build, Cargo-lock, Git-tracked, hard-link, shared-data, or Move-to-Trash protections with raw `rm -rf`. Rust/Go execution is permanent. If Settings uses Move to Trash, Cublet refuses with an `isError: true` Move-to-Trash error — explain that moving to Trash does not free APFS volume space and how to switch Settings to Permanent deletion. Do not change the setting on the user's behalf.
- **Pause recovery for one focused question only** when L1+L2 are exhausted and a gap remains, the request is vague or symptom-only with no cleanup authorization, or missing Full Disk Access (FDA) / Move-to-Trash refusal blocks progress. For a gap, report actual freed space and remaining headroom first, name the 1–2 safest evidence-backed high-yield options and their cost if any, and explicitly say WeChat/Photos were untouched.

## Connect and use the advertised profile

- Inspect `tools/list`. **Full (recommended)** `--mcp --allow-cleanup` gives 16 macOS tools for storage, scans, growth, cache cleanup and uninstall. Full `cleanup_status` takes `jobId`. Omit `--allow-cleanup` for 14 read-only/preview tools.
- **Optional Compact** `--mcp --profile cleanup --allow-cleanup` gives `reclaim_space` and `cleanup_status` (status only without cleanup permission). Status takes `operationId`. Both take integer `waitMs` **0–2000**, default `2000`. If scans/growth/uninstall are requested in Compact, give the exact Full switch command from the reference and offer bounded next steps. Never invent tools or fall back to unbounded `du`/`find`.
- If disconnected, check `/Applications/Cublet.app/Contents/Resources/bin/cublet-cleaner` or the equivalent in `~/Applications`. If still in Downloads, move the app into Applications and launch once. If absent, use `brew install --cask undertone0809/tap/cublet` or cublet.cc.
- Provide copy-pasteable Codex or Claude Code setup from the [MCP tools and setup reference](https://github.com/Undertone0809/Cublet/blob/main/skills/cublet/references/mcp-tools.md), or open **Cublet → AI connections → Connection instructions**. Launching the updated app from Applications refreshes its managed Skill in the client. `cublet-cleaner --skill` prints the embedded guide.

## Measure what changed

- `storage_status` measures the resolved Home directory's volume (`overview.capacity.path`). Check the affected mount under `/Volumes` for external disks. `targetAvailableBytes` is desired **total** available bytes on the scope volume (current available + needed headroom), not a deletion delta.
- For sparse files, state **logical and allocated bytes**. Report **deleted allocated bytes** separately from **observed available volume delta**. APFS clones, hard links, Trash, concurrent writes, and local snapshots can prevent 1:1 recovery. Use `tmutil listlocalsnapshots /` to inspect APFS local snapshots.
- State retention reasons, incomplete coverage, excluded scopes, and FDA blind spots. Never count unreadable paths as empty. For `scan_growth`, cite **exact baseline and current snapshot timestamps**. With no prior baseline, report current largest measured items and say this scan is the first baseline. Don't fabricate growth or call it zero.
- Poll `scan_poll` or `cleanup_status` only while active. Stop at the cleanup result, not after `optional_history_refresh`.
