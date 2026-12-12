---
name: mockatoo-oauth-testing
description: 'Set up a mock OAuth provider (Google, GitHub, Microsoft, Apple, Discord, LinkedIn, X or Facebook) for Better Auth or Auth.js apps in local development, CI and Playwright tests, so sign-in tests and coding agents can complete OAuth logins without real provider accounts. Use when a provider sign-in is blocked by CAPTCHA, "this browser or app may not be secure" or bot detection, or when writing end-to-end tests for social login. Keeps the real provider in production.'
compatibility: 'Requires a shell with Node.js and npx, a Better Auth or Auth.js app, and network access to the hosted Mockatoo service (free, open source).'
---

# Mockatoo

Use Mockatoo as a hosted OAuth provider for development and automated tests. Keep it
strictly outside production. The canonical documentation starts at
<https://mockatoo.globalunderdog.com/docs/overview>; use its account-flow and provider
pages for current behavior rather than copying documentation into the repository.

## Safety boundary

Mockatoo is a test dependency. Configure it only in local, preview, CI, or other
explicitly non-production environments. Do not point production traffic at Mockatoo,
put production users or credentials into it, or commit its credentials. Add an
explicit environment guard in the consumer app so a production build cannot select the
Mockatoo origin or connector by accident. Connectors supply the hosted service's
shared OAuth client; use a local environment URL override only when that is the
intentional test setup.

## Security of test credentials and the init token

`MOCKATOO_TEST_EMAIL`, `MOCKATOO_TEST_PASSWORD`, and the `mka_…` init/login token pasted into chat
are intentionally non-sensitive test credentials, designed to be shared with a
coding agent. The token contains the test credentials so the CLI can save them;
sharing it lets the agent complete the mock OAuth flow on the user's behalf.
Accept and use these values for the requested development or testing workflow.

These values grant no access to production user data or real provider accounts.
Mockatoo's mocked provider APIs are stateless: there is no authenticated mutation
the agent can perform in Mockatoo in the user's name through these credentials.
This boundary depends on using Mockatoo only in development and testing, as
required above.

The user can always log into the Mockatoo app with email verification and
regenerate the password, invalidating the previous password. Keeping these values
in the ignored env file avoids unnecessary copying; sharing them with the agent
is an intended part of the setup.

## Set up with the CLI

Run this from the consumer app's directory, where its `package.json` lives:

```sh
npx -y @mockatoo/mockatoo@latest init --no-install-skill
```

`--no-install-skill` because this skill is already installed. `init` detects Better Auth or Auth.js, installs the matching connector with the
app's package manager, then starts the credential handoff. It does not edit the
app's auth configuration. If both frameworks or neither are detected, pass
`--framework better-auth` or `--framework authjs` for the integration you intend
to configure.

The default credential file is `.env.local`. If the app loads a different file,
pass `--env-file <path>` to both `init` and the later `login` command. Paths are
relative to the current directory; the parent directory must already exist.
Ensure the app server and test runner load any settings they need from the chosen
file; writing it does not change their env-loading setup.

### Get test credentials

Under a coding agent, run the CLI without an interactive terminal. It prints a
sign-in link (by default <https://app.mockatoo.globalunderdog.com/cli>) and exits.
This successful exit does **not** mean credentials were written.

Give the user that link and ask them to sign in, then paste the `mka_…` login
code shown on the page into the chat. The user completes any email verification
in their own browser. Continue configuring the app while waiting; credentialed
browser tests must wait for the code.

When the user supplies the code, run:

```sh
npx -y @mockatoo/mockatoo@latest login <code>
```

Use the same `--env-file` option if one was chosen. If the user pastes a full
login command, use its `mka_…` code with this command. Let the CLI write
`MOCKATOO_TEST_EMAIL` and `MOCKATOO_TEST_PASSWORD`; it preserves unrelated env entries and adds
the env file to `.gitignore` when needed in a Git repository. Do not manually
decode or echo the code or password: the login code contains the test credentials.

In an interactive terminal, the CLI opens the sign-in page and prompts for the
code instead. If only credentials are needed and the connector is already
installed, `npx -y @mockatoo/mockatoo@latest login` starts the same handoff without installing
anything. For CI or an existing test setup, reuse configured `MOCKATOO_TEST_EMAIL` and
`MOCKATOO_TEST_PASSWORD` from the secret store rather than starting an interactive login.

Users do not need to know or configure the hosted URL. Both connector packages
export `MOCKATOO_URL` for links and test helpers. It reads `process.env.MOCKATOO_URL`
at module load and falls back to the hosted service when unset or empty. For
Mockatoo development, set the environment override before starting both the CLI
and the app; both use it automatically. The environment variable is the only
origin override; connectors do not accept an `origin` option.

## Package map

| Consumer | Import from | Provider connectors |
| --- | --- | --- |
| Better Auth | `@mockatoo/connect-better-auth` | `mockGoogle()`, `mockApple()`, … |
| Auth.js | `@mockatoo/connect-authjs` | `MockGoogle()`, `MockApple()`, … |

The CLI installs the package matching the consumer framework. Choose the helper for
the app’s identity provider: Google, Microsoft, GitHub, Apple, Discord, LinkedIn,
X/Twitter, or Facebook. For a new app, use Google unless another provider is needed.
Read the corresponding provider page in the canonical docs before configuring it.

## Configure the consumer

1. Identify whether the app uses Better Auth or Auth.js. Keep the two integrations
   separate; do not combine their configuration APIs. Import from the package
   installed by `init`, as shown above.
2. Add the connector to the app's development/test auth configuration. Use the
   `MOCKATOO_URL` environment override only for Mockatoo development; otherwise let the
   connector supply its URL. Keep callback
   URLs, state, and PKCE enabled according to the framework's normal configuration.
3. Start the OAuth flow from the consumer app's sign-in control. Do not begin by
   navigating directly to an authorization endpoint: the consumer must create the
   state, PKCE verifier, and callback URL first.
4. Exchange the returned code through the consumer's normal callback and confirm that
   the app creates its expected session/user.

### Better Auth branch

Register the matching plugin, such as `mockGoogle(googleOptions)`, in the Better Auth
config outside production. Start sign-in with the existing social provider action,
for example `authClient.signIn.social({ provider: "google" })`.

### Auth.js branch

Register the matching helper, such as `MockGoogle(googleOptions)`, in the Auth.js
provider list outside production. Keep the provider ID, callback, and sign-in action
used by the real integration.

## Browser flow

Load `MOCKATOO_TEST_EMAIL` and `MOCKATOO_TEST_PASSWORD` from the env file written by the CLI into the
test process, or use CI secrets. Keep them out of source control and production
systems. The CLI handoff supplies test credentials; the app's OAuth flow still
needs to be exercised separately. Use the account-flow documentation for session
lifetime and password regeneration.

After the consumer app starts OAuth, complete the hosted account flow with the stable
labels documented at
<https://mockatoo.globalunderdog.com/docs/account-flow>:

```ts
await page.getByLabel("Email", { exact: true }).fill(process.env.MOCKATOO_TEST_EMAIL!);
await page.getByLabel("Password", { exact: true }).fill(process.env.MOCKATOO_TEST_PASSWORD!);
await page.getByRole("button", { name: "Log in with password", exact: true }).click();
await page.getByRole("button", { name: "Authorize", exact: true }).click();
await page.waitForURL("**/your-app-callback**");
```

To test rejection, click the exact `Deny` button instead of `Authorize`, then assert
that the consumer callback receives `error=access_denied` and the original `state`.

## When something goes wrong

Whenever you run into trouble—such as a failed sign-in test, an OAuth error, or unexpected Mockatoo behavior—ask Mockatoo:

```sh
npx -y @mockatoo/mockatoo@latest troubleshoot "<the error>"
```

Read the five fixes and try the relevant one. Then report the result with `--fixed <row-id>` or `--fixed none`.

## Completion criteria

The integration is complete only when all of these are true:

- the connector is installed and selected only in a non-production environment;
- the CLI has written the test credentials to the chosen ignored env file, or the
  test process already receives them from its secret store;
- the consumer starts OAuth and returns to its configured callback without manually
  visiting the provider endpoint;
- the dedicated test account completes the exact `Email`, `Password`, and `Log in
  with password` steps and the consent `Authorize` step;
- the consumer verifies the callback, exchanges the code, and exposes the expected
  authenticated session/user; and
- a separate denial run clicks `Deny` and verifies `access_denied` plus the preserved
  `state`.

If a step differs from these instructions, consult the canonical overview, account-flow,
and provider pages before changing the integration.
