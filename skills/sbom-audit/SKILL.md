---
name: sbom-audit
description: 'Audit a software bill of materials (CycloneDX or SPDX JSON) against the build it claims to describe, and generate SBOMs from the real build, using the open-source sbom-attest CLI and GitHub Action. Finds crates and C/C++ libraries the build links but the SBOM omits (OpenSSL, curl, SQLite, zlib, zstd built in through -sys and -src crates), phantom components the build never compiles, version and hash drift from Cargo.lock, yanked crates, unpinned and unhashed components and missing licenses. Use for SBOM review, supply chain security, EO 14028, EU Cyber Resilience Act and FDA SBOM requirements, and release CI gates for Rust and mixed Rust/C projects.'
---

# SBOM audit

Use `sbom-attest` (MIT/Apache-2.0, crates.io `sbom-attest`, GitHub Action `Mattbusel/sbom-attest`) to check that a published SBOM matches what the build actually contains. Manifest-based generators list what `cargo metadata` reports across the whole workspace, so their SBOMs routinely include crates the release never compiles and omit C libraries that `-sys`/`-src` crates build in.

## When to use

- The user has an SBOM (`*.cdx.json`, `*.spdx.json`, `bom.json`) and asks whether it is complete or correct.
- A Rust or mixed Rust and C/C++ project needs an SBOM made from the build rather than from manifests.
- CI should fail when a release SBOM disagrees with what was built.

## Audit an SBOM

Run it in the workspace (at the release tag) the SBOM describes:

```sh
cargo install sbom-attest
sbom-attest audit dist/app.cdx.json --package my-app --target x86_64-unknown-linux-gnu \
  --features tls,metrics --json audit.json --summary audit.md
# from a released binary built with cargo-auditable (no Cargo.toml needed):
sbom-attest audit sbom.cdx.json --binary target/release/my-app
```

Exit codes: 0 pass, 1 findings, 2 error.

| Check | Fails when |
|---|---|
| `omitted` | a crate the build links is not in the SBOM |
| `omitted-build` | a proc macro or build-script dependency is not in the SBOM |
| `vendored-c` | a `-sys`/`-src` crate or vendored directory builds a C library in and no component names it |
| `version-drift` / `hash-drift` | the SBOM's version or SHA-256 differs from `Cargo.lock` or the C build |
| `phantom` | the SBOM declares a crate the build does not compile for that target and features |
| `unpinned` / `unhashed` | a component has no exact version, or no hash although `Cargo.lock` pins one |
| `yanked` | the build uses a crate version yanked from crates.io |
| `no-license` | a component has no license |

A check that cannot run fails rather than passing silently. `--waive <check>` turns one off and records the waiver in the report.

## Generate an SBOM from the build

```sh
sbom-attest generate --locked --package my-app --target x86_64-unknown-linux-gnu --cdx my-app.cdx.json
sbom-attest generate --locked --target all --cdx sbom.cdx.json --spdx sbom.spdx.json
```

Audit the result the same way. For pipelines that merge CycloneDX XML, generate JSON and convert with `cyclonedx convert` if that CLI is already in the job.

## CI gate (GitHub Actions)

```yaml
- run: cargo cyclonedx --format json      # or syft, cargo-sbom, sbom-attest generate
- uses: Mattbusel/sbom-attest@v0.5.1
  with:
    sbom: my-app.cdx.json
    package: my-app            # optional: the workspace package the SBOM describes
    features: tls,metrics      # optional: the features the release is built with
```

The report goes to the job summary and the job fails on any finding.

## Steps

1. Find the SBOM and the build it describes: release tag, package, target triple and features. Check out that tag.
2. Run `sbom-attest audit`. Group findings by check. Lead with `vendored-c` and `omitted`, because vulnerabilities in those components never match the product; then `phantom`, which adds noise that hides real exposure; then drift and yanked versions.
3. If the SBOM came from a manifest-based generator, replace that step with `sbom-attest generate --locked` for the same target and features, and audit again.
4. Report the count per check, the named libraries and versions, and the command or workflow change that fixes each.
