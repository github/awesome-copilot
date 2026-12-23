# visionOS, RealityKit and spatial SwiftUI

Windows, volumes and immersive spaces on Apple Vision Pro, and RealityKit content inside SwiftUI. For plain SwiftUI layout, see the swiftui skill; for Liquid Glass, the ios-version-upgrades skill.

## Contents
1. Scene types and when to use them
2. Opening and closing spaces
3. RealityView and loading content
4. Entities, components and systems
5. Interaction: gestures, manipulation, attachments
6. ARKit on visionOS
7. Windows, ornaments and look and feel
8. visionOS 27 notes
9. Review checklist

---

## 1. Scene types and when to use them
| Need | Scene |
|---|---|
| 2D app UI | `WindowGroup` (glass background by default) |
| Bounded 3D object that sits beside other apps | `WindowGroup(id:) { }.windowStyle(.volumetric)` with `.defaultSize(width:height:depth:in: .meters)` |
| Content around the user, alone in their space | `ImmersiveSpace(id:) { }` |

- Immersion: `.immersionStyle(selection: $style, in: .mixed, .progressive, .full)`. Mixed keeps passthrough; progressive lets the Digital Crown dial it; full replaces the surroundings.
- Only one immersive space is open at a time, across all apps. Other apps' windows hide while yours is open.
- The Shared Space (windows and volumes) is the default. Start in a window and let the user choose to go immersive.

## 2. Opening and closing spaces
```swift
struct LaunchView: View {
    @Environment(\.openImmersiveSpace) private var openImmersiveSpace
    @Environment(\.dismissImmersiveSpace) private var dismissImmersiveSpace
    @State private var isOpen = false        // what the toggle asks for
    @State private var isShowing = false     // what is actually open
    @State private var isBusy = false        // an open or dismiss is in progress

    var body: some View {
        Toggle("Show globe", isOn: $isOpen)
            .disabled(isBusy)                    // one change at a time, so a slow open can't outlast the toggle
            .onChange(of: isOpen) { _, open in
                guard open != isShowing else { return }
                isBusy = true
                Task {
                    defer { isBusy = false }
                    if open {
                        switch await openImmersiveSpace(id: "Globe") {
                        case .opened: isShowing = true
                        default: isOpen = false      // back to off; the guard skips the dismiss
                        }
                    } else {
                        await dismissImmersiveSpace()
                        isShowing = false
                    }
                }
            }
    }
}
```
- Always handle `.userCancelled` and `.error`; opening can fail when another app holds immersion.
- Track open state in the app model, not only in a view, because the user can close the space with the system controls. Use `.onDisappear` on the space's root view to reset it.
- Open extra windows with `@Environment(\.openWindow)` and an id.

## 3. RealityView and loading content
```swift
import RealityKit
import RealityKitContent

struct GlobeView: View {
    var body: some View {
        RealityView { content in
            if let globe = try? await Entity(named: "Globe", in: realityKitContentBundle) {
                content.add(globe)
            }
        } update: { content in
            // Runs when SwiftUI state read here changes. Keep it cheap and idempotent.
        }
    }
}
```
- The make closure is `async` and runs once; load assets there, never in `update`.
- Load with `try await Entity(named:in:)` or `ModelEntity(named:)`. Don't block the main actor with synchronous loads of large USDZ files.
- `Model3D(named:bundle:)` shows a single model in SwiftUI without a `RealityView`. In visionOS 26 it can play animations and pick USD variants and `.reality` configurations; use `.resizable()` and `.scaledToFit3D()` on the model.
- In visionOS 26, `Entity` and its animations are observable, so SwiftUI views can read entity properties directly.
- Units are meters. In a volume, convert between SwiftUI and RealityKit spaces with the `RealityViewContent` and `GeometryProxy3D` conversion APIs instead of guessing scales.

## 4. Entities, components and systems
- An `Entity` holds components. Common ones: `ModelComponent` (mesh and materials), `CollisionComponent` and `InputTargetComponent` (both required for an entity to receive input), `HoverEffectComponent`, `PhysicsBodyComponent`, `OpacityComponent`, `ImageBasedLightComponent`, `SpatialAudioComponent`, `VideoPlayerComponent`.
- `entity.generateCollisionShapes(recursive: true)` builds collision shapes from the model.
- Custom behavior: define a `Component` struct and a `System` with `update(context:)` that queries entities with `EntityQuery(where: .has(MyComponent.self))`. Call `MyComponent.registerComponent()` and `MySystem.registerSystem()` once at launch.
- Keep per-frame work in systems, not in SwiftUI `update` closures.
- RealityKit types are main-actor isolated. Do asset loading with `await`, then mutate entities on the main actor.

## 5. Interaction: gestures, manipulation, attachments
```swift
RealityView { content in
    // ...
}
.gesture(
    TapGesture()
        .targetedToAnyEntity()
        .onEnded { value in
            value.entity.components.set(OpacityComponent(opacity: 0.5))
        }
)
```
- Gestures reach an entity only when it has `InputTargetComponent` and `CollisionComponent`.
- visionOS 26 object manipulation: `.manipulable()` on a `Model3D`, or `ManipulationComponent.configureEntity(entity)` in RealityKit, gives the system's move, rotate and scale behavior with both hands.
- visionOS 26 `GestureComponent(DragGesture()...)` attaches a SwiftUI gesture to one entity.
- SwiftUI in 3D: `ViewAttachmentComponent(rootView: NameSign())` (visionOS 26) puts a SwiftUI view on an entity. Earlier releases use `RealityView { content, attachments in } attachments: { Attachment(id:) { ... } }`.

## 6. ARKit on visionOS
- ARKit data is available only while your app has an open immersive space.
```swift
let session = ARKitSession()
let hands = HandTrackingProvider()

func startTracking() async {
    guard HandTrackingProvider.isSupported else { return }
    do {
        try await session.run([hands])
        for await update in hands.anchorUpdates {
            // update.anchor.handSkeleton, update.anchor.chirality
        }
    } catch {
        // Not authorized or not supported: fall back to standard gestures.
    }
}
```
- `anchorUpdates` never finishes on its own. Call `startTracking()` from `.task { }` on the immersive space's content so the loop is cancelled when the space closes, or keep the task handle and cancel it yourself.
- Providers: `WorldTrackingProvider`, `HandTrackingProvider`, `PlaneDetectionProvider`, `SceneReconstructionProvider`, `ImageTrackingProvider`, `ObjectTrackingProvider`. Check `isSupported` before running.
- Hand tracking and world sensing need usage descriptions: `NSHandsTrackingUsageDescription` and `NSWorldSensingUsageDescription`. Call `requestAuthorization(for:)` and handle denial.
- Use `AnchorEntity` targets (for example `.hand(.left, location: .palm)`) when you only need to attach content, without running ARKit yourself.
- Enterprise-only APIs (main camera access and similar) need a managed entitlement and an enterprise license file. Don't use them in App Store apps.

## 7. Windows, ornaments and look and feel
- `.ornament(attachmentAnchor: .scene(.bottom)) { ... }` puts controls outside the window. Use it for toolbars on visionOS.
- `.glassBackgroundEffect()` for custom glass panels; don't draw opaque backgrounds on windows.
- `.hoverEffect()` on custom controls so eye focus highlights them. Standard controls have it already.
- Targets of at least 60 points. Keep text on glass, not floating in space.
- Volumes: `.volumeBaseplateVisibility(_:)` and `.onVolumeViewpointChange { }` react to where the user stands.

## 8. visionOS 27 notes
- RealityKit adds projective textures on spotlights, cloth simulation, Gaussian splat rendering and a custom reverb mesh for spatial audio. `VideoPlayerComponent` supports custom aspect ratios for wide portals. Check the exact symbols in the visionOS 27 SDK before using them; they were announced without code.
- Reality Composer Pro 3 adds Animation Graph and Script Graph. Generated logic still runs through the same entities and components.
- No new scene types; the window, volume and immersive space model is unchanged.
- Gate 27-only APIs with `if #available(visionOS 27, *)`.

## 9. Review checklist
- [ ] App starts in a window; immersion is the user's choice.
- [ ] `openImmersiveSpace` result handled, and state reset when the system closes the space.
- [ ] Assets load asynchronously in the `RealityView` make closure.
- [ ] Interactive entities have `CollisionComponent` and `InputTargetComponent`.
- [ ] Per-frame logic in a `System`, registered once.
- [ ] ARKit providers checked with `isSupported`, authorization requested, usage descriptions present.
- [ ] Ornaments for toolbars, glass backgrounds, hover effects on custom controls.
- [ ] `#if os(visionOS)` or availability checks keep shared code building for iOS.
