# Localization and formatting

## Contents
1. Localization with String Catalogs
2. Formatting data
3. Right-to-left and pseudolocalization
4. Localization pitfalls

---

## 1. Localization with String Catalogs
- String Catalogs (`.xcstrings`) extract strings automatically from `Text("...")`, `String(localized:)`, `LocalizedStringResource`, `Button("...")`, `navigationTitle("...")`.
- SwiftUI literal strings are `LocalizedStringKey`. Variables passed as `String` are **not** localized; use `Text(verbatim:)` for non-localized strings and `LocalizedStringKey(variable)` only when the variable is a key.
- Comments for translators: `Text("Gate", comment: "Airport gate label on boarding card")`, `String(localized: "Gate", comment: "...")`.
- Interpolation creates format specifiers: `Text("\(count) legs remaining")`. Configure plural variants in the catalog (vary by plural, device).
- Tables: `String(localized: "Title", table: "Settings")`.
- Packages and frameworks: pass the bundle (`bundle: .module`) or use `#bundle`.
- `LocalizedStringResource` for App Intents, widgets, notifications and deferred localization.
- Grammatical agreement: `AttributedString(localized: "^[\(count) leg](inflect: true)")` for languages that support automatic inflection.
- Export/import `.xcloc` for translators; Xcode can generate state tracking (new, needs review, translated, stale).

## 2. Formatting data
Never hand-format user-visible numbers, dates, measurements or lists.
```swift
Text(fuel, format: .number.precision(.fractionLength(0)))
Text(price, format: .currency(code: "USD"))
Text(departure, format: .dateTime.weekday().day().month().hour().minute())
Text(Measurement(value: altitude, unit: UnitLength.feet), format: .measurement(width: .abbreviated))
Text(duration, format: .units(allowed: [.hours, .minutes], width: .abbreviated))
Text(crewNames, format: .list(type: .and))
Text(ratio, format: .percent)
Text(departure, style: .relative)
```
- Honor `\.locale`, `\.calendar`, `\.timeZone` environment values. For operational apps that must show UTC or station local time, format with an explicit `TimeZone` and label it.
- Parse user input with format styles: `try Double("1,234.5", format: .number)` or `TextField(value:format:)`.
- ISO 8601 for data interchange (`Date.ISO8601FormatStyle`), never localized formats in APIs.

## 3. Right-to-left and pseudolocalization
- Use leading/trailing, not left/right. SwiftUI mirrors automatically.
- Flip directional images: `Image(systemName: "chevron.forward")` or `.flipsForRightToLeftLayoutDirection(true)`.
- Test with Right-to-Left Pseudolanguage and Double-Length Pseudolanguage in scheme options or preview variants.

## 4. Localization pitfalls
- Concatenating localized fragments (`"Hello " + name`). Use one interpolated string.
- Using `String` variables in `Text` and expecting localization.
- Hard-coded date formats (`"MM/dd/yyyy"`) for display.
- Assuming plural rules like English.
- Text in images.
- Truncation in German/Finnish; test double-length.
- Logging localized strings for analytics; log keys or enums instead.
