# Accessibility: limiting Dynamic Type

- Cap Dynamic Type only where layout truly cannot adapt (tab bars, compact badges), never for body content:

```swift
TabBadge(count: unread)
    .dynamicTypeSize(...DynamicTypeSize.accessibility2)
```
