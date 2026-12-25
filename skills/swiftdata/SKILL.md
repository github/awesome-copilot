---
name: swiftdata
description: 'SwiftData persistence for Apple platform apps: @Model, @Query, ModelContainer, ModelContext, predicates, sort descriptors, relationships, unique attributes, VersionedSchema and SchemaMigrationPlan, CloudKit sync, @ModelActor background work, history tracking, ResultsObserver and HistoryObserver. Use it when designing models, writing queries, migrating a schema, syncing with CloudKit or moving SwiftData work off the main actor. Part of iOS Swift Master.'
---

# SwiftData

Storing and querying app data with SwiftData, from the first model to shipped schema migrations and CloudKit sync. One of the iOS Swift Master skills; the list at the end says which skill covers what.

## Load the right reference

Read only the file the task needs; each is self-contained.

| Task involves | Read |
|---|---|
| `@Model`, `@Query`, `ModelContainer`, `ModelContext`, predicates, relationships, migrations, CloudKit, `@ModelActor`, history, `ResultsObserver`, `HistoryObserver` | [references/swiftdata.md](references/swiftdata.md) |

<!-- rules: Concurrency (Swift 6 language mode) | SwiftData | Testing -->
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

### Concurrency (Swift 6 language mode)

- Swift 6 language mode, complete concurrency checking. Check the deployment target, default actor isolation and approachable concurrency settings before adding annotations.
- UI code and view models/stores are `@MainActor`. New projects may already default to MainActor isolation; don't add redundant annotations.
- No `DispatchQueue`, `DispatchGroup`, `OperationQueue` or completion handlers in new code except to bridge legacy APIs. Use `async`/`await`, `TaskGroup`, `AsyncStream`.
- Mark CPU-heavy async functions `@concurrent` (Swift 6.2+) so they leave the caller's actor. No scattered `Task.detached`.
- Handle errors inside unstructured `Task { }` or keep the handle. Swift 6.4 warns about ignored throwing tasks.
- Check `Task.isCancelled` / `try Task.checkCancellation()` in long loops; never show `CancellationError` to users. In SwiftUI use `.task` / `.task(id:)`, not `onAppear` plus a manual task.
- SwiftData models and `ModelContext` are not `Sendable` and never cross actors; share the `PersistentIdentifier` instead.

### SwiftData

- `@Query` inside views, `ResultsObserver` (iOS 27+) for query-driven state outside views, `@ModelActor` for background writes.
- Every schema change on a shipped app goes through `VersionedSchema` + `SchemaMigrationPlan`.
- CloudKit-synced models: no `@Attribute(.unique)`, every property optional or defaulted, relationships optional.
- `@Attribute(.codable)` is an escape hatch for types you don't own; its contents can't be filtered, sorted or migrated.

### Testing

- New tests use Swift Testing (`import Testing`, `@Test`, `#expect`, `#require`, `@Suite`). From Xcode 27.3 UI tests can too, with `XCUIAutomation`; keep XCTest for performance tests and UI tests on earlier Xcode.
- Test logic without SwiftUI. SwiftData tests use `ModelConfiguration(isStoredInMemoryOnly: true)`. Inject clocks; no sleeps.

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
- `ios-version-upgrades`: Swift 6.x changes, Swift 6 migration, Liquid Glass, the 2027 SwiftUI changes, iPhone Duo
- `ios-app-architecture`: modules, dependency injection, networking, security, privacy, enterprise iPad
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
