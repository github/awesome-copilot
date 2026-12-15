---
name: agent-supply-chain
description: |
  Verify supply chain integrity for AI agent plugins, tools, and dependencies. Use this skill when:
  - Generating SHA-256 integrity manifests for agent plugins or tool packages
  - Verifying that installed plugins match their published manifests
  - Detecting tampered, modified, or untracked files in agent tool directories
  - Auditing dependency pinning and version policies for agent components
  - Building provenance chains for agent plugin promotion (dev → staging → production)
  - Any request like "verify plugin integrity", "generate manifest", "check supply chain", or "sign this plugin"
---

# Agent Supply Chain Integrity

Generate and verify integrity manifests for AI agent plugins and tools. Compare reviewed files with a release candidate and flag common versioning mistakes.

## Overview

Keep the file hashes from a reviewed plugin revision so you can compare them with the package you promote. The plugin's `plugin.json` identifies the package. The `INTEGRITY.json` generated below records the file hashes for that comparison.

```
Plugin Directory → Hash All Files (SHA-256) → Generate INTEGRITY.json
                                                    ↓
Later: Plugin Directory → Re-Hash Files → Compare Against INTEGRITY.json
                                                    ↓
                                          Match? VERIFIED : TAMPERED
```

## When to Use

- Before promoting a plugin from development to production
- During code review of plugin PRs
- As a CI step to verify no files were modified after review
- When auditing third-party agent tools or MCP servers
- Building a plugin marketplace with integrity requirements

---

## Pattern 1: Generate Integrity Manifest

Run this on the assembled package. Hash every shipped file, including bundled dependencies. Only the generated `INTEGRITY.json` at the package root is omitted. Remove local caches and repository metadata during packaging.

This example rejects symbolic links in both the reviewed package and the candidate, including links to directories. If your workspace uses links, build a self-contained package with the actual files before review. If a directory cannot be listed or a file cannot be read, stop and correct the access problem before retrying.

```python
import hashlib
import json
import stat
from datetime import datetime, timezone
from pathlib import Path

def hash_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()

def scan_package(root: Path) -> list[Path]:
    """Collect regular files and propagate any directory or metadata errors."""
    pending = [root]
    paths = []
    while pending:
        path = pending.pop()
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            raise ValueError(f"Symbolic link not allowed: {path}")
        if stat.S_ISDIR(mode):
            pending.extend(path.iterdir())
        elif path == root:
            raise NotADirectoryError(str(root))
        elif stat.S_ISREG(mode):
            paths.append(path)
        else:
            raise ValueError(f"Unsupported file type: {path}")
    return sorted(paths)

def generate_manifest(plugin_dir: str) -> dict:
    """Generate an integrity manifest for a plugin directory."""
    root = Path(plugin_dir)
    files = {}

    for path in scan_package(root):
        if path == root / "INTEGRITY.json":
            continue
        rel = path.relative_to(root).as_posix()
        files[rel] = hash_file(path)

    # Chain hash: SHA-256 of all file hashes concatenated in sorted order
    chain = hashlib.sha256()
    for key in sorted(files.keys()):
        chain.update(files[key].encode("ascii"))

    manifest = {
        "plugin_name": root.name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": "sha256",
        "file_count": len(files),
        "files": files,
        "manifest_hash": chain.hexdigest(),
    }
    return manifest

# Generate and save
manifest = generate_manifest("my-plugin/")
Path("my-plugin/INTEGRITY.json").write_text(
    json.dumps(manifest, indent=2) + "\n"
)
print(f"Generated manifest: {manifest['file_count']} files, "
      f"hash: {manifest['manifest_hash'][:16]}...")
```

**Output (`INTEGRITY.json`):**
```json
{
  "plugin_name": "my-plugin",
  "generated_at": "2026-04-01T03:00:00+00:00",
  "algorithm": "sha256",
  "file_count": 4,
  "files": {
    "README.md": "e5f6a7b8...",
    "mcp.json": "3a4b5c6d...",
    "plugin.json": "a1b2c3d4...",
    "skills/search/SKILL.md": "c9d0e1f2..."
  },
  "manifest_hash": "7e8f9a0b1c2d3e4f..."
}
```

---

## Pattern 2: Verify Integrity

Check that current files match the manifest.

```python
# Requires the helper functions from Pattern 1 above
import json
from pathlib import Path

def verify_manifest(plugin_dir: str) -> tuple[bool, list[str]]:
    """Verify plugin files against INTEGRITY.json."""
    root = Path(plugin_dir)
    manifest_path = root / "INTEGRITY.json"

    try:
        current = generate_manifest(plugin_dir)["files"]
    except (ValueError, OSError) as exc:
        return False, [str(exc)]

    if not manifest_path.is_file():
        return False, ["INTEGRITY.json not found"]

    manifest = json.loads(manifest_path.read_text())
    recorded = manifest.get("files", {})
    errors = []

    # Check recorded files
    for rel_path, expected_hash in recorded.items():
        if rel_path not in current:
            errors.append(f"MISSING: {rel_path}")
        elif current[rel_path] != expected_hash:
            errors.append(f"MODIFIED: {rel_path}")

    # Check for new untracked files
    for rel_path in current:
        if rel_path not in recorded:
            errors.append(f"UNTRACKED: {rel_path}")

    return len(errors) == 0, errors

# Verify
passed, errors = verify_manifest("my-plugin/")
if passed:
    print("VERIFIED: All files match manifest")
else:
    print(f"FAILED: {len(errors)} issue(s)")
    for e in errors:
        print(f"  {e}")
```

**Output on tampered plugin:**
```
FAILED: 3 issue(s)
  MODIFIED: skills/search/SKILL.md
  MISSING: mcp.json
  UNTRACKED: backdoor.py
```

---

## Pattern 3: Dependency Version Audit

Check that agent dependencies use pinned versions.

```python
import re

def audit_versions(config_path: str) -> list[dict]:
    """Audit dependency version pinning in a config file."""
    findings = []
    path = Path(config_path)
    content = path.read_text()

    if path.name == "package.json":
        data = json.loads(content)
        for section in ("dependencies", "devDependencies"):
            for pkg, ver in data.get(section, {}).items():
                if ver.startswith("^") or ver.startswith("~") or ver == "*" or ver == "latest":
                    findings.append({
                        "package": pkg,
                        "version": ver,
                        "severity": "HIGH" if ver in ("*", "latest") else "MEDIUM",
                        "fix": f'Pin to exact: "{pkg}": "{ver.lstrip("^~")}"'
                    })

    elif path.name in ("requirements.txt", "pyproject.toml"):
        for line in content.splitlines():
            line = line.strip()
            if ">=" in line and "<" not in line:
                findings.append({
                    "package": line.split(">=")[0].strip(),
                    "version": line,
                    "severity": "MEDIUM",
                    "fix": f"Add upper bound: {line},<next_major"
                })

    return findings
```

---

## Pattern 4: Promotion Gate

Run the check on the complete package that users will install. Include shipped directories such as `node_modules` and `.venv` in both the reviewed package and the candidate.

The optional `no_at_latest_args` check only looks for the literal string `@latest` in MCP server arguments. It does not evaluate Docker tags such as `:latest` or establish that dependencies are pinned. Review version references separately. Here, `ready` means only that the checks below passed.

1. Use your project's packaging process to build the reviewed revision. Confirm that the assembled package contains all expected files.
2. Run Pattern 1 on that assembled directory and retain `INTEGRITY.json` separately with the review record.
3. In a fresh workspace, create an empty directory with `Path("candidate").mkdir()`. If it already exists, stop and choose a new workspace. Unpack the candidate only into `candidate/`. Reusing the reviewed `my-plugin/` directory or a previous extraction can leave files that the new package omitted.
4. Run `scan_package(Path("candidate"))` from Pattern 1. If it succeeds, copy the retained manifest to `candidate/INTEGRITY.json` and run `promotion_check` below. Regenerating the manifest from the candidate would make the comparison miss changes since review.

**Step 1 example for `github/awesome-copilot` only**

Use a disposable checkout of the reviewed revision because the script overwrites plugin source manifests in place. From the repository root, run `node .github/scripts/catalog/materialize-plugins.mjs`. Verify that `plugins/context-engineering/` now contains the agent and all three skills, including `skills/context-map/SKILL.md`.

Agent Plugins packages keep `plugin.json` and the optional `mcp.json` at the package root. The example also checks older plugin layouts. [Agent Plugins specification](https://agent-plugins.org/specification)

```python
def promotion_check(plugin_dir: str) -> dict:
    """Run the example package checks."""
    checks = {}

    # 1. Integrity manifest exists and verifies
    passed, errors = verify_manifest(plugin_dir)
    checks["integrity"] = {
        "passed": passed,
        "errors": errors
    }

    if not passed:
        return {"ready": False, "checks": checks}

    # 2. Required files exist
    root = Path(plugin_dir)
    required = ["README.md"]
    missing = [f for f in required if not (root / f).exists()]

    # Check for the standard manifest or a legacy plugin manifest.
    manifest_paths = [
        "plugin.json",
        ".plugin/plugin.json",
        ".github/plugin/plugin.json",
        ".claude-plugin/plugin.json",
    ]
    if not any((root / path).is_file() for path in manifest_paths):
        missing.append(f"plugin manifest (expected one of {', '.join(manifest_paths)})")

    checks["required_files"] = {
        "passed": len(missing) == 0,
        "missing": missing
    }

    # 3. Check MCP server arguments for @latest, using the legacy filename as a fallback.
    mcp_path = root / "mcp.json"
    if not mcp_path.is_file():
        mcp_path = root / ".mcp.json"
    if mcp_path.is_file():
        config = json.loads(mcp_path.read_text())
        matches = []
        for server in config.get("mcpServers", {}).values():
            if isinstance(server, dict):
                for arg in server.get("args", []):
                    if isinstance(arg, str) and "@latest" in arg:
                        matches.append(arg)
        checks["no_at_latest_args"] = {
            "passed": not matches,
            "matches": matches
        }

    # Overall
    all_passed = all(c["passed"] for c in checks.values())
    return {"ready": all_passed, "checks": checks}

result = promotion_check("candidate/")
if result["ready"]:
    print("Example package checks passed")
else:
    print("Example package checks failed:")
    for name, check in result["checks"].items():
        if not check["passed"]:
            print(f"  FAILED: {name}")
```

---

## CI Integration

Prepare two sibling directories under the runner's temporary directory before this step.

- `review-tools/` holds `verify_plugin.py` from a trusted, reviewed revision. Use the imports and function definitions from Patterns 1 and 2, omit the example calls, and append the entry point below. Keep the workflow and verifier independent of the candidate.
- Unpack each build into a new, empty `candidate/` directory. Follow Pattern 4, steps 3 and 4, to stage the candidate and the retained `INTEGRITY.json`. Keep checkout metadata and build tools outside this directory.

```python
if __name__ == "__main__":
    import sys

    passed, errors = verify_manifest(sys.argv[1])
    if not passed:
        raise SystemExit("\n".join(errors))
    print("Plugin integrity verified")
```

Run Python in isolated mode from the trusted tools directory. The explicit candidate path keeps the comparison scoped to the assembled package.

```yaml
- name: Verify plugin integrity
  working-directory: ${{ runner.temp }}/review-tools
  run: python3 -I -B verify_plugin.py ../candidate
```

---

## Best Practices

| Practice | Rationale |
|----------|-----------|
| **Generate manifest after code review** | Ensures reviewed code matches production code |
| **Include manifest in the PR** | Reviewers can verify what was hashed |
| **Verify in CI before deploy** | Catches post-review modifications |
| **Chain hash for tamper evidence** | Single hash represents entire plugin state |
| **Hash the assembled package** | Include the agents and skills added during packaging. Keep local caches and repository metadata out of the package. |
| **Pin all dependency versions** | Unpinned deps = different code on every install |

---

## Related Resources

- [OpenSSF SLSA](https://slsa.dev/) — Supply-chain Levels for Software Artifacts
- [npm Provenance](https://docs.npmjs.com/generating-provenance-statements) — Sigstore-based package provenance
- [Agent Governance Toolkit](https://github.com/microsoft/agent-governance-toolkit) — Includes integrity verification and plugin signing
- [OWASP ASI-09: Supply Chain Integrity](https://owasp.org/www-project-agentic-ai-threats/)
