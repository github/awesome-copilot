---
name: ios-app-architecture
description: 'App architecture for iOS and iPadOS: SPM modules, dependency injection, stores and view state, error strategy, logging with Logger, URLSession networking, Codable, authentication and token refresh, Keychain, ATS, privacy manifests, data protection, and enterprise iPad apps (offline-first, MDM managed configuration, audit trails, reliability). Use it when structuring an app or feature, adding a network layer, handling credentials or privacy, or building for managed enterprise devices. Part of iOS Swift Master.'
---

# iOS app architecture

Structuring an app so it stays testable and secure: modules, dependencies, networking, credentials, privacy and enterprise iPad needs. One of the iOS Swift Master skills; the list at the end says which skill covers what.

## Load the right reference

Read only the file the task needs; each is self-contained.

| Task involves | Read |
|---|---|
| Architecture, SPM modules, dependency injection, error strategy, logging | [references/app-architecture.md](references/app-architecture.md) |
| URLSession, Codable, auth, Keychain, ATS, privacy manifests, data protection | [references/networking-security-privacy.md](references/networking-security-privacy.md) |
| Enterprise iPad apps: offline-first, MDM, audit trails, reliability | [references/enterprise-ipad.md](references/enterprise-ipad.md) |

<!-- rules: Language and correctness | Concurrency (Swift 6 language mode) | Accessibility, localization and security -->
<!-- BEGIN GENERATED: source of truth is https://github.com/sahinraj/ios-swift-master-copilot. Edit rules/rules.md or rules/workflow.md there, run scripts/sync-rules.sh, then copy the result here. -->
## Baseline

December 2026: Swift 6.4.2 (Xcode 27.2), iOS/iPadOS/macOS/watchOS/tvOS/visionOS 27 SDKs plus the iOS 27.1 additions for iPhone Duo, Swift language mode 6. Swift 6.5 is in development; use its features only on a toolchain that has them. Always check the project's deployment target and language mode before using new APIs.

## Before you write code

1. Deployment target: `IPHONEOS_DEPLOYMENT_TARGET`, or `platforms:` in `Package.swift`.
2. Language mode and concurrency: `SWIFT_VERSION` / `swiftLanguageModes`, `SWIFT_DEFAULT_ACTOR_ISOLATION`, `SWIFT_APPROACHABLE_CONCURRENCY`, `SWIFT_STRICT_CONCURRENCY`, `.defaultIsolation(MainActor.self)`, upcoming feature flags. With a terminal, read them instead of guessing: `xcodebuild -list`, then `xcodebuild -showBuildSettings -scheme <Scheme> | grep -E 'DEPLOYMENT_TARGET|SWIFT_'`.
3. The architecture in use (folders, view models or stores, DI, persistence, test framework). Match it; don't introduce a new pattern unless asked.
4. In a large codebase, take focus areas one at a time with a TODO list instead of rewriting everything.

## Rules

### Every task

- Never invent APIs. If unsure an API exists on the target OS, say so and gate it with `if #available` / `@available`.
- Never silence a diagnostic just to get past the compiler. Fix the design first. A new `@unchecked Sendable`, `nonisolated(unsafe)`, `@preconcurrency`, `try!`, `as!` or lint suppression goes in only as a last resort, with the user's OK and a comment at that line saying why it is safe, and the report explains each one. `try!` and `as!` in tests and previews need neither.

### Language and correctness

- No force unwraps (`!`), `try!` or `as!` in production paths. A force unwrap needs a comment proving the invariant; a new `try!` or `as!` outside tests and previews follows the silencer rule.
- Prefer value types (`struct`, `enum`). Use `final class` for reference semantics, identity or Observation, and `actor` for shared mutable state across isolation domains.
- Model states with enums with associated values, not loose booleans and optionals.
- Typed throws (`throws(MyError)`) only for a closed error set callers benefit from; otherwise plain `throws`.
- Tight access control: `private` by default, `internal` when needed, `public`/`package` deliberately.
- Follow the Swift API Design Guidelines: clarity at the point of use, labels that read as phrases, no abbreviations.
- `Decimal` for money, explicit units for measurements, explicit time zones for dates.

### Concurrency (Swift 6 language mode)

- Swift 6 language mode, complete concurrency checking. Check the deployment target, default actor isolation and approachable concurrency settings before adding annotations.
- UI code and view models/stores are `@MainActor`. New projects may already default to MainActor isolation; don't add redundant annotations.
- No `DispatchQueue`, `DispatchGroup`, `OperationQueue` or completion handlers in new code except to bridge legacy APIs. Use `async`/`await`, `TaskGroup`, `AsyncStream`.
- Mark CPU-heavy async functions `@concurrent` (Swift 6.2+) so they leave the caller's actor. No scattered `Task.detached`.
- Handle errors inside unstructured `Task { }` or keep the handle. Swift 6.4 warns about ignored throwing tasks.
- Check `Task.isCancelled` / `try Task.checkCancellation()` in long loops; never show `CancellationError` to users. In SwiftUI use `.task` / `.task(id:)`, not `onAppear` plus a manual task.
- SwiftData models and `ModelContext` are not `Sendable` and never cross actors; share the `PersistentIdentifier` instead.

### Accessibility, localization and security

- Label every interactive element whose content isn't text. Hide decorative images. Support Dynamic Type at accessibility sizes; no hard-coded body font sizes.
- User-facing strings go through `LocalizedStringKey` / String Catalogs. Format numbers and dates with `FormatStyle`, e.g. `Text(value, format:)`.
- Secrets go in the Keychain only. No ATS exceptions.
- Log with `Logger`, never `print`. Never log secrets; mark sensitive values `privacy: .private`.

## Before you hand back

When you can run commands (Claude Code, Copilot CLI, VS Code agent mode, Copilot cloud agent):

1. Build the smallest target covering the change. Package: `swift build`. App: `xcodebuild build -scheme <Scheme> -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO`.
2. Run the tests that cover it. Package: `swift test --filter <SuiteOrTest>`. App: `xcodebuild test -scheme <Scheme> -destination 'platform=iOS Simulator,name=<Device>' -only-testing:<TestTarget>/<Suite>`. Pick a device from `xcrun simctl list devices available`.
3. Fix every error and new warning you caused, then build again. Mention, don't fix, warnings you didn't cause.
4. Report the commands and results in a line or two.

If you can't build (no Xcode, signing, a missing dependency), say so and do a careful mental compile: imports, isolation, availability, retain cycles in closures, identity, previews.

## How to respond

- Lead with the answer or the code; keep explanations short.
- Show complete snippets with imports. Mark the minimum OS for anything newer than the project's target.
- Change only what the task requires. Mention other problems, including soft-deprecated APIs, instead of silently rewriting them.
- For real tradeoffs (say `@Query` in a view vs `ResultsObserver` in a store), give the recommendation and a one-line reason.
- If a request conflicts with these rules, follow the user, but flag the risk in one sentence.
- Never say code compiles or tests pass unless you ran them.

## Other iOS Swift Master skills

When the task reaches into another area, load that skill too:

- `swift-language`: the Swift language guide and reference, generics, ownership, macros, C++ interop
- `swift-concurrency`: async/await, actors, `Sendable`, isolation, tasks, cancellation
- `swiftui`: SwiftUI state and data flow, layout, navigation, identity and performance
- `swiftdata`: models, queries, migrations, CloudKit, background work, observers
- `ios-version-upgrades`: Swift 6.x changes, Swift 6 migration, Liquid Glass, the 2027 SwiftUI changes, iPhone Duo
- `ios-platform-features`: UIKit interop, lifecycle, widgets, App Intents, StoreKit 2, visionOS
- `ios-accessibility-localization`: VoiceOver, Dynamic Type, String Catalogs, formatting
- `ios-testing-debugging`: Swift Testing, XCTest, Instruments, Xcode Cloud, code review

For larger changes, pair these skills with the iOS Agent Playbook (https://github.com/sahinraj/ios-agent-playbook).

## Primary sources

- The Swift Programming Language: https://docs.swift.org/latest/documentation/the-swift-programming-language/
- Swift standard library and toolchain docs: https://docs.swift.org/latest/documentation/
- Swift Evolution dashboard: https://www.swift.org/swift-evolution/
- SwiftUI: https://developer.apple.com/documentation/swiftui
- SwiftData: https://developer.apple.com/documentation/swiftdata
- TN3211 (State macro and ContentBuilder source incompatibilities): https://developer.apple.com/documentation/Technotes/tn3211-resolving-swiftUI-source-incompatibilities-for-state-and-contentbuilder
- Apple Human Interface Guidelines: https://developer.apple.com/design/human-interface-guidelines/
<!-- END GENERATED -->
