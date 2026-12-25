---
name: ios-accessibility-localization
description: 'Accessibility and localization for SwiftUI and UIKit apps: VoiceOver labels, traits and actions, Dynamic Type at accessibility sizes, reduce motion, contrast and transparency, String Catalogs, pluralization, FormatStyle for numbers, dates and measurements, right-to-left layout and pseudolocalization. Use it when building or reviewing any user-facing screen, fixing an accessibility audit finding, or preparing an app for other languages and regions. Part of iOS Swift Master.'
---

# Accessibility and localization

Making every screen work with VoiceOver, Dynamic Type and other languages. One of the iOS Swift Master skills; the list at the end says which skill covers what.

## Load the right reference

Read only the file the task needs; each is self-contained.

| Task involves | Read |
|---|---|
| Accessibility baseline, VoiceOver labels, traits, actions, rotors, announcements | [references/accessibility-voiceover.md](references/accessibility-voiceover.md) |
| Dynamic Type text styles and scaled metrics | [references/accessibility-scaled-metrics.md](references/accessibility-scaled-metrics.md) |
| Layouts that adapt at accessibility sizes, wrapping text | [references/accessibility-adaptive-layout.md](references/accessibility-adaptive-layout.md) |
| Capping Dynamic Type for tab bars and badges | [references/accessibility-type-size-limits.md](references/accessibility-type-size-limits.md) |
| Contrast, color without meaning alone, reduce motion and transparency | [references/accessibility-color-motion.md](references/accessibility-color-motion.md) |
| Voice Control, keyboard and pointer input, accessibility audits and testing | [references/accessibility-input-testing.md](references/accessibility-input-testing.md) |
| String Catalogs, plurals, FormatStyle for numbers, dates and measurements, right-to-left, pseudolocalization | [references/localization.md](references/localization.md) |

<!-- rules: SwiftUI | Accessibility, localization and security -->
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
- `ios-app-architecture`: modules, dependency injection, networking, security, privacy, enterprise iPad
- `ios-platform-features`: UIKit interop, lifecycle, widgets, App Intents, StoreKit 2, visionOS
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
