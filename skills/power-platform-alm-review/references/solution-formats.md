# Solution source formats

Use this reference to locate components when the scanner cannot run, or to verify a finding by hand.

## Supported inputs

| Input | How to recognize it | Produced by |
|---|---|---|
| Classic XML layout | `<root>/Other/Solution.xml` and `<root>/Other/Customizations.xml` | `pac solution unpack`, SolutionPackager `/action:Extract`, Power Platform Build Tools / GitHub actions `unpack-solution` |
| YAML layout | `<repo>/solutions/<UniqueName>/solution.yml` plus `publishers/<name>/publisher.yml` | Dataverse Git integration, `pac solution clone` / `pac solution sync` (pac CLI 2.4.1 or later) |
| Exported package | `.zip` with `solution.xml`, `customizations.xml`, `[Content_Types].xml` at the root | Solution export from the maker portal or `pac solution export` |

A repository can contain several solutions in either layout. In the YAML layout all solutions share the repository-level component
folders, and `solutions/<name>/solutioncomponents.yml` lists the paths that belong to each solution.

## Where things live

| Component | XML layout | YAML layout |
|---|---|---|
| Solution manifest (name, version, managed flag, publisher, root components, missing dependencies) | `Other/Solution.xml` | `solutions/<name>/solution.yml`, `rootcomponents.yml`, `missingdependencies.yml`, `solutioncomponents.yml` |
| Publisher (prefix, option value prefix) | inside `Other/Solution.xml` | `publishers/<name>/publisher.yml` |
| Connection references | `<connectionreferences>` in `Other/Customizations.xml` | `connectionreferences/<logicalname>/connectionreference.yml` |
| Environment variable definitions | `environmentvariabledefinitions/<schema>/environmentvariabledefinition.xml` | same path (XML or YAML file) |
| Environment variable current values | `environmentvariabledefinitions/<schema>/environmentvariablevalues.json` | `environment_variable_values.json` |
| Cloud flows | `Workflows/<Name>-<GUID>.json` + `<file>.json.data.xml` | `modernflows/<guid>/<Name>-<GUID>.json` + `workflow.yml` |
| Classic workflows / actions / business rules | `Workflows/*.xaml` + `*.xaml.data.xml` | `workflows/...` |
| Canvas apps | `CanvasApps/<name>_DocumentUri.msapp` + `<name>.meta.xml`; unpacked source in `CanvasApps/src/<name>/Src/*.fx.yaml` when `--processCanvasApps` was used | `canvasapps/<name>/canvasapp.yml` + `.msapp` or unpacked `<name>_DocumentUri/Src/*.pa.yaml` |
| Custom connectors | `Connectors/<name>_openapidefinition.json`, `_connectionparameters.json`, `_policytemplateinstances.json` | `connectors/...` |
| Copilot Studio agents | `bots/<schema>/bot.xml`, `configuration.json`; `botcomponents/<schema>/botcomponent.xml` + `data` (YAML topic) | `bots/<schema>/bot.yml`; `botcomponents/<schema>/botcomponent.yml` + `data` |
| Web resources | `WebResources/...` | `webresources/...` |
| Plug-ins | `PluginAssemblies/<name>/`, `SdkMessageProcessingSteps/{guid}.xml` (the step's non-secure configuration string is in `<Configuration>`) | similar folders |
| Tables, forms, views | `Entities/<table>/Entity.xml`, `FormXml/`, `SavedQueries/` | `entities/<table>/...`, `entityrelationships/` |

## Key fields inside flows

```jsonc
{
  "properties": {
    "connectionReferences": {
      "shared_sharepointonline": {
        "api": { "name": "shared_sharepointonline" },
        "connection": { "connectionReferenceLogicalName": "contoso_sharepoint" }, // solution-aware: good
        "runtimeSource": "embedded"                                            // "invoker" = run-only user (CR-004)
      },
      "shared_office365": {
        "connectionName": "shared-office365-1234...", "source": "Embedded"     // legacy embedded connection (CR-001)
      }
    },
    "definition": {
      "parameters": {
        "Site URL (contoso_SiteUrl)": {                                         // environment variable reference
          "defaultValue": "https://contoso.sharepoint.com/sites/dev",           // snapshot only, not a hard-coded value
          "metadata": { "schemaName": "contoso_SiteUrl" }
        }
      },
      "actions": {
        "Get_items": { "inputs": {
          "host": { "connectionName": "shared_sharepointonline", "operationId": "GetItems" }, // key into connectionReferences
          "parameters": { "dataset": "@parameters('Site URL (contoso_SiteUrl)')", "table": "<list GUID or env var>" }
        } },
        "Run_child": { "type": "Workflow", "inputs": { "host": { "workflowReferenceName": "<child flow GUID>" } } }
      }
    }
  }
}
```

## Canvas app data sources and environment variables

`References/DataSources.json` inside the `.msapp` always contains the resolved site URL and list ID. Whether a data source is bound to
environment variables is recorded in the app's `ConnectionReferences` JSON (`.meta.xml` / `canvasapp.yml`, or `Properties.json`
inside the `.msapp`):

```json
"dataSets": {
  "https://contoso.sharepoint.com/sites/Retail_new_SPSite": {
    "datasetOverride": { "environmentVariableName": "new_SPSite" },
    "dataSources": { "Orders": { "tableName": "27d3...", "tableNameOverride": { "environmentVariableName": "new_SPList" } } }
  }
}
```

Missing `datasetOverride` / `tableNameOverride` means the site or list is hard-coded (URL-002). `CdsDependencies` entries with
`componenttype` 380 list the environment variables an app depends on.

## Code tables

| Field | Values |
|---|---|
| `Managed` (Solution.xml) | 0 unmanaged, 1 managed, 2 both (unpacked with `--packagetype Both`) |
| `RootComponent@behavior` | 0 include subcomponents, 1 do not include subcomponents, 2 include as shell only |
| Root component `type` | 1 table, 2 column, 9 choice, 10 relationship, 20 security role, 26 view, 29 process/flow, 59 chart, 60 form, 61 web resource, 62 site map, 66 PCF control, 80 model-driven app, 90 plug-in type, 91 plug-in assembly, 92 plug-in step, 300 canvas app, 371/372 connector, 380 environment variable definition, 381 environment variable value. Values ≥ 10000 are organization-specific solution-aware tables (for example connection references, agents). |
| Environment variable `type` | 100000000 text, 100000001 number, 100000002 boolean, 100000003 JSON, 100000004 data source, 100000005 secret |
| Workflow `Category` | 0 classic workflow, 1 dialog, 2 business rule, 3 action, 4 business process flow, 5 cloud flow, 6 desktop flow |
| Workflow `StateCode` | 0 draft/off, 1 activated/on |
| `MissingDependency/Required@solution` | Solution name and version, or `Active` / `Default` when the component is unmanaged in the source environment |

## Deployment settings file

Generated with `pac solution create-settings --solution-zip <zip> --settings-file <file>` (or `--solution-folder`):

```json
{
  "EnvironmentVariables": [ { "SchemaName": "contoso_SiteUrl", "Value": "" } ],
  "ConnectionReferences": [
    { "LogicalName": "contoso_sharepoint", "ConnectionId": "", "ConnectorId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline" }
  ]
}
```

Keep one file per target stage (for example `settings/test.json`, `settings/prod.json`) or keep a template and substitute values in
the pipeline. Secret variables take a Key Vault reference, never the secret itself.

## Pipeline building blocks

| Task | Azure DevOps (Power Platform Build Tools) | GitHub (`microsoft/powerplatform-actions`) | pac CLI |
|---|---|---|---|
| Export | `PowerPlatformExportSolution@2` (`Managed: true`) | `export-solution` (`managed: true`) | `pac solution export --managed` |
| Pack | `PowerPlatformPackSolution@2` (`SolutionType: Managed\|Unmanaged\|Both`) | `pack-solution` (`solution-type`) | `pac solution pack --packagetype` |
| Check | `PowerPlatformChecker@2` | `check-solution` | `pac solution check` |
| Version | `PowerPlatformSetSolutionVersion@2` | `set-online-solution-version` | `pac solution version` |
| Import | `PowerPlatformImportSolution@2` (`UseDeploymentSettingsFile`, `DeploymentSettingsFile`, `HoldingSolution`, `OverwriteUnmanagedCustomizations`, `SkipProductUpdateDependencies`, `ConvertToManaged` obsolete) | `import-solution` (`use-deployment-settings-file`, `deployment-settings-file`, `stage-and-upgrade`, `import-as-holding`, `force-overwrite`, `skip-dependency-check`, `convert-to-managed`) | `pac solution import --settings-file --stage-and-upgrade` |
| Upgrade | `PowerPlatformApplySolutionUpgrade@2` | `upgrade-solution`, after an `import-solution` step with `import-as-holding: true` | `pac solution upgrade` |
| Auth | `authenticationType: PowerPlatformSPN` (service principal) | `app-id` + `client-secret` + `tenant-id` | `pac auth create --applicationId --clientSecret --tenant` or federated credentials |
