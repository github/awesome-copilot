---
name: ios-version-upgrades
description: 'Moving an Apple platform app to newer Swift and iOS releases: Swift 6.0 to 6.4 changes and the Swift 6.5 preview, Swift 6 language mode migration, upcoming feature flags, Liquid Glass (iOS 26), the 2027 SwiftUI changes (@State macro, ContentBuilder, TupleContent, reordering, swipe actions, toolbar overflow, Document API, AsyncImage caching), Xcode 27 source incompatibilities (TN3211) and iPhone Duo layouts in iOS 27.1 (ArrangementView, reserved regions, hinge). Use it when raising a deployment target, adopting a new SDK, fixing errors after an Xcode upgrade, or asking what is new. Part of iOS Swift Master.'
---

# iOS and Swift version upgrades

Adopting new Swift and SDK releases: what changed, what breaks after an Xcode upgrade, and how to use new APIs without dropping older OS versions. One of the iOS Swift Master skills; the list at the end says which skill covers what.

## Load the right reference

Read only the file the task needs; each is self-contained.

| Task involves | Read |
|---|---|
| Swift 6.0 to 6.4 changes, 6.5 preview, migration, upcoming features | [references/swift-whats-new-6x.md](references/swift-whats-new-6x.md) |
| Liquid Glass and 2027 SwiftUI: `@State` macro, `ContentBuilder`, reordering, swipe actions, toolbar overflow, Document API, `AsyncImage` caching; iPhone Duo (27.1): `ArrangementView`, reserved regions, hinge | [references/swiftui-ios26-ios27-new.md](references/swiftui-ios26-ios27-new.md) |

<!-- rules: all -->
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

### SwiftUI

- `@Observable` for reference-type state. No new `ObservableObject`/`@Published`/`@StateObject` unless the deployment target is below iOS 17.
- Own reference state with `@State`, pass it down as a plain `let`/`var` or via `.environment(_:)`, read shared objects with `@Environment(Type.self)`, and use `@Bindable` for bindings into it.
- Split large bodies into separate `View` structs with narrow inputs, not computed properties or `@ViewBuilder` functions; only a separate type is an invalidation boundary.
- Pass views only the data they read. Keep `init` and `body` cheap: no decoding, formatting objects, sorting or allocation.
- Stable identity: `ForEach` over `Identifiable` data or a stable key path. Never `indices` with `id: \.self` for mutable collections, never `UUID()` made in `body`.
- List and lazy stack rows have a single root view.
- No conditional `.if { }` modifier. Use ternaries inside modifier arguments to keep structural identity.
- Make `@Observable` property types `Equatable` where possible so redundant assignments don't invalidate views. Keep environment defaults stable.
- `NavigationStack`/`NavigationSplitView` with value-based `navigationDestination`. `NavigationView` is soft-deprecated.
- Use item-based `sheet`, `alert` and `confirmationDialog` (item-based `alert` and `confirmationDialog` need the 27 SDK).
- Xcode 27 (TN3211): never give a `@State` property a default value and also assign it in `init`, and assign other stored properties before any `@State` one. Fix `ContentBuilder` errors with closure forms, `TupleContent` and explicit `EmptyContent()`.
- Gate each API on the release that introduced it (`if #available(iOS 26, *)` for iOS 26 APIs, `if #available(iOS 27, *)` or `@available(anyAppleOS 27, *)` for iOS 27 ones) when the deployment target is lower.
- Lay out by size class and container size, never device idiom; iPhone apps are resizable on iOS 27.
- Foldable layouts (iOS 27.1+): use `ArrangementView` for two related panes and `GeometryProxy.reservedRegions(kind:)` for custom layouts near the fold or cameras. Never drive layout from the hinge angle or the device model.
- Use `foregroundStyle` (not `foregroundColor`), `clipShape(.rect(cornerRadius:))` (not `cornerRadius`), and `onChange(of:initial:_:)` with a two- or zero-parameter closure.
- Every view gets a `#Preview` with self-contained mock data; `@Previewable @State` for interactive previews.

### SwiftData

- `@Query` inside views, `ResultsObserver` (iOS 27+) for query-driven state outside views, `@ModelActor` for background writes.
- Every schema change on a shipped app goes through `VersionedSchema` + `SchemaMigrationPlan`.
- CloudKit-synced models: no `@Attribute(.unique)`, every property optional or defaulted, relationships optional.
- `@Attribute(.codable)` is an escape hatch for types you don't own; its contents can't be filtered, sorted or migrated.

### Accessibility, localization and security

- Label every interactive element whose content isn't text. Hide decorative images. Support Dynamic Type at accessibility sizes; no hard-coded body font sizes.
- User-facing strings go through `LocalizedStringKey` / String Catalogs. Format numbers and dates with `FormatStyle`, e.g. `Text(value, format:)`.
- Secrets go in the Keychain only. No ATS exceptions.
- Log with `Logger`, never `print`. Never log secrets; mark sensitive values `privacy: .private`.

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
- `swiftdata`: models, queries, migrations, CloudKit, background work, observers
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
