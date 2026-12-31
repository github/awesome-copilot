# Accessibility: baseline and VoiceOver

## Contents
1. Accessibility baseline
2. VoiceOver in SwiftUI

---

## 1. Accessibility baseline (every screen)
- Every control reachable and operable with VoiceOver, Voice Control, Full Keyboard Access and Switch Control.
- Every non-text control has a meaningful label; images are either labeled or hidden.
- Text scales with Dynamic Type up to accessibility sizes without truncating critical info.
- Minimum hit target 44x44 pt.
- Information is never conveyed by color alone.
- Motion respects Reduce Motion; transparency respects Reduce Transparency.
- Status changes are announced.

## 2. VoiceOver in SwiftUI
```swift
HStack {
    Image(systemName: "airplane.departure")
        .accessibilityHidden(true)
    VStack(alignment: .leading) {
        Text(flight.number)
        Text(flight.departure, format: .dateTime.hour().minute())
    }
    Spacer()
    StatusBadge(status: flight.status)
}
.accessibilityElement(children: .combine)
.accessibilityAddTraits(.isButton)
.accessibilityHint("Opens flight details")
.accessibilityAction(named: "Acknowledge") { acknowledge(flight) }
```
- `accessibilityLabel`, `accessibilityValue`, `accessibilityHint` (short, optional), `accessibilityIdentifier` (UI tests only, not read aloud).
- Grouping: `.accessibilityElement(children: .combine | .contain | .ignore)`.
- Traits: `.isHeader` for section titles, `.isButton`, `.isSelected`, `.updatesFrequently`.
- Custom actions: `.accessibilityAction(named:)`; swipe actions and context menus are exposed automatically.
- Adjustable controls: `.accessibilityAdjustableAction { direction in }`.
- Rotors: `.accessibilityRotor("Alerts") { ForEach(alerts) { alert in AccessibilityRotorEntry(alert.title, id: alert.id) } }`.
- Sort order: `.accessibilitySortPriority`.
- Announcements: `AccessibilityNotification.Announcement("Sync complete").post()`.
- Charts: `accessibilityLabel`/`accessibilityValue` per mark and `AXChartDescriptor` for audio graphs.
- `.accessibilityRepresentation { }` to expose a custom control as a standard one (e.g. a custom slider as `Slider`).
- `Label` and `Button("Title", systemImage:)` provide labels automatically; icon-only buttons still need `labelStyle(.iconOnly)` with a real title.
