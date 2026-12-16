import { randomBytes } from "node:crypto";

const token = () => randomBytes(32).toString("hex");

const MAX_DOCUMENTS = 256;

/**
 * Browse scopes for one selection. A document served from the selected local
 * origin is issued under the `local` scope; every other document is issued under
 * `public`, which cannot reach local services.
 */
export function createCapabilities(policy = {}) {
    return {
        local: policy.authorizedOrigin ? { token: token(), policy } : null,
        public: { token: token(), policy: { ...policy, authorizedOrigin: null } },
        documents: new Map(),
    };
}

/**
 * A capability for one served document: its scope's network policy plus its own
 * subresource-integrity expectations, so no other document (such as an embedded
 * third-party frame) can replace them. Revoking the scope revokes it too.
 */
export function documentCapability(capabilities, scope) {
    const doc = { token: token(), policy: scope.policy, scope, integrity: new Map() };
    capabilities.documents.set(doc.token, doc);
    while (capabilities.documents.size > MAX_DOCUMENTS) {
        capabilities.documents.delete(capabilities.documents.keys().next().value);
    }
    return doc;
}

/** The capability a document served from `url` may hold. */
export function capabilityFor(capabilities, url) {
    try {
        if (capabilities.local && new URL(url).origin === capabilities.local.policy.authorizedOrigin) {
            return capabilities.local;
        }
    } catch {
        /* not a URL: public scope */
    }
    return capabilities.public;
}

export function createAccess() {
    return {
        uiToken: token(),
        policy: {},
        capabilities: createCapabilities(),
    };
}

const BROWSE_PATH = /^\/browse\/([a-f0-9]{64})(\/api\/proxy(?:\/.*)?)$/;

/** Browse content can fetch resources, but cannot select origins or use tools. */
export function requestAccess(entry, req, url) {
    if (req.headers.host !== new URL(entry.url).host) return null;
    const browse = BROWSE_PATH.exec(url.pathname);
    if (browse) {
        const capabilities = entry.capabilities;
        const capability = capabilities.documents.get(browse[1]);
        const live = capability && (capability.scope === capabilities.local || capability.scope === capabilities.public);
        if (!live || (req.method !== "GET" && req.method !== "OPTIONS")) return null;
        // Keep documents in use ahead of idle ones when the cap evicts.
        capabilities.documents.delete(browse[1]);
        capabilities.documents.set(browse[1], capability);
        return { path: browse[2], privileged: false, capability, capabilities };
    }
    if (url.searchParams.get("key") === entry.uiToken) {
        return { path: url.pathname, privileged: true };
    }
    return null;
}
