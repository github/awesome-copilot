# What's New in Swift 6.0 to 6.4 (plus a 6.5 preview)

Use this to pick features the project's toolchain supports and to migrate safely. Always check `swift --version` / Xcode version before using a feature. Check the Swift Evolution dashboard (https://www.swift.org/swift-evolution/) for the exact proposal status.

## Swift 6.5 preview (in development, not shipping yet)

The `release/6.5.x` branch was cut on November 17, 2026, and, going by the usual cadence, Swift 6.5 should ship with a spring 2027 Xcode 27.x release (no date announced yet). **Nothing in this section compiles with Xcode 27.2 or 27.3 (Swift 6.4).** Use it only when the project is on a 6.5 toolchain (check `swift --version`), and gate SDK-backed APIs with availability. Do not suggest these features for code that has to build today.

Implemented or accepted for 6.5 (check the dashboard for final status):
- **`withDeadline`** (SE-0526): run an operation with an absolute deadline; the operation is cancelled when the deadline passes and the call returns or throws however the operation responds to cancellation. `CancellationError` gains a `reason` (`.unspecified` and deadline cases).
```swift
let clock = ContinuousClock()
let prefs = try await withDeadline(clock.now.advanced(by: .seconds(5)), clock: clock) {
    try await api.fetchPreferences()
}
```
  On Swift 6.4, emulate it with a task group that races the operation against `clock.sleep(until:)` and cancels the loser.
  Deadlines respect cancellation shields (SE-0504, amended December 2026): inside `withTaskCancellationShield`, a deadline set outside the shield neither cancels the work nor shows in `Task.hasActiveDeadline` / `Task.activeDeadline(for:)`. A `withDeadline` started inside the shield still applies to that inner scope. `activeDeadline(for:)` defaults to `ContinuousClock()`, so `Task.activeDeadline()` reads the continuous-clock deadline.
- **Split continuations** (SE-0564): `withContinuation(of:throwing:) { continuation, waiter in ... }` separates registering a continuation from waiting on it, with `waiter.wait(onCancel:)` so cancellation handlers only run once the operation is registered. Mostly for event-loop and I/O library authors; app code keeps `withCheckedThrowingContinuation`.
- **`Task.currentID`** (SE-0553): a cheap, process-unique `Task.ID` for tracing and structured logging. Use it to label logs and spans, never to drive control flow.
- **Same-file memberwise initializer extensions** (SE-0546): a hand-written init in a same-file extension that matches the synthesized memberwise (or default `init()`) signature now replaces it, so you can make the memberwise init `public` without retyping every property in the type body.
- **Inferred result builder generics** (SE-0566): `@ArrayBuilder` instead of `@ArrayBuilder<String>`.
- **`Span(ofOne:)` / `MutableSpan(ofOne:)`** (SE-0551), bulk `MutableSpan` updates (SE-0558), `Hasher` over `RawSpan` (SE-0557), ownership modifiers on subscript parameters (SE-0562).
- **SwiftPM**:
  - Debug-only or release-only dependencies (SE-0560): `.product(name: "DebugMenu", package: "debug-menu", condition: .when(configuration: .debug))`.
  - Default target settings in the `Package` initializer (SE-0540).
  - Compilation caching (SE-0547): `swift build --enable-build-caching`, or persist it with `swift package build-cache configure --enable-caching`.
  - Build performance traces for Perfetto (SE-0545, experimental flags).
- **Swift Testing**: tag filtering on the command line (`swift test --filter tag:integration`, `--skip tag:uiTest`, ST-0025), a `.taskLocal($value, withValue:)` trait to bind a task-local for a test or suite (ST-0026), a public `#sourceLocation` macro (ST-0027), and richer JSON event-stream metadata (ST-0029).

Accepted in December 2026, not yet in a shipping toolchain: task cancellation scopes (SE-0568), `TopLevelEncoder`/`TopLevelDecoder` moved into the standard library (SE-0569), dynamic casting of noncopyable values (SE-0572). Check the dashboard for which release they land in before suggesting them.

In review as of December 2026 (may change or be rejected): `Cell`/`MutableCell` (SE-0556), `@once` functions (SE-0571), importing C arrays as `InlineArray` instead of tuples (SE-0573), synchronous `withTaskCancellationHandler` and `withTaskPriorityEscalationHandler` (SE-0574), `nowait` actor method calls and `@oneway` distributed methods (SE-0575). SE-0554 (`#if deploymentTargetAtLeast`) was **rejected**; keep using `#available` and `@available`.

## Swift 6.4 (Xcode 27, released September 2026)

Current point releases: **Swift 6.4.4** ships in Xcode 27.3 (the current Xcode as of December 2026). Xcode 27.2 has Swift 6.4.2. Swift 6.4.3 is a Linux/Windows-only fix release and is not part of Xcode.

### Language ergonomics
- **`anyAppleOS` availability** covers iOS, iPadOS, macOS, watchOS, tvOS and visionOS at a shared version: `@available(anyAppleOS 27, *)`, `#if os(anyAppleOS)`. Combine with a separate `@available(tvOS ..., unavailable)` when one platform differs.
- **`@diagnose` attribute** gives per-declaration control over warnings: silence a deprecation warning for one function, promote a warning to an error, or downgrade a future error to a warning during migration.
- **Async `defer`** (SE-0493): `await` is allowed in `defer` inside async functions. Cleanup is implicitly awaited before return.
- **Existential syntax** relaxed: parentheses are no longer required in some positions, e.g. `any P?`.
- **Memberwise initializers** improved for structs mixing `private` and non-private stored properties (an internal init for accessible properties plus a private init with everything).
- **Optional `some`/`any` without parentheses** (SE-0521): `some Rocket?` instead of `(some Rocket)?`.

### Ownership, memory and containers (library and performance code)
- **`Iterable`** (SE-0516): a borrowing iteration protocol that hands out `Span`s of elements, so `for-in` works over noncopyable containers like `InlineArray` and `Span` without copies, and iteration can throw. Ordinary app collections keep using `Sequence`.
- **Borrow and mutate accessors** (SE-0507): `borrow`/`mutate` accessors expose stored storage (for example a `Span` or `InlineArray` property) without copying.
- **`Ref` / `MutableRef`** (SE-0519): non-escapable, storable references that borrow or exclusively mutate one value.
- **`UniqueBox`** (SE-0517): a noncopyable, uniquely owned heap box with no reference counting; works with noncopyable payloads.
- **`UniqueArray`** (SE-0527) in the new `Containers` module: a growable array of noncopyable elements without copy-on-write.
- **`withTemporaryAllocation` returning an initialized `Span`** (SE-0524) and a safe `RawSpan` loading API (SE-0525) that replaces unsafe load/store calls.
- None of these replace `Array`, `struct` or `class` in normal app code. Use them only when profiling shows copies or ARC traffic in hot paths, or when modelling noncopyable resources.

### Concurrency
- **Task cancellation shields** (SE-0504): `await withTaskCancellationShield { await transaction.rollback() }` makes cleanup code see `Task.isCancelled == false`. Use only for short cleanup, never to hide cancellation from long work.
- **Warnings for ignored throwing tasks** (SE-0520): `Task { try await work() }` with an unused handle and unhandled errors now warns. Handle errors inside the task, keep the handle and await `value`, or write `_ = Task { }` when ignoring is intentional.
- **Typed throws in `Task` initializers**: `Task<String, URLError>`.
- **Async `Result` initializer** (SE-0530): `let result = await Result { try await fetch() }`.
- **`~Sendable`** (SE-0518): declare that a type is intentionally not `Sendable` and suppress inference, without blocking a thread-safe subclass from conforming.
- **Advanced observation tracking** (SE-0506): `withObservationTracking(options:_:onChange:)` and `withContinuousObservationTracking(options:_:)` returning an `ObservationTracking.Token`. See section 12 of the swift-concurrency skill.

### Interop and platforms
- Better C interop, Swift-Java improvements, WebAssembly/JavaScriptKit work, Embedded Swift gains full metatype support.

### Foundation
- `URL` unified into a single Swift implementation (NSURL/CFURL), parsing up to 4x faster.
- Faster `Data` operations and `NSData` bridging.
- `ProgressManager` and `Subprogress` for structured, async-friendly progress reporting (also used by SwiftUI's Document API writers).
- **Subprocess 1.0**: the cross-platform, async `swift-subprocess` package is stable (macOS command-line tools, build plugins, server code; not available to iOS apps).

### SwiftPM and tooling
- **Swift Build is the default build system** for SwiftPM on macOS, Linux and Windows. If a package build behaves differently after upgrading, compare with `--build-system native` and report the difference rather than pinning the old system long term.
- **SBOMs** (SE-0509): `swift build --sbom-spec cyclonedx` (or `spdx`, or both) produces a software bill of materials, useful for regulated and enterprise supply-chain reviews.
- The VS Code Swift extension is on Open VSX (Cursor and compatible editors) and uses Swiftly for toolchains.
- **CocoaPods is read-only from December 2, 2026**: no new pods or versions. Recommend SwiftPM for new dependencies and plan migrations for apps still on Pods.

### Swift Testing
- XCTest interoperability (ST-0021): XCTest assertion failures inside Swift Testing tests are reported as issues, and Swift Testing APIs such as `#expect` work inside XCTest. Cross-framework issues default to warnings; Xcode has a setting to make them failures.
- Per-test-case repetition (ST-0024): `swift test --maximum-repetitions 5 --repeat-until pass` re-runs only the test cases that still meet the condition (useful for flaky-test triage in CI). There is no `.repeating` trait yet; that is a future direction.
- `CustomTestReflectable` (ST-0022) customizes how a value is shown in failed expectations.
- `Transferable` attachments (ST-0023): `try await Attachment(exporting: value, as: .pdf)` on Apple platforms.
- Builds on 6.3's warning-severity issues and `Test.cancel()`.

## Swift 6.3 (March 2026)
- **`@c`** exposes Swift functions and enums to C with a generated header declaration; `@c(CustomName)`; `@c @implementation` implements a C-declared function in Swift.
- **Module selectors**: `ModuleA::getValue()`; `Swift::Task { }`.
- **Library performance attributes**: `@specialize`, `@inline(always)`, `@export(implementation)`.
- **`weak let`** (SE-0481) for immutable weak references, which makes some classes checkably `Sendable`.
- **SwiftPM**: Swift Build integration preview, prebuilt swift-syntax for shared macro libraries, `swift package show-traits`.
- **Swift Testing**: `Issue.record(_:severity: .warning)`, `try Test.cancel()`, image attachments (UIKit/AppKit/CoreGraphics overlays).
- **DocC**: experimental Markdown output, static HTML content, code block annotations (`nocopy`, `highlight=[...]`, `showLineNumbers`, `wrap=`).
- Official Swift SDK for Android.

## Swift 6.2 (September 2025, Xcode 26)

### Approachable concurrency
- **Default actor isolation** (SE-0466): module-wide `MainActor` isolation. Xcode build setting `SWIFT_DEFAULT_ACTOR_ISOLATION = MainActor` (default for new app projects in Xcode 26+). SwiftPM: `.defaultIsolation(MainActor.self)` in `swiftSettings`.
- **`nonisolated(nonsending)` by default** (SE-0461, upcoming feature `NonisolatedNonsendingByDefault`, enabled by `SWIFT_APPROACHABLE_CONCURRENCY = YES`): nonisolated async functions run on the caller's actor instead of hopping to the global executor.
- **`@concurrent`**: explicitly run an async function on the concurrent thread pool. Use for CPU-heavy work.
- **Isolated conformances** (SE-0470): `extension ViewModel: @MainActor Equatable`.
- **`Task.immediate`** (SE-0472) starts synchronously on the current actor until the first suspension.
- **Task naming** (SE-0469): `Task(name: "SyncFlights") { }`.
- **`Observations`** (SE-0475): `for await value in Observations({ model.count }) { }` streams changes from `@Observable` types outside SwiftUI.
- **Isolated `deinit`** for actor-isolated classes.
- **Global-actor-isolated conformances and `@MainActor` default** reduce `Sendable` errors in app targets.

### Performance and safety
- `InlineArray<N, T>` with `[N of T]` sugar (SE-0453, SE-0483).
- `Span`, `MutableSpan`, `RawSpan`, `UTF8Span` (SE-0447 and follow-ups).
- Strict memory safety checking (opt-in, SE-0458) with `unsafe` expressions.
- Integer generic parameters (SE-0452).
- Raw identifiers with backticks (SE-0451), great for test names.
- `@abi` attribute for ABI-preserving API changes.
- Subprocess package, `NotificationCenter` typed messages (Foundation), `Duration` improvements.
- WebAssembly support; VS Code Swift extension officially published by swift.org.

## Swift 6.1 (March 2025, Xcode 16.3)
- `nonisolated` on types and extensions.
- Trailing commas in tuples, parameter lists, generic lists, closure capture lists (SE-0439).
- Task group child result type inference.
- `@objc @implementation` for implementing Objective-C classes in Swift.
- Swift Testing: `ConfirmationSteps`, test scoping traits (`TestScoping`).
- Package traits in SwiftPM.

## Swift 6.0 (September 2024, Xcode 16)
- **Swift 6 language mode** with complete data-race safety checking by default.
- **Region-based isolation** (SE-0414) and **`sending`** (SE-0430) remove many false positive `Sendable` errors.
- **Typed throws** (SE-0413).
- **Noncopyable generics** (SE-0427), `~Copyable` in `Optional`, `Result`, etc.
- **`count(where:)`** (SE-0220), `RangeSet` and discontiguous collection ops.
- **Access level on imports** (SE-0409).
- **Pack iteration** (SE-0408).
- **`Int128`/`UInt128`**.
- **Synchronization module**: `Mutex`, `Atomic`.
- **`@retroactive`** conformance marker.
- **Swift Testing** introduced.
- **Embedded Swift** preview.
- Foundation re-core in Swift (swift-foundation) begins.

## Migration playbook: Swift 5 mode to Swift 6 mode

1. Update to the newest Xcode. Build in Swift 5 mode with `SWIFT_STRICT_CONCURRENCY = complete` to see warnings first.
2. For app targets, set Default Actor Isolation to `MainActor` and enable Approachable Concurrency. This removes most noise in UI code.
3. Work module by module, leaves first (models, utilities), then services, then UI.
4. Fix patterns in this order:
   - Global mutable state: make it `let`, move into an actor, or isolate to `@MainActor`.
   - Non-Sendable types crossing actors: make value types `Sendable`, pass IDs instead of models, use `sending` parameters.
   - Completion-handler APIs: wrap with `withCheckedThrowingContinuation` once; resume exactly once.
   - Delegates from Apple frameworks called on arbitrary queues: mark methods `nonisolated` and hop to MainActor explicitly.
   - Timers, NotificationCenter and KVO closures: move to `Task` loops with `AsyncSequence` (`NotificationCenter.default.notifications(named:)`) or typed notification messages.
5. Use `@preconcurrency import` only for modules you do not control that lack annotations, and remove it when they update.
6. Flip `SWIFT_VERSION = 6` per target when warnings reach zero. Keep a short allowlist of documented `@unchecked Sendable` types.
7. Add tests for anything whose threading changed. Run with Thread Sanitizer.

## Upcoming feature flags worth knowing
Enable in SwiftPM with `.enableUpcomingFeature("Name")`, in Xcode under Swift Compiler, Upcoming Features.
- `NonisolatedNonsendingByDefault`
- `InferIsolatedConformances`
- `ExistentialAny` (require `any`)
- `MemberImportVisibility` (imports must be explicit in each file)
- `InternalImportsByDefault`
- `InferSendableFromCaptures`

Strict memory safety is not an upcoming feature flag; it is opted into with the `-strict-memory-safety` compiler flag (SwiftPM: `.strictMemorySafety()`). Verify flag spelling against the current toolchain before adding it.
