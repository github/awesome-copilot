# Accessibility: input methods and testing

## Contents
1. Input methods
2. Testing accessibility

---

## 1. Input methods
- Voice Control uses labels; keep them short and match visible text. Provide `.accessibilityInputLabels(["Sync", "Refresh"])` for alternatives.
- Full Keyboard Access and hardware keyboards: focusable controls, `.keyboardShortcut`, `.focusable()`, `onKeyPress`.
- Pointer on iPad/Mac: `.hoverEffect(.highlight)`, `.pointerStyle`.
- Large hit targets: `.contentShape(.rect)` and padding.

## 2. Testing accessibility
- Accessibility Inspector (Xcode > Open Developer Tool) with Audit.
- Xcode Previews: Dynamic Type variants, Dark Mode, Increase Contrast.
- XCUITest: `try app.performAccessibilityAudit()` (iOS 17+) with filters for known issues.
- Manual passes with VoiceOver and Voice Control on device for critical flows.
