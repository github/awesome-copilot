import { randomBytes } from "node:crypto";

const token = () => randomBytes(32).toString("hex");

/**
 * Browse capabilities for one selection. Sandboxed documents receive the
 * `local` capability only when they were served from the selected local origin;
 * every other document receives `public`, which cannot reach local services.
 */
export function createCapabilities(policy = {}) {
    return {
        local: policy.authorizedOrigin ? { token: token(), policy } : null,
        public: { token: token(), policy: { ...policy, authorizedOrigin: null } },
        // Subresource integrity expected by rewritten documents, keyed by URL.
        integrity: new Map(),
    };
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
        const capability = [capabilities.local, capabilities.public].find((c) => c && c.token === browse[1]);
        if (!capability || req.method !== "GET") return null;
        return { path: browse[2], privileged: false, capability, capabilities };
    }
    if (url.searchParams.get("key") === entry.uiToken) {
        return { path: url.pathname, privileged: true };
    }
    return null;
}
