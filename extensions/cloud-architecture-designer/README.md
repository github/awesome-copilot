# Cloud Architecture Designer

A GitHub Copilot Canvas extension for VS Code that transforms Helm charts into interactive diagrams of the Kubernetes resources they render, enabling developers to visualize, explore, and redesign their Kubernetes architecture.

![The canvas showing the Harbor chart](assets/preview.png)

## Requirements

| For | You need |
| --- | --- |
| The canvas | VS Code desktop with Copilot and the setting `chat.canvases.enabled` turned on, Node.js and npm for the one-time `npm ci`. Tested with VS Code 1.148.0. After `npm ci`, viewing needs no Helm, Python, Graphviz or network access. |
| Rendering charts | Helm, used by Copilot in your terminal (`helm template`, client-side only). Tested with Helm v4.3.1. |

## Setup

After installing the plugin, install this extension's two pinned libraries **once**, in this folder:

```bash
npm ci --prefix "<installed-plugin-path>/com.github.copilot/extensions/cloud-architecture-designer"
```

You don't need to find that folder yourself: until the libraries are installed, the canvas opens with a
**Setup needed** box that shows this command with the real folder path, ready to copy. After running it, reload the
window (**Developer: Reload Window** in VS Code). `npm ci` installs exactly the versions in `package-lock.json`:
the renderer, Viz.js with Graphviz compiled to WebAssembly, and the YAML parser `yaml`.

## Use

Open a repository that contains a Helm chart and ask Copilot, for example:

- *Render the checkout chart with prod values and submit it to the Cloud Architecture Designer canvas.*
- *Why does the checkout Service connect to the Deployment?*
- *Hide Secrets and lay it out left to right.*
- *Compare staging and prod.*
- *Publish the diagram.* (writes an SVG and its view file below `docs/diagrams/`)

In the panel you can select any item to see its evidence, hide kinds, compare renders, and ask Copilot about an item
or suggest a change. Copilot edits your chart only after you agree in chat.

Copilot renders charts into `.cache/cloud-architecture-designer/`, and Helm's output can contain real secret values.
Copilot deletes each render as soon as the canvas has received it, or when Helm fails, and the canvas makes Git
ignore that folder (it writes a `.gitignore` containing `*` there, and warns with `CACHE_NOT_IGNORED` if Git still
does not ignore it). On macOS and Linux the folder is readable only by you; on Windows it has your project folder's
permissions.

## What the canvas keeps and sends to Copilot

The canvas keeps only kinds, names and namespaces, Service selectors and ports, Ingress backends, replica counts,
the pod labels that Service selectors use, the names of referenced ConfigMaps, Secrets and PersistentVolumeClaims, Helm hooks, and
the chart, release, profile and values file paths. These can appear in the panel, in published diagrams and in what
Copilot reads.

It drops everything else while parsing: Secret and ConfigMap data, literal environment values, container images,
Ingress hosts and annotations. **Don't put secrets in names, labels or file paths.** Copilot itself can still read
your chart and values files, like any file in the workspace.

## Security

The panel talks to a small web server inside the extension that listens on 127.0.0.1 only, needs a secret token in
every URL, checks the Host and Origin headers, and serves the panel with a strict Content-Security-Policy. Copilot
cannot create requests in your name: only the panel can. Copilot edits files only after you agree in chat.

## Uninstall

```bash
copilot plugin uninstall cloud-architecture-designer
```

Then delete `.cache/cloud-architecture-designer/` in your repositories, which may hold leftover rendered manifests.

## Roadmap

**Terraform support is planned.**

## Notices

Third-party parts and their licenses (Kubernetes icons, Viz.js and Graphviz, yaml, and the Harbor chart shown in
the preview) are listed in [NOTICE.md](NOTICE.md).

## License

MIT
