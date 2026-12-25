# Accessibility: layouts that adapt to large text

- Switch layouts at large sizes. `AnyLayout` keeps the children's identity and state when the layout changes:

```swift
struct StatRow: View {
    @Environment(\.dynamicTypeSize) private var typeSize
    var title: String
    var icon: String
    var value: String

    private var layout: AnyLayout {
        typeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading))
            : AnyLayout(HStackLayout())
    }

    var body: some View {
        layout {
            Label(title, systemImage: icon)
            Spacer()
            Text(value)
        }
    }
}
```

- Or use `ViewThatFits`, which shows the first child that fits.
- Avoid fixed heights on text containers. Allow wrapping, and stop the text from being cut off where needed:

```swift
Text(flight.remarks)
    .lineLimit(nil)
    .fixedSize(horizontal: false, vertical: true)
```
