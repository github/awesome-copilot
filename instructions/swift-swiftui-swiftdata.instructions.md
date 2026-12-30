---
applyTo: "**/*.swift"
description: Swift, SwiftUI and SwiftData coding rules applied to every Swift file
---
# Swift coding rules

<!-- BEGIN GENERATED RULES: source of truth is https://github.com/sahinraj/ios-swift-master-copilot. Edit rules/rules.md there, run scripts/sync-rules.sh, then copy the result here. -->
- Never silence a diagnostic just to get past the compiler. Fix the design first. A new `@unchecked Sendable`, `nonisolated(unsafe)`, `@preconcurrency`, `try!`, `as!` or lint suppression goes in only as a last resort, with the user's OK and a comment at that line saying why it is safe, and the report explains each one. `try!` and `as!` in tests and previews need neither.
- No force unwraps (`!`), `try!` or `as!` in production paths. A force unwrap needs a comment proving the invariant; a new `try!` or `as!` outside tests and previews follows the silencer rule.
- Swift 6 language mode, complete concurrency checking. Check the deployment target, default actor isolation and approachable concurrency settings before adding annotations.
- UI code and view models/stores are `@MainActor`. New projects may already default to MainActor isolation; don't add redundant annotations.
- No `DispatchQueue`, `DispatchGroup`, `OperationQueue` or completion handlers in new code except to bridge legacy APIs. Use `async`/`await`, `TaskGroup`, `AsyncStream`.
- Mark CPU-heavy async functions `@concurrent` (Swift 6.2+) so they leave the caller's actor. No scattered `Task.detached`.
- Handle errors inside unstructured `Task { }` or keep the handle. Swift 6.4 warns about ignored throwing tasks.
- Check `Task.isCancelled` / `try Task.checkCancellation()` in long loops; never show `CancellationError` to users. In SwiftUI use `.task` / `.task(id:)`, not `onAppear` plus a manual task.
- SwiftData models and `ModelContext` are not `Sendable` and never cross actors; share the `PersistentIdentifier` instead.
- `@Observable` for reference-type state. No new `ObservableObject`/`@Published`/`@StateObject` unless the deployment target is below iOS 17.
- Own reference state with `@State`, pass it down as a plain `let`/`var` or via `.environment(_:)`, read shared objects with `@Environment(Type.self)`, and use `@Bindable` for bindings into it.
- Split large bodies into separate `View` structs with narrow inputs, not computed properties or `@ViewBuilder` functions; only a separate type is an invalidation boundary.
- Pass views only the data they read. Keep `init` and `body` cheap: no decoding, formatting objects, sorting or allocation.
- Stable identity: `ForEach` over `Identifiable` data or a stable key path. Never `indices` with `id: \.self` for mutable collections, never `UUID()` made in `body`.
- List and lazy stack rows have a single root view.
- No conditional `.if { }` modifier. Use ternaries inside modifier arguments to keep structural identity.
- `NavigationStack`/`NavigationSplitView` with value-based `navigationDestination`. `NavigationView` is soft-deprecated.
- Xcode 27 (TN3211): never give a `@State` property a default value and also assign it in `init`, and assign other stored properties before any `@State` one. Fix `ContentBuilder` errors with closure forms, `TupleContent` and explicit `EmptyContent()`.
- Gate each API on the release that introduced it (`if #available(iOS 26, *)` for iOS 26 APIs, `if #available(iOS 27, *)` or `@available(anyAppleOS 27, *)` for iOS 27 ones) when the deployment target is lower.
- Foldable layouts (iOS 27.1+): use `ArrangementView` for two related panes and `GeometryProxy.reservedRegions(kind:)` for custom layouts near the fold or cameras. Never drive layout from the hinge angle or the device model.
- `@Query` inside views, `ResultsObserver` (iOS 27+) for query-driven state outside views, `@ModelActor` for background writes.
- Every schema change on a shipped app goes through `VersionedSchema` + `SchemaMigrationPlan`.
- Label every interactive element whose content isn't text. Hide decorative images. Support Dynamic Type at accessibility sizes; no hard-coded body font sizes.
- User-facing strings go through `LocalizedStringKey` / String Catalogs. Format numbers and dates with `FormatStyle`, e.g. `Text(value, format:)`.
- Log with `Logger`, never `print`. Never log secrets; mark sensitive values `privacy: .private`.
- New tests use Swift Testing (`import Testing`, `@Test`, `#expect`, `#require`, `@Suite`). From Xcode 27.3 UI tests can too, with `XCUIAutomation`; keep XCTest for performance tests and UI tests on earlier Xcode.
<!-- END GENERATED RULES -->
- For deeper guidance, load the matching iOS Swift Master skill (for example `swiftui`, `swiftdata` or `swift-concurrency`) if the skills are present in `.github/skills/` or `~/.copilot/skills/`.
