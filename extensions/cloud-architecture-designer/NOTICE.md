# Notices

## This extension

Cloud Architecture Designer is released under the MIT License, Copyright (c) 2026 Jahnavi Manoj.

## Shipped in this folder

**Kubernetes icons** (`assets/icons/k8s-*.svg`)
From the Kubernetes community icon set, https://github.com/kubernetes/community/tree/master/icons.
Licensed under the Apache License 2.0; the license text is in `assets/icons/LICENSE-kubernetes-community.txt`.
The icons were modified: editor metadata, ids and text styling removed, style properties converted to attributes,
decimals shortened. `assets/icons/registry.json` records the exact source file and commit of each icon.

**Preview image** (`assets/preview.png`)
Shows a diagram drawn by this extension from the `prod` profile of the public Harbor Helm chart,
https://github.com/goharbor/harbor-helm (commit `ed46e35fc022100d90c9fd743e72ddc8b5b82de4`), licensed under the
Apache License 2.0. Only resource names and kinds from the rendered chart appear; no chart code is included.

## Installed by `npm ci` (not shipped in this folder)

`npm ci` installs these exact versions from `package-lock.json`.

| Package | Version | License | Includes |
| --- | --- | --- | --- |
| [@viz-js/viz](https://github.com/mdaines/viz-js) | 3.31.0 | MIT, Copyright (c) Michael Daines | [Graphviz](https://graphviz.org) 16.1.0 compiled to WebAssembly, under the [Eclipse Public License 2.0](https://graphviz.org/license/); the [Expat](https://libexpat.github.io) XML parser (MIT) and the [Emscripten](https://emscripten.org) runtime (MIT or University of Illinois/NCSA) |
| [yaml](https://github.com/eemeli/yaml) | 2.9.1 | ISC, Copyright Eemeli Aro | — |
