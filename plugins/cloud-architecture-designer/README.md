# Cloud Architecture Designer Plugin

A GitHub Copilot Canvas extension for VS Code that transforms Helm charts into interactive diagrams of the Kubernetes resources they render, enabling developers to visualize, explore, and redesign their Kubernetes architecture.

## Requirements

- VS Code desktop with Copilot and the setting `chat.canvases.enabled` turned on
- Node.js and npm, for a one-time `npm ci`
- Helm, used by Copilot to render your charts

## Installation

```bash
copilot plugin install cloud-architecture-designer@awesome-copilot
```

Then install the extension's two pinned libraries once. Until you do, the canvas opens with a **Setup needed** box
that shows the exact command for your installed folder, ready to copy:

```bash
npm ci --prefix "<installed-plugin-path>/com.github.copilot/extensions/cloud-architecture-designer"
```

After running it, reload the window (**Developer: Reload Window** in VS Code).

## Usage

See the [extension's README](../../extensions/cloud-architecture-designer/README.md).

## Uninstall

```bash
copilot plugin uninstall cloud-architecture-designer
```

## Source

This plugin is part of [Awesome Copilot](https://github.com/github/awesome-copilot).

## License

MIT
