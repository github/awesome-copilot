# Rule catalog

Every finding produced by `scripts/alm_scan.py` has one of the rule IDs below. The scanner's JSON output already includes the rule's
rationale (`why`), remediation (`remediation`) and a Microsoft Learn link (`reference`) for each finding. This catalog explains **how
each rule detects the problem** and **how to verify it**, so findings can be triaged before they are reported.

Severity is the default. The scanner lowers it in a few documented cases (for example first-party dependencies or email-only
defaults). Tags: **B** = deployment blocker, **E** = environment-specific dependency, **S** = security.

## Environment variables

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| ENV-001 | Warning | E | A value file (`environmentvariablevalues.json`, `environment_variable_values.json`) exists under `environmentvariabledefinitions/<schema>/`. | Real whenever the file exists: the value will be imported. Acceptable only for a deliberate "seed" value that is identical in all stages. Check whether the value is environment-specific (detail lists the reason). The value is shown only when it is clearly not a credential (a single URL, GUID, number, boolean, email, host name or Teams ID); JSON objects show only their keys, and all other values (prose, opaque tokens, values of variables whose name suggests a secret) are masked: open the file to inspect them. |
| ENV-002 | Warning (Info for email-only) | E | `defaultvalue` contains a Dataverse/SharePoint/Azure URL, Power Platform environment ID, a stage-named host, localhost, a tenant ID or a bare GUID (list IDs, record IDs). | A GUID default for a *Data source* variable is a SharePoint list ID: always environment-specific. Shared mailboxes that are truly identical in every stage are acceptable. |
| ENV-003 | Critical | B | A flow parameter (`metadata.schemaName`, `@parameters('Name (schema)')`), canvas app dependency (`CdsDependencies` type 380, `datasetOverride`/`tableNameOverride`), agent (`Env.<schema>`) or connector (`@environmentVariables("schema")`) references a variable that has no definition in the solution and is not listed in the missing dependencies. | If another solution in the repository owns it, the scanner reports DEP-003 instead. Confirm the variable is not supplied by a managed base solution that is always installed first. |
| ENV-004 | Warning (Info when no importing pipeline or settings file exists) | B | Definition has no default, no committed value, and no non-empty `Value` in any associated deployment settings file. | Manual imports prompt for the value, so this is a blocker for automated deployments only. |
| ENV-005 | Critical | S | Type `Secret` (100000005) with a default/current/settings value that is not an Azure Key Vault secret reference (`/subscriptions/.../providers/Microsoft.KeyVault/vaults/<vault>/secrets/<name>`). | Pipeline tokens (`#{...}#`, `$(...)`, `${{ ... }}`) are ignored. Treat any literal as a leaked credential. |
| ENV-006 | Info | | Schema name does not appear in any scanned component (flows, canvas sources, agents, connectors, web resources). | Plug-ins and JavaScript that read variables through the Web API with a computed name are not detected. Search the plug-in source before recommending removal. |
| ENV-007 | Warning | | Value invalid for its type (JSON parse failure, non-numeric number, boolean not yes/no) or longer than 2,000 characters. | Booleans exported as `yes`/`no`, `true`/`false` or `1`/`0` are accepted. |
| ENV-008 | Info | | Schema name does not start with the solution publisher prefix. | Expected when the solution intentionally contains variables owned by another publisher. |

## Connection references

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| CR-001 | Critical | B, E | A flow `properties.connectionReferences` entry has no `connection.connectionReferenceLogicalName` (legacy `connectionName` / `source: Embedded`). | `host.connectionName` inside actions is **not** an embedded connection: it points at the connectionReferences key. The scanner only inspects the top-level block. |
| CR-002 | Critical | B | A flow, canvas app or agent uses a logical name that is not defined in this solution and not listed in missing dependencies. | DEP-003 is reported instead when another solution in the repo owns it. When the reference is listed as a missing dependency on solution `Active`, DEP-002 already covers it. |
| CR-003 | Warning | | Connection reference not referenced by any flow, canvas app, agent topic or other scanned file. | Canvas apps only use connection references for implicitly shared (non-OAuth) connectors, so a reference kept "for the app" is usually unused. Confirm before removal. |
| CR-004 | Warning | E | `runtimeSource: invoker` (run-only user provides the connection). | Intentional for some instant flows. Report as a post-deployment step rather than a defect when documented. |
| CR-005 | Info | | Logical name lacks the publisher prefix or contains a GUID (auto-generated). | Naming hygiene only. |
| CR-006 | Warning | E | Flow uses `shared_commondataservice` (CDS legacy) or `shared_dynamicscrmonline` (Dynamics 365). | None: both connectors are deprecated and environment-bound. |
| CR-007 | Warning | B | Solution contains a custom connector (`Connectors/`, `connectors/`) and also flows/connection references that use a custom connector (`shared_<prefix>-5f<name>-5f<hash>`). | Microsoft requires custom connectors in a separate solution imported first. |
| CR-008 | Warning | E | Canvas app connection list includes a custom connector. | Canvas apps do not recognize connection references for custom connectors; plan the post-import edit. |

## Dependencies

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| DEP-001 | Warning (Info for Microsoft/first-party) | B | `MissingDependencies` (XML) or `missingdependencies.yml` lists required components, grouped by required solution. | First-party solutions (msdyn_, AppModuleWebResources, PowerAppsAppFramework…) are normally present but confirm in every target, especially in environments without Dynamics 365 apps. |
| DEP-002 | Critical | B | A required component comes from solution `Active`/`Default` (unmanaged in the source environment) and no other solution scanned in the same run contains it. When another scanned solution does contain it, DEP-003 is reported instead. | Real unless the component is supplied by a solution that is not in the scanned folder: scan all solutions of the repository together, then confirm the providing solution is built and deployed as managed before this one. |
| DEP-003 | Warning | B | A referenced environment variable or connection reference belongs to another solution in the repository. | Valid architecture (base + app solutions). The finding exists to make the required deployment order explicit. |
| DEP-004 | Critical | B | A flow action of type `Workflow` references a `workflowReferenceName` not present among the solution's flows, including a child flow that exists only in another solution (the detail names it). | Microsoft requires the parent and child flow in the same solution, so importing another solution first does not fix it: keep Critical until the child flow is added to the parent's solution. |
| DEP-005 | Warning | B | A path in `solutioncomponents.yml` (YAML format) does not exist on disk. | Relationship/intersect entries (for example `botcomponent_workflowset/...`) may legitimately have no folder in some CLI versions. Confirm by packing with `pac solution pack` and reading its warnings. |

## Solution layering

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| LAY-001 | Warning | | Root component type 1 (table) with `behavior="0"` (include all subcomponents) where the table is a system table (no prefix) or a Microsoft first-party table (msdyn_, mspp_, adx_…). | None for standard tables. `behavior` 1 = do not include subcomponents, 2 = shell only. |
| LAY-002 | Warning | | Publisher prefix `new` or `crXXX`, or publisher unique name starting with `DefaultPublisher`. | None: always a default publisher. |
| LAY-003 | Warning | | `<Managed>1</Managed>` in source. `2` means "Both" and is fine. Not reported for exported `.zip` packages, which are release artifacts rather than source. | Repos that only *distribute* managed packages (ISV releases) can accept this. |
| LAY-004 | Warning | | Unique name contains `_Patch_` or the manifest has a parent solution element. | |
| LAY-005 | Info | | Root table owned by a non-Microsoft publisher prefix different from the solution's. | Common after switching publishers or when the default `crXXX` publisher created tables. |
| LAY-006 | Info | | Version is `1.0`, `1.0.0` or `1.0.0.0`. | Pipelines that stamp the version at build time keep 1.0.0.0 in source. Check DPL-010 together with this. |

## Hard-coded environment values

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| URL-001 | Warning | E | `*.crm*.dynamics.com`, `*.api.crm*.dynamics.com`, GCC/China clouds, external Dataverse data sets in canvas apps, `organization` parameters of "selected environment" actions. | Defaults of flow parameters bound to an environment variable (`metadata.schemaName`) are skipped because they are a snapshot of the variable (reviewed on the variable itself). Defaults of ordinary flow parameters are scanned: a hard-coded URL there is a real finding. |
| URL-002 | Warning | E | SharePoint site URLs (`*.sharepoint.com/...`), list IDs in SharePoint `table` parameters, canvas app SharePoint data sets/lists without `datasetOverride`/`tableNameOverride` (no environment variable). | Canvas `DataSources.json` always contains the resolved URL even when environment variables are used, so the scanner reads the app's `ConnectionReferences` overrides instead. |
| URL-003 | Warning | E | `make.powerapps.com/environments/...`, `apps.powerapps.com/play/...`, `make.powerautomate.com/environments/...`, `*.environment.api.powerplatform.com`. | Links in descriptions or help text are low risk; links used at runtime are not. |
| URL-004 | Critical | S, E | Callback URLs with `sig=` on `logic.azure.com`, `environment.api.powerplatform.com` or `azure-api.net` (also when the query separator is encoded as `&amp;`, `&#38;` or `\u0026`). | Treat as a leaked credential and regenerate the trigger URL. |
| URL-005 | Warning | E | Any non-Microsoft URL whose host labels include a stage token (dev, test, uat, qa, sit, stg, staging, preprod, prod…). | Public hosts that coincidentally contain a token (for example `api.prod-vendor.com` used in all stages) are false positives. |
| URL-006 | Warning | E | Dataverse actions (not AI Builder, not solution-component tables) with GUID `recordId`/`…id` parameters, `$filter … eq <guid>`, `@odata.bind` to `/entityset(<guid>)`, and classic workflow `EntityReference("entity", New Guid(...))`. | IDs of records migrated with stable IDs (Configuration Migration tool) are acceptable when that process is documented. |
| URL-007 | Info | E | Email addresses in flows, canvas apps, agents, classic workflows and environment variable values. Example/placeholder domains and OData annotations are excluded, and `user:password@host` in a URL is reported as SEC-001, not as an email. | Shared mailboxes identical in every stage are acceptable. |
| URL-008 | Info | E | `login.microsoftonline.com/<tenant>` or `*.onmicrosoft.com` outside an email address. | Relevant only when stages span tenants. |
| URL-009 | Info | E | Custom connector `host` not using `@environmentVariables("…")`. | Escalate to Warning yourself when the host is clearly a Dev/Test backend. |
| URL-010 | Warning | E | Azure endpoints: Key Vault, storage, Service Bus, SQL, App Service/Functions, APIM, Cognitive Services/Azure OpenAI, Search, Cosmos DB, ACR, Event Grid, IoT Hub, Redis. Microsoft-generated canvas resource URLs are excluded. | Shared, multi-stage resources exist but are uncommon. |
| URL-011 | Warning | E | Non-Dataverse actions with GUID / Teams thread (`19:…@thread.tacv2`) / drive (`b!…`) values for keys such as `groupId`, `teamId`, `channelId`, `planId`, `bucketId`, `driveId`, `siteId`. | Tenant-wide resources deliberately shared by all stages are acceptable. |

## Dev/Test/Prod assumptions

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| STG-001 | Warning | E | Comparisons against stage literals (`= "Prod"`, `eq 'dev'`, `equals(..., 'UAT')`, `Find("test", ...)`) in flows, canvas formulas, agents and web resources. | UI text such as `Label.Text = "Test"` is not branching; check the surrounding formula. |
| STG-002 | Info | | `workflow()['tags']['environmentName']` in a flow. | Legitimate for building deep links; a finding only when used for branching. |
| STG-003 | Warning | E | `http(s)://localhost`, `127.0.0.1`, `[::1]`. | |
| STG-004 | Warning | E | `Default-<guid>` environment identifiers. | |
| STG-005 | Warning | E | A stage settings file contains a URL whose host names a different stage, the same `ConnectionId` is used in two stage files, or the same environment-specific value appears in two stage files. | Shared services used by all stages are acceptable. Identical ConnectionIds across environments are always wrong because connections are environment-scoped. |
| STG-006 | Info | | Flow, app or solution name starts with "Copy of" or contains Test/Dev/Temp/POC/Draft/Backup/Old as a separate word. | |

## Configuration separation

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| CFG-001 | Warning (Info when no importing pipeline exists) | | Solution has environment variables or connection references but no deployment settings file (`{"EnvironmentVariables": [...], "ConnectionReferences": [...]}`) is associated with it. | Settings may live in a separate pipeline repository or a secure library; ask. |
| CFG-002 | Critical (Warning when the variable has a default/value; Info when ownership is ambiguous) | B | A settings file lacks a connection reference or environment variable that the solution contains. A settings file belongs to the solution whose package an import deploys with it; otherwise to the solutions whose entries it lists. Files that list nothing of a solution and are not imported with it are not checked against it. | When a file lists entries of several solutions and no import ties it to one, findings are Info: confirm which solution it configures. |
| CFG-003 | Critical (Info for an all-empty template) | B | Empty `ConnectionId`, or empty `Value` for a variable without default. Placeholder tokens are treated as filled. | A file without a stage name in its path whose values are all empty is reported once as a template, unless a pipeline imports with it and no token-substitution step before that import targets the file (by name or a JSON file pattern); then every empty value is Critical. |
| CFG-004 | Info | | Settings entries for components that are not in the (single) solution. | |
| CFG-005 | Warning | B | `ConnectorId` differs from the solution's connection reference. | |
| CFG-006 | Info | | Publisher-owned tables named like configuration (config/setting/parameter/referencedata) and no Configuration Migration schema (`data_schema.xml`) in the repository. | Heuristic: confirm the table holds configuration rather than transactional data. |

## Deployment configuration

Pipelines are detected in `.github/workflows`, Azure Pipelines YAML and PowerShell/shell scripts that use Power Platform Build Tools,
`microsoft/powerplatform-actions`, `pac`, SolutionPackager or Xrm PowerShell.

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| DPL-001 | Critical (Info when managed packaging cannot be confirmed) | B | Decided per import from the package it imports: an `Unmanaged` option on the import, a package name containing `unmanaged`, or a pack/export step (in any pipeline) that produces that package as Unmanaged (`--packagetype Unmanaged`, `solution-type: Unmanaged`, `managed: false`). Info when the imported package cannot be classified. | Importing unmanaged into a *development* or build-validation environment is legitimate. Check the target environment of the job. |
| DPL-002 | Warning | B | Import without a deployment settings file, while the solution it imports has environment variables or connection references (repository-wide when the imported package cannot be matched to a solution). An action/task import needs both the switch (`use-deployment-settings-file: true` / `UseDeploymentSettingsFile: true`) and a path (`deployment-settings-file` / `DeploymentSettingsFile`); a CLI import needs `--settings-file <path>`. Judged per import: the YAML step of an action/task, or the single `pac solution import` command with its continuation lines. When a command passes splatted arguments (`@args`), the whole file is used. Commented-out imports are ignored. | |
| DPL-003 | Critical | S | Literal value for `client-secret`, `password-secret`, `password`, `ClientSecret`… (also with a prefix such as `AZURE_CLIENT_SECRET`, and in `export`/`set`/`$env:` shell assignments) or `pac auth create --clientSecret/--password <literal>` (also when the command continues over several lines with `\`, a backtick or `^`). Values using `${{ }}`, `$( )`, `$env:`, `${ }`, `#{ }#`, `secrets.`/`variables.` (at the start of the value) are ignored. YAML block scalars (`client-secret: |-` with the value on the next line) and commented-out lines are checked too: a commented secret is still in the repository. | Comments, file names or values claiming the secret is fake, a test or a sample do not dismiss it. Keep Critical and recommend rotation unless the user confirms it was never valid. |
| DPL-004 | Warning | | `user-name:`, `authenticationType: PowerPlatformEnvironment`, `pac auth create --username`. | |
| DPL-005 | Warning | | No `PowerPlatformChecker@2`, `check-solution` or `pac solution check` in any pipeline that packs, exports or imports. | Solution checker may run in Power Platform Pipelines or managed environments instead; ask. |
| DPL-006 | Warning | | `skip-dependency-check: true`, `SkipProductUpdateDependencies: true`, `--skip-dependency-check`. | |
| DPL-007 | Warning | | `force-overwrite: true`, `OverwriteUnmanagedCustomizations: true`, `--force-overwrite`. | |
| DPL-008 | Warning | | `convert-to-managed` / `ConvertToManaged` (obsolete). | |
| DPL-009 | Warning | | `microsoft/powerplatform-actions/*@v0|@main|@master|@latest` or Build Tools `@0` tasks. | |
| DPL-010 | Info | | No version stamping (`pac solution version`, `PowerPlatformSetSolutionVersion@2`, `online-version`, …). | |
| DPL-011 | Info | | Import without `stage-and-upgrade`, holding solution + apply upgrade, or `pac solution upgrade`. | Update semantics are fine as long as no components are removed. |
| DPL-012 | Info | | GitHub job importing a solution without `environment:`; Azure Pipelines file without a deployment job/environment. | Approvals may be configured in Power Platform Pipelines instead. |
| DPL-013 | Info | | `.zip` files containing `solution.xml` and `customizations.xml` committed to the repository. | Release assets kept intentionally (for example samples) are acceptable. |
| DPL-014 | Info | | `.msapp` without an unpacked source folder next to it. Not reported inside exported `.zip` packages, where `.msapp` is the normal format. | |
| DPL-015 | Info | | Cloud flow exported with `StateCode` 0 (Off). | |

## Secrets

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| SEC-001 | Critical | S | Storage account keys, SAS signatures, JWTs, private keys, GitHub tokens, bearer tokens, `password=` in connection strings, passwords in URLs (`https://user:password@host`, including all-digit passwords), and quoted literal values assigned to client_secret / password / api_key / subscription_key / x-functions-key… (also with a prefix such as `db_password`) in any scanned file (under component folders such as `WebResources` this includes `bin`, `obj`, `node_modules` and `packages` subfolders, which are deployable content there), including the original JSON of cloud flows (so `"password": "..."` in an HTTP action is found). Only expressions, variable references, masks, wrapped placeholders (`<...>`, `[...]`, `{...}`, `%...%`, `#{...}#`) and UI text in plain words that names the credential with a form or validation word (`"lbl_password": "Enter your password"`, `"Password must be at least 8 characters long."`, `"Password:"`) are ignored, plus Key Vault references. A GUID-shaped value assigned to a credential name is reported (many API keys are GUIDs). In solution content (flows, apps, web resources, environment variables) `$name` and `${name}` are literal text, never variables, so such values are reported; only pipelines and scripts treat them as variable references. A credential's text is never also reported as an email address, URL or identifier. Credentials inside canvas app sections of `Customizations.xml`, and in a canvas app's stored `Controls`/`Components` even when its `Src` folder exists, are reported too. SAS signatures are found after encoded query separators (`&amp;sig=`). A SAS signature is not repeated when it is the signature of a URL-004 callback URL or of a Microsoft-generated canvas asset URL. Evidence and details of **every** rule are redacted, and URLs in them keep only what is safe to print (all user information is hidden, webhook URLs keep only the host, opaque path segments and query values are hidden). Quoted credential values of any length are reported, including short ones. | Do not dismiss a value because it looks like, or is labeled as, a sample or test value. Keep Critical, recommend removal and rotation unless the user confirms it was never a real credential. Never print the full secret in the report. |

## Scan coverage

| ID | Sev | Tags | Detection | Verify / common false positives |
|---|---|---|---|---|
| SCN-001 | Warning | | A file, folder or solution could not be scanned: larger than 64 MB (component metadata in `Customizations.xml` is streamed up to 1 GB, but its text is checked for credentials and URLs only up to 64 MB, so a larger `Customizations.xml` is still reported), unreadable, binary/undecodable text, invalid or unsupported JSON/YAML/XML (including YAML aliases and flow-style collections), an empty YAML/JSON file, an unexpected structure (for example a list where a mapping is expected), a flow file whose `properties.definition` is missing or empty (or whose `connectionReferences`/`definition.parameters` is not a mapping), a second flow file with the same workflow ID (its text is still checked for credentials), a malformed deployment settings file (a JSON file in a `settings/` folder or named `*settings*.json`, excluding `appsettings*.json`, `local.settings.json` and `.vscode/`), a custom connector definition that is not a JSON object, a solution manifest without an identity, a missing `solutioncomponents.yml` (with other solutions in the repository only the solution folder is then reviewed, so no component is misattributed), a symbolic link (never followed; reported for linked files with a reviewable extension and linked folders inside a solution, while unrelated links such as `CLAUDE.md` are ignored) or path outside the solution, a folder that cannot be listed, a corrupt package or a zip with only one of `solution.xml`/`customizations.xml` in a folder of exports, an unpacked `Other/` folder with only one of `Solution.xml`/`Customizations.xml`, several different current values for one environment variable (each is still checked for credentials), a component whose structure the scanner did not expect (reported instead of aborting the scan), two package entries extracting to the same path, a package entry with a non-canonical name (`..`, `.`, absolute or, on Windows, invalid characters), an undecodable canvas app member, a pipe, socket or device file with a reviewable extension (never opened), an archive whose member list is larger than the scan budget (checked before it is opened), or the scan budget (2 GB / 200,000 files across packages and nested canvas apps, 512 MB of nested canvas content) was reached. When present, `complete` is `false` in the JSON and `--fail-on` always exits 2. `complete` is also `false` when no solution was found (exit code 1). | Never dismiss: say in the report which files were not reviewed. Fix or unpack the file and re-run, or record the gap under limitations. |

## Manual review checklist

The scanner cannot decide these reliably. Review them with the inventory and the user's context and report them under the
closest category, labeled **(manual review)**.

1. **Solution segmentation and size.** One solution per deployable unit, a base/core solution for shared tables and configuration,
   and an export below the 95 MB limit. Watch for unrelated apps bundled together.
2. **DLP alignment.** DLP policies are evaluated per app and per flow, not across the whole solution. For each app and flow,
   check that the connectors it uses together are in the same data group (and none is blocked) under every policy that
   applies to each target environment; otherwise that flow will not turn on, or the app will not run, after import. Two
   separate flows that use connectors from different groups are fine.
3. **Connection ownership.** Connections behind connection references should belong to a service account or service principal,
   not to an individual maker. Flows should be owned by the deployment identity or a service account.
4. **Security roles and sharing.** Apps and tables in the solution should have matching security roles in the solution or a base
   solution. Canvas app sharing and model-driven app role assignment are post-deployment steps.
5. **Managed properties.** For solutions distributed to other teams, decide whether components should allow customization.
6. **Plug-ins and PCF.** Build assemblies and code components in the pipeline (SolutionPackager `/map`) rather than committing
   binaries; keep secrets in secure configuration or Key Vault.
7. **Copilot Studio agents.** Knowledge sources, authentication settings and channel configuration are often environment-specific.
   Check agent topics for hard-coded sites, URLs and connection references.
8. **Source of truth.** Confirm the unpacked source is regularly synchronized with the development environment
   (`pac solution sync`, `pac solution clone` or Dataverse Git integration) and that nobody customizes Test/Prod directly.
9. **Reference and configuration data.** Configuration rows in custom tables, business units, teams and queues need a repeatable
   migration (Configuration Migration tool / `pac data`) with stable IDs.
10. **Solution checker output.** `AppCheckerResult.sarif` files inside canvas apps or committed SARIF files can be summarized as
    supporting evidence.
