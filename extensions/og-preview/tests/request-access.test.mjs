import assert from "node:assert/strict";
import { test } from "node:test";
import { capabilityFor, createAccess, createCapabilities, requestAccess } from "../lib/request-access.mjs";

const req = { method: "GET", headers: { host: "127.0.0.1:4321" } };
const local = { authorizedOrigin: "http://127.0.0.1:3000", allowPrivateNetwork: false };

test("requires the UI key and literal server host for privileged routes", () => {
    const entry = { ...createAccess(), url: "http://127.0.0.1:4321/" };
    const url = new URL(`/api/fetch?key=${entry.uiToken}`, entry.url);
    assert.deepEqual(requestAccess(entry, req, url), { path: "/api/fetch", privileged: true });
    assert.equal(requestAccess(entry, { ...req, headers: { host: "rebound.example:4321" } }, url), null);
    assert.equal(requestAccess(entry, req, new URL("/api/fetch", entry.url)), null);
});

test("browse keys only grant GET access to exact proxy routes", () => {
    const entry = { ...createAccess(), capabilities: createCapabilities(local), url: "http://127.0.0.1:4321/" };
    for (const capability of [entry.capabilities.local, entry.capabilities.public]) {
        const prefix = `/browse/${capability.token}`;
        for (const path of ["/api/proxy", "/api/proxy/http/example.com/path"]) {
            const url = new URL(prefix + path, entry.url);
            const access = requestAccess(entry, req, url);
            assert.equal(access.path, path);
            assert.equal(access.privileged, false);
            assert.equal(access.capability, capability);
            assert.equal(requestAccess(entry, { ...req, method: "POST" }, url), null);
        }
        for (const path of ["/api/proxyevil", "/api/fetch", "/events", "/api/create-issue"]) {
            assert.equal(requestAccess(entry, req, new URL(prefix + path, entry.url)), null);
        }
    }
});

test("capabilities are distinct across roles and canvas instances", () => {
    const first = { ...createAccess(), capabilities: createCapabilities(local) };
    const second = createAccess();
    const tokens = [first.uiToken, first.capabilities.local.token, first.capabilities.public.token, second.uiToken, second.capabilities.public.token];
    assert.equal(new Set(tokens).size, tokens.length);
    assert.equal(first.uiToken.length, 64);
    const entry = { ...first, url: "http://127.0.0.1:4321/" };
    assert.equal(requestAccess(entry, req, new URL(`/api/fetch?key=${first.capabilities.public.token}`, entry.url)), null);
    assert.equal(requestAccess(entry, req, new URL(`/api/fetch?key=${second.uiToken}`, entry.url)), null);
});

test("only documents from the selected local origin hold local authority", () => {
    const capabilities = createCapabilities(local);
    assert.equal(capabilityFor(capabilities, "http://127.0.0.1:3000/page"), capabilities.local);
    for (const url of ["https://evil.example/", "http://127.0.0.1:3001/", "not a url"]) {
        const capability = capabilityFor(capabilities, url);
        assert.equal(capability, capabilities.public);
        assert.equal(capability.policy.authorizedOrigin, null);
    }
    assert.equal(createCapabilities({}).local, null);
});