import assert from "node:assert/strict";
import { test } from "node:test";
import { ownerEnv } from "./data.mjs";

function withEnv(t, env) {
    const original = process.env;
    process.env = { ...env };
    t.after(() => {
        process.env = original;
    });
}

test("ownerEnv reads the owner's Copilot account token", (t) => {
    withEnv(t, { COPILOT_GH_ACCOUNT_github_2E_com_octocat: "account-token" });
    assert.deepEqual(ownerEnv("octocat"), { GH_HOST: "github.com", GH_TOKEN: "account-token" });
});

test("ownerEnv matches the app's lowercased, escaped login", (t) => {
    withEnv(t, { COPILOT_GH_ACCOUNT_github_2E_com_mona_2D_lisa: "account-token" });
    assert.deepEqual(ownerEnv("Mona-Lisa"), { GH_HOST: "github.com", GH_TOKEN: "account-token" });
});

test("ownerEnv still prefers a variable named after the owner exactly", (t) => {
    withEnv(t, {
        "COPILOT_GH_ACCOUNT_github_2E_com_Mona-Lisa": "exact-token",
        COPILOT_GH_ACCOUNT_github_2E_com_mona_2D_lisa: "account-token",
    });
    assert.deepEqual(ownerEnv("Mona-Lisa"), { GH_HOST: "github.com", GH_TOKEN: "exact-token" });
});

test("ownerEnv leaves the environment alone without a matching account", (t) => {
    withEnv(t, { COPILOT_GH_ACCOUNT_github_2E_com_hubot: "other-token" });
    assert.deepEqual(ownerEnv("octocat"), {});
    assert.deepEqual(ownerEnv(""), {});
});
