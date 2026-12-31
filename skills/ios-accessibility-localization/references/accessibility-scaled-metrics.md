# Accessibility: text styles and scaled metrics

- Use text styles (`.body`, `.headline`) or `Font.custom(_:size:relativeTo:)`.
- Scale non-text dimensions, such as icon sizes, with `ScaledMetric`:

```swift
struct FlightIcon: View {
    @ScaledMetric(relativeTo: .body) private var iconSize = 24

    var body: some View {
        Image(systemName: "airplane").frame(width: iconSize, height: iconSize)
    }
}
```
