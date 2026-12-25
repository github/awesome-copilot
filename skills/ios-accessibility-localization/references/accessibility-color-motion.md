# Accessibility: color, contrast, motion and transparency

## Color, contrast, motion, transparency
- Semantic colors adapt to Dark Mode and Increase Contrast. Custom asset colors need high-contrast variants.
- Target WCAG AA contrast (4.5:1 body text, 3:1 large text and UI components).
- `@Environment(\.colorSchemeContrast)`, `\.accessibilityDifferentiateWithoutColor` (add shapes/icons), `\.accessibilityReduceMotion`, `\.accessibilityReduceTransparency`, `\.accessibilityInvertColors` (mark photos `.accessibilityIgnoresInvertColors()`).
- Replace motion with fades when Reduce Motion is on.
