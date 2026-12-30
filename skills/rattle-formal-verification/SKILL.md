---
name: rattle-formal-verification
description: 'Write, build, formally prove, and audit Rattle (.rt) packages and AnTT (.antt) proofs without a Bazel bootstrap using maraca and maraca.dev. Use when creating or editing Rattle libraries/binaries or AnTT proof modules, searching 3,533+ verified Rattle packages before re-implementing from scratch, debugging AnTT proof obligations/axiom leaks/proof holes, auditing dependency capabilities or contract weakening, or wiring maraca MCP tools into VS Code / GitHub Copilot.'
---

# Rattle & AnTT Formal Verification with Maraca

Build, prove, audit, and cross-compile formally verified [Rattle](https://github.com/rattle-foundation/rattle) (`.rt`) code and AnTT (`.antt`) proofs in seconds with [`maraca`](https://github.com/apenugon/maraca) — a zero-Bazel native driver, Cargo-style package manager, and MCP server backed by the [maraca.dev](https://maraca.dev) verified registry.

> **Scope note:** Upstream Rattle, AnTT, and `maraca` are community research previews; do not rely on them for production security guarantees without independent review.

## When to Use

- Writing new Rattle modules with `#[total]`, `requires(...)`, and `ensures(...)` functional contracts
- Resolving stuck AnTT proof goals or discovering reusable lemmas (`maraca lemmas`)
- Checking whether a verified Rattle package already exists on `maraca.dev` before writing code from scratch
- Running fast (~2s incremental) proof-checked builds, tests, and Couplet spec-strength audits without a multi-hour Bazel bootstrap
- Auditing dependency upgrades for contract weakening, capability escalation, axioms, or proof holes

---

## 1. Install `maraca` & Toolchain

```sh
# macOS Apple Silicon & Linux x86-64 (Homebrew)
brew install apenugon/tap/maraca

# Or install from source with Cargo (Linux / macOS / Windows)
cargo install --git https://github.com/apenugon/maraca

# Or run via Nix Flakes
nix run github:apenugon/maraca -- --version

# Install the prebuilt Rattle + AnTT toolchain bundle (or download signed SLSA L3 binaries from GitHub Releases)
maraca toolchain install latest
```

To wire `maraca`'s MCP tools into VS Code / Copilot (or other supported clients), run:

```sh
maraca mcp install vscode
```

Or connect zero-auth to the hosted read-only Streamable HTTP MCP endpoint at `https://maraca.dev/mcp` (13 tools: `search_seeds`, `get_contracts`, `get_capabilities`, `diff_versions`, `check_advisories`, `maraca_get_score`, `maraca_couplet_audit`, and more).

---

## 2. Discover & Audit Verified Dependencies First

Before implementing a parser, codec, data structure, or protocol in Rattle, search the verified registry:

```sh
maraca search <query>                  # search 3,533+ verified seeds
maraca info <seed>                     # proof status, axioms, proof holes, Couplet score
maraca inspect <seed> --contracts      # machine-readable requires/ensures contracts
maraca capabilities --remote <seed>    # inspect transitive IO / FFI / unsafe surface
maraca add <seed>                      # pin version + SHA-256 + proof provenance in maraca.lock
```

Inspect upgrade safety before bumping any dependency:

```sh
maraca diff --remote <seed> <old_ver> <new_ver> --fail-on-escalation
maraca audit --online --severity medium
```

---

## 3. Fast Zero-Bazel Build, Prove & Test Loop

Create a new verified project (`maraca new my_seed --lib` generates an exact `SomeIf` `full_spec` contract that scores `1/1 ONE-LINER` under Couplet), then iterate with:

```sh
maraca shake --brief                   # incremental build + AnTT proof check + Couplet audit + tests
maraca build --target wasm             # cross-compile to WebAssembly (or native linux/macos/windows)
maraca build --frozen                  # reproducible offline CI check against maraca.lock
```

Every verified dependency and build must satisfy:
- `proved == true`
- `axioms == 0`
- `proof_holes == 0`
- `unproved_modules == 0`

---

## 4. Strengthening Contracts & Resolving Stuck Proofs

1. **Avoid vacuous or bounds-only specs:** Prefer exact relational postconditions (e.g., `SomeIf` / bijective characterization of output values) over mere `result >= 0` or `is_ok` bounds.
2. **Audit spec strength & trust boundaries:**
   ```sh
   maraca audit --level full_spec               # require 0 axioms, 0 holes, 0 unsafe/foreign escapes
   maraca audit --mutate --max-mutants 12       # proof-level mutation testing to catch loose specs
   maraca diff --prove --fail-on-weakening      # verify new contracts refine previous specs in AnTT
   ```
3. **Search AnTT lemmas when a proof goal is stuck:**
   ```sh
   maraca lemmas "<goal or symbol query>"       # MePo-ranked AnTT lemma discovery
   ```
4. **Bisect proof regressions:**
   ```sh
   maraca bisect --good HEAD~1                  # isolates the exact dependency/version breaking proofs
   ```

---

## 5. CI Integration

Add a single GitHub Actions step (works on Linux, macOS, and Windows runners):

```yaml
- uses: apenugon/maraca@v0.1.35
  with:
    command: audit --level full_spec
```

---

## References

- CLI & source: `https://github.com/apenugon/maraca`
- Verified registry & docs: `https://maraca.dev`
- Machine-readable agent docs: `https://maraca.dev/llms.txt` · `https://maraca.dev/llms-full.txt`
- Upstream Rattle compiler: `https://github.com/rattle-foundation/rattle`
