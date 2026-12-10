// Default manifest parsing limits. Kept apart from manifests.mjs, which imports
// the YAML parser, so the extension's main thread can read them without loading
// that package: the canvas must start even before `npm ci` has run.

export const DEFAULT_PARSE_LIMITS = Object.freeze({
    maxDocuments: 2000,
    maxAliasCount: 100,
    maxResources: 500,
});
