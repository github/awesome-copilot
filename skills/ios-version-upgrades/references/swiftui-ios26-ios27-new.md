# SwiftUI: iOS 26 Liquid Glass and the 2027 Releases (iOS 27 and 27.1)

Gate everything here with availability checks unless the deployment target already covers it. API names are from Apple's WWDC26 "What's new in SwiftUI" session and SDK docs; confirm exact signatures in Xcode 27 Quick Help when compiling fails.

## Contents
- Part A: iOS 26 (2025) Liquid Glass and related APIs
- Part B: 2027 releases
  1. Source-breaking changes: `@State` macro and `ContentBuilder`
  2. Look and feel refresh
  3. Resizable iPhone apps
  4. Tabs and toolbars
  5. Document API
  6. Reorderable containers
  7. Swipe actions on any view
  8. Item-based alerts and confirmation dialogs
  9. AsyncImage caching and custom sessions
  10. Smaller 2027 additions: cross-fade sheets, gesture input kinds
  11. Agent skills in Xcode 27
  12. Adoption checklist
- Part C: iOS 27.1 (iPhone Duo and foldable layouts)
  1. ArrangementView
  2. Reserved regions (fold, cameras, Dynamic Island)
  3. Hinge input
  4. Vertical-axis toolbars
  5. CameraCaptureAccessory
  6. UIKit and Xcode 27.1/27.2 notes

---

## Part A: iOS 26 Liquid Glass

Apps built with the iOS 26 SDK adopt Liquid Glass automatically for system bars, tab bars, sheets, menus, toolbars and controls. Custom chrome needs explicit adoption.

### Core APIs
```swift
// A custom floating control on glass
HStack {
    Button("Arm", systemImage: "bolt") { arm() }
    Button("Reset", systemImage: "arrow.counterclockwise") { reset() }
}
.padding()
.glassEffect(.regular.tint(.blue).interactive(), in: .capsule)
```
- `glassEffect(_:in:)` with `Glass.regular`, `.clear`, `.identity`; modifiers `.tint(_:)`, `.interactive()`.
- `GlassEffectContainer(spacing:) { }` groups nearby glass shapes so they blend and morph together; improves rendering performance.
- `glassEffectID(_:in:)` with a `@Namespace` for morphing transitions between glass elements; `glassEffectUnion(id:namespace:)` to merge shapes; `glassEffectTransition(_:)`.
- Buttons: `.buttonStyle(.glass)` and `.buttonStyle(.glassProminent)`.
- `backgroundExtensionEffect()` extends imagery under sidebars and inspectors.
- `scrollEdgeEffectStyle(_:for:)` for soft or hard edge effects under bars.
- Tab bars: `tabBarMinimizeBehavior(.onScrollDown)`, `tabViewBottomAccessory { }`, `Tab(role: .search)`.
- Toolbars: `ToolbarSpacer(.fixed | .flexible)`, `sharedBackgroundVisibility(.hidden)`, badges on toolbar items.
- `ConcentricRectangle` and container-concentric corners to match device and window corners.
- Sheets get glass backgrounds at partial detents; remove custom opaque `presentationBackground` unless required.

### Guidance
- Do not put glass on content (lists, cards of data). Glass is for the navigation and control layer that floats above content.
- Do not stack glass on glass. Use a `GlassEffectContainer` instead.
- Remove custom bar backgrounds (`toolbarBackground(.visible)` with opaque colors) that fight the system look unless branding requires them.
- Test with Reduce Transparency and Increase Contrast; glass falls back automatically, custom overlays may not.
- Mixed UIKit + SwiftUI: `UIGlassEffect` and SwiftUI `glassEffect` do not share containers. Keep morphing groups within one framework.

### Other iOS 26 SwiftUI additions
- `@Animatable` macro and `@AnimatableIgnored`.
- `WebView` and `WebPage` (WebKit for SwiftUI).
- Rich text editing: `TextEditor(text: $attributedString)` with `AttributedTextSelection`.
- `navigationSubtitle(_:)`.
- Swift Charts 3D (`Chart3D`).
- Drag and drop improvements (`dragContainer`, multi-item drags on macOS).
- `@Observable` works with `Observations` async sequence from Swift 6.2.
- Foundation Models framework for on-device LLM features (see the ios-platform-features skill).

---

## Part B: 2027 releases (iOS/iPadOS/macOS/watchOS/tvOS/visionOS 27, Xcode 27)

### 1. Source-breaking changes (fix these first when upgrading to Xcode 27)

#### `@State` is now a macro
- `@State` is a macro, not a property wrapper. A reference type stored in `@State` is created once, when the view is first created, instead of on every view init. Apple back-ported this to iOS 17, macOS 14 and aligned releases (WWDC26 "What's new in SwiftUI").
- The compiler now treats a `@State` property like any other stored property during `init`. Three patterns change:

1. **Assign every other stored property before any `@State` property.** Assigning `@State` first now fails with `'self' used in property access '_counter' before 'super.init' call` or `variable 'self.counter' used before being initialized`:
```swift
// Error in Xcode 27: 'self' used in property access '_draft' before 'super.init' call
struct PageEditor: View {
    let title: String
    @State private var draft: Draft
    init(title: String) {
        self.draft = Draft(title: title)
        self.title = title
    }
    var body: some View { Text(draft.title) }
}

// Fix: plain stored properties first, then @State
struct PageEditor: View {
    let title: String
    @State private var draft: Draft
    init(title: String) {
        self.title = title
        self.draft = Draft(title: title)
    }
    var body: some View { Text(draft.title) }
}
```
   Apple's WWDC26 example fixes this error by removing the inline default, but TN3211 shows the order matters too. Do both: no inline default, and `@State` assigned last.
2. **Never give a `@State` property an inline default and also assign it in `init`.** Even when it compiles, the inline default wins and the `init` value is thrown away at runtime, so the view silently shows the default. Remove the inline default:
```swift
// Shows 0, never 42
@State private var counter: Int = 0
init() { self.counter = 42 }

// Fix
@State private var counter: Int
init() { self.counter = 42 }
```
3. **Don't stack another property wrapper on `@State`.** It fails with `invalid redeclaration of synthesized property '_counter'`. Remove the other wrapper.

- A view with a `private` `@State` property no longer gets the synthesized private memberwise init, so `self.init(bar:baz:)` from an extension fails with "no exact matches in call to initializer". Write that init explicitly.
- Reference: TN3211, "Resolving SwiftUI source incompatibilities for State and ContentBuilder".

#### `ContentBuilder` unifies result builders
- Common SwiftUI builders (`ViewBuilder` and friends used by `Section`, `Group`, `ForEach`, etc.) share a single builder, `@ContentBuilder`, which is an evolution of `ViewBuilder` and works for any deployment target.
- Big win: far fewer "unable to type-check this expression in reasonable time" errors.
- New ambiguity errors to fix:
  - Passing a styled `ShapeStyle` expression directly to `overlay`/`background` can report `ambiguous use of 'opacity'`. Use the trailing closure form:
```swift
// Before (may be ambiguous in Xcode 27)
Text("Hold short").overlay(Color.red.opacity(0.4).blendMode(.multiply))
// After
Text("Hold short").overlay { Color.red.opacity(0.4).blendMode(.multiply) }
```
  - A type in another module named like a SwiftUI type (e.g. its own `Color` with a `clear` member) may now be ambiguous (`ambiguous use of 'clear'`). Qualify as `SwiftUI.Color`.
  - A generic constraint that spells `TupleView` fails with `cannot convert value of type 'VStack<TupleContent<Text, Text>>' to expected argument type 'VStack<TupleView<(Text, Text)>>'`, because builders now produce `TupleContent`. Prefer `some View`. When the concrete type is required and the deployment target is 27, write `TupleContent`. Below 27, where `TupleContent` isn't available, keep `TupleView` and build it explicitly:
```swift
// Deployment target 27
extension CardView where Content == VStack<TupleContent<Text, Text>> {
    init(title: String, subtitle: String) {
        self = CardView { VStack { Text(title); Text(subtitle) } }
    }
}
// Deployment target below 27
extension CardView where Content == VStack<TupleView<(Text, Text)>> {
    init(title: String, subtitle: String) {
        self = CardView { VStack { TupleView((Text(title), Text(subtitle))) } }
    }
}
```
  - With MapKit in scope (even without `import MapKit` in that file, unless member import visibility is on), an empty nested builder, or an `#if` block whose only branch is compiled out, fails with `return type of property 'body' requires that 'EmptyMapContent' conform to 'View'`. Write `EmptyContent()` (or `EmptyView()`) explicitly, and give the `#if` an `#else` branch that returns it:
```swift
Group {
    #if SHOW_DEBUG
    DebugPanel()
    #else
    EmptyContent()
    #endif
}
```
  - Swift Charts with about ten or more `if`/`else if`/`switch` branches and a deployment target below 27 can hit "unable to type-check this expression in reasonable time". Extract the branches into a `@ChartContentBuilder` function that returns `some ChartContent`. This doesn't happen with a 27 deployment target.
- You can annotate your own helpers: `@ContentBuilder func legend() -> some View { }`.

### 2. Look and feel refresh
- Liquid Glass gets a refined appearance automatically and follows the new system Liquid Glass tint slider. No code changes needed.
- On macOS, custom glass elements can be `interactive()` and respond to the pointer.
- iPad windows dim icons and text when inactive, like Mac. Adjust custom elements with `@Environment(\.appearsActive)`:
```swift
struct AccountFooter: View {
    @Environment(\.appearsActive) private var appearsActive
    var body: some View {
        AccountBadge().opacity(appearsActive ? 1 : 0.5)
    }
}
```
- iPad and Mac menu bars show a minimal set of icons by default. Show an icon for a key item with `.labelStyle(.titleAndIcon)` on its `Label`.

### 3. Resizable iPhone apps
- iPhone apps are resizable on iOS 27 (iPhone Mirroring, iPhone apps running on iPad).
- Xcode 27 Live Previews have resize handles.
- Use size classes and container sizes, never device idiom, for layout decisions. Handle orientation and geometry changes without assuming screen bounds. Mixed UIKit apps: see "Modernize your UIKit app" (WWDC26).

### 4. Tabs and toolbars
```swift
TabView {
    Tab("Schedule", systemImage: "calendar") { ScheduleView() }
    Tab("Trades", systemImage: "arrow.left.arrow.right") { TradesView() }
    Tab("Cart", systemImage: "cart", role: .prominent) { CartView() }
}
```
- `Tab(role: .prominent)` places a distinguished tab at the bottom trailing edge.
- Toolbar space management when the window shrinks:
```swift
.toolbar {
    ToolbarItemGroup {
        UndoButton()
        RedoButton()
    }
    .visibilityPriority(.high)            // stays visible longest

    ToolbarOverflowMenu {                  // always in the overflow menu
        ExportButton()
        ClearAllButton()
    }

    ToolbarItem(placement: .topBarPinnedTrailing) {   // never hidden
        ShareButton()
    }
}
```
- `.toolbarMinimizationBehavior(.onScrollDown, for: .navigationBar)` (iOS 27) minimizes the nav bar, and an integrated top tab bar, while scrolling down. Tune the safe area with `toolbarMinimizationSafeAreaAdjustment(_:for:)`.
- `contentMarginsRemoved()` removes default margins around a toolbar item.
- `ToolbarPlacement.statusBar` visibility replaces `statusBarHidden(_:)` on iOS (now deprecated).
- Toolbar builders accept `ForEach` and `EmptyView`.
- Availability differs per API and platform; check each.

### 5. Document API (new foundation for document apps)
New protocols for iOS, macOS and visionOS 27 that complement `FileDocument`/`ReferenceFileDocument`. Prefer them for new document apps targeting 27+.

Concepts:
- The document is an `@Observable` **class** (not recreated on edits, so editors like `TextEditor` keep their models).
- `WritableDocument`: list of writable content types, an `@MainActor` `snapshot(contentType:)` that captures current content as a value, and a `writer(configuration:)` returning a `DocumentWriter`.
- `DocumentWriter`: a `nonisolated async` `write(snapshot:to:previous:progress:)` that runs in the background, receives the previous snapshot for incremental package writes, and reports progress with `Subprogress`.
- `ReadableDocument` + `DocumentReader`: the twin for reading.
- Convenience `FileWrapperDocumentReader` / `FileWrapperDocumentWriter` if you do not need custom streaming or direct URL access.
- Direct document URL access is first-class.
- Multiple export formats: add content types (e.g. `.png`) and branch on `contentType.conforms(to:)` inside the writer.
- `DocumentCreationSource` + `NewDocumentButton(_:source:)` in `DocumentGroupLaunchScene` offer multiple ways to create a document; the creation closure receives a `context` with the chosen source.
- Autosave depends on registered undo actions. Register undo for edits or changes will not be detected.

Shape (verify exact signatures in the SDK):
```swift
import SwiftUI
import UniformTypeIdentifiers

extension UTType {
    static let flightLog = UTType(exportedAs: "com.example.flightlog")
}

struct LogSnapshot: Sendable {
    var entries: [LogEntry]
}

@Observable
final class FlightLogDocument: WritableDocument, ReadableDocument {
    static let writableContentTypes: [UTType] = [.flightLog, .commaSeparatedText]
    static let readableContentTypes: [UTType] = [.flightLog]

    var entries: [LogEntry] = []

    @MainActor
    func snapshot(contentType: UTType) async throws -> sending LogSnapshot {
        LogSnapshot(entries: entries)
    }

    func writer(configuration: sending WriteConfiguration) -> sending LogWriter {
        LogWriter(contentType: configuration.contentType)
    }

    // ReadableDocument requirements: provide a DocumentReader and apply the read snapshot.
}

struct LogWriter: DocumentWriter {
    typealias Snapshot = LogSnapshot
    let contentType: UTType

    nonisolated func write(
        snapshot: sending LogSnapshot,
        to destination: URL,
        previous: sending LogSnapshot?,
        progress: consuming Subprogress
    ) async throws {
        if contentType.conforms(to: .flightLog) {
            // Encode and write only what changed compared to `previous`.
        } else if contentType.conforms(to: .commaSeparatedText) {
            // Export CSV.
        }
    }
}

@main
struct FlightLogApp: App {
    var body: some Scene {
        DocumentGroupLaunchScene("Flight Logs") {
            NewDocumentButton("New Log", source: .blank)
            NewDocumentButton("Import From Template…", source: .template)
        }
        DocumentGroup { document in
            FlightLogEditor(document: document)
        } { configuration, context in
            FlightLogDocument(configuration: configuration, context: context)
        }
    }
}

extension DocumentCreationSource {
    static let blank = Self(id: "blank")
    static let template = Self(id: "template")
}
```

### 6. Reorderable containers (drag to reorder anywhere)
Works with `List`, `LazyVStack`, `LazyVGrid`, stacks and custom layouts on iOS, macOS, watchOS (first time) and visionOS 27. Not tvOS.
```swift
struct WaypointList: View {
    @State private var waypoints: [Waypoint]
    init(waypoints: [Waypoint]) { _waypoints = State(initialValue: waypoints) }

    var body: some View {
        ScrollView {
            LazyVStack {
                ForEach(waypoints) { waypoint in
                    WaypointRow(name: waypoint.name)
                }
                .reorderable()
            }
            .reorderContainer(for: Waypoint.self) { difference in
                difference.apply(to: &waypoints)
            }
        }
    }
}
```
- The closure receives a `ReorderDifference` with `sources` (moved IDs) and a `destination` whose `position` is `.before(id)` or `.end`. Apply it to your data yourself.
- `apply(to:)` above is your own helper, not an SDK method. A dependency-free version:
```swift
extension ReorderDifference where CollectionID == ReorderableSingleCollectionIdentifier {
    func apply(to items: inout [some Identifiable<ItemID>]) {
        let moving = items.filter { sources.contains($0.id) }
        items.removeAll { sources.contains($0.id) }
        let insertIndex: Int = switch destination.position {
        case .before(let id): items.firstIndex { $0.id == id } ?? items.endIndex
        case .end: items.endIndex
        }
        items.insert(contentsOf: moving, at: insertIndex)
    }
}
```
  Apple's session sample uses `OrderedDictionary` from swift-collections for the same job. Check the generic constraint names in Quick Help if this does not compile.
- Multiple sections: tag each `ForEach` with `.reorderable(collectionID:)` and use `reorderContainer(for:in:)` so the difference includes destination collection.
- The reorder container is already a drag source and drop target. Add `dragContainer(for:)` to customize payloads or per-child `dropDestination(for:isEnabled:)` to support drop-onto-item actions.
- For SwiftData-backed order, persist an explicit `sortIndex` property and update it in the closure.

### 7. Swipe actions on any view
```swift
ScrollView {
    LazyVStack(spacing: 0) {
        ForEach(notices) { notice in
            NoticeRow(notice: notice)
                .swipeActions(edge: .trailing) {
                    Button("Acknowledge", systemImage: "checkmark") { acknowledge(notice) }
                        .tint(.green)
                }
        }
    }
}
.swipeActionsContainer()
```
- Without `.swipeActionsContainer()` on the scroll container, `swipeActions` does nothing outside `List`.
- New overload with `onPresentationChanged` tells you when actions reveal or hide.
- iOS, macOS, watchOS, visionOS 27. Not tvOS.

### 8. Item-based alerts and confirmation dialogs
```swift
@State private var pendingDeletion: Waypoint?

.confirmationDialog("Delete waypoint?", item: $pendingDeletion) { waypoint in
    Button("Delete \(waypoint.name)", role: .destructive) { delete(waypoint) }
} message: { waypoint in
    Text("\(waypoint.name) will be removed from the route.")
}

.alert("Sync failed", item: $syncError) { _ in
    Button("OK", role: .cancel) { }
} message: { _ in
    Text("Your changes are still on this device. Try again when you're back online.")   // log the error itself privately
}
```
- One optional drives presentation and value; SwiftUI resets it to `nil` on dismissal. No `Identifiable` requirement.

### 9. AsyncImage caching and custom sessions
- `AsyncImage` honors standard HTTP caching by default on 2027 OS versions, even for apps built with older SDKs (runtime behavior).
- New `AsyncImage(request:)` initializer accepts a `URLRequest` for per-image cache policy, headers or auth.
- `asyncImageURLSession(_:)` sets the `URLSession` for all `AsyncImage`s in a subtree (custom `URLCache` sizes, auth, timeouts).
```swift
enum ImageSessions {
    static let charts: URLSession = {
        let config = URLSessionConfiguration.default
        config.urlCache = URLCache(memoryCapacity: 50_000_000, diskCapacity: 300_000_000)
        return URLSession(configuration: config)
    }()
}

ChartThumbnailGrid()
    .asyncImageURLSession(ImageSessions.charts)

AsyncImage(request: URLRequest(url: chartURL, cachePolicy: .returnCacheDataElseLoad)) { phase in
    switch phase {
    case .success(let image): image.resizable().scaledToFit()
    case .failure: Image(systemName: "exclamationmark.triangle")
    default: ProgressView()
    }
}
```
- Both new APIs require the 27 SDK.

### 10. Smaller 2027 additions
- Sheets can fade in over content: `.navigationTransition(.crossFade)` on the presented view.
- Gestures can limit which input sources they recognize with `GestureInputKinds` (`.directTouch`, `.indirectTouch`, `.pencil`, `.pointer`, `.all`). For example, a drawing canvas that ignores fingers:
```swift
Canvas { context, size in drawStrokes(in: context) }
    .gesture(
        DragGesture(minimumDistance: 0, coordinateSpace: .local, inputKinds: .pencil)
            .onChanged { addPoint($0.location) }
    )
```
  `TapGesture`, `SpatialTapGesture`, `LongPressGesture`, `MagnifyGesture`, `RotateGesture`, `RotateGesture3D`, `SpatialEventGesture` and `WindowDragGesture` gained matching initializers. Check the exact initializer in Quick Help for each.

### 11. Agent skills in Xcode 27
- Xcode 27's Coding Assistant ships Apple skills: **SwiftUI Specialist** (best practices) and **What's New in SwiftUI** (adopting 2027 APIs).
- Export them for other tools with `xcrun agent skills export` (run with `--help` for options). The exported Markdown can live next to this skill in `~/.copilot/skills/`.

### 12. Adoption checklist for an existing app
1. Build with Xcode 27. Fix `@State` macro and `ContentBuilder` ambiguity errors (TN3211).
2. Review Liquid Glass appearance, inactive iPad window state, menu bar icons.
3. Test iPhone resizing with Live Preview resize handles; remove idiom-based layout.
4. Audit toolbars on compact widths; add `visibilityPriority`, `ToolbarOverflowMenu`, pinned placements.
5. Replace `isPresented` + stored optional patterns with item-based `alert`/`confirmationDialog` where you touch that code.
6. Replace custom image caches with `AsyncImage` caching if deployment target allows.
7. Replace hand-rolled drag-reorder or `onMove` workarounds in non-List containers with reorderable containers (27+).
8. Document apps targeting 27+: evaluate `WritableDocument`/`ReadableDocument` for background, incremental saves.
9. Wrap all new APIs in `if #available(iOS 27, *)` or `@available(anyAppleOS 27, *)` when supporting older OS versions.
10. iPhone Duo (27.1): check every custom layout folded and unfolded (Part C).

---

## Part C: iOS 27.1 (iPhone Duo and foldable layouts)

iOS 27.1 (Xcode 27.1, October 2026) shipped with iPhone Duo, Apple's folding iPhone. The APIs below are `@available(iOS 27.1, *)` (most are also declared for the other 27.1 platforms). Gate them with `if #available(iOS 27.1, *)`; Xcode 27.1's SDK is the first that has them. Apple's guides: "Preparing your app for iPhone Duo" and HIG "Designing for iPhone Duo".

Most apps need little work: system containers (`NavigationSplitView`, `TabView`, sheets, alerts, menus, lists' own chrome) already avoid the fold and cameras. Spend effort on custom layouts, floating controls and media screens. Never branch layout on a device model or on the hinge angle.

### 1. ArrangementView
Lays out a primary and secondary view and adapts to size class, orientation and the fold. Use it instead of hand-written `HStack`/`VStack` switching.
```swift
@available(iOS 27.1, *)
struct PlayerScreen: View {
    var body: some View {
        ArrangementView {
            PlayerControls()          // primary
        } secondary: {
            VideoPlayerView()         // secondary
        }
        .arrangementViewStyle(.overlay)
    }
}
```
- `.split`: primary and secondary always get separate space (top/bottom in portrait, leading/trailing in landscape; a closed iPhone Duo in landscape shows only the primary). `.split.axes(.vertical)` limits the axes.
- `.overlay`: primary floats over secondary on a flat display and moves beside it when the device is folded. Good for video plus controls, maps plus a card. Pin it with `.overlayArrangementEdge(_:)`.
- Size the panes with `.splitArrangementLayoutRatio(_:)`, `.splitArrangementLayoutSize(minWidth:idealWidth:maxWidth:minHeight:idealHeight:maxHeight:)` or `.splitArrangementFixedLayoutSize(horizontal:vertical:)`. Read `@Environment(\.splitArrangementAxis)` or `\.overlayArrangementZIndex` in subviews.
- Custom styles: conform to `ArrangementViewStyle` and use `configuration.primary` / `configuration.secondary`.
- Do not nest an `ArrangementView` inside a `ScrollView`, `List`, grid or `NavigationSplitView`, and do not put a `NavigationSplitView` or `TabView` inside one.

### 2. Reserved regions
`ReservedRegion` describes parts of a view that hardware covers (`.occlusion`: cameras, Dynamic Island, window controls) or splits (`.division`: the fold, active only when partially folded). Query them from a `GeometryProxy`:
```swift
@available(iOS 27.1, *)
struct FoldAwareBoard: View {
    var body: some View {
        GeometryReader { proxy in
            if let fold = proxy.reservedRegions(kind: .division).first {
                let frame = fold.frame
                if frame.height > frame.width {          // book fold: side by side
                    HStack(spacing: 0) {
                        BoardPane().frame(width: frame.minX)
                        Color.clear.frame(width: frame.width)
                        DetailPane().frame(width: proxy.size.width - frame.maxX)
                    }
                } else {                                  // laptop fold: stacked
                    VStack(spacing: 0) {
                        BoardPane().frame(height: frame.minY)
                        Color.clear.frame(height: frame.height)
                        DetailPane().frame(height: proxy.size.height - frame.maxY)
                    }
                }
            } else {
                BoardPane()
            }
        }
    }
}
```
- Frames are in the reading view's own coordinates and already include `margins`. Regions are mirrored for right-to-left layouts by default; pass `layoutDirectionBehavior: .fixed` for unmirrored frames.
- Pass `options: .includeInactive` and check `isActive` to reserve space ahead of time so the layout does not jump when the device folds or the inner camera turns on.
- `ReservedRegion` is `Identifiable` (`ReservedRegion.ID` is stable across queries), so you can `ForEach` over regions.
- Scrolling containers do not split content at the fold; check `.division` yourself if rows become hard to read. Grids: prefer an even column count.
- For two related panes, prefer `ArrangementView` over reading regions manually.

### 3. Hinge input
```swift
@available(iOS 27.1, *)
struct HingeDial: View {
    @State private var hinge: DeviceHinge?

    var body: some View {
        DialView(angle: hinge?.angle, status: hinge?.status)
            .onHingeChange { _, newContext in
                hinge = newContext.hinge
            }
    }
}
```
- `onHingeChange(isEnabled:_:)` passes old and new `DeviceHingeContext`; `DeviceHinge` has `angle` and `status` (`.closed`, `.partiallyOpen`, `.fullyOpen`). `hinge` is `nil` on devices without one.
- Use hinge updates only as input (animations, games, showing the angle). **Do not drive layout from the hinge**; use `ArrangementView` or reserved regions, which update during layout.

### 4. Vertical-axis toolbars
On iPhone Duo the system can place bars along a vertical edge.
- Read `@Environment(\.toolbarVerticalEdge)` to position custom bars relative to the system's.
- `.toolbarVerticalBehavior(.disabled)` falls back to horizontal top/bottom bars. Use it only for screens that need horizontal bars (full-screen video, calculator-style layouts), set it once per screen, and use `toolbarVisibility(_:for:)` to hide bars instead.
- Per item: `.axisBehavior(.horizontalOnly)` or `.axisBehavior(.verticalPreferred)` on `ToolbarContent` (a `ToolbarItemAxisBehavior`).
- `.toolbarVerticalCompressionBehavior(.prefersToolbarItems)` or `.prefersTabBar` decides what compresses first when bars compete for space.

### 5. CameraCaptureAccessory
Shows interactive content on iPhone Duo's outer display while the device is open, the app is in the foreground, and a camera capture session is running (for example a teleprompter for the person being filmed). iOS and iPadOS only.
```swift
@available(iOS 27.1, *)
struct CameraRootView: View {
    @State private var model = TeleprompterModel()

    var body: some View {
        CameraView(model: model)
            .sceneAccessory {
                CameraCaptureAccessory {
                    TeleprompterView(model: model)
                }
            }
    }
}
```
- `CameraCaptureAccessory(isEnabled: $showsPrompter) { }` toggles it programmatically. The system decides whether and where it appears.

### 6. UIKit and Xcode 27.1/27.2 notes
- **UIKit layout margins**: from iOS 27.1, a plain `UIView`'s default layout margins are zero. View controllers still give their root view `systemMinimumLayoutMargins`; subviews that relied on inherited margins need `preservesSuperviewLayoutMargins = true`.
- Xcode 27.1 adds an iPhone Duo simulator and an "alternative display" preview group. Mac Catalyst targets can fail on iOS-27.1-only APIs; wrap them in `#if !targetEnvironment(macCatalyst)`.
- Xcode 27.2 (Swift 6.4.2) adds an opt-in JSON-based project format that earlier Xcode 27 versions can open. Only switch a shared project when every developer and CI machine is on Xcode 27.x. Its macOS/watchOS/tvOS/visionOS SDKs wrongly accept a 27.1 deployment target; do not set one.
- App Store Connect will require iPhone Duo screenshots starting April 2027.
