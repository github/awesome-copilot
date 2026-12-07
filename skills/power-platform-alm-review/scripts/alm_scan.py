#!/usr/bin/env python3
"""
Power Platform ALM static scanner.

Inspects a source-controlled Power Platform solution (classic SolutionPackager XML
layout or the Dataverse Git integration YAML layout) plus any deployment settings
files and CI/CD pipeline definitions found in the repository, and emits findings
about environment variables, connection references, missing/unmanaged dependencies,
hard-coded environment values, solution layering, configuration separation,
Dev/Test/Prod assumptions, deployment configuration and committed secrets.

* Python 3.8+ standard library only. YAML is always read with the built-in strict
  parser for the machine-generated YAML subset (PyYAML is never used), so results
  are identical on every machine.
* Read-only: never modifies the scanned files and never calls any network service.

Usage:
    python alm_scan.py <path> [--format json|markdown] [--output FILE]
                       [--repo-root DIR] [--fail-on critical|warning|none]
"""

import argparse
import array
import bisect
import collections
import datetime
import io
import json
import os
import re
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib

SCANNER_NAME = "power-platform-alm-review"
SCANNER_VERSION = "1.0.0"

SEVERITY_ORDER = {"Critical": 0, "Warning": 1, "Info": 2}
TAG_BLOCKER = "deployment-blocker"
TAG_ENV = "environment-specific"
TAG_SECURITY = "security"

MAX_TEXT_BYTES = 64 * 1024 * 1024
MAX_STREAMED_XML_BYTES = 1024 * 1024 * 1024  # Customizations.xml is parsed as a stream; larger files are reported
MAX_ZIP_UNCOMPRESSED_BYTES = 2 * 1024 ** 3  # scan-wide budget for extracted solution packages
MAX_ZIP_ENTRIES = 200000  # scan-wide budget for archive members
MAX_NESTED_BYTES = 512 * 1024 * 1024  # scan-wide budget for members read from nested .msapp archives
MAX_FINDINGS_PER_RULE_PER_FILE = 10
MAX_CENTRAL_DIRECTORY_BYTES = 64 * 1024 * 1024
# Everything zipfile can raise on a damaged or hostile archive (ValueError covers undecodable member names).
ZIP_ERRORS = (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError, EOFError, NotImplementedError, RuntimeError, zlib.error)
SKIP_DIRS = {".git", "node_modules", "bin", "obj", ".vs", ".vscode", "__pycache__", ".idea", "packages", ".venv", "venv"}
TEXT_EXTENSIONS = {".json", ".xml", ".xaml", ".yml", ".yaml", ".js", ".ts", ".html", ".htm", ".resx", ".txt", ".fx", ".svg"}

ENV_TOKENS = ("dev", "develop", "development", "test", "testing", "tst", "uat", "qa", "sit", "stg", "stage", "staging",
              "preprod", "preproduction", "prd", "prod", "production", "sandbox", "sbx", "nonprod")
ENV_TOKEN_SET = set(ENV_TOKENS)
MS_FIRST_PARTY_PREFIXES = ("msdyn", "mspp", "msft", "adx", "msfp", "msa", "mserp", "msevtmgt", "msdynce", "msdynmkt",
                           "mspcat", "msdyusd", "msnfp", "mshr", "msiot", "msrex", "mscrm", "bot", "botcomponent")

ROOT_COMPONENT_TYPES = {
    "1": "Table", "2": "Column", "3": "Relationship", "9": "Choice (global option set)", "10": "Table relationship",
    "20": "Security role", "26": "View", "29": "Process / cloud flow", "31": "Report", "36": "Email template",
    "59": "Chart", "60": "Form", "61": "Web resource", "62": "Site map", "63": "Connection role", "65": "Hierarchy rule",
    "66": "Custom control (PCF)", "70": "Field security profile", "80": "Model-driven app", "90": "Plug-in type",
    "91": "Plug-in assembly", "92": "Plug-in step", "95": "Service endpoint", "161": "Mobile offline profile", "300": "Canvas app",
    "371": "Custom connector", "372": "Custom connector", "380": "Environment variable definition",
    "381": "Environment variable value",
}

DOCS = {
    "env": "https://learn.microsoft.com/power-apps/maker/data-platform/environmentvariables",
    "env_kv": "https://learn.microsoft.com/power-apps/maker/data-platform/environmentvariables-azure-key-vault-secrets",
    "env_canvas": "https://learn.microsoft.com/power-apps/maker/data-platform/environmentvariables-data-source-canvas-apps",
    "env_flow": "https://learn.microsoft.com/power-apps/maker/data-platform/environmentvariables-power-automate",
    "cr": "https://learn.microsoft.com/power-apps/maker/data-platform/create-connection-reference",
    "settings": "https://learn.microsoft.com/power-platform/alm/conn-ref-env-variables-build-tools",
    "cc_solution": "https://learn.microsoft.com/connectors/custom-connectors/customconnectorssolutions",
    "cc_env": "https://learn.microsoft.com/connectors/custom-connectors/environment-variables",
    "concepts": "https://learn.microsoft.com/power-platform/alm/solution-concepts-alm",
    "layers": "https://learn.microsoft.com/power-platform/alm/solution-layers-alm",
    "segmented": "https://learn.microsoft.com/power-platform/alm/segmented-solutions-alm",
    "organize": "https://learn.microsoft.com/power-platform/alm/organize-solutions",
    "update": "https://learn.microsoft.com/power-platform/alm/update-solutions-alm",
    "publisher": "https://learn.microsoft.com/power-apps/maker/data-platform/create-solution#solution-publisher",
    "dependencies": "https://learn.microsoft.com/power-platform/alm/removing-dependencies",
    "yaml": "https://learn.microsoft.com/power-platform/alm/solution-source-control-yaml-format",
    "packager": "https://learn.microsoft.com/power-platform/alm/solution-packager-tool",
    "build_tasks": "https://learn.microsoft.com/power-platform/alm/devops-build-tool-tasks",
    "gh_actions": "https://learn.microsoft.com/power-platform/alm/devops-github-available-actions",
    "checker": "https://learn.microsoft.com/power-apps/maker/data-platform/use-powerapps-checker",
    "cmt": "https://learn.microsoft.com/power-platform/admin/manage-configuration-data",
    "default_env": "https://learn.microsoft.com/power-platform/guidance/adoption/manage-default-environment",
    "healthy_alm": "https://learn.microsoft.com/power-platform/alm/implement-healthy-alm",
    "build_tools": "https://learn.microsoft.com/power-platform/alm/devops-build-tools",
    "child_flows": "https://learn.microsoft.com/power-automate/create-child-flows",
}


def _rule(severity, category, title, why, fix, doc, tags=()):
    return {"severity": severity, "category": category, "title": title, "why": why, "fix": fix,
            "reference": DOCS[doc], "tags": list(tags)}


RULES = {
    # ---------------------------------------------------------------- Environment variables
    "ENV-001": _rule("Warning", "Environment variables", "Environment variable current value is committed to source",
                     "Current values travel inside the solution and override the target environment's value on import, so a Dev value can silently reach Test/Prod. Values imported in a managed solution can only be removed by an upgrade.",
                     "Remove the current value from the solution before export (solution > environment variable > Current Value > Remove from this solution) and supply per-environment values through a deployment settings file or the import dialog.",
                     "env", (TAG_ENV,)),
    "ENV-002": _rule("Warning", "Environment variables", "Environment variable default value is environment-specific",
                     "The default value is part of the managed definition and ships to every environment. An environment-specific default (URL, GUID, mailbox) is used wherever no current value is set, which hides missing configuration.",
                     "Use an environment-neutral default (or none) and provide the environment-specific value as a current value per environment through deployment settings.",
                     "env", (TAG_ENV,)),
    "ENV-003": _rule("Critical", "Environment variables", "Component references an environment variable that is not in the solution",
                     "The solution will fail dependency checks on import, or the component will resolve an empty value, in any environment where the definition does not already exist.",
                     "Add the environment variable definition to this solution, or document and deploy the solution that owns it first.",
                     "env", (TAG_BLOCKER,)),
    "ENV-004": _rule("Warning", "Environment variables", "Environment variable has no default value, no current value and no deployment setting",
                     "Automated imports leave the variable empty and the dependent apps/flows fail at runtime; manual imports rely on whoever imports remembering the value.",
                     "Add the variable to every stage's deployment settings file with the correct value (or a pipeline token).",
                     "settings", (TAG_BLOCKER,)),
    "ENV-005": _rule("Critical", "Secrets", "Secret-type environment variable holds a value that is not an Azure Key Vault reference",
                     "Secret environment variables must point to an Azure Key Vault secret. A literal value is a leaked credential and will be rejected or exposed.",
                     "Store the secret in Azure Key Vault and set the value to /subscriptions/{sub}/resourceGroups/{rg}/providers/Microsoft.KeyVault/vaults/{vault}/secrets/{name}. Rotate the exposed credential.",
                     "env_kv", (TAG_SECURITY,)),
    "ENV-006": _rule("Info", "Environment variables", "Environment variable is not referenced by any scanned component",
                     "Unused variables add deployment prompts and configuration that nobody maintains. (Plug-ins and JavaScript that read variables through the Web API cannot always be detected.)",
                     "Confirm the variable is still needed; remove it from the solution if not.",
                     "env"),
    "ENV-007": _rule("Warning", "Environment variables", "Environment variable value is invalid for its data type or too long",
                     "Values are not validated by Dataverse. Invalid JSON/number/boolean values or values over 2,000 characters break the consuming component at runtime.",
                     "Correct the value so it matches the declared type and stays within 2,000 characters.",
                     "env"),
    "ENV-008": _rule("Info", "Environment variables", "Environment variable naming does not follow the solution publisher prefix",
                     "Variables created under another publisher are owned by that publisher's layer, complicating ownership and removal.",
                     "Create variables under the solution's own publisher prefix.",
                     "publisher"),
    # ---------------------------------------------------------------- Connection references
    "CR-001": _rule("Critical", "Connection references", "Cloud flow uses an embedded connection instead of a connection reference",
                    "Embedded connections are bound to a specific connection in the source environment. The flow cannot be re-bound on import and will not turn on in the target.",
                    "Open the flow in a solution and switch each action to use a connection reference (Power Automate shows a banner to do this), then re-export.",
                    "cr", (TAG_BLOCKER, TAG_ENV)),
    "CR-002": _rule("Critical", "Connection references", "Component references a connection reference that is not in the solution",
                    "Import fails dependency validation or the flow/agent cannot be turned on in environments where the connection reference does not already exist.",
                    "Add the connection reference to the solution (Add existing > Connection reference) or deploy the solution that owns it first and record the dependency.",
                    "cr", (TAG_BLOCKER,)),
    "CR-003": _rule("Warning", "Connection references", "Connection reference is not used by any component in the solution",
                    "Every connection reference must be bound to a connection during import, so unused references add manual work and service-account permission requests.",
                    "Remove the unused connection reference from the solution.",
                    "cr"),
    "CR-004": _rule("Warning", "Connection references", "Flow connection is provided by the run-only user (invoker)",
                    "Run-only-user connections must be configured in every environment after import; automated deployments cannot set them.",
                    "Confirm this is intentional and document the post-deployment step, or switch to a connection reference owned by a service account.",
                    "cr", (TAG_ENV,)),
    "CR-005": _rule("Info", "Connection references", "Connection reference name is auto-generated or does not use the publisher prefix",
                    "Auto-generated names (containing connection GUIDs or the default publisher prefix) make deployment settings files hard to read and maintain.",
                    "Create connection references deliberately with a meaningful logical name under the solution publisher prefix.",
                    "cr"),
    "CR-006": _rule("Warning", "Connection references", "Flow uses a deprecated, environment-bound Dataverse connector",
                    "The 'Common Data Service (legacy)' and 'Dynamics 365' connectors are deprecated and bind to a specific organization URL, which breaks when the solution moves between environments.",
                    "Replace the actions with the Microsoft Dataverse connector (current environment) actions.",
                    "cr", (TAG_ENV,)),
    "CR-007": _rule("Warning", "Connection references", "Custom connector is packaged in the same solution as the components that use it",
                    "Microsoft requires custom connectors to be imported in a separate solution before the connection references and flows that use them; otherwise import or flow activation can fail.",
                    "Move custom connectors to their own solution and deploy it first.",
                    "cc_solution", (TAG_BLOCKER,)),
    "CR-008": _rule("Warning", "Connection references", "Canvas app uses a custom connector",
                    "Canvas apps do not recognise connection references for custom connectors. After import, the app must be edited to re-add the connector, which creates an unmanaged layer on a managed app.",
                    "Plan the post-import step, or call the API through a flow or a certified connector instead.",
                    "cr", (TAG_ENV,)),
    # ---------------------------------------------------------------- Dependencies
    "DEP-001": _rule("Warning", "Dependencies", "Solution declares missing dependencies on other solutions",
                     "Import fails unless every required solution (at the required version or later) is installed in the target first.",
                     "Document the prerequisite solutions and versions, and make the pipeline install or verify them before import.",
                     "dependencies", (TAG_BLOCKER,)),
    "DEP-002": _rule("Critical", "Dependencies", "Solution depends on an unmanaged component that no managed solution provides",
                     "The required component exists only as an unmanaged customization in the source environment (solution 'Active'/'Default'). It will not exist in the target and the import fails.",
                     "Add the required component to this solution (or to a base solution that is deployed first), then re-export.",
                     "dependencies", (TAG_BLOCKER,)),
    "DEP-003": _rule("Warning", "Dependencies", "Component depends on another solution in this repository",
                     "Cross-solution references require a strict deployment order and matching versions in every environment.",
                     "Document the dependency and enforce the deployment order in the pipeline (base solution first).",
                     "organize", (TAG_BLOCKER,)),
    "DEP-004": _rule("Critical", "Dependencies", "Flow calls a child flow that is not in the solution",
                     "Child flows must be in the same solution as the parent flow (Microsoft: build the parent flow in the same solution as the child flow). A missing child flow breaks import or the parent flow at runtime.",
                     "Add the child flow to this solution, the same solution as its parent flow.",
                     "child_flows", (TAG_BLOCKER,)),
    "DEP-005": _rule("Warning", "Dependencies", "Component path listed in the solution manifest is missing from source",
                     "SolutionPackager drops missing components with only a warning, so the packed solution silently lacks them and the import can fail later.",
                     "Restore the missing component folder (pac solution clone or sync again) or remove it from the manifest.",
                     "yaml", (TAG_BLOCKER,)),
    # ---------------------------------------------------------------- Solution layering
    "LAY-001": _rule("Warning", "Solution layering", "Standard or Microsoft table included with all subcomponents",
                     "Including an entire system or first-party table adds every column, form, view and ribbon to your managed layer. This blocks other solutions and Microsoft updates, causes unnecessary dependencies and slows import.",
                     "Add the table without 'Include all objects' (and without 'Include table metadata' unless changed), then add only the columns, forms and views you changed.",
                     "segmented"),
    "LAY-002": _rule("Warning", "Solution layering", "Solution uses a default publisher",
                     "The default publisher prefix ('new' or 'crXXX') cannot be changed later, gives no ownership, and mixes components from unrelated makers in the same layer.",
                     "Create a custom publisher with a meaningful prefix and use it for all new solutions. Existing components cannot be re-prefixed, so plan a migration if necessary.",
                     "publisher"),
    "LAY-003": _rule("Warning", "Solution layering", "Source control contains only the managed version of the solution",
                     "Managed solutions cannot be edited or re-exported, so this source cannot be the authoritative development source.",
                     "Unpack the unmanaged (or 'Both') export from the development environment into source control.",
                     "concepts"),
    "LAY-004": _rule("Warning", "Solution layering", "Solution is a patch",
                     "Patches create extra layers that must be rolled up into the parent before upgrades, and complicate source control and pipelines.",
                     "Prefer versioned updates or upgrades of the parent solution; clone the solution to roll patches up.",
                     "update"),
    "LAY-005": _rule("Info", "Solution layering", "Solution customizes components owned by another publisher",
                     "Changes to other publishers' managed components become layers on top of theirs, and the base solution must be present in every environment.",
                     "Confirm the customization is intended and document the base solution dependency.",
                     "layers"),
    "LAY-006": _rule("Info", "Solution layering", "Solution version has never been incremented",
                     "Without version increments you cannot tell what is deployed, roll back, or use update/upgrade semantics reliably.",
                     "Increment the version for every release (major.minor.build.revision), ideally automatically in the pipeline.",
                     "update"),
    # ---------------------------------------------------------------- Hard-coded environment values
    "URL-001": _rule("Warning", "Hard-coded environment values", "Hard-coded Dataverse environment URL",
                     "Dataverse org URLs differ in every environment. A hard-coded URL makes Test/Prod call the Dev environment (or fail).",
                     "Use 'current environment' actions, relative URLs in JavaScript (Xrm.Utility.getGlobalContext().getClientUrl()), or an environment variable.",
                     "env", (TAG_ENV,)),
    "URL-002": _rule("Warning", "Hard-coded environment values", "Hard-coded SharePoint site or list",
                     "SharePoint sites and list GUIDs differ between environments. Hard-coded values point Test/Prod at Dev data.",
                     "Use data source environment variables for the site and list (flows and canvas apps support this natively).",
                     "env_canvas", (TAG_ENV,)),
    "URL-003": _rule("Warning", "Hard-coded environment values", "Hard-coded Power Platform environment or app identifier",
                     "Environment IDs, app play links and maker-portal URLs are specific to the source environment and break after deployment.",
                     "Build links at runtime or store them in environment variables.",
                     "env", (TAG_ENV,)),
    "URL-004": _rule("Critical", "Secrets", "Hard-coded HTTP trigger URL with signature (sig=)",
                     "HTTP-trigger callback URLs embed a SAS signature that grants anyone the right to run the flow, and they change in every environment.",
                     "Move the URL into a secret environment variable (Azure Key Vault) or call the flow as a child flow. Regenerate the trigger URL to revoke the exposed signature.",
                     "env_kv", (TAG_SECURITY, TAG_ENV)),
    "URL-005": _rule("Warning", "Hard-coded environment values", "Hard-coded URL that names a specific stage (dev/test/uat/prod)",
                     "Host names that include a stage name mean the component calls the same stage's service from every environment.",
                     "Move the base URL into an environment variable (or a custom connector host using @environmentVariables).",
                     "env", (TAG_ENV,)),
    "URL-006": _rule("Warning", "Hard-coded environment values", "Hard-coded Dataverse record GUID",
                     "Record IDs (users, teams, queues, business units, configuration rows) differ between environments unless the data is migrated with stable IDs.",
                     "Look records up by an alternate key or name at runtime, or migrate reference data with the Configuration Migration tool to keep IDs stable.",
                     "cmt", (TAG_ENV,)),
    "URL-007": _rule("Info", "Hard-coded environment values", "Hard-coded email address",
                     "Recipients and mailboxes are usually different per environment (test mailboxes vs real users).",
                     "Move recipients into an environment variable or a configuration table.",
                     "env", (TAG_ENV,)),
    "URL-008": _rule("Info", "Hard-coded environment values", "Hard-coded Microsoft Entra tenant identifier",
                     "Tenant IDs and domains break if the solution is deployed to another tenant (for example a separate test tenant).",
                     "Store tenant-specific identifiers in environment variables.",
                     "env", (TAG_ENV,)),
    "URL-009": _rule("Info", "Hard-coded environment values", "Custom connector host is hard-coded",
                     "Custom connectors can read their host and auth settings from environment variables. A fixed host means every environment calls the same backend.",
                     "Use @environmentVariables(\"<schema name>\") in the connector host and connection parameters.",
                     "cc_env", (TAG_ENV,)),
    "URL-010": _rule("Warning", "Hard-coded environment values", "Hard-coded Azure resource endpoint",
                     "Azure resources (Key Vault, storage, Service Bus, Functions, APIM, Azure OpenAI) are normally provisioned per environment.",
                     "Move the endpoint into an environment variable.",
                     "env", (TAG_ENV,)),
    "URL-011": _rule("Warning", "Hard-coded environment values", "Hard-coded Microsoft 365 resource identifier",
                     "Teams teams and channels, Microsoft 365 groups, Planner plans and OneDrive/SharePoint drive IDs used in Dev are rarely the ones Test/Prod should post to or read from.",
                     "Store the identifier in an environment variable (or look it up at runtime) and set it per environment.",
                     "env", (TAG_ENV,)),
    # ---------------------------------------------------------------- Dev/Test/Prod assumptions
    "STG-001": _rule("Warning", "Dev/Test/Prod assumptions", "Logic branches on a stage name",
                     "Comparing against literals such as 'Dev' or 'Prod' couples behaviour to environment naming and is easy to break. It usually hides configuration that belongs in an environment variable.",
                     "Replace the comparison with an environment variable (for example a feature flag or 'IsProduction' boolean).",
                     "env", (TAG_ENV,)),
    "STG-002": _rule("Info", "Dev/Test/Prod assumptions", "Flow reads its own environment identity",
                     "Expressions such as workflow()['tags']['environmentName'] are legitimate for building links but are often used for environment-specific branching.",
                     "Confirm the value is not used to branch on a specific environment.",
                     "env"),
    "STG-003": _rule("Warning", "Dev/Test/Prod assumptions", "Reference to localhost or a loopback address",
                     "Loopback endpoints only work on a developer machine and fail in every hosted environment.",
                     "Replace with an environment variable pointing to the real endpoint.",
                     "env", (TAG_ENV,)),
    "STG-004": _rule("Warning", "Dev/Test/Prod assumptions", "Default environment identifier referenced",
                     "References to the Default environment ('Default-<tenant id>') suggest the solution was built in or depends on the Default environment, which is not suitable for ALM.",
                     "Build in a dedicated development environment and remove references to the Default environment.",
                     "default_env", (TAG_ENV,)),
    "STG-005": _rule("Warning", "Dev/Test/Prod assumptions", "Deployment settings for one stage contain another stage's values",
                     "Settings files for a stage that contain another stage's host names, or identical environment-specific values across stages, indicate copy/paste configuration.",
                     "Review each stage's settings file and set stage-appropriate values.",
                     "settings", (TAG_ENV,)),
    "STG-006": _rule("Info", "Dev/Test/Prod assumptions", "Component name suggests a temporary or stage-specific artifact",
                     "Names such as 'Copy of', 'Test', 'Dev' or 'Temp' usually indicate artifacts that should not be promoted.",
                     "Rename or remove the component before promoting the solution.",
                     "healthy_alm"),
    # ---------------------------------------------------------------- Configuration separation
    "CFG-001": _rule("Warning", "Configuration separation", "No deployment settings file found for a solution with environment-specific configuration",
                     "Without source-controlled deployment settings, environment variable values and connections are entered by hand during every import.",
                     "Generate a template with 'pac solution create-settings' and keep one settings file per target stage (values or pipeline tokens).",
                     "settings"),
    "CFG-002": _rule("Critical", "Configuration separation", "Deployment settings file is missing a connection reference or environment variable",
                     "Connection references that are not in the settings file stay unbound, so their flows cannot be turned on. Environment variables without a default stay empty.",
                     "Regenerate the template with 'pac solution create-settings' and add the missing entries to every stage file.",
                     "settings", (TAG_BLOCKER,)),
    "CFG-003": _rule("Critical", "Configuration separation", "Deployment settings file has an empty value",
                     "An empty ConnectionId leaves the connection reference unbound. An empty Value leaves the environment variable unset unless it has a default.",
                     "Fill in the connection ID or value for the stage, or use a pipeline token that is replaced at deploy time.",
                     "settings", (TAG_BLOCKER,)),
    "CFG-004": _rule("Info", "Configuration separation", "Deployment settings file contains entries that are not in the solution",
                     "Stale entries are harmless at import but show that the settings and solution have drifted apart.",
                     "Remove entries for components that no longer exist.",
                     "settings"),
    "CFG-005": _rule("Warning", "Configuration separation", "Deployment settings connector ID does not match the solution",
                     "A connection created for a different connector cannot bind to the connection reference, and the import fails.",
                     "Correct the ConnectorId (and ConnectionId) to match the connection reference in the solution.",
                     "settings", (TAG_BLOCKER,)),
    "CFG-006": _rule("Info", "Configuration separation", "Configuration tables found without Configuration Migration data",
                     "Relational configuration stored in custom tables is not moved by solutions. Without CMT schema and data files, configuration is recreated by hand per environment.",
                     "Use the Configuration Migration tool (or pac data) to source-control and deploy configuration data with stable IDs.",
                     "cmt"),
    # ---------------------------------------------------------------- Deployment configuration
    "DPL-001": _rule("Critical", "Deployment configuration", "Pipeline imports an unmanaged solution",
                     "Microsoft recommends managed solutions in every environment except development. Unmanaged imports cannot be cleanly removed and mix with other customizations.",
                     "Export or pack the solution as Managed for every non-development target.",
                     "concepts", (TAG_BLOCKER,)),
    "DPL-002": _rule("Warning", "Deployment configuration", "Solution import does not use a deployment settings file",
                     "Without a settings file, connection references and environment variables cannot be set during an automated import.",
                     "Set use-deployment-settings-file / UseDeploymentSettingsFile (or pac --settings-file) to a per-stage file.",
                     "settings", (TAG_BLOCKER,)),
    "DPL-003": _rule("Critical", "Secrets", "Credential is hard-coded in a pipeline definition",
                     "Secrets committed to source control are exposed to everyone with read access and remain in history.",
                     "Move the secret to GitHub secrets, Azure DevOps secret variables or Key Vault, rotate it, and prefer workload identity federation.",
                     "build_tools", (TAG_SECURITY,)),
    "DPL-004": _rule("Warning", "Deployment configuration", "Pipeline authenticates with username and password",
                     "User credentials break with MFA and Conditional Access and tie deployments to a person.",
                     "Use a service principal (application user), ideally with workload identity federation.",
                     "build_tools"),
    "DPL-005": _rule("Warning", "Deployment configuration", "No solution checker step in any pipeline",
                     "Without automated static analysis, performance, upgrade and supportability issues reach production unnoticed.",
                     "Add PowerPlatformChecker@2, the check-solution action or 'pac solution check' with an error threshold.",
                     "checker"),
    "DPL-006": _rule("Warning", "Deployment configuration", "Import skips dependency checks",
                     "Skipping product-update dependency checks can import a solution into an environment that is missing required components.",
                     "Remove the skip flag and install prerequisites first.",
                     "build_tasks"),
    "DPL-007": _rule("Warning", "Deployment configuration", "Import force-overwrites unmanaged customizations",
                     "Overwriting unmanaged customizations hides layering problems and silently discards hotfixes made in the target.",
                     "Remove the overwrite flag and remove unmanaged layers deliberately.",
                     "layers"),
    "DPL-008": _rule("Warning", "Deployment configuration", "Obsolete convert-to-managed option is used",
                     "ConvertToManaged is obsolete; importing a managed solution already converts matching unmanaged components.",
                     "Remove the option and import a managed solution.",
                     "build_tasks"),
    "DPL-009": _rule("Warning", "Deployment configuration", "Deprecated or unpinned Power Platform pipeline tooling",
                     "Version 0 Build Tools tasks and powerplatform-actions are deprecated. Floating references (@main) change behaviour without review.",
                     "Use PowerPlatform*@2 tasks and microsoft/powerplatform-actions@v1 (pinned to a release or commit SHA).",
                     "gh_actions"),
    "DPL-010": _rule("Info", "Deployment configuration", "Pipeline does not set the solution version",
                     "Without automated versioning, builds are not traceable to deployed versions.",
                     "Stamp the version during build (pac solution version, PowerPlatformSetSolutionVersion@2 or online-version).",
                     "update"),
    "DPL-011": _rule("Info", "Deployment configuration", "Import does not use upgrade semantics",
                     "Without stage-and-upgrade (or holding solution plus apply upgrade), the import runs as an update and components deleted from the solution are not removed in the target.",
                     "Use stage-and-upgrade (or a holding-solution import followed by PowerPlatformApplySolutionUpgrade@2 / the upgrade-solution action / pac solution upgrade) when components are removed.",
                     "update"),
    "DPL-012": _rule("Info", "Deployment configuration", "Deployment job has no environment protection",
                     "Without a GitHub environment or Azure DevOps environment, deployments to Test/Prod run without approvals or protection rules.",
                     "Run deployment jobs against protected environments with required reviewers.",
                     "healthy_alm"),
    "DPL-013": _rule("Info", "Deployment configuration", "Solution .zip files are committed to source control",
                     "Binary solution packages cannot be reviewed or merged and drift from the unpacked source.",
                     "Keep only the unpacked source and build the .zip in the pipeline.",
                     "packager"),
    "DPL-014": _rule("Info", "Deployment configuration", "Canvas app is stored only as a binary .msapp",
                     "Binary apps cannot be reviewed or diffed in pull requests.",
                     "Use the Dataverse Git integration / YAML format, or unpack canvas apps (--processCanvasApps / pa.yaml) for review.",
                     "packager"),
    "DPL-015": _rule("Info", "Deployment configuration", "Cloud flow is exported in the Off state",
                     "The flow imports turned off and must be switched on after every deployment.",
                     "Confirm this is intentional; otherwise turn the flow on before export or activate it in the pipeline.",
                     "cr"),
    # ---------------------------------------------------------------- Secrets
    "SEC-001": _rule("Critical", "Secrets", "Possible secret committed to source",
                     "Credentials in solution files are exported to every environment and visible to anyone with access to the repository or the solution.",
                     "Remove the secret, rotate it, and use a secret environment variable backed by Azure Key Vault or secure plug-in configuration.",
                     "env_kv", (TAG_SECURITY,)),
    # ---------------------------------------------------------------- Scan coverage
    "SCN-001": _rule("Warning", "Scan coverage", "Part of the input could not be scanned",
                     "A file or solution could not be read or parsed (too large, unreadable, malformed, or over the scan budget), so the findings and inventory are incomplete and a clean result cannot be trusted.",
                     "Fix or unpack the listed file (check its size, encoding and JSON/XML validity) and run the scan again. Treat the review as incomplete until this finding is gone.",
                     "packager"),
}

# =============================================================================
# Generic helpers
# =============================================================================

GUID_RE = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
GUID_ONLY = re.compile(r"^\{?" + GUID_RE + r"\}?$")


def long_path(path):
    """Use extended-length paths on Windows so deep solution folders (long names + GUIDs) stay readable."""
    path = os.path.abspath(path)
    if os.name != "nt" or path.startswith("\\\\?\\"):
        return path
    if path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


def display_path(path):
    if path and path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    if path and path.startswith("\\\\?\\"):
        return path[4:]
    return path


def s(value):
    """Normalise a scalar coming from XML, JSON or YAML to a string (None stays None)."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return s(value.get("#text"))
    return str(value).strip()


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def dig(obj, *keys):
    for key in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


_SKIPPED = None  # per-scan list of (path, reason) for SCN-001; set by scan()
SKIP_REPORT_EXTENSIONS = (TEXT_EXTENSIONS - {".svg"}) | {".msapp", ".ps1", ".psm1", ".sh", ".cmd", ".bat"}


def note_skip(path, reason):
    if _SKIPPED is not None and path:
        _SKIPPED.append((path, reason))


def read_text(path):
    try:
        if os.path.getsize(path) > MAX_TEXT_BYTES:
            if os.path.splitext(path)[1].lower() in SKIP_REPORT_EXTENSIONS:
                note_skip(path, "larger than {} MB; not scanned".format(MAX_TEXT_BYTES // (1024 * 1024)))
            return None
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        note_skip(path, "unreadable ({})".format(exc.__class__.__name__))
        return None
    text = decode_bytes(raw)
    if text is None and os.path.splitext(path)[1].lower() in SKIP_REPORT_EXTENSIONS:
        note_skip(path, "binary or undecodable content (NUL bytes without a byte-order mark); not scanned")
    return text


def decode_bytes(raw):
    """UTF-8 (with or without BOM), UTF-16 only when its BOM is present, otherwise Windows-1252/Latin-1. None for binary."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if b"\x00" in raw[:4096]:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def load_json_text(text):
    try:
        return json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return None


class LineIndex:
    """
    Maps character offsets to 1-based line numbers. Only every 256th line start is stored (compact array), and the lines
    in between are counted on demand, so a newline-heavy 64 MB file needs about 1 MB of index instead of gigabytes.
    """

    STEP = 256

    def __init__(self, text):
        self.text = text or ""
        self._lower = None
        self.cursor, self.fallbacks = 0, 0
        self.marks = array.array("q", [0])  # offset just after the (k * STEP)-th newline
        count, pos = 0, self.text.find("\n")
        while pos >= 0:
            count += 1
            if count % self.STEP == 0:
                self.marks.append(pos + 1)
            pos = self.text.find("\n", pos + 1)

    def line_of(self, offset):
        offset = min(max(offset, 0), len(self.text))
        block = bisect.bisect_right(self.marks, offset) - 1
        return block * self.STEP + self.text.count("\n", self.marks[block], offset) + 1

    def _search(self, needle, start=0):
        pos = self.text.find(needle, start)
        if pos < 0:
            escaped = json.dumps(needle)[1:-1]
            pos = self.text.find(escaped, start) if escaped != needle else -1
        if pos < 0:
            if self._lower is None:
                self._lower = self.text.lower()  # built once, not per lookup
            pos = self._lower.find(needle.lower(), start)
        return pos

    def find(self, needle, start=0):
        if not needle:
            return None
        pos = self._search(needle, start)
        return self.line_of(pos) if pos >= 0 else None

    WINDOW = 65536
    MAX_FALLBACKS = 64

    def find_next(self, needles):
        """
        Line of the first of 'needles' found after the previous match. Values of a parsed document arrive in document
        order, so a bounded forward window usually finds them; only a capped number of lookups fall back to a whole-text
        search, so many findings in one file cannot make locating them quadratic.
        """
        needles = [n for n in needles if n]
        needles += [e for e in (json.dumps(n)[1:-1] for n in needles) if e not in needles]
        pos = -1
        for needle in needles:
            pos = self.text.find(needle, self.cursor, self.cursor + self.WINDOW + len(needle))
            if pos >= 0:
                break
        if pos < 0 and needles and self.fallbacks < self.MAX_FALLBACKS:
            self.fallbacks += 1
            for needle in needles:
                pos = self._search(needle)
                if pos >= 0:
                    break
        if pos < 0:
            return None
        self.cursor = pos + 1  # the next identical value is a later occurrence
        return self.line_of(pos)


def local_name(tag):
    return tag.split("}", 1)[1] if "}" in tag else tag


def xml_to_dict(elem):
    """Convert an Element into the same shape the Dataverse YAML format uses ('@attr', '#text')."""
    result = {}
    for key, val in elem.attrib.items():
        result["@" + local_name(key)] = val
    children = list(elem)
    for child in children:
        tag = local_name(child.tag)
        value = xml_to_dict(child)
        if tag in result:
            if not isinstance(result[tag], list):
                result[tag] = [result[tag]]
            result[tag].append(value)
        else:
            result[tag] = value
    text = (elem.text or "").strip()
    if not children and not elem.attrib:
        return text if text else None
    if text:
        result["#text"] = text
    return result


def parse_xml_file(path):
    try:
        if os.path.getsize(path) > MAX_TEXT_BYTES:
            note_skip(path, "larger than {} MB; not scanned".format(MAX_TEXT_BYTES // (1024 * 1024)))
            return None, None
        root = ET.parse(path).getroot()
        return local_name(root.tag), xml_to_dict(root)
    except ET.ParseError:
        note_skip(path, "malformed XML; not scanned")
    except RecursionError:
        note_skip(path, "XML nested too deeply; not scanned")
    except OSError as exc:
        note_skip(path, "unreadable ({})".format(exc.__class__.__name__))
    return None, None


def iter_xml_elements(path, wanted, what):
    """
    Stream a (possibly very large) XML file and yield each element whose local name is in 'wanted', as a dict.
    Every other element is cleared once parsed, so memory stays bounded regardless of file size.
    """
    try:
        if os.path.getsize(path) > MAX_STREAMED_XML_BYTES:
            note_skip(path, "larger than {} MB; {} not read".format(MAX_STREAMED_XML_BYTES // (1024 * 1024), what))
            return
        keep, stack = 0, []
        for event, elem in ET.iterparse(path, events=("start", "end")):
            name = local_name(elem.tag)
            if event == "start":
                stack.append(elem)
                if name in wanted:
                    keep += 1
                continue
            stack.pop()
            if name in wanted:
                keep -= 1
                yield xml_to_dict(elem)
            if keep == 0 and stack:
                # Outside any wanted subtree every child already attached to the open parent is finished and handled,
                # so release them (at any depth, not only under the root).
                elem.clear()
                del stack[-1][:]
    except (ET.ParseError, OSError, RecursionError) as exc:
        note_skip(path, "malformed or unreadable XML ({}); {} not read".format(exc.__class__.__name__, what))


def parse_xml_text(text):
    try:
        root = ET.fromstring(text.encode("utf-8"))
        return local_name(root.tag), xml_to_dict(root)
    except (ET.ParseError, RecursionError):
        return None, None


# ----------------------------------------------------------------------------- YAML
class MiniYaml:
    """Parser for the block-style YAML subset emitted by Dataverse Git integration / pac solution clone."""

    def __init__(self, text):
        self.lines = text.replace("\t", "    ").splitlines()
        self.i = 0

    @staticmethod
    def indent(line):
        return len(line) - len(line.lstrip(" "))

    def skip_blank(self):
        while self.i < len(self.lines):
            stripped = self.lines[self.i].strip()
            if stripped == "" or stripped.startswith("#") or stripped in ("---", "..."):
                self.i += 1
            else:
                break

    def parse(self):
        self.skip_blank()
        if self.i >= len(self.lines):
            return None
        return self.parse_block(self.indent(self.lines[self.i]))

    @staticmethod
    def is_seq(stripped):
        return stripped == "-" or stripped.startswith("- ")

    def parse_block(self, ind):
        if self.is_seq(self.lines[self.i].strip()):
            return self.parse_seq(ind)
        return self.parse_map(ind)

    @staticmethod
    def split_key(text):
        if text[:1] in ("'", '"'):
            quote = text[0]
            j = 1
            while j < len(text):
                if text[j] == quote:
                    if quote == "'" and j + 1 < len(text) and text[j + 1] == "'":
                        j += 2
                        continue
                    break
                if quote == '"' and text[j] == "\\":
                    j += 1
                j += 1
            key = text[1:j].replace("''", "'") if quote == "'" else text[1:j]
            rest = text[j + 1:].lstrip()
            if rest.startswith(":") and (len(rest) == 1 or rest[1] == " "):
                return key, rest[1:].strip()
            return None, None
        # Linear scan (no regex backtracking): the key ends at the first ':' that is followed by whitespace or the end.
        if not text or text[0] in " \t'\"#[{" or (text[0] == "-" and (len(text) == 1 or text[1].isspace())):
            return None, None
        idx = text.find(":")
        if idx <= 0 or (idx + 1 < len(text) and not text[idx + 1].isspace()):
            return None, None
        key = text[:idx].strip()
        return (key, text[idx + 1:].strip()) if key else (None, None)

    def parse_seq(self, ind):
        out = []
        while True:
            self.skip_blank()
            if self.i >= len(self.lines):
                break
            line = self.lines[self.i]
            stripped = line.strip()
            if self.indent(line) != ind or not self.is_seq(stripped):
                break
            rest = stripped[1:].lstrip()
            if rest == "":
                self.i += 1
                self.skip_blank()
                if self.i < len(self.lines) and self.indent(self.lines[self.i]) > ind:
                    out.append(self.parse_block(self.indent(self.lines[self.i])))
                else:
                    out.append(None)
            elif self.split_key(rest)[0] is not None:
                new_ind = ind + (len(stripped) - len(rest))
                self.lines[self.i] = " " * new_ind + rest
                out.append(self.parse_map(new_ind))
            else:
                self.i += 1
                out.append(self.read_scalar(rest, ind))
        return out

    def parse_map(self, ind):
        out = {}
        while True:
            self.skip_blank()
            if self.i >= len(self.lines):
                break
            line = self.lines[self.i]
            cur = self.indent(line)
            stripped = line.strip()
            if cur < ind or (cur == ind and self.is_seq(stripped)):
                break
            if cur > ind:
                self.i += 1
                continue
            key, rest = self.split_key(stripped)
            self.i += 1
            if key is None:
                raise UnsupportedYaml("line {} is not a 'key: value' entry".format(self.i))
            if rest == "" or rest.startswith("#"):
                self.skip_blank()
                if self.i < len(self.lines):
                    nxt = self.lines[self.i]
                    nind = self.indent(nxt)
                    if nind > ind:
                        out[key] = self.parse_block(nind)
                    elif nind == ind and self.is_seq(nxt.strip()):
                        out[key] = self.parse_seq(nind)
                    else:
                        out[key] = None
                else:
                    out[key] = None
            else:
                out[key] = self.read_scalar(rest, ind)
        return out

    def read_scalar(self, first, parent_ind):
        if first[:1] in ("|", ">"):
            return self.read_block_scalar(first, parent_ind)
        if first[:1] == "'":
            return self.read_quoted(first, "'")
        if first[:1] == '"':
            return self.read_quoted(first, '"')
        if first in ("{}", "[]"):
            return {} if first == "{}" else []
        if first[:1] in ("{", "[", "&", "*", "!"):
            raise UnsupportedYaml("flow collections, anchors, aliases and tags are not supported (line {})".format(self.i))
        parts = [re.sub(r"\s+#.*$", "", first)]
        if re.search(r":(?:\s|$)", parts[0]):
            # "key: a: b" is invalid YAML (a mapping value inside a plain scalar); machine-generated files quote such text.
            raise UnsupportedYaml("unquoted ': ' inside a plain value (line {})".format(self.i))
        while self.i < len(self.lines):
            nxt = self.lines[self.i]
            if nxt.strip() == "" or self.indent(nxt) <= parent_ind:
                break
            self.i += 1
            if RE_YAML_ATTR_LINE.match(nxt):
                continue  # Dataverse writes attributes ('@xsi:nil': true) under a scalar value; they are not part of it
            if re.search(r":(?:\s|$)", nxt):
                raise UnsupportedYaml("unquoted ': ' inside a plain value (line {})".format(self.i))
            parts.append(nxt.strip())
        value = " ".join(parts).strip()
        return None if value in ("", "~", "null") else value

    def read_quoted(self, first, quote):
        """Read a quoted scalar that may span lines; each line is scanned once (no rescans of the growing value)."""
        chunks = []
        text, escaped = first[1:], False
        while True:
            end, escaped = self.find_close(text, quote, escaped)
            if end is not None:
                chunks.append(text[:end])
                break
            chunks.append(text)
            if self.i >= len(self.lines):
                raise UnsupportedYaml("unterminated quoted value (starts before line {})".format(self.i))
            nxt = self.lines[self.i].strip()
            self.i += 1
            text = ("\n" if nxt == "" else " ") + nxt
        body = "".join(chunks)
        if quote == "'":
            return body.replace("''", "'")
        try:
            return json.loads('"' + body.replace("\n", "\\n") + '"')
        except ValueError:
            return body

    @staticmethod
    def find_close(buf, quote, escaped=False):
        """Index of the closing quote in buf, plus whether the chunk ends inside a backslash escape."""
        j = 1 if escaped else 0
        while j < len(buf):
            ch = buf[j]
            if quote == '"' and ch == "\\":
                if j + 1 >= len(buf):
                    return None, True
                j += 2
                continue
            if ch == quote:
                if quote == "'" and j + 1 < len(buf) and buf[j + 1] == "'":
                    j += 2
                    continue
                return j, False
            j += 1
        return None, False

    def read_block_scalar(self, header, parent_ind):
        folded = header.startswith(">")
        block = []
        while self.i < len(self.lines):
            nxt = self.lines[self.i]
            if nxt.strip() != "" and self.indent(nxt) <= parent_ind:
                break
            block.append(nxt)
            self.i += 1
        indents = [self.indent(b) for b in block if b.strip()]
        cut = min(indents) if indents else 0
        lines = [b[cut:] for b in block]
        while lines and lines[-1].strip() == "":
            lines.pop()
        return (" " if folded else "\n").join(lines)


class UnsupportedYaml(ValueError):
    pass


RE_YAML_ATTR_LINE = re.compile(r"^\s*'@[A-Za-z_][\w.:-]*'\s*:\s*\S")


def load_yaml_text(text, path=None):
    """
    Parse YAML strictly with the built-in parser (never PyYAML, so every machine gives the same result): invalid or
    unsupported YAML is reported as SCN-001 instead of being partially read.
    """
    try:
        return MiniYaml(text).parse()
    except Exception as exc:  # noqa: BLE001
        note_skip(path, "YAML could not be read ({}); not scanned".format(str(exc)[:120] or exc.__class__.__name__))
        return None


def load_structured(path):
    """Load .xml / .yml / .yaml / .json into the common dict shape. Files that cannot be parsed are reported as SCN-001."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xml":
        return parse_xml_file(path)[1]
    text = read_text(path)
    if text is None:
        return None
    if ext in (".yml", ".yaml", ".json") and not text.strip():
        note_skip(path, "empty file; not read")
        return None
    if ext in (".yml", ".yaml"):
        return load_yaml_text(text, path)
    if ext == ".json":
        data = load_json_text(text)
        if data is None:
            note_skip(path, "invalid JSON; not scanned")
        return data
    return None


# ----------------------------------------------------------------------------- findings
def redact(value):
    """Mask a credential: values shorter than 12 characters are hidden completely; longer ones keep at most 1/4 (max 4)."""
    value = value or ""
    keep = min(4, len(value) // 4) if len(value) >= 12 else 0
    return value[:keep] + "…[redacted]" if keep else "[redacted]"


SECRET_KEYS = (r"client[_-]?secret|password[_-]?secret|password|passwd|pwd|api[_-]?key|access[_-]?key|secret[_-]?key|"
               r"subscription[_-]?key|ocp-apim-subscription-key|x-api-key|x-functions-key|client[_-]?key|serviceprincipalkey|appsecret|"
               r"access[_-]?token|refresh[_-]?token")
QUERY_SEP = r"(?:[?&]|&amp;|&#0*38;|\\u0026)"
SCRUB_PATTERNS = (
    re.compile(r"(://[^/\s:@?#\"<>]{1,256}:)([^@\s/?#\"<>]{1,256})(?=@)"),
    re.compile(r"(://)([^/\s:@?#\"<>]{1,256})(?=@)"),  # a token as the whole userinfo (https://TOKEN@host)
    re.compile(r"(?i)(" + QUERY_SEP + r"(?:sig|signature|code|access_token|token|client_secret|api-key|apikey|key|password)=)([^&\s\"'#<>\\]+)"),
    re.compile(r"(?i)(\b(?:AccountKey|SharedAccessKey|SharedAccessSignature|Password|Pwd|ClientSecret|Secret)\s*=\s*)([^;\"'\s]+)"),
    re.compile(r"(?i)((?<![A-Za-z0-9-])(?:" + SECRET_KEYS + r")[\"']?\s*[:=]\s*)(\"(?:[^\"\\\n]|\\.)*\"|'[^'\n]*')"),
    re.compile(r"(?i)((?<![A-Za-z0-9-])(?:" + SECRET_KEYS + r")[\"']?\s*[:=]\s*[\"']?)([^\s\"',;}]+)"),
    re.compile(r"(?i)((?<![\w-])(?:--clientSecret|-cs|--password)\s+)(\"[^\"\n]*\"|'[^'\n]*'|[^\s\"']+)"),
    re.compile(r"(\bBearer\s+)([A-Za-z0-9\-_.~+/]{8,}=*)"),
    re.compile(r"()\b(eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"),
    re.compile(r"()\b(gh[pousr]_[A-Za-z0-9]{36,})\b"),
    re.compile(r"()(-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----[^\n]*)"),
)
# Only expression / variable / placeholder syntax at the very start of a value is kept readable.
SCRUB_KEEP = re.compile(r"^(?:@\{|@[A-Za-z_][\w.]*\(|\$\{\{|\$\(|#\{.*\}#?$|\{\{.*\}\}$|__\w+__$|<[^<>]*>$|"
                        r"\[[^\[\]]*\]$|%\w+%$|\*+$|(?:true|false|null|none)$|(?:secrets|variables|vars|parameters)[.(\[]|"
                        r".*\[redacted\]$)", re.I)


def _scrub_match(match):
    value = match.group(2)
    quote = value[0] if value[:1] in ("'", '"') and len(value) >= 2 and value[-1] == value[0] else ""
    inner = value[1:-1] if quote else value
    if match.group(1).startswith("://"):
        # A password in a URL is literal wherever the URL is stored; only masks and placeholders stay readable.
        keep = re.match(r"^(?:\*+|<[^<>]*>|\{[^{}]*\}|.*\[redacted\])$", inner)
    else:
        keep = SCRUB_KEEP.search(inner)
    if not inner or keep:
        return match.group(0)
    return match.group(1) + quote + redact(inner) + quote


def scrub(text):
    """Redact credential values inside free text (keys and URLs stay readable). Applied to all evidence and details."""
    if not text:
        return text
    for pattern in SCRUB_PATTERNS:
        text = pattern.sub(_scrub_match, text)
    return mask_urls(text)


def shorten(value, limit=180):
    value = re.sub(r"\s+", " ", value or "").strip()
    return value if len(value) <= limit else value[: limit - 1] + "…"


class Findings:
    def __init__(self):
        self.items = []
        self._seen = set()
        self._per_file = {}
        self._overflow = {}

    def add(self, rule_id, file=None, line=None, evidence=None, detail=None, solution=None, severity=None,
            extra_tags=(), component=None):
        rule = RULES[rule_id]
        evidence, detail, component = scrub(evidence), scrub(detail), scrub(component)
        key = (rule_id, file, line, solution, shorten(evidence or "", 120), component, detail if not evidence else None)
        if key in self._seen:
            return
        self._seen.add(key)
        severity = severity or rule["severity"]
        tags = list(rule["tags"])
        for tag in extra_tags:
            if tag not in tags:
                tags.append(tag)
        bucket = (rule_id, file)
        count = self._per_file.get(bucket, 0)
        if file and count >= MAX_FINDINGS_PER_RULE_PER_FILE:
            extra = self._overflow.setdefault(bucket, {"count": 0, "severity": severity, "tags": []})
            extra["count"] += 1
            if SEVERITY_ORDER[severity] < SEVERITY_ORDER[extra["severity"]]:
                extra["severity"] = severity
            extra["tags"] += [t for t in tags if t not in extra["tags"]]
            return
        self._per_file[bucket] = count + 1
        self.items.append({
            "rule_id": rule_id,
            "severity": severity,
            "category": rule["category"],
            "title": rule["title"],
            "solution": solution,
            "component": component,
            "file": file,
            "line": line,
            "evidence": shorten(evidence or "", 240) or None,
            "detail": detail,
            "why": rule["why"],
            "remediation": rule["fix"],
            "reference": rule["reference"],
            "tags": tags,
        })

    def finalize(self):
        for (rule_id, file), extra in sorted(self._overflow.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
            rule = RULES[rule_id]
            self.items.append({
                "rule_id": rule_id, "severity": extra["severity"], "category": rule["category"],
                "title": rule["title"] + " (additional occurrences)", "solution": None, "component": None,
                "file": file, "line": None, "evidence": None,
                "detail": "{} more occurrence(s) of {} in this file were suppressed.".format(extra["count"], rule_id),
                "why": rule["why"], "remediation": rule["fix"], "reference": rule["reference"], "tags": extra["tags"],
            })
        self.items.sort(key=lambda f: (SEVERITY_ORDER.get(f["severity"], 9), f["rule_id"], f["file"] or "", f["line"] or 0))
        return self.items

# =============================================================================
# Detection patterns
# =============================================================================

HOST_CHARS = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
RE_DATAVERSE = re.compile(r"\b(?:https?://)?(" + HOST_CHARS + r")\.(?:api\.)?crm\d*\.(?:dynamics\.com|microsoftdynamics\.us|appsplatform\.us|dynamics\.cn|microsoftdynamics\.de)\b[^\s\"'<>\\,)]*", re.I)
RE_SHAREPOINT = re.compile(r"\bhttps?://" + HOST_CHARS + r"\.sharepoint\.(?:com|us|de|cn)(?:/[^\s\"'<>\\,)]*)?", re.I)
RE_SHAREPOINT_BARE = re.compile(r"(?<![\w./-])" + HOST_CHARS + r"\.sharepoint\.(?:com|us|de|cn)(?:/sites/[^\s\"'<>\\,)]*)?", re.I)
RE_PP_ENV = re.compile(
    r"(?:make|apps|create|make\.preview)\.powerapps\.com/(?:environments/|play/e/)[^\s\"'<>\\]+"
    r"|apps\.powerapps\.com/play/" + GUID_RE + r"[^\s\"'<>\\]*"
    r"|(?:make\.powerautomate\.com|flow\.microsoft\.com)/(?:manage/)?environments/[^\s\"'<>\\]+"
    r"|\b" + HOST_CHARS + r"\.environment\.api\.powerplatform\.com[^\s\"'<>\\]*", re.I)
RE_DEFAULT_ENV = re.compile(r"\bDefault-" + GUID_RE + r"\b", re.I)
# URLs are found as linear tokens and then classified in Python, so no pattern backtracks across a long untrusted string.
RE_URL_TOKEN = re.compile(r"https?://[^\s\"'<>\\]+", re.I)
RE_URL_USERINFO = re.compile(r"(?<=://)[^/\s:@?#\"<>]{1,256}:[^@\s/?#\"<>]{1,256}@")
CALLBACK_HOSTS = ("logic.azure.com", "environment.api.powerplatform.com", "azure-api.net")
RE_SIG_PARAM = re.compile(QUERY_SEP + r"sig=[A-Za-z0-9%_\-]{10,}", re.I)


def is_signed_callback(token):
    low = token.lower()
    return any(host in low for host in CALLBACK_HOSTS) and bool(RE_SIG_PARAM.search(token))


WEBHOOK_HINTS = ("webhook", "hooks.", "/hooks/")
RE_URL_PARTS = re.compile(r"(?i)^(https?://[^/?#\s]+)([^?#\s]*)(\?[^#\s]*)?(#\S*)?$")
OPAQUE_SEGMENT = re.compile(r"^(?=[^\d]*\d)(?=[^A-Za-z]*[A-Za-z])[A-Za-z0-9_\-+=.~%:]{16,}$")  # ":" for bot123:token paths


def mask_url(url):
    """
    A URL that is safe to print: webhook URLs (Teams, Slack, Discord… embed their credential in the path) keep only the
    host, opaque path segments (16+ characters mixing letters and digits, other than GUIDs) and all query values are hidden.
    """
    match = RE_URL_PARTS.match(url)
    if not match or "…[redacted:" in url:  # a webhook URL masked by an earlier pass (scrub runs again on final output)
        return url
    base, path, query, fragment = match.group(1), match.group(2) or "", match.group(3) or "", match.group(4) or ""
    # All user information is hidden (a token can be the whole userinfo: https://TOKEN@host); the host stays readable.
    base = re.sub(r"(?<=://)[^/@]*@", "[redacted]@", base)
    if any(hint in url.lower() for hint in WEBHOOK_HINTS):
        return base + ("/…[redacted: webhook URL]" if path.strip("/") or query else "")
    path = "/".join("[redacted]" if OPAQUE_SEGMENT.match(seg) and not GUID_ONLY.match(seg) else seg for seg in path.split("/"))
    query = re.sub(r"=[^&]+", "=[redacted]", query)
    return base + path + query + ("#[redacted]" if fragment else "")


def mask_urls(text):
    """Applied by scrub() to every finding: webhook paths, opaque path segments and query values are credentials-risky."""
    return RE_URL_TOKEN.sub(lambda m: mask_url(m.group(0)), text) if text and "://" in text else text
RE_AZURE = re.compile(r"\b(?:https?://)?(" + HOST_CHARS + r")\.(vault\.azure\.net|servicebus\.windows\.net|blob\.core\.windows\.net|table\.core\.windows\.net|queue\.core\.windows\.net|file\.core\.windows\.net|dfs\.core\.windows\.net|database\.windows\.net|azurewebsites\.net|azure-api\.net|cognitiveservices\.azure\.com|openai\.azure\.com|search\.windows\.net|documents\.azure\.com|azurecr\.io|eventgrid\.azure\.net|azure-devices\.net|redis\.cache\.windows\.net)\b[^\s\"'<>\\,)]*", re.I)
RE_URL = re.compile(r"\bhttps?://([a-z0-9.-]+)(?::\d+)?[^\s\"'<>\\,)]*", re.I)
RE_LOCALHOST = re.compile(r"\bhttps?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?[^\s\"'<>\\]*", re.I)
RE_EMAIL = re.compile(r"(?<![\w.%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}\b")
RE_TENANT = re.compile(r"login\.microsoftonline\.(?:com|us)/(" + GUID_RE + r"|[a-z0-9-]+\.onmicrosoft\.com)|(?<![@\w.-])[a-z0-9-]+\.onmicrosoft\.com\b", re.I)
RE_RECORD_BIND = re.compile(r"/?(?<!\w)(\w+)\((" + GUID_RE + r")\)")
RE_FILTER_GUID = re.compile(r"\b(?:eq|ne)\s+'?(" + GUID_RE + r")'?", re.I)
RE_ENV_IDENTITY = re.compile(r"workflow\(\)\??\[\s*'tags'\s*\]\??\[\s*'environmentName'\s*\]", re.I)
RE_STAGE_LITERAL = "|".join(ENV_TOKENS)
RE_STAGE_COMPARE = re.compile(
    r"(?:===?|!==?|<>|(?<![<>!=])=(?!=)|\beq\b|\bne\b)\s*['\"](" + RE_STAGE_LITERAL + r")['\"]"
    r"|['\"](" + RE_STAGE_LITERAL + r")['\"]\s*(?:===?|!==?|<>|(?<![<>!=])=(?!=)|\beq\b)"
    r"|\b(?:equals|contains|startsWith|endsWith|Find|StartsWith|EndsWith)\s*\((?:[^()]|\([^()]*\)){0,120}?['\"](" + RE_STAGE_LITERAL + r")['\"]",
    re.I)
RE_XAML_ENTITYREF = re.compile(r"EntityReference\(\s*\"(\w+)\"\s*,\s*New\s+(?:System\.)?Guid\(\s*\"(" + GUID_RE + r")\"\s*\)", re.I)
RE_KEYVAULT_REF = re.compile(r"^/subscriptions/[^/]+/resourceGroups/[^/]+/providers/Microsoft\.KeyVault/vaults/[^/]+/secrets/[^/]+(?:/[^/]+)?$", re.I)
RE_MS_GENERATED = re.compile(r"https://(?:docserverpwa|pafeblob|pafe|paeu|pawu|appresources)[a-z0-9]*\.blob\.core\.windows\.net/[^\s\"'<>\\]*", re.I)
RE_TEAMS_THREAD = re.compile(r"^19:[A-Za-z0-9_\-]+@thread\.(?:tacv2|skype|v2)$")
M365_ID_KEY = re.compile(r"(?i)(?:^|/)(?:team|teamid|groupid|group|channel|channelid|planid|plan|bucketid|driveid|drive|"
                         r"siteid|calendarid|chatid|conversationid|threadid|mailboxid|folderid)$")
SOLUTION_COMPONENT_SETS = {"workflows", "msdyn_aimodels", "msdyn_aiconfigurations", "environmentvariabledefinitions",
                           "connectionreferences", "roles", "systemforms", "savedqueries", "webresourceset", "solutions",
                           "botcomponents", "bots", "canvasapps", "appmodules", "sitemaps", "templates", "msdyn_aitemplates"}
RE_PLACEHOLDER = re.compile(r"^\s*(?:#\{.+\}#|__.+__|\$\(.+\)|\$\{\{.+\}\}|\$\{.+\}|\{\{.+\}\}|@@.+@@|<.+>|%.+%|\[.+\])\s*$")

SECRET_PATTERNS = [
    ("connection string account key", re.compile(r"(?:AccountKey|SharedAccessKey)=([A-Za-z0-9+/=]{20,})", re.I),
     ("accountkey", "sharedaccesskey")),
    ("SAS signature", re.compile(QUERY_SEP + r"sig=([A-Za-z0-9%+/=_-]{20,})", re.I), ("sig=",)),
    ("JSON web token", re.compile(r"\b(eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"), ("eyj",)),
    ("private key", re.compile(r"(-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----)"), ("-----begin",)),
    ("GitHub token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,})\b"), ("ghp_", "gho_", "ghu_", "ghs_", "ghr_")),
    ("bearer token", re.compile(r"\bBearer\s+([A-Za-z0-9\-_.~+/]{30,}=*)"), ("bearer ",)),
    ("credential assignment", re.compile(
        r"(?i)[\"']?(?<![A-Za-z0-9])(client[_-]?secret|password|passwd|pwd|api[_-]?key|apikey|access[_-]?key|secret[_-]?key|subscription[_-]?key|"
        r"ocp-apim-subscription-key|x-api-key|x-functions-key|client[_-]?key)\b[\"']?\s*[:=]\s*"
        r"(?:\"((?:[^\"\\\n]|\\.){1,256})\"|'([^'\n]{1,256})')"),  # any non-empty literal: short passwords are credentials too
     ("secret", "password", "passwd", "pwd", "apikey", "api_key", "api-key", "access_key", "access-key", "accesskey",
      "subscription", "functions-key", "client_key", "client-key", "clientkey")),
    ("password in connection string", re.compile(r"(?i)\b(?:password|pwd)=([^;\"'\s]{6,})"), ("password=", "pwd=")),
    ("password in URL", re.compile(r"://[^/\s:@?#\"<>]{1,256}:([^@\s/?#\"<>]{3,256})@"), ("://",)),  # ' is valid in userinfo
]
# Code or expressions that assemble a URL from quoted pieces ('https://' + user + ':' + pass + '@' ...), not a literal URL.
RE_STRING_ASSEMBLY = re.compile(r"'\s*[+,)&]|[+,(&]\s*'|:'|'@|'$")
# Only expression, variable, mask and wrapped-placeholder syntax is excluded. Values that merely look like samples
# ("changeme", "sample...", "test") are still reported: the label is not evidence that the value was never valid.
_SECRET_EXCLUDE_COMMON = (r"@\{|@[A-Za-z_][\w.]*\(|\$\{\{|\$\(|#\{.*\}#?$|\{\{.*\}\}$|__\w+__$|"
                          r"(?:parameters|variables|body|outputs|triggerBody|triggerOutputs|item|items|environment|secrets|vars)\s*[(.\[]|"
                          r"(?:true|false|null|none|string|password|securestring|secureobject)$|\*+$|x+$|•+$|<[^<>]+>$|\[[^\[\]]+\]$|"
                          r"%[^%]+%$|\{[^{}]+\}$")
SECRET_VALUE_EXCLUDE = re.compile(r"^(?:" + _SECRET_EXCLUDE_COMMON + r"|\$\{|\$env:|\$[A-Za-z_]\w*$)", re.I)
# Solution content (flows, apps, web resources...) is never shell-expanded: $name and ${name} there are literal text.
SECRET_VALUE_EXCLUDE_STATIC = re.compile(r"^(?:" + _SECRET_EXCLUDE_COMMON + r")", re.I)
# UI text assigned to a credential-named key ("lbl_password": "Enter your password", "Password:"), not a credential:
# a short phrase of letters that names the credential and contains a typical form-label word.
CREDENTIAL_NOUN = re.compile(r"(?i)\b(?:password|passwords|passwd|passcode|pin|secret|key)\b")
CREDENTIAL_LABEL_WORDS = re.compile(r"(?i)\b(?:enter|entered|your|please|confirm|required|invalid|incorrect|wrong|must|re-enter|"
                                    r"current|new|old|show|hide|forgot|forgotten|reset|change|match|empty|missing|type|try|"
                                    r"least|minimum|maximum|length|long|characters?|contains?|letters?|digits?|numbers?|"
                                    r"symbols?|uppercase|lowercase|special)\b")
CREDENTIAL_KEY_WORDS = {"password", "passwd", "pwd", "secret", "clientsecret", "apikey", "accesskey", "secretkey",
                        "subscriptionkey", "clientkey"}
# A property whose name ends with a credential word ("password", "db_password", "clientSecret", "x-api-key").
CREDENTIAL_KEY_NAME = re.compile(r"(?i)(?:^|[_\-.]|(?<=[a-z]))(?:client[_-]?secret|password|passwd|pwd|api[_-]?key|access[_-]?key|"
                                 r"secret[_-]?key|subscription[_-]?key|functions-key|client[_-]?key|secret)$")
UI_WORD = re.compile(r"^(?:[A-Za-z]+(?:['-][A-Za-z]+)*|\d{1,3})$")


def is_ui_label(value):
    if re.search(r"\s", value):
        # Form labels and validation messages: plain words (and small numbers such as "8 characters") that name the
        # credential and use a form word. Tokens mixing letters with digits or symbols mean it may be a passphrase.
        tokens = [t.strip(".,:;!?()\"") for t in value.split()]
        return (all(t == "" or (UI_WORD.match(t) and len(t) < 16) for t in tokens) and
                bool(CREDENTIAL_NOUN.search(value)) and bool(CREDENTIAL_LABEL_WORDS.search(value)))
    return re.sub(r"[^a-z]", "", value.lower()) in CREDENTIAL_KEY_WORDS and bool(re.match(r"^[A-Za-z]+[\s:.!?*]*$", value))

MS_INFRA_HOSTS = ("microsoft.com", "microsoftonline.com", "azurefd.net", "azureedge.net", "aka.ms", "office.com",
                  "office365.com", "office.net", "w3.org", "schema.org", "json-schema.org", "xmlsoap.org", "openxmlformats.org",
                  "msecnd.net", "powerapps.com", "powerautomate.com", "powerplatform.com", "dynamics.com", "live.com",
                  "windows.net", "azure.com", "sharepoint.com", "bing.com", "githubusercontent.com", "github.com",
                  "visualstudio.com", "outlook.com", "skype.com", "teams.microsoft.com", "gstatic.com", "googleapis.com",
                  "cloudflare.com", "jsdelivr.net", "unpkg.com", "schemas.microsoft.com")
EMAIL_DOMAIN_EXCLUDE = ("example.com", "example.org", "contoso.com", "fabrikam.com", "domain.com", "email.com", "test.com",
                        "sample.com", "company.com", "yourdomain.com", "xyz.com")


def host_has_stage_token(host):
    labels = re.split(r"[.\-_]", host.lower())
    return any(label in ENV_TOKEN_SET for label in labels[:-1])


def is_ms_infra(host):
    host = host.lower()
    return any(host == h or host.endswith("." + h) for h in MS_INFRA_HOSTS)


def anchored(pattern, value, low, anchors, before=130, after=700):
    """
    Run 'pattern' only around occurrences of literal anchors (found with str.find, which is fast).
    Short strings are scanned directly. Match offsets stay absolute because finditer(pos, endpos) is used.
    """
    if len(value) < 4096:
        if any(a in low for a in anchors):
            yield from pattern.finditer(value)
        return
    # Windows are merged as they are found (occurrences of one anchor arrive in order), so a repetitive string keeps a
    # handful of ranges instead of one tuple per occurrence.
    merged = []
    for anchor in anchors:
        ranges, pos = [], low.find(anchor)
        while pos >= 0:
            start, end = max(0, pos - before), min(len(value), pos + len(anchor) + after)
            if ranges and start <= ranges[-1][1]:
                ranges[-1][1] = max(ranges[-1][1], end)
            else:
                ranges.append([start, end])
            pos = low.find(anchor, pos + 1)
        merged.extend(ranges)
    if not merged:
        return
    merged.sort()
    spans = [merged[0]]
    for start, end in merged[1:]:
        if start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    for start, end in spans:
        yield from pattern.finditer(value, start, end)


STAGE_QUOTED = tuple(q + t + q for t in ENV_TOKENS for q in ("'", '"'))


def secret_hits(text, expand=True):
    """
    (start, kind, value) of credentials in text. 'expand' is True for pipelines and scripts, where $name and ${name}
    are variables; solution content is never shell-expanded, so there they are literal values.
    """
    exclude = SECRET_VALUE_EXCLUDE if expand else SECRET_VALUE_EXCLUDE_STATIC
    hits = []
    low = text.lower()
    for label, pattern, hints in SECRET_PATTERNS:
        for match in anchored(pattern, text, low, hints, before=200, after=600):
            value = match.group(match.lastindex or 0)
            if label == "credential assignment":
                value = match.group(2) if match.group(2) is not None else match.group(3)
                # Quoted values may contain spaces (passphrases); only short form-label phrases are UI text. A GUID-shaped
                # value assigned to a credential name is a credential (many API keys are GUIDs).
                if exclude.search(value) or RE_KEYVAULT_REF.match(value) or is_ui_label(value) or \
                        not re.search(r"[A-Za-z0-9]", value):  # whitespace or punctuation only is not a credential
                    continue
            if label == "password in connection string" and exclude.search(value):
                continue
            if label == "password in URL" and (exclude.search(value) or RE_STRING_ASSEMBLY.search(match.group(0))):
                continue  # a placeholder such as {password}, or a URL built from string pieces; digits are a password
            hits.append((match.start(), label, value))
    return hits


class SpanSet:
    """
    Disjoint, sorted character spans with O(log n) overlap checks (claimed matches in classify_string).
    Spans added during a pattern pass are buffered and merged once by commit() before the next pass. Matches of one
    pattern never overlap each other, so checking only committed spans gives the same answer without per-insert shifts.
    """

    def __init__(self):
        self.starts, self.ends = [], []
        self.pending = []

    def add(self, start, end):
        self.pending.append((start, end))

    def commit(self):
        if not self.pending:
            return
        spans = sorted(list(zip(self.starts, self.ends)) + self.pending)
        self.pending = []
        starts, ends = [], []
        for start, end in spans:
            if starts and start <= ends[-1]:
                ends[-1] = max(ends[-1], end)
            else:
                starts.append(start)
                ends.append(end)
        self.starts, self.ends = starts, ends

    def overlaps(self, start, end):
        """True when 'start' falls inside a committed span or 'end' falls inside (start, end] of one."""
        i = bisect.bisect_right(self.starts, start) - 1
        if i >= 0 and start < self.ends[i]:
            return True
        j = bisect.bisect_left(self.starts, end) - 1
        return j >= 0 and end <= self.ends[j]

    def contains(self, pos):
        self.commit()
        i = bisect.bisect_right(self.starts, pos) - 1
        return i >= 0 and pos < self.ends[i]


def classify_string(value, context="generic"):
    """
    Return a list of (rule_id, evidence, start_offset) tuples describing environment-specific
    values or secrets inside a single string. 'context' tunes noisy rules:
    generic | flow | canvas | bot | webresource | envvar | xaml | connector.
    Patterns only run around literal anchors so large canvas/web resource files stay fast.
    """
    hits = []
    if not value or len(value) < 6:
        return hits
    low = value.lower()
    claimed = SpanSet()
    generated = SpanSet()
    callbacks = SpanSet()

    def find(pattern, *anchors, **kw):
        claimed.commit()  # start of a new pattern pass
        return anchored(pattern, value, low, anchors, **kw)

    def claim(match):
        claimed.add(match.start(), match.end())

    def overlaps(match):
        return claimed.overlaps(match.start(), match.end())

    for match in find(RE_MS_GENERATED, "blob.core.windows.net", before=200, after=1500):
        claim(match)
        generated.add(match.start(), match.end())
    for match in find(RE_URL_TOKEN, "appdynamicresources", before=200, after=1500):
        if "appdynamicresources/" in match.group(0).lower():
            claim(match)
            generated.add(match.start(), match.end())
    for match in find(RE_URL_TOKEN, "sig=", before=1500, after=200):
        if is_signed_callback(match.group(0)):
            hits.append(("URL-004", scrub(match.group(0)), match.start()))
            claim(match)
            callbacks.add(match.start(), match.end())
    for match in find(RE_URL_USERINFO, "://"):
        claim(match)  # user:password@host is reported as SEC-001 below, never as an email address
    claimed.commit()
    for start, label, secret in secret_hits(value, expand=False):
        if label == "SAS signature" and (callbacks.contains(start) or generated.contains(start)):
            continue
        hits.append(("SEC-001", "{}: {}".format(label, redact(secret)), start))
        if label in ("credential assignment", "password in connection string"):
            # The credential's text is never also reported (and printed) as an email address, URL or identifier.
            end = value.find(secret, start)
            claimed.add(start, end + len(secret) if end >= 0 else start + 1)
    for match in find(RE_DEFAULT_ENV, "default-"):
        hits.append(("STG-004", match.group(0), match.start()))
        claim(match)
    for match in find(RE_PP_ENV, "powerapps.com", "powerautomate.com", "flow.microsoft.com", "powerplatform.com"):
        if not overlaps(match):
            hits.append(("URL-003", match.group(0), match.start()))
            claim(match)
    for match in find(RE_DATAVERSE, "dynamics.", "appsplatform.us"):
        if not overlaps(match) and match.group(1).lower() not in ("org", "yourorg", "contoso", "myorg", "orgname", "example"):
            hits.append(("URL-001", match.group(0), match.start()))
            claim(match)
    for pattern in (RE_SHAREPOINT, RE_SHAREPOINT_BARE):
        for match in find(pattern, ".sharepoint."):
            if not overlaps(match) and not re.match(r"(?:https?://)?(?:contoso|fabrikam|tenant|yourtenant|example)\.", match.group(0), re.I):
                hits.append(("URL-002", match.group(0), match.start()))
                claim(match)
    for match in find(RE_AZURE, "windows.net", "azure.net", "azurewebsites", "azure-api", "azure.com", "azurecr.io", "azure-devices"):
        if not overlaps(match):
            hits.append(("URL-010", match.group(0), match.start()))
            claim(match)
    for match in find(RE_LOCALHOST, "localhost", "127.0.0.1", "[::1]"):
        if not overlaps(match):
            hits.append(("STG-003", match.group(0), match.start()))
            claim(match)
    for match in find(RE_URL, "http", before=2):
        if overlaps(match):
            continue
        host = match.group(1)
        if not is_ms_infra(host) and host_has_stage_token(host):
            hits.append(("URL-005", match.group(0), match.start()))
            claim(match)
    for match in find(RE_TENANT, "onmicrosoft", "microsoftonline"):
        if not overlaps(match):
            hits.append(("URL-008", match.group(0), match.start()))
            claim(match)
    if context in ("flow", "xaml", "bot", "envvar", "canvas"):
        for match in find(RE_EMAIL, "@", before=80, after=280):
            if overlaps(match):
                continue
            domain = match.group(0).split("@", 1)[1].lower()
            if domain in EMAIL_DOMAIN_EXCLUDE or domain.endswith((".png", ".jpg", ".svg", ".gif")) or \
                    domain.startswith(("odata.", "microsoft.dynamics", "mscrm.")) or \
                    domain.endswith((".formattedvalue", ".lookuplogicalname", ".associatednavigationproperty")):
                continue
            hits.append(("URL-007", match.group(0), match.start()))
    if context in ("flow", "canvas", "webresource", "bot"):
        for match in find(RE_STAGE_COMPARE, *STAGE_QUOTED, before=160, after=30):
            hits.append(("STG-001", match.group(0), match.start()))
    if context == "flow":
        for match in find(RE_ENV_IDENTITY, "environmentname"):
            hits.append(("STG-002", match.group(0), match.start()))
    if context == "xaml":
        for match in find(RE_XAML_ENTITYREF, "entityreference"):
            hits.append(("URL-006", match.group(0), match.start()))
    return hits

# =============================================================================
# Solution model and discovery
# =============================================================================

XML_NON_SOLUTION_DIRS = {".github", ".azuredevops", ".pipelines", "pipelines", "pipeline", "deploy", "deployment",
                         "deployments", "settings", "deploymentsettings", "docs", "documentation", "tests", "test",
                         "scripts", "tools", "build", "dist", "artifacts", "out"}


class Solution:
    def __init__(self, fmt, root, manifest_path):
        self.fmt = fmt
        self.root = root
        self.manifest_path = manifest_path
        self.name = None
        self.display_name = None
        self.version = None
        self.managed = None
        self.publisher = None
        self.prefix = None
        self.root_components = []
        self.missing_deps = []
        self.component_paths = None
        self.files = []
        self.connection_refs = {}
        self.env_vars = {}
        self.flows = {}
        self.canvas_apps = []
        self.connectors = []
        self.bots = []
        self.cr_usage = {}
        self.env_usage = {}
        self.structured_env_refs = {}
        self.text_cache = {}
        self.handled_files = set()

    def rel(self, path, repo_root):
        return os.path.relpath(path, repo_root).replace("\\", "/")


def note_link(path):
    note_skip(path, "symbolic link; not followed, its target was not scanned")


# Only links that could be reviewable input are coverage gaps; an unrelated link (CLAUDE.md -> AGENTS.md, a shared docs
# folder outside the solution) is not followed and not reported.
LINK_REPORT_EXTENSIONS = tuple(sorted(TEXT_EXTENSIONS | {".zip", ".msapp", ".ps1", ".psm1", ".sh", ".cmd", ".bat"}))


def regular_files(dirpath, dirnames, filenames, in_solution=False):
    """
    Regular files of one os.walk step. Links are never followed. Linked files with a reviewable extension are reported
    (SCN-001); linked folders are reported inside solution folders (non-solution folders are pruned before this).
    """
    linked = [name for name in dirnames if os.path.islink(os.path.join(dirpath, name))]
    if in_solution:
        for name in linked:
            note_link(os.path.join(dirpath, name))
    dirnames[:] = [name for name in dirnames if name not in linked]
    for name in filenames:
        path = os.path.join(dirpath, name)
        try:
            mode = os.lstat(path).st_mode
        except OSError:
            if name.lower().endswith(LINK_REPORT_EXTENSIONS):
                note_skip(path, "cannot be read (file disappeared or access denied); not scanned")
            continue
        if stat.S_ISREG(mode) and not os.path.islink(path):
            yield name, path
        elif name.lower().endswith(LINK_REPORT_EXTENSIONS):
            # Links are never followed; named pipes and devices are never opened (reading one can block forever).
            if stat.S_ISLNK(mode) or os.path.islink(path):
                note_link(path)
            else:
                note_skip(path, "not a regular file (pipe, socket or device); not read")


# Inside solution content only tool and editor folders are skipped: bin, node_modules or packages under a component
# folder (for example WebResources) are deployable content. Repository-wide exclusions apply at the solution root only.
SOLUTION_SKIP_DIRS = {".git", "__pycache__", ".vs", ".idea", ".vscode", ".venv", "venv"}


def in_component(dirpath, top):
    """True below a solution component folder (WebResources, CanvasApps, Workflows...)."""
    rel = os.path.relpath(dirpath, top).replace("\\", "/")
    return rel != "." and any(part.lower() in COMPONENT_DIR_NAMES for part in rel.split("/"))


def walk_files(root, skip_dirs=SKIP_DIRS, in_solution=False, top=None):
    """Yield regular files under root. Symbolic links are skipped (see regular_files) so content cannot point outside."""
    for dirpath, dirnames, filenames in os.walk(root, onerror=walk_error):
        relaxed = in_solution and in_component(dirpath, top or root)
        dirnames[:] = [d for d in dirnames if d not in (SOLUTION_SKIP_DIRS if relaxed else skip_dirs)]
        for _, path in regular_files(dirpath, dirnames, filenames, in_solution):
            yield path


def is_within(path, root):
    real_path = os.path.normcase(os.path.realpath(path))
    real_root = os.path.normcase(os.path.realpath(root))
    return real_path == real_root or real_path.startswith(real_root.rstrip(os.sep) + os.sep)


SAFE_NAME = re.compile(r"^(?!\.{1,2}$)[A-Za-z0-9_.\-]+$")
ROOT_ARTIFACT_EXTENSIONS = (".yml", ".yaml", ".json", ".ps1", ".psm1", ".sh", ".cmd", ".bat", ".md")


def open_zip(path):
    """
    zipfile.ZipFile after a preflight of the central directory, located exactly as zipfile does it (the zip64 record
    is used whenever its locator is present). ZipFile() reads the whole directory and creates one object per record,
    so a directory over 64 MB or with more records than the scan budget is rejected first; the records are counted,
    not taken from the declared total.
    """
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - 65557))
        tail = handle.read()
        pos = tail.rfind(b"PK\x05\x06")
        if pos < 0 or len(tail) - pos < 22:
            raise zipfile.BadZipFile("no end-of-central-directory record")
        eocd = size - len(tail) + pos
        cd_size = int.from_bytes(tail[pos + 12:pos + 16], "little")
        cd_offset = int.from_bytes(tail[pos + 16:pos + 20], "little")
        concat = eocd - cd_size - cd_offset
        if eocd >= 76:
            handle.seek(eocd - 20)
            if handle.read(4) == b"PK\x06\x07":
                handle.seek(eocd - 76)
                record = handle.read(56)
                if record[:4] == b"PK\x06\x06":
                    cd_size = int.from_bytes(record[40:48], "little")
                    cd_offset = int.from_bytes(record[48:56], "little")
                    concat = eocd - 76 - cd_size - cd_offset
        if cd_size > MAX_CENTRAL_DIRECTORY_BYTES:
            raise zipfile.LargeZipFile("member list of {} MB is over the scan budget".format(cd_size // (1024 * 1024)))
        handle.seek(max(0, cd_offset + concat))
        consumed, records = 0, 0
        while consumed < cd_size:
            header = handle.read(46)
            if len(header) < 46 or header[:4] != b"PK\x01\x02":
                break  # zipfile reports the damage itself
            extra = sum(int.from_bytes(header[i:i + 2], "little") for i in (28, 30, 32))
            handle.seek(extra, os.SEEK_CUR)
            consumed += 46 + extra
            records += 1
            if records > MAX_ZIP_ENTRIES:
                raise zipfile.LargeZipFile("archive has more than {} members, over the scan budget".format(MAX_ZIP_ENTRIES))
    return zipfile.ZipFile(path)


def walk_error(error):
    note_skip(getattr(error, "filename", None), "folder could not be listed ({}); its contents were not scanned".format(
        error.__class__.__name__))


def discover_solutions(scan_root):
    found = []
    for dirpath, dirnames, filenames in os.walk(scan_root, onerror=walk_error):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        base = os.path.basename(dirpath)
        lower = {name.lower(): name for name, _ in regular_files(dirpath, dirnames, filenames)}
        if base.lower() == "other" and "solution.xml" in lower and "customizations.xml" in lower:
            found.append(Solution("xml", os.path.dirname(dirpath), os.path.join(dirpath, lower["solution.xml"])))
        elif base.lower() == "other" and ("solution.xml" in lower) != ("customizations.xml" in lower):
            note_skip(os.path.join(dirpath, lower.get("solution.xml") or lower["customizations.xml"]),
                      "unpacked solution folder lacks {}; the solution was not reviewed".format(
                          "Customizations.xml" if "solution.xml" in lower else "Solution.xml"))
        if "solution.yml" in lower and os.path.basename(os.path.dirname(dirpath)).lower() == "solutions":
            repo = os.path.dirname(os.path.dirname(dirpath))
            found.append(Solution("yaml", repo, os.path.join(dirpath, lower["solution.yml"])))
    return found


def load_companion(path, root, what):
    return mapping(load_structured(path), path, what) if safe_file(path, root) else {}


def load_manifest(sol):
    rc_source = md_source = sol.manifest_path
    if sol.fmt == "xml":
        _, data = parse_xml_file(sol.manifest_path)
        manifest = mapping(dig(data, "SolutionManifest"), sol.manifest_path, "solution manifest")
        publisher = mapping(manifest.get("Publisher"), sol.manifest_path, "publisher")
        root_components = as_list(dig(manifest, "RootComponents", "RootComponent"))
        missing = as_list(dig(manifest, "MissingDependencies", "MissingDependency"))
    else:
        data = mapping(load_structured(sol.manifest_path), sol.manifest_path, "solution manifest")
        manifest = mapping(dig(data, "ImportExportXml", "SolutionManifest") or dig(data, "SolutionManifest"),
                           sol.manifest_path, "solution manifest")
        publisher = dict(mapping(manifest.get("Publisher"), sol.manifest_path, "publisher"))
        sol_dir = os.path.dirname(sol.manifest_path)
        pub_name = s(publisher.get("UniqueName"))
        if pub_name and SAFE_NAME.match(pub_name):
            pub_file = os.path.join(sol.root, "publishers", pub_name, "publisher.yml")
            pub_data = load_companion(pub_file, sol.root, "publisher")
            publisher.update(mapping(pub_data.get("Publisher"), pub_file, "publisher"))
        rc_source = os.path.join(sol_dir, "rootcomponents.yml")
        rc = load_companion(rc_source, sol.root, "root components")
        root_components = as_list(dig(rc, "RootComponents", "RootComponent"))
        md_source = os.path.join(sol_dir, "missingdependencies.yml")
        md = load_companion(md_source, sol.root, "missing dependencies")
        if md:
            sol.missing_deps_file = md_source  # findings point at the declaration, not at solution.yml
        missing = as_list(dig(md, "MissingDependencies", "MissingDependency"))
        sc_path = os.path.join(sol_dir, "solutioncomponents.yml")
        sc = load_structured(sc_path) if safe_file(sc_path, sol.root) else None
        if sc is None:
            # Without the membership list every component folder in the repository would be attributed to this
            # solution. With other solutions in the same repository that would misattribute their components, so only
            # the solution folder itself is reviewed then.
            try:
                siblings = [d for d in os.listdir(os.path.dirname(sol_dir)) if d != os.path.basename(sol_dir) and
                            os.path.isfile(os.path.join(os.path.dirname(sol_dir), d, "solution.yml"))]
            except OSError:
                siblings = []
            if not os.path.lexists(sc_path):  # an unreadable or invalid file is already reported by the loader
                note_skip(sc_path, "solutioncomponents.yml is missing; component membership unknown, {}".format(
                    "only the solution folder was reviewed" if siblings else "every component folder in the repository was "
                    "attributed to this solution"))
            if siblings:
                sol.component_paths = []
        if sc is not None:
            sol.component_paths = []
            entries = as_list(dig(sc, "SolutionComponents", "Component")) if isinstance(sc, dict) else as_list(sc)
            for entry in entries:
                if isinstance(entry, dict):
                    path = s(entry.get("@path") or entry.get("Path") or entry.get("path"))
                else:
                    path = s(entry)
                if path:
                    path = path.replace("\\", "/").strip("/")
                    if os.path.isabs(path) or re.match(r"^[A-Za-z]:", path) or ".." in path.split("/"):
                        note_skip(os.path.join(sol_dir, "solutioncomponents.yml"),
                                  "component path '{}' points outside the solution and was ignored".format(path[:120]))
                        continue
                    sol.component_paths.append(path)
    sol.name = s(manifest.get("UniqueName"))
    names = as_list(dig(manifest, "LocalizedNames", "LocalizedName"))
    sol.display_name = s(names[0].get("@description")) if names and isinstance(names[0], dict) else sol.name
    sol.version = s(manifest.get("Version"))
    sol.managed = s(manifest.get("Managed"))
    sol.publisher = {"unique_name": s(publisher.get("UniqueName")), "prefix": s(publisher.get("CustomizationPrefix")),
                     "option_value_prefix": s(publisher.get("CustomizationOptionValuePrefix"))}
    sol.prefix = (sol.publisher["prefix"] or "").lower() or None
    sol.manifest = manifest
    for rc in root_components:
        if isinstance(rc, dict):
            sol.root_components.append({"type": s(rc.get("@type")), "schema": s(rc.get("@schemaName")),
                                        "id": s(rc.get("@id")), "behavior": s(rc.get("@behavior"))})
        elif rc is not None:
            note_skip(rc_source, "unexpected root component entry ({}); not read".format(type(rc).__name__))
    for dep in missing:
        if not isinstance(dep, dict):
            if dep is not None:
                note_skip(md_source, "unexpected missing dependency entry ({}); not read".format(type(dep).__name__))
            continue
        req = mapping(dep.get("Required"), md_source, "missing dependency")
        dpt = mapping(dep.get("Dependent"), md_source, "missing dependency")
        sol.missing_deps.append({
            "required_type": s(req.get("@type")), "required_schema": s(req.get("@schemaName")) or s(req.get("@id.uniquename")),
            "required_display": s(req.get("@displayName")), "required_solution": s(req.get("@solution")),
            "dependent_type": s(dpt.get("@type")), "dependent_schema": s(dpt.get("@schemaName")),
            "dependent_display": s(dpt.get("@displayName")),
            "required_keys": {v.lower() for k, v in req.items() if k.startswith("@") and isinstance(v, str) and k != "@solution"},
        })


def collect_files(sol):
    def wanted_at_root(dirpath, name):
        # Root-level pipelines, settings and docs belong to the repository, not to the solution package.
        return not (dirpath == sol.root and name.lower().endswith(ROOT_ARTIFACT_EXTENSIONS))

    if sol.fmt == "yaml":
        roots = [os.path.dirname(sol.manifest_path)]
        if sol.component_paths is not None:
            roots += [os.path.join(sol.root, p.replace("/", os.sep)) for p in sol.component_paths]
        else:
            roots = [sol.root]
        seen = set()
        for base in roots:
            if not os.path.lexists(base):
                continue
            if not is_within(base, sol.root):
                note_skip(base, "resolves outside the solution folder and was ignored")
                continue
            if os.path.islink(base):
                note_link(base)
                candidates = []
            elif os.path.isfile(base):
                candidates = [base]
            elif os.path.isdir(base):
                skip = SKIP_DIRS | (XML_NON_SOLUTION_DIRS if base == sol.root else set())
                candidates = [p for p in walk_files(base, skip, in_solution=True, top=sol.root)
                              if wanted_at_root(os.path.dirname(p), os.path.basename(p))]
            else:
                candidates = []
            for path in candidates:
                if path not in seen:
                    seen.add(path)
                    sol.files.append(path)
    else:
        for dirpath, dirnames, filenames in os.walk(sol.root, onerror=walk_error):
            dirnames[:] = [d for d in dirnames if d not in (SOLUTION_SKIP_DIRS if in_component(dirpath, sol.root) else SKIP_DIRS) and
                           not (dirpath == sol.root and d.lower() in XML_NON_SOLUTION_DIRS)]
            for name, path in regular_files(dirpath, dirnames, filenames, in_solution=True):
                if wanted_at_root(dirpath, name):
                    sol.files.append(path)


def path_parts(path):
    return [p.lower() for p in re.split(r"[\\/]", path)]


def text_of(sol, path):
    if path not in sol.text_cache:
        sol.text_cache[path] = read_text(path)
    return sol.text_cache[path]


def line_index(sol, path):
    """One LineIndex per file, built once (Customizations.xml is shared by many components)."""
    cache = sol.__dict__.setdefault("index_cache", {})
    if path not in cache:
        cache[path] = LineIndex(text_of(sol, path) or "")
    return cache[path]


RE_CR_DECLARATION = re.compile(r"(?i)connectionreferencelogicalname['\"]?\s*[=:]\s*['\"]?([^\s'\"<>]+)")


def cr_line(sol, path, logical):
    """Line of a connection reference declaration; all declarations in a file are located in one pass."""
    positions = sol.__dict__.setdefault("cr_positions", {})
    if path not in positions:
        found = {}
        for match in RE_CR_DECLARATION.finditer(text_of(sol, path) or ""):
            found.setdefault(match.group(1).lower(), match.start(1))
        positions[path] = found
    pos = positions[path].get(logical.lower())
    index = line_index(sol, path)
    return index.line_of(pos) if pos is not None else index.find(logical)


# ----------------------------------------------------------------------------- components
def mapping(data, path, what="file"):
    """Return data when it is a mapping; otherwise {} and an SCN-001 note (a list or scalar where a mapping is expected)."""
    if isinstance(data, dict):
        return data
    if data is not None:
        note_skip(path, "unexpected {} structure ({} instead of a mapping); not read".format(what, type(data).__name__))
    return {}


def safe_file(path, root):
    """A regular file inside 'root' (not a symbolic link and not resolving outside). Rejected links are reported."""
    if not os.path.lexists(path):
        return False
    if os.path.islink(path) or not is_within(path, root):
        note_skip(path, "symbolic link or path outside the solution; ignored")
        return False
    return os.path.isfile(path)


def parse_connection_references(sol):
    for path in sol.files:
        name = os.path.basename(path).lower()
        if sol.fmt == "xml" and name == "customizations.xml":
            for data in iter_xml_elements(path, {"connectionreference"}, "connection references"):
                data = mapping(data, path, "connection reference")
                logical = s(data.get("@connectionreferencelogicalname"))
                if logical:
                    sol.connection_refs[logical] = {
                        "connector_id": s(data.get("connectorid")),
                        "display_name": s(data.get("connectionreferencedisplayname")), "file": path}
        elif name in ("connectionreference.yml", "connectionreference.yaml", "connectionreference.xml"):
            data = mapping(load_structured(path), path, "connection reference")
            data = mapping(data.get("connectionreference", data), path, "connection reference")
            logical = s(data.get("@connectionreferencelogicalname"))
            if logical:
                sol.connection_refs[logical] = {"connector_id": s(data.get("connectorid")),
                                                "display_name": s(data.get("connectionreferencedisplayname")), "file": path}
                sol.handled_files.add(path)


ENV_TYPES = {"100000000": "String", "100000001": "Number", "100000002": "Boolean", "100000003": "JSON",
             "100000004": "Data source", "100000005": "Secret"}


def _find_value(obj, depth=0):
    if depth > 64:
        return None
    if isinstance(obj, dict):
        for key in ("value", "Value"):
            if key in obj and not isinstance(obj[key], (dict, list)):
                return s(obj[key])
        for child in obj.values():
            found = _find_value(child, depth + 1)
            if found is not None:
                return found
    if isinstance(obj, list):
        for child in obj:
            found = _find_value(child, depth + 1)
            if found is not None:
                return found
    return None


def parse_environment_variables(sol):
    for path in sol.files:
        parts = path_parts(path)
        if "environmentvariabledefinitions" not in parts:
            continue
        name = os.path.basename(path).lower()
        schema_from_dir = os.path.basename(os.path.dirname(path))
        if name.startswith("environmentvariabledefinition."):
            data = mapping(load_structured(path), path, "environment variable definition")
            if "environmentvariabledefinition" in data:
                data = mapping(data["environmentvariabledefinition"], path, "environment variable definition")
            schema = s(data.get("@schemaname")) or schema_from_dir
            entry = sol.env_vars.setdefault(schema, {})
            entry.update({"def_file": path, "type": ENV_TYPES.get(s(data.get("type")), s(data.get("type"))),
                          "default": s(data.get("defaultvalue")), "is_required": s(data.get("isrequired")) == "1",
                          "secret_store": s(data.get("secretstore")), "display_name": s(dig(data, "displayname", "@default"))})
            sol.handled_files.add(path)
        elif "value" in name and name.endswith((".json", ".yml", ".yaml", ".xml")):
            data = load_structured(path)
            if data is None:
                sol.handled_files.add(path)  # already reported as SCN-001 by load_structured / read_text
                continue
            pairs = _collect_schema_values(data)
            if not pairs and schema_from_dir.lower() != "environmentvariabledefinitions":
                pairs = [(schema_from_dir, _find_value(data))]
            seen = {}
            for schema, value in pairs:
                if schema in seen and seen[schema] != value:
                    # Which value an import applies is undefined; every value is still checked for credentials below.
                    note_skip(path, "several different current values for {}; only one is reviewed as its value".format(schema))
                seen.setdefault(schema, value)
                entry = sol.env_vars.setdefault(schema, {})
                entry.setdefault("other_values", [])
                if "value" in entry and entry.get("value_file") == path:
                    entry["other_values"].append(value)
                    continue
                entry.update({"value": value, "value_file": path})
            sol.handled_files.add(path)


def _collect_schema_values(obj, out=None, depth=0):
    out = [] if out is None else out
    if depth > 64:
        return out
    if isinstance(obj, dict):
        schema = s(obj.get("@schemaname") or obj.get("schemaname") or obj.get("SchemaName"))
        if schema and any(k in obj for k in ("value", "Value")):
            out.append((schema, s(obj.get("value", obj.get("Value")))))
        for child in obj.values():
            if isinstance(child, (dict, list)):
                _collect_schema_values(child, out, depth + 1)
    elif isinstance(obj, list):
        for child in obj:
            _collect_schema_values(child, out, depth + 1)
    return out


def flow_metadata(path, root):
    folder = os.path.dirname(path)
    for candidate in (path + ".data.xml", os.path.join(folder, "workflow.yml"), os.path.join(folder, "workflow.xml")):
        if safe_file(candidate, root):
            data = mapping(load_structured(candidate), candidate, "flow metadata")
            if "Workflow" in data:
                data = mapping(data["Workflow"], candidate, "flow metadata")
            return candidate, data
    return None, {}


def parse_flows(sol):
    for path in sol.files:
        parts = path_parts(path)
        if not path.lower().endswith(".json") or not ({"workflows", "modernflows"} & set(parts[:-1])):
            continue
        text = text_of(sol, path)
        if text is None:
            continue  # already reported by read_text when it matters
        data = load_json_text(text)
        if data is None:
            note_skip(path, "flow definition is empty or not valid JSON; not scanned")
            sol.handled_files.add(path)
            continue
        definition = dig(data, "properties", "definition")
        if not isinstance(definition, dict) or not definition:
            note_skip(path, "flow file has {} properties.definition; flow not reviewed".format(
                "an empty" if isinstance(definition, dict) or definition in ("", []) else "no usable"))
            continue
        bad = [name for name, value in (("properties.connectionReferences", dig(data, "properties", "connectionReferences")),
                                        ("properties.definition.parameters", definition.get("parameters")))
               if value and not isinstance(value, dict)]
        if bad:
            note_skip(path, "{} is not a mapping; flow not reviewed".format(" and ".join(bad)))
            continue
        meta_file, meta = flow_metadata(path, sol.root)
        match = re.search(r"(" + GUID_RE + r")\.json$", path, re.I)
        flow_id = (s(meta.get("@WorkflowId")) or (match.group(1) if match else os.path.basename(path))).strip("{}").lower()
        if flow_id in sol.flows:
            # Keep the first; the second is not marked handled, so its text is still checked for credentials and URLs.
            note_skip(path, "same workflow ID as {}; this copy of the flow was not reviewed as a flow".format(
                os.path.basename(sol.flows[flow_id]["file"])))
            continue
        sol.flows[flow_id] = {"id": flow_id, "file": path, "data": data, "meta_file": meta_file,
                              "name": s(meta.get("@Name")) or s(dig(data, "properties", "displayName")) or os.path.basename(path),
                              "state": s(meta.get("StateCode")), "category": s(meta.get("Category"))}
        sol.handled_files.add(path)
        if meta_file:
            sol.handled_files.add(meta_file)


def _json_field(value):
    if isinstance(value, (dict, list)):
        return value
    return load_json_text(s(value) or "") if value else None


def parse_canvas_apps(sol):
    seen = set()
    for path in sol.files:
        parts = path_parts(path)
        name = os.path.basename(path).lower()
        if sol.fmt == "xml" and name == "customizations.xml":
            for data in iter_xml_elements(path, {"CanvasApp"}, "canvas apps"):
                data = mapping(data, path, "canvas app")
                app_name = s(data.get("Name"))
                if app_name and app_name not in seen:
                    seen.add(app_name)
                    sol.canvas_apps.append({"name": app_name, "display_name": s(data.get("DisplayName")), "meta_file": path,
                                            "connection_refs": _json_field(data.get("ConnectionReferences")) or {},
                                            "cds_dependencies": _json_field(data.get("CdsDependencies")) or {}})
            continue
        if "canvasapps" not in parts:
            continue
        if name.endswith(".meta.xml") or name in ("canvasapp.yml", "canvasapp.yaml", "canvasapp.xml"):
            data = mapping(load_structured(path), path, "canvas app metadata")
            if "CanvasApp" in data:
                data = mapping(data["CanvasApp"], path, "canvas app metadata")
            app_name = s(data.get("Name")) or name
            if app_name in seen:
                sol.handled_files.add(path)
                continue
            seen.add(app_name)
            sol.canvas_apps.append({"name": app_name, "display_name": s(data.get("DisplayName")),
                                    "meta_file": path, "connection_refs": _json_field(data.get("ConnectionReferences")) or {},
                                    "cds_dependencies": _json_field(data.get("CdsDependencies")) or {}})
            sol.handled_files.add(path)


def parse_connectors_and_bots(sol):
    connector_dirs = set()
    for path in sol.files:
        parts = path_parts(path)
        if "connectors" in parts[:-1] or "connector" in parts[:-1]:
            name = os.path.basename(path).lower()
            if "openapidefinition" in name or "connectionparameters" in name or "policytemplateinstances" in name:
                connector_dirs.add(os.path.dirname(path))
                sol.connectors.append({"file": path, "kind": "openapi" if "openapidefinition" in name else
                                       ("connectionparameters" if "connectionparameters" in name else "policies")})
        if "bots" in parts[:-1] and os.path.basename(path).lower() in ("bot.xml", "bot.yml", "bot.yaml"):
            sol.bots.append({"name": os.path.basename(os.path.dirname(path)), "file": path})

# =============================================================================
# Content analysis
# =============================================================================

LEGACY_DATAVERSE_APIS = {"shared_commondataservice": "Common Data Service (legacy)",
                         "shared_dynamicscrmonline": "Dynamics 365 (deprecated)"}
CUSTOM_CONNECTOR_API = re.compile(r"shared_[a-z0-9]+-5f[a-z0-9-]+", re.I)
FLOW_SKIP_KEYS = {"operationMetadataId", "$schema", "contentVersion", "description", "title", "x-ms-content-hint",
                  "x-ms-dynamically-added", "apiId", "connectionName", "operationId", "connection", "runtimeSource",
                  "templateName", "portalOperationId", "portalOperationGroup", "portalOperationApiDisplayName",
                  "portalOperationIconUri", "portalOperationApiTier", "portalOperationBrandColor", "iconUri"}
RECORD_KEY = re.compile(r"(?i)(?:recordid$|@odata\.bind$|^item/.+_value$|/_[a-z0-9_]+_value$|^_[a-z0-9_]+_value$|^(?:item/)?[a-z0-9_]*id$)")
STAGE_NAME = re.compile(r"(?i)^(?:copy of|copy_of)\b|(?:^|[\s_\-\[(])(?:test|testing|dev|temp|tmp|poc|draft|backup|bak|old|delete ?me)(?:$|[\s_\-\])])")
TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{1,64}_[A-Za-z0-9_.\-]{1,200}")
CANVAS_SKIP_PARTS = {"references", "resources", "assets", "datasources", "connections", "other", "pkgs", "entropy"}
CANVAS_SKIP_NAMES = {"properties.json", "header.json", "checksum.json", "componentsmetadata.json", "publishinfo.json",
                     "_editorstate.pa.yaml", "entropy.json", "connections.json", "datasources.json", "templates.json",
                     "themes.json", "modernthemes.json", "qualifiedvalues.json", "appcheckerresult.sarif"}


class Context:
    def __init__(self, repo_root, findings):
        self.repo_root = repo_root
        self.findings = findings
        self.tokens = {}
        self.has_cmt = False
        self.mounts = []
        self.scanned_zips = set()
        self.extracted_bytes = 0
        self.extracted_entries = 0
        self.nested_bytes = 0
        self.duplicate_packages = []

    def is_mounted(self, path):
        return any(path == prefix or path.startswith(prefix + os.sep) for prefix, _ in self.mounts)

    def rel(self, path):
        for prefix, label in self.mounts:
            if path == prefix or path.startswith(prefix + os.sep):
                inner = os.path.relpath(path, prefix).replace("\\", "/")
                return label if inner == "." else "{}!{}".format(label, inner)
        return os.path.relpath(path, self.repo_root).replace("\\", "/")

    def add_tokens(self, sol, text):
        bucket = self.tokens.setdefault(id(sol), set())
        for token in TOKEN_RE.findall(text or ""):
            bucket.add(token.rstrip(".-").lower())


def emit_hits(ctx, sol, hits, rel, text_index, value, component=None, severity_map=None, key=None):
    if not hits:
        return
    pair_line = None
    if key and text_index and value:
        pair_line = text_index.find_next(['{}: {}'.format(json.dumps(key), json.dumps(value)),
                                          '{}: {}'.format(json.dumps(key, ensure_ascii=False), json.dumps(value, ensure_ascii=False))])
    located = {}
    for rule_id, evidence, start in hits:
        line = pair_line
        if line is None and text_index and value:
            needle = value[start:start + 60]
            if needle not in located:  # several findings in one value share its location
                located[needle] = text_index.find_next([needle, value[:60]])
            line = located[needle]
        severity = (severity_map or {}).get(rule_id)
        ctx.findings.add(rule_id, rel, line, evidence, solution=sol.name, component=component, severity=severity)


def record_env_ref(sol, schema, where):
    if schema:
        sol.structured_env_refs.setdefault(schema, set()).add(where)


def record_cr_use(sol, logical, where):
    if logical:
        sol.cr_usage.setdefault(logical, set()).add(where)


MAX_WALK_DEPTH = 200


def iter_strings(node, path=()):
    if len(path) > MAX_WALK_DEPTH:
        return
    if isinstance(node, dict):
        for key, val in node.items():
            yield from iter_strings(val, path + (key,))
    elif isinstance(node, list):
        for i, val in enumerate(node):
            yield from iter_strings(val, path + (i,))
    elif isinstance(node, str):
        yield path, node


def iter_dicts(node, depth=0):
    if depth > MAX_WALK_DEPTH:
        return
    if isinstance(node, dict):
        yield node
        for val in node.values():
            yield from iter_dicts(val, depth + 1)
    elif isinstance(node, list):
        for val in node:
            yield from iter_dicts(val, depth + 1)


def flow_path_skipped(path, env_params=frozenset()):
    """Paths whose values are metadata or environment-variable snapshots rather than flow logic."""
    if path[:3] == ("properties", "definition", "parameters"):
        # Parameters bound to an environment variable hold a snapshot of its value (reviewed on the variable itself);
        # ordinary parameters with literal defaults are flow logic and are analyzed.
        if len(path) < 4 or path[3] in env_params or str(path[3]).startswith("$"):
            return True
    if path[:2] == ("properties", "connectionReferences"):
        return True
    for key in path:
        if key in ("schema", "metadata", "runtimeConfiguration", "flowSystemMetadata"):
            return True
    last = path[-1] if path else None
    return isinstance(last, str) and (last in FLOW_SKIP_KEYS or last.startswith("x-ms-"))


def flow_action_info(data, spath, conn_api):
    """Return (connector api name, operationId, Dataverse entity set) for the action that owns a string value."""
    if "inputs" not in spath:
        return "", "", ""
    idx = len(spath) - 1 - list(reversed(spath)).index("inputs")
    action = data
    try:
        for key in spath[:idx]:
            action = action[key]
    except (KeyError, IndexError, TypeError):
        return "", "", ""
    host = dig(action, "inputs", "host")
    host = host if isinstance(host, dict) else {}
    api = (s(host.get("apiId")) or "").split("/")[-1].lower()
    if not api:
        api = conn_api.get(s(host.get("connectionName")) or "", (s(host.get("connectionName")) or "").lower())
    params = dig(action, "inputs", "parameters") or {}
    entity = (s(params.get("entityName")) or "").lower() if isinstance(params, dict) else ""
    return api, (s(host.get("operationId")) or "").lower(), entity


def analyze_flow(ctx, sol, flow):
    path, data = flow["file"], flow["data"]
    rel = ctx.rel(path)
    text = text_of(sol, path) or ""
    index = LineIndex(text)
    ctx.add_tokens(sol, text)
    label = "flow '{}'".format(flow["name"])
    props = data.get("properties") or {}
    flow["connection_refs"], flow["env_vars"], flow["child_flows"] = [], [], []
    for key, ref in (props.get("connectionReferences") or {}).items():
        if not isinstance(ref, dict):
            continue
        logical = s(dig(ref, "connection", "connectionReferenceLogicalName"))
        api = s(dig(ref, "api", "name")) or (s(ref.get("id")) or "").split("/")[-1] or key
        line = index.find('"{}"'.format(key))
        if logical:
            record_cr_use(sol, logical, label)
            flow["connection_refs"].append(logical)
        else:
            legacy = s(ref.get("connectionName")) or s(dig(ref, "connection", "name")) or "(none)"
            ctx.findings.add("CR-001", rel, line, "{} -> connection '{}' (source: {})".format(key, legacy, s(ref.get("source")) or s(ref.get("runtimeSource")) or "embedded"),
                             solution=sol.name, component=label)
        if (s(ref.get("runtimeSource")) or s(ref.get("source")) or "").lower() == "invoker":
            ctx.findings.add("CR-004", rel, line, "{} (runtimeSource: invoker)".format(key), solution=sol.name, component=label)
        if api.lower() in LEGACY_DATAVERSE_APIS:
            ctx.findings.add("CR-006", rel, line, "{} uses {}".format(api, LEGACY_DATAVERSE_APIS[api.lower()]), solution=sol.name, component=label)
        if CUSTOM_CONNECTOR_API.fullmatch(api or ""):
            flow.setdefault("custom_connectors", []).append(api)
    for pname, param in (dig(props, "definition", "parameters") or {}).items():
        schema = s(dig(param, "metadata", "schemaName")) if isinstance(param, dict) else None
        if schema:
            record_env_ref(sol, schema, label)
            flow["env_vars"].append(schema)
    for match in re.finditer(r"parameters\(\s*'[^']*\(([A-Za-z0-9_]+)\)'\s*\)", text):
        record_env_ref(sol, match.group(1), label)
    for node in iter_dicts(props.get("definition")):
        if s(node.get("type")) == "Workflow":
            child = s(dig(node, "inputs", "host", "workflowReferenceName"))
            if child:
                flow["child_flows"].append(child.strip("{}").lower())
    conn_api = {}
    for key, ref in (props.get("connectionReferences") or {}).items():
        if isinstance(ref, dict):
            conn_api[key] = (s(dig(ref, "api", "name")) or (s(ref.get("id")) or "").split("/")[-1] or key).lower()
    # Strings are walked without their property names, so key/value credentials ("password": "...") are found in the
    # original JSON text, one finding per occurrence at its exact line. A credential inside a string value that is itself
    # JSON (an HTTP body stored as a string) has escaped quotes there and is found by the value walk instead; the walk
    # skips as many occurrences of each credential as the raw pass already reported.
    raw_kinds = ("credential assignment", "password in connection string")
    raw_hits = [(start, kind, secret) for start, kind, secret in secret_hits(text, expand=False) if kind in raw_kinds]
    raw_left = collections.Counter((kind, secret) for _, kind, secret in raw_hits)  # compared unredacted, in memory only

    def value_hits(value, keep=None):
        hits = [h for h in classify_string(value, "flow")
                if not (h[0] == "SEC-001" and h[1].startswith(tuple(k + ": " for k in raw_kinds))) and (keep is None or h[0] in keep)]
        for start, kind, secret in secret_hits(value, expand=False):
            if kind not in raw_kinds:
                continue
            if raw_left[(kind, secret)] > 0:
                raw_left[(kind, secret)] -= 1  # this occurrence is already reported from the raw text
            else:
                hits.append(("SEC-001", "{}: {}".format(kind, redact(secret)), start))
        return hits

    env_params = frozenset(name for name, param in (dig(props, "definition", "parameters") or {}).items()
                           if isinstance(param, dict) and s(dig(param, "metadata", "schemaName")))
    for spath, value in iter_strings(data):
        last = spath[-1] if spath else ""
        if flow_path_skipped(spath, env_params) or (isinstance(last, str) and CREDENTIAL_KEY_NAME.search(last)):
            # Metadata and environment-variable snapshots are not flow logic, but credentials there are still exposed.
            # A value under a credential-named key is the credential: it is never reported as an email, URL or ID.
            hits = value_hits(value, keep=("SEC-001", "URL-004"))
            emit_hits(ctx, sol, hits, rel, index, value, component=label)
            continue
        hits = value_hits(value)
        if "expression" in spath and value.strip().lower() in ENV_TOKEN_SET:
            hits.append(("STG-001", "condition compares with '{}'".format(value.strip()), 0))
        if isinstance(last, str) and "parameters" in spath:
            api, operation, entity = flow_action_info(data, spath, conn_api)
            stripped = value.strip()
            dataverse = api.startswith(("shared_commondataservice", "shared_dynamicscrmonline")) and "aibuilder" not in operation \
                and entity not in SOLUTION_COMPONENT_SETS
            if last == "table" and GUID_ONLY.match(stripped) and "sharepoint" in api:
                hits.append(("URL-002", "list ID {}".format(value), 0))
            if dataverse and RECORD_KEY.search(last) and GUID_ONLY.match(stripped):
                hits.append(("URL-006", "{} = {}".format(last, value), 0))
            if last.lower().endswith("@odata.bind") and RE_RECORD_BIND.search(value) and \
                    RE_RECORD_BIND.search(value).group(1).lower() not in SOLUTION_COMPONENT_SETS:
                hits.append(("URL-006", "{} = {}".format(last, value), 0))
            if dataverse and "filter" in last.lower():
                for match in RE_FILTER_GUID.finditer(value):
                    hits.append(("URL-006", "{} contains {}".format(last, match.group(0)), match.start()))
            if not api.startswith(("shared_commondataservice", "shared_dynamicscrmonline")) and M365_ID_KEY.search(last) and \
                    (GUID_ONLY.match(stripped) or RE_TEAMS_THREAD.match(stripped) or re.match(r"^b![A-Za-z0-9_\-]{20,}$", stripped)):
                hits.append(("URL-011", "{} = {}".format(last, value), 0))
        emit_hits(ctx, sol, hits, rel, index, value, component=label, key=last if isinstance(last, str) else None)
    for start, kind, secret in raw_hits:
        ctx.findings.add("SEC-001", rel, index.line_of(start), "{}: {}".format(kind, redact(secret)), solution=sol.name,
                         component=label)
    if flow.get("state") == "0" and flow.get("category") in (None, "5"):
        ctx.findings.add("DPL-015", rel, None, "StateCode 0 (Off)", solution=sol.name, component=label)
    if STAGE_NAME.search(flow["name"] or ""):
        ctx.findings.add("STG-006", rel, None, flow["name"], solution=sol.name, component=label)


def analyze_canvas_meta(ctx, sol, app):
    rel = ctx.rel(app["meta_file"])
    text = text_of(sol, app["meta_file"]) or ""
    index = LineIndex(text)
    label = "canvas app '{}'".format(app.get("display_name") or app["name"])
    if os.path.basename(app["meta_file"]).lower() != "customizations.xml":
        # The metadata file is handled here, not by the generic text pass, so check it for credentials and signed
        # callbacks (data-source URLs are reported from the parsed connection references below).
        for rule_id, evidence, start in stored_canvas_credentials(text):
            ctx.findings.add(rule_id, rel, index.line_of(start), evidence, solution=sol.name, component=label)
    app["custom_connectors"] = []
    conns = app["connection_refs"] if isinstance(app["connection_refs"], dict) else {}
    for conn in conns.values():
        if not isinstance(conn, dict):
            continue
        api_id = s(conn.get("id")) or ""
        api = api_id.split("/")[-1]
        logical = s(conn.get("connectionReferenceLogicalName"))
        if logical:
            record_cr_use(sol, logical, label)
        if CUSTOM_CONNECTOR_API.fullmatch(api):
            app["custom_connectors"].append(api)
            ctx.findings.add("CR-008", rel, index.find(api), api, solution=sol.name, component=label)
        datasets = conn.get("dataSets") or conn.get("datasets") or {}
        for ds_key, ds in (datasets.items() if isinstance(datasets, dict) else []):
            ds = ds if isinstance(ds, dict) else {}
            ds_env = s(dig(ds, "datasetOverride", "environmentVariableName"))
            record_env_ref(sol, ds_env, label)
            if not ds_env and "sharepoint" in api_id.lower():
                ctx.findings.add("URL-002", rel, index.find(ds_key[:60]), "SharePoint site {}".format(ds_key), solution=sol.name, component=label)
            elif not ds_env and RE_DATAVERSE.search(ds_key):
                ctx.findings.add("URL-001", rel, index.find(ds_key[:60]), "External Dataverse environment {}".format(ds_key), solution=sol.name, component=label)
            for tbl_name, tbl in (ds.get("dataSources") or {}).items():
                tbl = tbl if isinstance(tbl, dict) else {}
                tbl_env = s(dig(tbl, "tableNameOverride", "environmentVariableName"))
                record_env_ref(sol, tbl_env, label)
                if not tbl_env and "sharepoint" in api_id.lower():
                    ctx.findings.add("URL-002", rel, index.find(tbl_name), "SharePoint list '{}' bound to ID {}".format(tbl_name, s(tbl.get("tableName"))),
                                     solution=sol.name, component=label)
    for dep in as_list(dig(app["cds_dependencies"], "cdsdependencies")):
        if isinstance(dep, dict) and s(dep.get("componenttype")) == "380":
            record_env_ref(sol, s(dep.get("logicalname")), label)
    if STAGE_NAME.search(app.get("display_name") or ""):
        ctx.findings.add("STG-006", rel, None, app.get("display_name"), solution=sol.name, component=label)


def stored_canvas_credentials(text):
    """
    Credential findings (SEC-001, URL-004) in stored canvas controls/components that Src already covers for other rules.
    The fast secret check runs first; the full classifier (which pairs signatures with their callback URLs) only on hits.
    """
    if not secret_hits(text, expand=False) and "sig=" not in text.lower():
        return []
    return [hit for hit in classify_string(text, "canvas") if hit[0] in ("SEC-001", "URL-004")]


def canvas_entry_wanted(entry_parts, has_src):
    """'full' for entries reviewed for every rule, 'secrets' for entries only checked for credentials, else None."""
    lower = [p.lower() for p in entry_parts]
    name = lower[-1]
    if name in CANVAS_SKIP_NAMES or name.endswith((".sarif", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ttf", ".woff")):
        return None
    if CANVAS_SKIP_PARTS & set(lower[:-1]):
        return None
    stored = bool({"controls", "components"} & set(lower[:-1]))
    if has_src:
        # Src is the readable form of the same formulas; the stored controls can still hold an older credential.
        return "full" if "src" in lower[:-1] else ("secrets" if stored else None)
    return "full" if stored or name.endswith((".fx.yaml", ".pa.yaml")) else None


def analyze_msapp(ctx, sol, path):
    rel = ctx.rel(path)
    try:
        archive = open_zip(path)
    except ZIP_ERRORS as exc:
        note_skip(path, "canvas app package cannot be opened ({}); not scanned".format(exc.__class__.__name__))
        return
    with archive:
        infos = archive.infolist()
        has_src = any(re.split(r"[\\/]", i.filename)[0].lower() == "src" for i in infos)
        for info in infos:  # every entry, including later entries that repeat an earlier name
            name = info.filename
            parts = re.split(r"[\\/]", name)
            mode = canvas_entry_wanted(parts, has_src)
            if not mode or info.is_dir():
                continue
            member = "{}!{}".format(path, name.replace("\\", "/"))
            if info.file_size > MAX_TEXT_BYTES:
                note_skip(member, "larger than {} MB; not scanned".format(MAX_TEXT_BYTES // (1024 * 1024)))
                continue
            if ctx.nested_bytes + info.file_size > MAX_NESTED_BYTES or ctx.extracted_entries + 1 > MAX_ZIP_ENTRIES:
                note_skip(path, "scan budget for packaged content ({} MB / {} files) exhausted; remaining members not scanned".format(
                    MAX_NESTED_BYTES // (1024 * 1024), MAX_ZIP_ENTRIES))
                return
            ctx.nested_bytes += info.file_size
            ctx.extracted_entries += 1
            try:
                raw = archive.read(info)
            except ZIP_ERRORS as exc:
                note_skip(member, "cannot be extracted ({}); not scanned".format(exc.__class__.__name__))
                continue
            text = decode_bytes(raw)
            if text is None:
                note_skip(member, "binary or undecodable content; not scanned")
                continue
            index = LineIndex(text)
            if mode == "secrets":
                for rule_id, evidence, start in stored_canvas_credentials(text):
                    ctx.findings.add(rule_id, "{}!{}".format(rel, name.replace("\\", "/")), index.line_of(start), evidence,
                                     solution=sol.name, component="canvas app " + os.path.basename(path))
                continue
            ctx.add_tokens(sol, text)
            for rule_id, evidence, start in classify_string(text, "canvas"):
                ctx.findings.add(rule_id, "{}!{}".format(rel, name.replace("\\", "/")), index.line_of(start), evidence,
                                 solution=sol.name, component="canvas app " + os.path.basename(path))


def canvas_regions(text):
    """(start, end) of each <CanvasApps>...</CanvasApps> block, found with str.find (linear; unclosed blocks run to the end)."""
    regions, pos = [], 0
    while True:
        start = text.find("<CanvasApps>", pos)
        if start < 0:
            return regions
        end = text.find("</CanvasApps>", start)
        end = len(text) if end < 0 else end + len("</CanvasApps>")
        regions.append((start, end))
        if end >= len(text):
            return regions
        pos = end


def analyze_text_file(ctx, sol, path, context):
    text = text_of(sol, path)
    if text is None:
        return
    rel = ctx.rel(path)
    if os.path.basename(path).lower() != "customizations.xml":
        ctx.add_tokens(sol, text)
    else:
        # Canvas app metadata is analyzed structurally (data source overrides), so its resolved URLs are not re-flagged;
        # credentials in it are still reported.
        full_index, parts, last = LineIndex(text), [], 0
        for start, end in canvas_regions(text):
            for rule_id, evidence, offset in classify_string(text[start:end], context):
                if rule_id in ("SEC-001", "URL-004"):
                    ctx.findings.add(rule_id, rel, full_index.line_of(start + offset), evidence, solution=sol.name)
            parts.append(text[last:start])
            parts.append(re.sub(r"[^\n]", " ", text[start:end]))
            last = end
        parts.append(text[last:])
        text = "".join(parts)
    index = LineIndex(text)
    for rule_id, evidence, start in classify_string(text, context):
        ctx.findings.add(rule_id, rel, index.line_of(start), evidence, solution=sol.name)
    if context == "bot":
        for match in re.finditer(r"connectionReference:\s*['\"]?([^\s'\"#]+)", text):
            record_cr_use(sol, match.group(1), "agent component " + os.path.basename(os.path.dirname(path)))
        for match in re.finditer(r"\bEnv\.([A-Za-z0-9]+_[A-Za-z0-9_]+)", text):
            record_env_ref(sol, match.group(1), "agent component " + os.path.basename(os.path.dirname(path)))
    if context == "connector":
        for match in re.finditer(r"@environmentVariables\(\s*\\?[\"']([^\"'\\]+)\\?[\"']\s*\)", text):
            record_env_ref(sol, match.group(1), "custom connector " + os.path.basename(path))


def analyze_connector_definition(ctx, sol, connector):
    if connector["kind"] != "openapi":
        return
    path = connector["file"]
    text = text_of(sol, path)
    if text is None or not path.lower().endswith(".json"):
        return
    data = load_json_text(text)
    if not isinstance(data, dict):
        note_skip(path, "custom connector definition is empty or not a JSON object; host not checked")
        return
    host = s(data.get("host")) or ""
    if host and "@environmentvariables" not in host.lower():
        index = LineIndex(text_of(sol, path))
        ctx.findings.add("URL-009", ctx.rel(path), index.find('"host"'), "host: {}".format(host), solution=sol.name,
                         component="custom connector " + (s(dig(data, "info", "title")) or os.path.basename(path)))


def text_context(path):
    parts = path_parts(path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xaml":
        return "xaml"
    if "bots" in parts or "botcomponents" in parts:
        return "bot"
    if "webresources" in parts:
        return "webresource"
    if "connectors" in parts or "connector" in parts:
        return "connector"
    if "canvasapps" in parts:
        return "canvas"
    return "generic"


GENERIC_SKIP_NAMES = {"[content_types].xml", "solution.xml", "solution.yml", "rootcomponents.yml", "solutioncomponents.yml",
                      "missingdependencies.yml", "publisher.yml", "relationships.xml"}


STRUCTURE_ERRORS = (AttributeError, TypeError, KeyError, IndexError, ValueError, RecursionError)


def guarded(path, what, function, *args):
    """Run one component analysis; unexpected structure in malformed input is a coverage gap, never a crash."""
    try:
        function(*args)
    except STRUCTURE_ERRORS as exc:
        note_skip(path, "{} has an unexpected structure ({}); not fully reviewed".format(what, exc.__class__.__name__))


def analyze_solution_content(ctx, sol):
    for flow in sol.flows.values():
        guarded(flow["file"], "cloud flow", analyze_flow, ctx, sol, flow)
    for app in sol.canvas_apps:
        guarded(app["meta_file"], "canvas app metadata", analyze_canvas_meta, ctx, sol, app)
    for connector in sol.connectors:
        guarded(connector["file"], "custom connector", analyze_connector_definition, ctx, sol, connector)
    for path in sol.files:
        if path in sol.handled_files:
            continue
        name = os.path.basename(path).lower()
        ext = os.path.splitext(name)[1]
        parts = path_parts(path)
        if ext == ".msapp":
            guarded(path, "canvas app package", analyze_msapp, ctx, sol, path)
            stem = path[:-6]
            if not ctx.is_mounted(path) and not (os.path.isdir(stem) or os.path.isdir(os.path.join(os.path.dirname(path), "src"))):
                ctx.findings.add("DPL-014", ctx.rel(path), None, os.path.basename(path), solution=sol.name)
            continue
        bot_file = ext == "" and ("botcomponents" in parts or "bots" in parts)
        if (ext not in TEXT_EXTENSIONS and not bot_file) or ext == ".svg" or name in GENERIC_SKIP_NAMES or name.endswith(".sarif"):
            continue
        if "canvasapps" in parts:
            rel_parts = parts[parts.index("canvasapps") + 1:]
            mode = canvas_entry_wanted(rel_parts, canvas_has_src(path))
            if not mode:
                continue
            if mode == "secrets":
                text = text_of(sol, path)
                index = LineIndex(text or "")
                for rule_id, evidence, start in stored_canvas_credentials(text or ""):
                    ctx.findings.add(rule_id, ctx.rel(path), index.line_of(start), evidence, solution=sol.name,
                                     component="canvas app source")
                continue
        guarded(path, "file", analyze_text_file, ctx, sol, path, text_context(path))


def canvas_has_src(path):
    current = os.path.dirname(path)
    while current and os.path.basename(current).lower() != "canvasapps":
        try:
            if any(d.lower() == "src" and os.path.isdir(os.path.join(current, d)) for d in os.listdir(current)):
                return True
        except OSError:
            return False
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return False

# =============================================================================
# Solution-level checks
# =============================================================================

FIRST_PARTY_SOLUTION = re.compile(r"^(?:msdyn|msft|mspp|msdynce|msa_|msevtmgt|Microsoft|AppModule|PowerApps|PowerAutomate|"
                                  r"System|Basic|Cds|CDS|Dynamics|D365|FieldService|Omnichannel|Customer|Sales|Marketing|"
                                  r"Portal|Bot|Copilot|AIBuilder|msai|mspcat|msnfp|Catalog|Teams|PowerPages|Power)", re.I)


def table_prefix(schema):
    return schema.split("_", 1)[0].lower() if schema and "_" in schema else None


def is_default_publisher(sol):
    prefix = sol.prefix or ""
    unique = (sol.publisher or {}).get("unique_name") or ""
    return prefix == "new" or bool(re.fullmatch(r"cr[0-9a-z]{3,4}", prefix)) or unique.lower().startswith("defaultpublisher")


def validate_env_value(entry, value):
    problems = []
    kind = entry.get("type")
    if value is None or value == "":
        return problems
    if len(value) > 2000:
        problems.append("longer than 2,000 characters ({})".format(len(value)))
    if kind == "JSON" and load_json_text(value) is None:
        problems.append("not valid JSON")
    if kind == "Number":
        try:
            float(value)
        except ValueError:
            problems.append("not a number")
    if kind == "Boolean" and value.lower() not in ("yes", "no", "true", "false", "1", "0"):
        problems.append("not a boolean (yes/no)")
    return problems


def env_specific_reasons(value):
    reasons = []
    if not value:
        return reasons
    for rule_id, evidence, _ in classify_string(value, "envvar"):
        if rule_id in ("SEC-001", "URL-004", "STG-001", "STG-002"):
            continue
        reasons.append((rule_id, evidence))
    if GUID_ONLY.match(value.strip()):
        reasons.append(("URL-006", value.strip()))
    return reasons


def is_other_solution(other, sol):
    """A different solution (an exported package of the same solution is not another owner)."""
    return other is not sol and (other.name or "").lower() != (sol.name or "").lower()


def find_owner(solutions, sol, attr, key):
    key_lower = (key or "").lower()
    for other in solutions:
        if not is_other_solution(other, sol):
            continue
        if any(k.lower() == key_lower for k in getattr(other, attr)):
            return other
    return None


def listed_as_missing(sol, schema):
    schema_lower = (schema or "").lower()
    return any(schema_lower in d.get("required_keys", set()) for d in sol.missing_deps)


def component_keys(sol):
    keys = {k.lower() for k in sol.env_vars} | {k.lower() for k in sol.connection_refs} | set(sol.flows)
    for rc in sol.root_components:
        for value in (rc.get("schema"), rc.get("id")):
            if value:
                keys.add(value.lower().strip("{}"))
    return keys


def component_owner(solutions, sol, dep):
    """Another scanned solution that contains the required component of a missing dependency, if any."""
    wanted = {k.strip("{}") for k in dep.get("required_keys", set()) if re.fullmatch(r"\{?" + GUID_RE + r"\}?", k)}
    if dep.get("required_schema"):
        wanted.add(dep["required_schema"].lower())
    for other in solutions:
        if is_other_solution(other, sol) and wanted & component_keys(other):
            return other
    return None


def describe_deps(deps):
    sample = "; ".join("{} ({}) needed by {}".format(d.get("required_display") or d.get("required_schema"),
                                                     ROOT_COMPONENT_TYPES.get(d.get("required_type") or "", d.get("required_type")),
                                                     d.get("dependent_display") or d.get("dependent_schema")) for d in deps[:5])
    if len(deps) > 5:
        sample += "; +{} more".format(len(deps) - 5)
    return sample


SAFE_TO_SHOW = re.compile(r"^(?:https?://\S+|" + GUID_RE + r"|-?\d+(?:\.\d+)?|true|false|yes|no|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|"
                          r"(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+\.[a-z]{2,}/?|19:[\w-]+@thread\.\w+)$", re.I)
SECRET_NAME = re.compile(r"(?i)key|secret|passw|pwd|token|credential|\bsas\b|_sas|sas_|connectionstring|connstr|signature")


def displayable(value, entry, schema=""):
    """
    Show a committed environment variable value only when it is clearly not a credential: a single URL, GUID, number,
    boolean, email, host name or Teams ID. Everything else (prose, JSON, opaque tokens) is masked because it may contain
    a passphrase or credential the patterns do not recognize; JSON objects show only their keys.
    """
    stripped = value.strip()
    if entry.get("type") == "Secret" or secret_hits(stripped, expand=False) or SECRET_NAME.search(schema or ""):
        return redact(stripped)
    if SAFE_TO_SHOW.match(stripped):
        return scrub(shorten(mask_urls(stripped), 120))
    as_json = load_json_text(stripped) if stripped[:1] in ("{", "[") else None
    if isinstance(as_json, dict) and as_json:
        keys = ", ".join(shorten(str(k), 40) for k in list(as_json)[:8]) + (", …" if len(as_json) > 8 else "")
        return scrub("JSON object with keys {} (values hidden: open the file to inspect them)".format(keys))
    return "{} (value hidden: it may be a credential; open the file to inspect it)".format(redact(stripped))


def check_solution(ctx, sol, solutions):
    f = ctx.findings
    manifest_rel = ctx.rel(sol.manifest_path)
    tokens = ctx.tokens.get(id(sol), set())

    # ---- environment variables
    for schema, entry in sorted(sol.env_vars.items()):
        def_rel = ctx.rel(entry["def_file"]) if entry.get("def_file") else None
        val_rel = ctx.rel(entry["value_file"]) if entry.get("value_file") else None
        label = "environment variable {}".format(schema)
        default, value = entry.get("default"), entry.get("value")
        if not entry.get("def_file"):
            f.add("ENV-003", val_rel, None, "value file without definition for {}".format(schema), solution=sol.name, component=label)
            continue
        if value not in (None, ""):
            reasons = env_specific_reasons(value)
            shown = displayable(value, entry, schema)
            detail = "Committed value: {}".format(shown)
            if reasons:
                detail += " (environment-specific: {})".format(", ".join(sorted({r for r, _ in reasons})))
            f.add("ENV-001", val_rel, line_index(sol, entry["value_file"]).find(value[:60]) or 1,
                  shown, detail=detail, solution=sol.name, component=label)
        for source, raw, rel in [("default value", default, def_rel), ("current value", value, val_rel)] + \
                [("current value", other, val_rel) for other in entry.get("other_values", [])]:
            if raw in (None, ""):
                continue
            if entry.get("type") == "Secret" and not RE_KEYVAULT_REF.match(raw.strip()) and not is_placeholder(raw):
                f.add("ENV-005", rel, None, "{}: {}".format(source, redact(raw)), solution=sol.name, component=label)
            for start, kind, secret in secret_hits(raw, expand=False):
                f.add("SEC-001", rel, None, "{} in {}: {}".format(kind, source, redact(secret)), solution=sol.name, component=label)
            problems = validate_env_value(entry, raw)
            if problems:
                f.add("ENV-007", rel, None, "{} {}".format(source, "; ".join(problems)), solution=sol.name, component=label)
        if default not in (None, "") and entry.get("type") != "Secret":
            reasons = env_specific_reasons(default)
            if reasons:
                only_email = all(r == "URL-007" for r, _ in reasons)
                f.add("ENV-002", def_rel, line_index(sol, entry["def_file"]).find(default[:60]),
                      displayable(default, entry, schema),
                      detail="Environment-specific: {} (open the definition to see the value)".format(
                          ", ".join(sorted({rule for rule, _ in reasons}))),
                      solution=sol.name, component=label, severity="Info" if only_email else None)
        if sol.prefix and not schema.lower().startswith(sol.prefix + "_"):
            f.add("ENV-008", def_rel, None, "{} (publisher prefix '{}')".format(schema, sol.prefix), solution=sol.name, component=label)
        if schema not in sol.structured_env_refs and schema.lower() not in tokens:
            f.add("ENV-006", def_rel, None, schema, solution=sol.name, component=label)
    known_env = {k.lower() for k in sol.env_vars}
    for schema, users in sorted(sol.structured_env_refs.items()):
        if schema.lower() in known_env:
            continue
        owner = find_owner(solutions, sol, "env_vars", schema)
        detail = "Referenced by: " + ", ".join(sorted(users))[:300]
        if owner:
            f.add("DEP-003", manifest_rel, None, "environment variable {} is defined in solution '{}'".format(schema, owner.name),
                  detail=detail, solution=sol.name)
        elif not listed_as_missing(sol, schema):
            f.add("ENV-003", manifest_rel, None, schema, detail=detail, solution=sol.name)

    # ---- connection references
    known_cr = {k.lower() for k in sol.connection_refs}
    for logical, users in sorted(sol.cr_usage.items()):
        if logical.lower() in known_cr:
            continue
        owner = find_owner(solutions, sol, "connection_refs", logical)
        detail = "Used by: " + ", ".join(sorted(users))[:300]
        if owner:
            f.add("DEP-003", manifest_rel, None, "connection reference {} is defined in solution '{}'".format(logical, owner.name),
                  detail=detail, solution=sol.name)
        elif not listed_as_missing(sol, logical):
            f.add("CR-002", manifest_rel, None, logical, detail=detail, solution=sol.name)
    for logical, cref in sorted(sol.connection_refs.items()):
        rel = ctx.rel(cref["file"])
        line = cr_line(sol, cref["file"], logical)
        label = "connection reference {}".format(logical)
        if logical not in sol.cr_usage and logical.lower() not in tokens:
            f.add("CR-003", rel, line, "{} ({})".format(logical, (cref.get("connector_id") or "").split("/")[-1]), solution=sol.name, component=label)
        if (sol.prefix and not logical.lower().startswith(sol.prefix + "_")) or re.search(GUID_RE, logical):
            f.add("CR-005", rel, line, logical, solution=sol.name, component=label)
    custom_used = sorted({(c.get("connector_id") or "").split("/")[-1] for c in sol.connection_refs.values()
                          if CUSTOM_CONNECTOR_API.fullmatch((c.get("connector_id") or "").split("/")[-1])} |
                         {api for flow in sol.flows.values() for api in flow.get("custom_connectors", [])})
    if sol.connectors and custom_used:
        f.add("CR-007", ctx.rel(sol.connectors[0]["file"]), None, ", ".join(custom_used), solution=sol.name)

    # ---- dependencies
    deps_file = getattr(sol, "missing_deps_file", None) or sol.manifest_path
    deps_rel, deps_index = ctx.rel(deps_file), line_index(sol, deps_file)
    by_solution = {}
    for dep in sol.missing_deps:
        by_solution.setdefault(dep.get("required_solution") or "(unknown)", []).append(dep)
    for req_solution, deps in sorted(by_solution.items()):
        sample = describe_deps(deps)
        name = req_solution.split(" (")[0].strip()
        if name.lower() in ("active", "default", "(unknown)"):
            owned = [(d, component_owner(solutions, sol, d)) for d in deps]
            for owner_name in sorted({o.name for _, o in owned if o}):
                provided = [d for d, o in owned if o and o.name == owner_name]
                f.add("DEP-003", deps_rel, None, "{} component(s) are provided by solution '{}' in this repository".format(
                    len(provided), owner_name), detail=describe_deps(provided), solution=sol.name)
            unowned = [d for d, o in owned if not o]
            if unowned:
                first = unowned[0].get("required_display") or unowned[0].get("required_schema") or req_solution
                f.add("DEP-002", deps_rel, deps_index.find(first) or deps_index.find(req_solution),
                      "solution '{}'".format(req_solution), detail=describe_deps(unowned), solution=sol.name)
        else:
            first_party = bool(FIRST_PARTY_SOLUTION.match(name))
            f.add("DEP-001", deps_rel, deps_index.find(req_solution), "requires solution {}".format(req_solution),
                  detail=sample + (" — Microsoft/first-party solution: confirm it is installed in every target." if first_party else ""),
                  solution=sol.name, severity="Info" if first_party else None)
    flow_ids = set(sol.flows)
    for flow in sol.flows.values():
        for child in flow.get("child_flows", []):
            if child in flow_ids:
                continue
            owner = next((o for o in solutions if is_other_solution(o, sol) and child in o.flows), None)
            # Microsoft requires the parent and child flow in the same solution, so a child in another solution is
            # still a blocker; the detail names where it is.
            f.add("DEP-004", ctx.rel(flow["file"]), line_index(sol, flow["file"]).find(child),
                  "workflowReferenceName {}".format(child), solution=sol.name, component="flow '{}'".format(flow["name"]),
                  detail="The child flow is in solution '{}'; move it into this solution.".format(owner.name) if owner else None)
    for comp_path in sol.component_paths or []:
        if not os.path.exists(os.path.join(sol.root, comp_path.replace("/", os.sep))):
            f.add("DEP-005", ctx.rel(os.path.join(os.path.dirname(sol.manifest_path), "solutioncomponents.yml")), None,
                  comp_path, solution=sol.name)

    # ---- layering
    manifest_text = line_index(sol, sol.manifest_path)
    if is_default_publisher(sol):
        f.add("LAY-002", manifest_rel, manifest_text.find(sol.publisher.get("unique_name") or ""),
              "publisher '{}' prefix '{}'".format(sol.publisher.get("unique_name"), sol.prefix), solution=sol.name)
    if sol.managed == "1" and not ctx.is_mounted(sol.root):
        f.add("LAY-003", manifest_rel, manifest_text.find("Managed"), "Managed = 1", solution=sol.name)
    if re.search(r"_patch_", sol.name or "", re.I) or dig(sol.manifest, "ParentSolution") or dig(sol.manifest, "ParentSolutionId"):
        f.add("LAY-004", manifest_rel, None, sol.name, solution=sol.name)
    if sol.version in ("1.0", "1.0.0", "1.0.0.0"):
        f.add("LAY-006", manifest_rel, manifest_text.find(sol.version), "Version {}".format(sol.version), solution=sol.name)
    for rc in sol.root_components:
        if rc["type"] != "1" or not rc["schema"]:
            continue
        prefix = table_prefix(rc["schema"])
        line = manifest_text.find(rc["schema"])
        system_or_ms = prefix is None or prefix in MS_FIRST_PARTY_PREFIXES
        if system_or_ms and rc["behavior"] == "0":
            f.add("LAY-001", manifest_rel, line, "table '{}' behavior 0 (include all subcomponents)".format(rc["schema"]), solution=sol.name)
        elif prefix and sol.prefix and prefix != sol.prefix and not system_or_ms:
            f.add("LAY-005", manifest_rel, line, "table '{}' (publisher prefix '{}')".format(rc["schema"], prefix), solution=sol.name)
    if not ctx.has_cmt:
        config_tables = [rc["schema"] for rc in sol.root_components if rc["type"] == "1" and rc["schema"]
                         and table_prefix(rc["schema"]) == sol.prefix
                         and re.search(r"config|setting|parameter|lookupvalue|referencedata", rc["schema"], re.I)]
        if config_tables:
            f.add("CFG-006", manifest_rel, None, ", ".join(config_tables[:8]), solution=sol.name)
    if STAGE_NAME.search(sol.display_name or ""):
        f.add("STG-006", manifest_rel, None, sol.display_name, solution=sol.name)

# =============================================================================
# Repository-level checks: deployment settings, pipelines, packages
# =============================================================================

STAGE_ALIASES = {"dev": "dev", "develop": "dev", "development": "dev", "sandbox": "dev", "sbx": "dev",
                 "test": "test", "testing": "test", "tst": "test", "qa": "test", "sit": "test", "uat": "uat",
                 "stg": "staging", "stage": "staging", "staging": "staging", "preprod": "staging", "preproduction": "staging",
                 "prd": "prod", "prod": "prod", "production": "prod"}
P_MARKER = re.compile(r"powerplatform-actions|PowerPlatform[A-Za-z]+@\d|\bpac(?:\.exe)?\s+(?:solution|auth|admin|pipeline|data|package)\b|"
                      r"SolutionPackager|Microsoft\.PowerApps\.CLI|microsoft-IsvExpTools|Microsoft\.Xrm\.Data\.PowerShell|Import-CrmSolution", re.I)
P_IMPORT = re.compile(r"powerplatform-actions/import-solution@|PowerPlatformImportSolution@|\bpac(?:\.exe)?\s+solution\s+import\b|Import-CrmSolution", re.I)
P_PACK_OR_EXPORT = re.compile(r"powerplatform-actions/(?:pack|export)-solution@|PowerPlatform(?:Pack|Export)Solution@|\bpac(?:\.exe)?\s+solution\s+(?:pack|export)\b", re.I)
P_MANAGED = re.compile(r"(?i)(?<![-\w])managed\s*:\s*['\"]?true|--managed\b|(?:solution-type|SolutionType)\s*:\s*['\"]?(?:Managed|Both)\b|"
                       r"--packagetype\s+['\"]?(?:Managed|Both)\b|(?<!un)managed\.zip")
P_UNMANAGED = re.compile(r"(?i)(?:solution-type|SolutionType)\s*:\s*['\"]?Unmanaged\b|--packagetype\s+['\"]?Unmanaged\b|"
                         r"(?<![-\w])managed\s*:\s*['\"]?false\b")
# An action/task import needs both the switch and a settings file path; a CLI import needs the path option with a value.
P_SETTINGS_SWITCH = re.compile(r"(?i)(?:use-deployment-settings-file|UseDeploymentSettingsFile)\s*:\s*['\"]?true")
P_SETTINGS_PATH = re.compile(r"(?i)(?<![\w-])(?:deployment-settings-file|DeploymentSettingsFile)\s*:\s*['\"]?[^\s'\"#]")
P_SETTINGS_CLI = re.compile(r"(?i)(?:--settings-file|(?<=\s)-sf)\s+['\"]?[^\s'\"-]")


def uses_settings(options, cli):
    if cli:
        return bool(P_SETTINGS_CLI.search(options))
    return bool(P_SETTINGS_SWITCH.search(options) and P_SETTINGS_PATH.search(options)) or bool(P_SETTINGS_CLI.search(options))
P_CHECKER = re.compile(r"(?i)check-solution@|PowerPlatformChecker@|\bpac(?:\.exe)?\s+solution\s+check\b")
P_VERSION = re.compile(r"(?i)\bpac(?:\.exe)?\s+solution\s+version\b|PowerPlatformSetSolutionVersion@|set-solution-version|online-version|"
                       r"update-solution-version|--buildversion|--revisionversion|--strategy\s")
P_UPGRADE = re.compile(r"(?i)stage-and-upgrade\s*:\s*['\"]?true|--stage-and-upgrade|import-as-holding\s*:\s*['\"]?true|--import-as-holding|"
                       r"HoldingSolution\s*:\s*['\"]?true|powerplatform-actions/upgrade-solution@|PowerPlatformApplySolutionUpgrade@|"
                       r"\bpac(?:\.exe)?\s+solution\s+upgrade\b")
P_SKIP_DEPS = re.compile(r"(?i)skip-dependency-check\s*:\s*['\"]?true|SkipProductUpdateDependencies\s*:\s*['\"]?true|--skip-dependency-check")
P_FORCE = re.compile(r"(?i)force-overwrite\s*:\s*['\"]?true|OverwriteUnmanagedCustomizations\s*:\s*['\"]?true|--force-overwrite")
P_CONVERT = re.compile(r"(?i)convert-to-managed\s*:\s*['\"]?true|ConvertToManaged\s*:\s*['\"]?true|--convert-to-managed")
P_DEPRECATED = re.compile(r"(?i)microsoft/powerplatform-actions/[\w-]+@(?:v0\b|main\b|master\b|latest\b)|PowerPlatform\w+@0\b")
P_USERPASS = re.compile(r"(?i)^\s*-?\s*user-name\s*:\s*\S|authenticationType\s*:\s*['\"]?PowerPlatformEnvironment\b|"
                        r"\bpac(?:\.exe)?\s+auth\s+create\b[^\n]*\s(?:--username|-un)\s")
# Accepts prefixed names (AZURE_CLIENT_SECRET, PP_PASSWORD) and shell assignments (export / set / $env:). The value is
# captured without a trailing lazy group, so long lines cannot cause backtracking; it is right-trimmed in code.
P_SECRET_INPUT = re.compile(r"(?i)^\s*-?\s*(?:export\s+|set\s+|\$env:)?['\"]?((?:[A-Za-z0-9]+[_-])*"
                            r"(?:client-secret|clientsecret|client_secret|password-secret|password|"
                            r"ClientSecret|serviceprincipalkey|appSecret))['\"]?\s*[:=]\s*(\S.*)$")
P_AUTH_OPTION = re.compile(r"(?i)\s(?:--clientSecret|-cs|--password|-p)\s+(['\"]?)([^\s'\"]+)\1")
P_COMMAND_END = re.compile(r"&&|\|\||;|\n")


def auth_cli_secrets(text):
    """
    Credential options of each 'pac auth create' command, searched only up to the end of that command (the next
    command separator or the next 'pac auth create'), so many commands on one line cannot make the search quadratic.
    """
    starts = [m.end() for m in P_AUTH_CREATE.finditer(text)]
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(text)
        stop = P_COMMAND_END.search(text, start, end)
        yield from P_AUTH_OPTION.finditer(text, start - 1, stop.start() if stop else end)
P_AUTH_CREATE = re.compile(r"(?i)\bpac(?:\.exe)?\s+auth\s+create\b")
SAFE_SECRET_VALUE = re.compile(r"^(?:['\"]?\s*)?(?:\$\{\{|\$\(|\$env:|\$\{|#\{|%|\$[A-Za-z_]|\[|<|''|\"\"|$|(?:secrets|variables|vars)\.)", re.I)
# YAML action/task inputs are not shell-expanded: only the platform's expression syntax is a reference there.
SAFE_INPUT_VALUE = re.compile(r"^(?:['\"]?\s*)?(?:\$\{\{|\$\(|\$\[|#\{|\[|<|''|\"\"|$|(?:secrets|variables|vars)\.)", re.I)
P_SCRIPT_KEY = re.compile(r"(?i)^(\s*)-?\s*(?:run|script|inlineScript|inline|bash|pwsh|powershell|cmd|scriptBlock)\s*:\s*(.*)$")
P_SECRET_SHELL = re.compile(r"(?i)(?:\bexport\s+|\bset\s+|\$env:)((?:[A-Za-z0-9]+[_-])*(?:client[_-]?secret|password[_-]?secret|"
                            r"password|serviceprincipalkey|appsecret))\s*=\s*(['\"]?)([^\s'\";&|]+)\2")
P_BLOCK_SCALAR = re.compile(r"^[|>][-+0-9]*\s*(?:#.*)?$")
P_COMMENT_LINE = re.compile(r"^\s*(?:#(?!\{)|(?i:rem)\b|::)")
P_CLI_IMPORT = re.compile(r"(?i)\bpac(?:\.exe)?\s+solution\s+import\b|Import-CrmSolution")
P_ARTIFACT = re.compile(r"(?i)(?:solution-file|SolutionInputFile|solution-output-file|SolutionOutputFile|--path|--zipfile|"
                        r"(?<![\w-])-(?:p|z))\s*[:=]?\s*['\"]?([^\s'\"]+\.zip)\b")
P_SPLAT = re.compile(r"\s@[A-Za-z_]\w*|\$\{\w+\[@\]\}")


def stage_of(text):
    labels = [l for l in re.split(r"[\\/._\-\s]", (text or "").lower()) if l]
    for label in reversed(labels):
        if label in STAGE_ALIASES:
            return STAGE_ALIASES[label]
    return None


def ci_get(obj, key):
    if not isinstance(obj, dict):
        return None
    for k, v in obj.items():
        if k.lower() == key.lower():
            return v
    return None


def is_placeholder(value):
    return bool(value) and bool(RE_PLACEHOLDER.match(value))


COMPONENT_DIR_NAMES = {"other", "entities", "workflows", "modernflows", "canvasapps", "botcomponents", "bots", "webresources",
                       "environmentvariabledefinitions", "pluginassemblies", "sdkmessageprocessingsteps", "appmodules",
                       "appmodulesitemaps", "optionsets", "connectionreferences", "entityrelationships", "publishers",
                       "customcontrols", "dvtablesearchs", "node_modules"}
MARKER_HINTS = ("powerplatform", "pac ", "pac.exe", "solutionpackager", "import-crmsolution", "microsoft.powerapps.cli",
                "isvexptools", "xrm.data.powershell")


SETTINGS_PATH = re.compile(r"(?i)(?:^|/)(?:settings|deploymentsettings|deployment-settings|deployment_settings)/[^/]+\.json$|"
                           r"(?:^|/)(?!appsettings)(?!local\.settings\.json$)[^/]*settings[^/]*\.json$")


def in_settings_location(rel):
    """Deployment settings by folder or file name; .NET/Functions app config and editor settings are not."""
    return bool(SETTINGS_PATH.search(rel)) and not re.search(r"(?i)(?:^|/)\.vscode/", rel)


def walk_repo_artifact_candidates(repo_root):
    for dirpath, dirnames, filenames in os.walk(repo_root, onerror=walk_error):
        parent = os.path.basename(dirpath).lower()
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and
                       not (d.lower() in COMPONENT_DIR_NAMES and not (parent == ".github" and d.lower() == "workflows"))]
        for _, path in regular_files(dirpath, dirnames, filenames):
            yield path


def discover_repo_artifacts(ctx, solutions):
    solution_files = set()
    for sol in solutions:
        solution_files.update(sol.files)
    settings, pipelines = [], []
    for path in walk_repo_artifact_candidates(ctx.repo_root):
        lower = path.lower()
        name = os.path.basename(lower)
        if name == "data_schema.xml" or "configurationmigration" in lower or re.search(r"[\\/](cmt|configdata|configuration-data)[\\/]", lower):
            ctx.has_cmt = True
        if lower.endswith(".zip"):
            try:
                with open_zip(path) as archive:
                    entries = {n.lower() for n in archive.namelist()}
            except ZIP_ERRORS:
                continue
            if "data_schema.xml" in entries:
                ctx.has_cmt = True
            in_git = os.path.exists(os.path.join(ctx.repo_root, ".git"))
            if in_git and "solution.xml" in entries and "customizations.xml" in entries:
                ctx.findings.add("DPL-013", ctx.rel(path), None, os.path.basename(path))
            continue
        if path in solution_files:
            continue
        if lower.endswith(".json"):
            text = read_text(path)  # oversized or unreadable JSON is reported by read_text (it may be a settings file)
            if text is None:
                continue
            if not re.search(r"(?i)\"(?:environmentvariables|connectionreferences)\"\s*:", text):
                # A file in a settings location that is not valid JSON may be a broken deployment settings file.
                if in_settings_location(ctx.rel(path)) and load_json_text(text) is None:
                    note_skip(path, "file in a deployment settings location is empty or not valid JSON; not checked")
                continue
            data = load_json_text(text)
            if data is None:
                note_skip(path, "looks like a deployment settings file but is not valid JSON; not checked")
                continue
            collections = [c for c in (ci_get(data, key) for key in ("EnvironmentVariables", "ConnectionReferences"))
                           if c is not None] if isinstance(data, dict) else []
            if collections:
                if not all(isinstance(c, list) for c in collections):
                    # Report it when it is clearly a settings file; other tools' JSON may use these key names too.
                    if any(isinstance(c, list) for c in collections) or in_settings_location(ctx.rel(path)):
                        note_skip(path, "deployment settings file has EnvironmentVariables/ConnectionReferences that is "
                                        "not a list; not checked")
                    continue
                settings.append({"file": path, "data": data, "stage": stage_of(ctx.rel(path))})
        elif lower.endswith((".yml", ".yaml", ".ps1", ".psm1", ".sh", ".cmd", ".bat")):
            text = read_text(path)
            if text and any(h in text.lower() for h in MARKER_HINTS) and P_MARKER.search(text):
                pipelines.append({"file": path, "text": text})
    return settings, pipelines


def settings_entries(data):
    env = {}
    for item in ci_get(data, "EnvironmentVariables") or []:
        if isinstance(item, dict) and s(ci_get(item, "SchemaName")):
            env[s(ci_get(item, "SchemaName"))] = s(ci_get(item, "Value"))
    crs = {}
    for item in ci_get(data, "ConnectionReferences") or []:
        if isinstance(item, dict) and s(ci_get(item, "LogicalName")):
            crs[s(ci_get(item, "LogicalName"))] = {"ConnectionId": s(ci_get(item, "ConnectionId")),
                                                   "ConnectorId": s(ci_get(item, "ConnectorId"))}
    return env, crs


P_SUBSTITUTION = re.compile(r"(?i)replacetokens|replace-tokens|qetza|FileTransform|variable-substitution|envsubst|tokenize|"
                            r"Set-Content|jq\s|yq\s|sed\s+-i|ConvertTo-Json")


def pipeline_lines(pipe):
    lines = pipe["text"].splitlines()
    return lines, pipe["file"].lower().endswith((".yml", ".yaml")), comment_mask(lines, pipe["file"].lower().endswith((".ps1", ".psm1")))


def import_blocks(pipe):
    """(line index, text) of each (uncommented) import step or command in a pipeline."""
    lines, is_yaml, comments = pipeline_lines(pipe)
    for index, line in enumerate(lines):
        if not comments[index] and P_IMPORT.search(line):
            yield index, command_block(lines, index) if P_CLI_IMPORT.search(line) or not is_yaml else step_block(lines, index)


def substituted_before(pipe, settings_file, import_index):
    """A token-replacement step before this import that targets the settings file (by name or a JSON file pattern)."""
    lines, is_yaml, comments = pipeline_lines(pipe)
    name = os.path.basename(settings_file).lower()
    for index in range(min(import_index, len(lines))):
        if comments[index] or not P_SUBSTITUTION.search(lines[index]):
            continue
        block = (step_block(lines, index) if is_yaml else command_block(lines, index)).lower()
        if name in block or re.search(r"\*[^\s'\"]*\.json|\*\*", block):
            return True
    return False


P_SETTINGS_REF = re.compile(r"(?i)(?<![\w-])(?:deployment-settings-file|DeploymentSettingsFile)\s*:\s*['\"]?([^\s'\"#]+)|"
                            r"(?:--settings-file|(?<=\s)-sf)\s+['\"]?([^\s'\"]+)")
P_ROOT_VAR = re.compile(r"^(?:\$\([^)]*\)|\$\{\{[^}]*\}\}|\$\{?[A-Za-z_]\w*\}?|%[^%]+%|\$env:[A-Za-z_]\w*)/")


def uses_settings_file(block, settings_file, name_unique=False):
    """
    Whether an import step deploys with this settings file. A literal argument (after a leading workspace variable such
    as $(System.DefaultWorkingDirectory)/ or ${{ github.workspace }}/) is matched by normalized path, so
    deploy/Alpha/settings.prod.json and deploy/Beta/settings.prod.json stay apart. When the path does not match (the
    import may read a copy, for example $(Pipeline.Workspace)/drop/settings.json) or the argument contains other
    expressions, the file name is used, but only when no other discovered settings file has the same name.
    Without a recognizable argument, the file name appearing in the step is used.
    """
    target = settings_file.replace("\\", "/").lower()
    name = target.rsplit("/", 1)[-1]
    refs = [(m.group(1) or m.group(2)).replace("\\", "/") for m in P_SETTINGS_REF.finditer(block)]
    if not refs:
        return name in block.lower()
    for ref in refs:
        ref = P_ROOT_VAR.sub("", ref).lower()
        if re.search(r"[$%{}]", ref):
            if ref.rsplit("/", 1)[-1] == name:
                return True  # unresolved expression: every same-named file may be the one used (kept ambiguous)
            continue
        ref = "/".join(p for p in ref.split("/") if p not in ("", ".", ".."))  # relative to an unknown working folder
        if ref and (target == ref or target.endswith("/" + ref)):
            return True
        if name_unique and ref.rsplit("/", 1)[-1] == name:
            return True  # a copy of the only settings file with this name (for example a published build artifact)
    return False


def imported_unsubstituted(settings_file, pipelines, name_unique=False):
    """A pipeline imports with this settings file and has no step that fills in its values first."""
    for pipe in pipelines:
        for index, block in import_blocks(pipe):
            if uses_settings_file(block, settings_file, name_unique) and not substituted_before(pipe, settings_file, index):
                return True
    return False


def package_base(file_name):
    """Solution unique name from a package file name: 'Contoso_1_0_0_2_managed.zip' -> 'contoso'."""
    base = re.sub(r"(?i)\.zip$", "", file_name).lower()
    while True:
        stripped = re.sub(r"(?:[_.-](?:managed|unmanaged)|[_.-]v?\d+(?:[_.]\d+)*)$", "", base)
        if stripped == base:
            return base
        base = stripped


def settings_import_owners(settings_file, pipelines, solutions, name_unique=False):
    """(referenced, owners): whether an import uses this settings file, and the solutions whose package that import deploys."""
    referenced, owners = False, []
    for pipe in pipelines:
        for _, block in import_blocks(pipe):
            if not uses_settings_file(block, settings_file, name_unique):
                continue
            referenced = True
            for match in P_ARTIFACT.finditer(block):
                base = package_base(os.path.basename(match.group(1)))
                owners += [sol for sol in solutions if sol.name and sol.name.lower() == base and sol not in owners]
    return referenced, owners


def assign_settings_owners(settings, solutions, pipelines):
    """
    Decide which solution(s) each deployment settings file configures: the solution whose package an import deploys
    with it; otherwise the solutions whose environment variables / connection references it lists. Files that list
    entries of several solutions are marked ambiguous, so missing entries are not reported as blockers for each of them.
    """
    names = [os.path.basename(e["file"]).lower() for e in settings]
    for entry in settings:
        entry["name_unique"] = names.count(os.path.basename(entry["file"]).lower()) == 1
        keys = {k.lower() for k in entry["env"]} | {k.lower() for k in entry["crs"]}
        referenced, owners = settings_import_owners(entry["file"], pipelines, solutions, entry["name_unique"])
        entry["ambiguous"] = False
        if not owners:
            owners = [sol for sol in solutions
                      if keys & ({k.lower() for k in sol.env_vars} | {k.lower() for k in sol.connection_refs})]
            entry["ambiguous"] = len({(o.name or "").lower() for o in owners}) > 1
            if not owners and referenced and len({(s_.name or "").lower() for s_ in solutions}) == 1:
                owners = list(solutions)
        entry["owners"] = owners


def ambiguous_args(entry):
    if not entry.get("ambiguous"):
        return {}
    return {"severity": "Info", "detail": "This settings file lists entries of several solutions and no import ties it to one "
                                          "of them; confirm which solution it configures."}


def check_settings(ctx, solutions, settings, has_import, pipelines=()):
    f = ctx.findings
    for entry in settings:
        entry["env"], entry["crs"] = settings_entries(entry["data"])
        entry["index"] = LineIndex(read_text(entry["file"]) or "")
    assign_settings_owners(settings, solutions, pipelines)
    for sol in solutions:
        associated = [e for e in settings if any(o is sol for o in e["owners"])]
        sol.settings_files = [ctx.rel(e["file"]) for e in associated]
        if not associated and (sol.env_vars or sol.connection_refs):
            f.add("CFG-001", ctx.rel(sol.manifest_path), None,
                  "{} environment variable(s), {} connection reference(s)".format(len(sol.env_vars), len(sol.connection_refs)),
                  solution=sol.name, severity=None if has_import else "Info")
        for entry in associated:
            rel = ctx.rel(entry["file"])
            idx = entry["index"]
            env_lower = {k.lower(): v for k, v in entry["env"].items()}
            cr_lower = {k.lower(): v for k, v in entry["crs"].items()}
            values = [v for v in entry["env"].values()] + [c["ConnectionId"] for c in entry["crs"].values()]
            template = entry["stage"] is None and values and all(v in (None, "") for v in values) and \
                not imported_unsubstituted(entry["file"], pipelines, entry.get("name_unique", False))
            if template:
                f.add("CFG-003", rel, None, "all values are empty", solution=sol.name, severity="Info",
                      detail="Looks like a 'pac solution create-settings' template. Keep one filled-in file per stage or substitute values in the pipeline.")
            for logical in sorted(sol.connection_refs):
                if logical.lower() not in cr_lower:
                    f.add("CFG-002", rel, None, "connection reference {}".format(logical), solution=sol.name,
                          **ambiguous_args(entry))
                    continue
                item = cr_lower[logical.lower()]
                line = idx.find(logical)
                if not template and not item["ConnectionId"]:
                    f.add("CFG-003", rel, line, "{} ConnectionId is empty".format(logical), solution=sol.name)
                want = (sol.connection_refs[logical].get("connector_id") or "").lower().rstrip("/")
                have = (item["ConnectorId"] or "").lower().rstrip("/")
                if want and have and not is_placeholder(have) and want.split("/")[-1] != have.split("/")[-1]:
                    f.add("CFG-005", rel, line, "{}: settings '{}' vs solution '{}'".format(logical, have, want), solution=sol.name)
            for schema in sorted(sol.env_vars):
                var = sol.env_vars[schema]
                has_fallback = var.get("default") not in (None, "") or var.get("value") not in (None, "")
                if schema.lower() not in env_lower:
                    args = ambiguous_args(entry) if entry["ambiguous"] else {
                        "severity": "Warning" if has_fallback else None,
                        "detail": "The solution's default/current value will be used." if has_fallback else None}
                    f.add("CFG-002", rel, None, "environment variable {}".format(schema), solution=sol.name, **args)
                    continue
                value = env_lower[schema.lower()]
                line = idx.find(schema)
                if not template and value in (None, "") and not has_fallback:
                    f.add("CFG-003", rel, line, "{} Value is empty".format(schema), solution=sol.name)
                if value and not is_placeholder(value):
                    if var.get("type") == "Secret" and not RE_KEYVAULT_REF.match(value):
                        f.add("ENV-005", rel, line, "{}: {}".format(schema, redact(value)), solution=sol.name)
                    for _, kind, secret in secret_hits(value):
                        f.add("SEC-001", rel, line, "{} in {}: {}".format(kind, schema, redact(secret)), solution=sol.name)
                    if entry["stage"]:
                        for match in RE_URL.finditer(value):
                            other = stage_of(match.group(1))
                            if other and other != entry["stage"]:
                                f.add("STG-005", rel, line, "{} points to host {} in a '{}' settings file".format(
                                    schema, match.group(1), entry["stage"]), solution=sol.name)
                    problems = validate_env_value(var, value)
                    if problems:
                        f.add("ENV-007", rel, line, "{} {}".format(schema, "; ".join(problems)), solution=sol.name)
            known = {k.lower() for k in sol.env_vars} | {k.lower() for k in sol.connection_refs}
            if len({(s_.name or "").lower() for s_ in solutions}) == 1:
                stale = [k for k in list(entry["env"]) + list(entry["crs"]) if k.lower() not in known]
                if stale:
                    f.add("CFG-004", rel, None, ", ".join(sorted(stale))[:200], solution=sol.name)
        staged = [e for e in associated if e["stage"]]
        for i, first in enumerate(staged):
            for second in staged[i + 1:]:
                if first["stage"] == second["stage"]:
                    continue
                for key, item in first["crs"].items():
                    other = second["crs"].get(key)
                    cid = item["ConnectionId"]
                    if other and cid and not is_placeholder(cid) and cid == other["ConnectionId"]:
                        f.add("STG-005", ctx.rel(second["file"]), second["index"].find(key),
                              "{} uses the same ConnectionId in '{}' and '{}'".format(key, first["stage"], second["stage"]), solution=sol.name)
                for key, value in first["env"].items():
                    if value and not is_placeholder(value) and second["env"].get(key) == value and env_specific_reasons(value):
                        f.add("STG-005", ctx.rel(second["file"]), second["index"].find(key),
                              "{} has the same environment-specific value in '{}' and '{}'".format(key, first["stage"], second["stage"]),
                              solution=sol.name)
        for schema, var in sorted(sol.env_vars.items()):
            if var.get("default") in (None, "") and var.get("value") in (None, "") and var.get("def_file") and \
                    not any(schema.lower() in {k.lower() for k, v in e["env"].items() if v not in (None, "")} for e in associated):
                automated = has_import or bool(associated)
                f.add("ENV-004", ctx.rel(var["def_file"]), None, schema, solution=sol.name,
                      severity=None if automated else "Info", component="environment variable {}".format(schema),
                      detail=None if automated else "No importing pipeline or settings file found: a manual import will prompt for this value.")


def line_indent(line):
    return len(line) - len(line.lstrip(" "))


def step_block(lines, index):
    """Text of the YAML step (list item) that contains line 'index'; for plain scripts the line plus continuations."""
    start, threshold = index, line_indent(lines[index])
    if not lines[index].lstrip().startswith("- "):
        j = index - 1
        while j >= 0:
            line = lines[j]
            if line.strip() and line_indent(line) < threshold:
                if line.lstrip().startswith("- "):
                    start = j
                    break
                threshold = line_indent(line)
            j -= 1
    base = line_indent(lines[start]) if lines[start].lstrip().startswith("- ") else -1
    end = index + 1
    while end < len(lines):
        line, previous = lines[end], lines[end - 1].rstrip()
        if (base >= 0 and (not line.strip() or line_indent(line) > base)) or previous.endswith(("\\", "`", "^")):
            end += 1
        else:
            break
    return "\n".join(lines[start:end])


def import_evidence(line):
    match = P_IMPORT.search(line)
    return "import step: {}".format(match.group(0).rstrip("@") if match else "solution import")


CONTINUATION = ("\\", "`", "^")


def command_span(lines, index):
    """(start, end) line indexes of one shell command: the line plus continuations (\\, ` or ^ at the end of a line)."""
    start = index
    while start > 0 and lines[start - 1].rstrip().endswith(CONTINUATION):
        start -= 1
    end = index + 1
    while end < len(lines) and lines[end - 1].rstrip().endswith(CONTINUATION):
        end += 1
    return start, end


def command_block(lines, index):
    """One shell command: the line plus the lines it continues from and onto (\\, ` or ^ at the end of a line)."""
    start, end = command_span(lines, index)
    return "\n".join(lines[start:end])


def continued_auth_secrets(lines, index):
    """
    Literal credentials of a 'pac auth create' command split over continued lines: (line number, value) pairs located
    on the line that holds the value. Single-line commands are handled by the per-line check.
    """
    start, end = command_span(lines, index)
    if end - start < 2:
        return []
    found = []
    joined = " ".join(re.sub(r"[\\`^]\s*$", " ", line.rstrip()) for line in lines[start:end])
    for cli in auth_cli_secrets(joined):
        value = cli.group(2)
        line = next((n for n in range(start, end) if value in lines[n]), start)
        found.append((line + 1, value))
    return found


def script_mask(lines):
    """True for YAML lines that are shell script: inline 'run: ...' values and the lines of 'run: |' style blocks."""
    mask, block_indent = [], None
    for line in lines:
        if block_indent is not None:
            if not line.strip() or line_indent(line) > block_indent:
                mask.append(True)
                continue
            block_indent = None
        match = P_SCRIPT_KEY.match(line)
        if match and P_BLOCK_SCALAR.match(match.group(2).strip()):
            block_indent = len(match.group(1))
            mask.append(False)
        else:
            mask.append(bool(match and match.group(2).strip()))
    return mask


def _content(line):
    return bool(line.strip()) and not line.lstrip().startswith("#")


def github_job_span(lines, index):
    """(start, end) of the GitHub Actions job (a key under 'jobs:') that contains line 'index', or None."""
    jobs = next((i for i, line in enumerate(lines) if re.match(r"^jobs\s*:\s*(?:#.*)?$", line)), None)
    if jobs is None or index <= jobs:
        return None
    job_indent = next((line_indent(line) for line in lines[jobs + 1:] if _content(line)), None)
    start = next((j for j in range(index, jobs, -1) if _content(lines[j]) and line_indent(lines[j]) == job_indent), None)
    if start is None:
        return None
    end = next((j for j in range(start + 1, len(lines)) if _content(lines[j]) and line_indent(lines[j]) <= job_indent), len(lines))
    return start, end


def ado_job_span(lines, index):
    """(start, end) of the Azure Pipelines '- job:' / '- deployment:' item that contains line 'index', or None."""
    start = next((j for j in range(index, -1, -1) if re.match(r"^\s*-\s*(?:job|deployment)\s*:", lines[j])), None)
    if start is None:
        return None
    indent = line_indent(lines[start])
    end = next((j for j in range(start + 1, len(lines)) if _content(lines[j]) and
                (line_indent(lines[j]) < indent or (line_indent(lines[j]) == indent and lines[j].lstrip().startswith("- ")))),
               len(lines))
    return start, end


def comment_mask(lines, powershell):
    """True for lines that are comments (YAML/shell '#', cmd REM/::, PowerShell <# ... #> blocks)."""
    mask, in_block = [], False
    for line in lines:
        stripped = line.strip()
        if powershell and not in_block and stripped.startswith("<#"):
            in_block = "#>" not in stripped[2:]
            mask.append(True)
            continue
        if in_block:
            in_block = "#>" not in stripped
            mask.append(True)
            continue
        mask.append(bool(P_COMMENT_LINE.match(line)))
    return mask


def artifact_kind(text):
    """'managed' / 'unmanaged' from a package option or file name in text, else None."""
    if P_UNMANAGED.search(text):
        return "unmanaged"
    for match in P_ARTIFACT.finditer(text):
        name = os.path.basename(match.group(1)).lower()
        if "unmanaged" in name:
            return "unmanaged"
        if "managed" in name:
            return "managed"
    return "managed" if P_MANAGED.search(text) else None


def produced_artifacts(pipelines):
    """Map package file name -> 'managed'/'unmanaged' for every pack/export step in any pipeline."""
    kinds = {}
    for pipe in pipelines:
        lines = pipe["text"].splitlines()
        is_yaml = pipe["file"].lower().endswith((".yml", ".yaml"))
        for index, line in enumerate(lines):
            if not P_PACK_OR_EXPORT.search(line):
                continue
            block = command_block(lines, index) if re.search(r"(?i)\bpac(?:\.exe)?\s+solution", line) or not is_yaml \
                else step_block(lines, index)
            kind = "unmanaged" if P_UNMANAGED.search(block) else "managed" if P_MANAGED.search(block) else None
            for match in P_ARTIFACT.finditer(block):
                if kind:
                    kinds.setdefault(os.path.basename(match.group(1)).lower(), kind)
    return kinds


def secret_value_below(lines, index):
    """Value of a YAML block scalar ('key: |-') that starts on the line after 'index': (line number, text)."""
    indent = line_indent(lines[index])
    for number in range(index + 1, len(lines)):
        line = lines[number]
        if not line.strip():
            continue
        if line_indent(line) <= indent:
            return None, None
        return number + 1, line.strip()
    return None, None


def check_pipelines(ctx, solutions, pipelines):
    f = ctx.findings
    if not pipelines:
        return False
    all_text = "\n".join(p["text"] for p in pipelines)
    needs_settings = any(sol.env_vars or sol.connection_refs for sol in solutions)
    produced = produced_artifacts(pipelines)
    any_import = False
    for pipe in pipelines:
        text, rel = pipe["text"], ctx.rel(pipe["file"])
        lines = text.splitlines()
        lower_rel = rel.lower()
        is_yaml = lower_rel.endswith((".yml", ".yaml"))
        comments = comment_mask(lines, lower_rel.endswith((".ps1", ".psm1")))
        # GitHub Actions and Azure DevOps do not expand $name in step inputs; GitLab, Bitbucket and others do.
        strict_inputs = is_yaml and (".github/workflows/" in lower_rel or bool(re.search(r"(?m)^\s*-\s*task\s*:", text)))
        shell = script_mask(lines) if strict_inputs else [True] * len(lines)
        import_lines = [i + 1 for i, line in enumerate(lines) if not comments[i] and P_IMPORT.search(line)]
        any_import = any_import or bool(import_lines)
        for number, line in enumerate(lines, 1):
            # Credentials are checked on every line: commenting a secret out does not remove it from the repository.
            content = re.sub(r"^(\s*)(?:#|(?i:rem)\b|::)\s?", r"\1", line) if comments[number - 1] else line
            # $name is a variable only where a shell expands it, not in YAML action/task inputs.
            safe = SAFE_SECRET_VALUE if shell[number - 1] else SAFE_INPUT_VALUE
            match = P_SECRET_INPUT.match(content)
            if match:
                value, where = match.group(2).strip(), number
                if re.match(r"(?i)^\s*-?\s*(?:export\s|set\s|\$env:)", content):
                    safe = SAFE_SECRET_VALUE
                if P_BLOCK_SCALAR.match(value):
                    where, value = secret_value_below(lines, number - 1)
                if value and not safe.search(value) and len(value.strip("'\" ")) >= 6:
                    f.add("DPL-003", rel, where, "{}: {}".format(match.group(1), redact(value.strip("'\" "))))
            for cli in auth_cli_secrets(content):
                if not SAFE_SECRET_VALUE.search(cli.group(2)):
                    f.add("DPL-003", rel, number, "pac auth create ... {}".format(redact(cli.group(2))))
            if P_AUTH_CREATE.search(content):
                for where, value in continued_auth_secrets(lines, number - 1):
                    if not SAFE_SECRET_VALUE.search(value):
                        f.add("DPL-003", rel, where, "pac auth create ... {}".format(redact(value)))
            for assignment in P_SECRET_SHELL.finditer(content):
                if not match and not SAFE_SECRET_VALUE.search(assignment.group(3)) and len(assignment.group(3)) >= 6:
                    f.add("DPL-003", rel, number, "{}: {}".format(assignment.group(1), redact(assignment.group(3))))
            for secret in secret_hits(content):
                if not safe.search(secret[2]):
                    f.add("SEC-001", rel, number, "{}: {}".format(secret[1], redact(secret[2])))
            if comments[number - 1]:
                continue
            userpass = P_USERPASS.search(line)
            if userpass:
                kind = userpass.group(0).lower()
                f.add("DPL-004", rel, number, "pac auth create --username" if "pac" in kind else
                      "authenticationType: PowerPlatformEnvironment" if "authenticationtype" in kind else "user-name input")
            for rule_id, pattern in (("DPL-006", P_SKIP_DEPS), ("DPL-007", P_FORCE), ("DPL-008", P_CONVERT), ("DPL-009", P_DEPRECATED)):
                hit = pattern.search(line)
                if hit:
                    f.add(rule_id, rel, number, hit.group(0).strip())
        if not import_lines:
            continue
        for number in import_lines:
            line = lines[number - 1]
            # A CLI import is judged on its own command (with continuations); an action/task on its own YAML step.
            cli = bool(P_CLI_IMPORT.search(line))
            block = command_block(lines, number - 1) if cli or not is_yaml else step_block(lines, number - 1)
            options = text if cli and P_SPLAT.search(block) else block  # splatted arguments are defined elsewhere
            evidence = import_evidence(line)
            kind = artifact_kind(block)
            if kind is None:
                for match in P_ARTIFACT.finditer(block):
                    kind = produced.get(os.path.basename(match.group(1)).lower()) or kind
            if kind == "unmanaged":
                names = [os.path.basename(m.group(1)) for m in P_ARTIFACT.finditer(block)]
                f.add("DPL-001", rel, number, "imports unmanaged package {}".format(names[0]) if names else evidence)
            elif kind is None:
                f.add("DPL-001", rel, number, evidence, severity="Info",
                      detail="No evidence of a managed package for this import; confirm the imported artifact is managed.")
            # Whether a settings file is needed depends on the solution this import deploys, when its package is known.
            imported = {package_base(os.path.basename(m.group(1))) for m in P_ARTIFACT.finditer(block)}
            matched = [sol for sol in solutions if sol.name and sol.name.lower() in imported]
            need = any(sol.env_vars or sol.connection_refs for sol in matched) if matched else needs_settings
            if need and not uses_settings(options, cli):
                f.add("DPL-002", rel, number, evidence)
            if not P_UPGRADE.search(text):
                f.add("DPL-011", rel, number, evidence)
        is_github = ".github/workflows/" in lower_rel
        if is_yaml:
            # Deployment protection is a property of the job that imports, so each importing job is checked on its own.
            flagged = set()
            for number in import_lines:
                span = github_job_span(lines, number - 1) if is_github else ado_job_span(lines, number - 1)
                block = "\n".join(lines[span[0]:span[1]]) if span else text
                protected = re.search(r"(?m)^\s*environment\s*:", block) if is_github else \
                    re.search(r"(?m)^\s*-?\s*(?:deployment|environment)\s*:", block)
                if not protected and (span or "file") not in flagged:
                    flagged.add(span or "file")
                    f.add("DPL-012", rel, number, "GitHub job without 'environment:'" if is_github else
                          "Azure Pipelines job without a deployment environment")
    builds = [p for p in pipelines if P_IMPORT.search(p["text"]) or P_PACK_OR_EXPORT.search(p["text"])]
    if builds and not P_CHECKER.search(all_text):
        f.add("DPL-005", ctx.rel(builds[0]["file"]), None, "no PowerPlatformChecker / check-solution / pac solution check")
    if builds and not P_VERSION.search(all_text):
        f.add("DPL-010", ctx.rel(builds[0]["file"]), None, "no solution version stamping step")
    return any_import

# =============================================================================
# Orchestration and output
# =============================================================================

MANAGED_LABEL = {"0": "Unmanaged", "1": "Managed", "2": "Both (managed + unmanaged)"}


def detect_repo_root(path):
    """Nearest folder with .git; otherwise the working directory when it contains the path; otherwise the path's folder."""
    start = path if os.path.isdir(path) else os.path.dirname(path)
    current = start
    while True:
        if os.path.isdir(os.path.join(current, ".git")) or os.path.isfile(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    cwd = long_path(os.getcwd())
    try:
        if os.path.commonpath([cwd.lower(), start.lower()]) == cwd.lower():
            return cwd
    except ValueError:
        pass
    return start


def discover_zip_layout(root):
    lower = {n.lower(): n for n in os.listdir(root)}
    if "solution.xml" in lower and "customizations.xml" in lower:
        # Same containment checks as every other manifest: a linked file could point outside the reviewed folder.
        if all(safe_file(os.path.join(root, lower[n]), root) for n in ("solution.xml", "customizations.xml")):
            return Solution("xml", root, os.path.join(root, lower["solution.xml"]))
    return None


def connectors_used(sol):
    names = set()
    for cref in sol.connection_refs.values():
        if cref.get("connector_id"):
            names.add(cref["connector_id"].split("/")[-1].lower())
    for flow in sol.flows.values():
        for key, ref in (dig(flow["data"], "properties", "connectionReferences") or {}).items():
            if isinstance(ref, dict):
                names.add((s(dig(ref, "api", "name")) or (s(ref.get("id")) or "").split("/")[-1] or key).lower())
    for app in sol.canvas_apps:
        conns = app["connection_refs"] if isinstance(app["connection_refs"], dict) else {}
        for conn in conns.values():
            if isinstance(conn, dict) and s(conn.get("id")):
                names.add(s(conn.get("id")).split("/")[-1].lower())
    return sorted(n for n in names if n)


def inventory(ctx, sol):
    rc_counts = {}
    for rc in sol.root_components:
        label = ROOT_COMPONENT_TYPES.get(rc["type"] or "", "Type {}".format(rc["type"]))
        if rc["type"] and rc["type"].isdigit() and int(rc["type"]) >= 10000:
            label = "Solution-aware component (org-specific type {})".format(rc["type"])
        rc_counts[label] = rc_counts.get(label, 0) + 1
    return {
        "name": sol.name, "display_name": scrub(sol.display_name), "format": sol.fmt, "root": ctx.rel(sol.root) or ".",
        "manifest": ctx.rel(sol.manifest_path), "version": sol.version,
        "package_type": MANAGED_LABEL.get(sol.managed or "", sol.managed), "publisher": sol.publisher,
        "root_components": dict(sorted(rc_counts.items())), "missing_dependencies": len(sol.missing_deps),
        "environment_variables": [{"schema_name": k, "type": v.get("type"), "has_default": v.get("default") not in (None, ""),
                                   "value_committed": v.get("value") not in (None, ""), "is_required": v.get("is_required", False),
                                   "used_by": sorted(scrub(u) for u in sol.structured_env_refs.get(k, []))}
                                  for k, v in sorted(sol.env_vars.items())],
        "connection_references": [{"logical_name": k, "connector": (v.get("connector_id") or "").split("/")[-1],
                                   "used_by": sorted(scrub(u) for u in sol.cr_usage.get(k, []))}
                                  for k, v in sorted(sol.connection_refs.items())],
        "cloud_flows": [{"name": scrub(fl["name"]), "file": ctx.rel(fl["file"]),
                         "state": {"0": "Off", "1": "On"}.get(fl.get("state") or "", fl.get("state")),
                         "connection_references": fl.get("connection_refs", []), "environment_variables": fl.get("env_vars", []),
                         "child_flows": fl.get("child_flows", [])} for fl in sorted(sol.flows.values(), key=lambda x: x["name"] or "")],
        "canvas_apps": [scrub(a.get("display_name") or a["name"]) for a in sol.canvas_apps],
        "custom_connector_files": len([c for c in sol.connectors if c["kind"] == "openapi"]),
        "connectors_used": connectors_used(sol),
        "agents": [scrub(b["name"]) for b in sol.bots],
        "deployment_settings_files": getattr(sol, "settings_files", []),
        "files_scanned": len(sol.files),
    }


def summarize(findings):
    summary = {"critical": 0, "warning": 0, "info": 0, "deployment_blockers": 0, "environment_specific": 0, "security": 0}
    for item in findings:
        summary[item["severity"].lower()] = summary.get(item["severity"].lower(), 0) + 1
        if item["severity"] != "Info":
            if TAG_BLOCKER in item["tags"]:
                summary["deployment_blockers"] += 1
            if TAG_ENV in item["tags"]:
                summary["environment_specific"] += 1
            if TAG_SECURITY in item["tags"]:
                summary["security"] += 1
    return summary


def scan(scan_path, repo_root=None):
    """Scan unpacked source, an exported solution .zip, or a folder of exported .zip files."""
    global _SKIPPED
    scan_path = long_path(scan_path)
    repo_root = long_path(repo_root) if repo_root else detect_repo_root(scan_path)
    previous, _SKIPPED = _SKIPPED, []
    try:
        with tempfile.TemporaryDirectory(prefix="alm-scan-") as tmp:
            return _scan(scan_path, repo_root, long_path(tmp))
    finally:
        _SKIPPED = previous


class ScanError(Exception):
    pass


def drop_findings_shared_with_source(findings, duplicates):
    """
    A committed package of a solution that is also present as unpacked source is reviewed in full, but only the findings
    that differ from the source are kept for it (for example a secret or blocker present only in a stale package).
    """
    if not duplicates:
        return
    labels = {d["file"]: d["solution"].lower() for d in duplicates}

    def package_of(item):
        file = item["file"] or ""
        return next((label for label in labels if file == label or file.startswith(label + "!")), None)

    def key(item):
        # Flows are identified by the GUID in their file name in both layouts (the display label can differ); other
        # file-level findings by the file name.
        name = os.path.basename((item["file"] or "").split("!")[-1])
        guid = re.search(GUID_RE, name)
        component = guid.group(0).lower() if guid else (item["component"] or name.lower())
        return (item["rule_id"], (item["solution"] or "").lower(), component, item["evidence"])

    def always_kept(item):
        # Every copy of a credential must be removed, and coverage gaps are never hidden.
        return TAG_SECURITY in item["tags"] or item["rule_id"] == "SCN-001"

    source = {key(i) for i in findings.items if package_of(i) is None}
    findings.items = [i for i in findings.items if package_of(i) is None or always_kept(i) or key(i) not in source]


def _extract(ctx, zip_path, target):
    name = os.path.basename(zip_path)
    try:
        archive = open_zip(zip_path)
    except ZIP_ERRORS as exc:
        raise ScanError("cannot open {} as a zip file: {}".format(name, exc))
    with archive:
        members = archive.infolist()
        if ctx.extracted_bytes + sum(m.file_size for m in members) > MAX_ZIP_UNCOMPRESSED_BYTES or \
                ctx.extracted_entries + len(members) > MAX_ZIP_ENTRIES:
            raise ScanError("{} exceeds the scan budget ({} GB or {} files across all packages); refusing to extract it".format(
                name, MAX_ZIP_UNCOMPRESSED_BYTES // (1024 ** 3), MAX_ZIP_ENTRIES))
        ctx.extracted_bytes += sum(m.file_size for m in members)
        ctx.extracted_entries += len(members)
        real_target = os.path.realpath(target)
        destinations = set()
        windows = os.sep == "\\"
        try:
            for member in members:
                entry = member.filename
                parts = re.split(r"[\\/]" if windows else "/", entry.rstrip("/\\" if windows else "/"))
                # zipfile.extract() rewrites such names (drops '..', '.', absolute and drive prefixes; on Windows also
                # invalid characters and trailing dots or spaces), so they could land on another member's path. They
                # are reported and not extracted.
                if not entry or entry[:1] in ("/", "\\") or any(p in ("", ".", "..") for p in parts) or \
                        (windows and any(re.search(r'[:<>|"?*\x00-\x1f]', p) or p != p.rstrip(". ") for p in parts)):
                    note_skip("{}!{}".format(zip_path, entry), "unsafe or non-canonical entry name; not extracted")
                    continue
                dest = os.path.realpath(os.path.join(target, *parts))
                if not dest.startswith(real_target + os.sep):
                    note_skip("{}!{}".format(zip_path, entry), "entry resolves outside the extraction folder; not extracted")
                    continue
                key = os.path.normcase(dest)
                if key in destinations and not member.is_dir():
                    # A later member would overwrite an earlier one, which would then never be reviewed.
                    note_skip("{}!{}".format(zip_path, entry), "duplicate entry for the same path; only one copy can be reviewed")
                    continue
                destinations.add(key)
                archive.extract(member, target)
        except ZIP_ERRORS as exc:
            raise ScanError("cannot extract {}: {}".format(name, exc))


def _scan(scan_path, repo_root, tmp):
    findings = Findings()
    ctx = Context(repo_root, findings)
    solutions = []
    zips = []
    single_zip = os.path.isfile(scan_path) and scan_path.lower().endswith(".zip")
    if single_zip:
        zips = [scan_path]
    elif os.path.isdir(scan_path):
        solutions = discover_solutions(scan_path)
        if not solutions:
            zipped = discover_zip_layout(scan_path)
            solutions = [zipped] if zipped else []
        zips = find_solution_zips(scan_path)
    unreadable = []
    for sol in solutions:
        load_manifest(sol)
        if not sol.name:
            unreadable.append(sol)
    source_names = {sol.name.lower() for sol in solutions if sol.name}
    for number, zip_path in enumerate(zips):
        rel = os.path.relpath(zip_path, repo_root)
        label = (os.path.basename(zip_path) if rel.startswith("..") else rel).replace("\\", "/")
        target = os.path.join(tmp, "pkg{}".format(number))
        os.makedirs(target)
        try:
            _extract(ctx, zip_path, target)
        except ScanError as exc:
            if single_zip:
                raise
            # In a folder of packages, one bad package must not hide the others: report it and continue.
            note_skip(zip_path, "{}; this package was not reviewed".format(exc))
            continue
        ctx.mounts.append((target, label))
        found = discover_zip_layout(target)
        if not found:
            continue
        load_manifest(found)
        if not found.name:
            unreadable.append(found)
            continue
        if found.name.lower() in source_names:
            # Same solution as the unpacked source. The package may be stale or built differently, so it is reviewed too.
            ctx.duplicate_packages.append({"file": label, "solution": found.name})
        solutions.append(found)
    ctx.scanned_zips = set(zips)
    for sol in unreadable:
        note_skip(sol.manifest_path, "solution manifest could not be read; this solution was not reviewed")
    solutions = [sol for sol in solutions if sol.name]
    for sol in solutions:
        collect_files(sol)
        parse_connection_references(sol)
        parse_environment_variables(sol)
        parse_flows(sol)
        parse_canvas_apps(sol)
        parse_connectors_and_bots(sol)
    settings, pipelines = discover_repo_artifacts(ctx, solutions)
    for sol in solutions:
        analyze_solution_content(ctx, sol)
    has_import = check_pipelines(ctx, solutions, pipelines)
    for sol in solutions:
        guarded(sol.manifest_path, "solution", check_solution, ctx, sol, solutions)
    check_settings(ctx, solutions, settings, has_import, pipelines)
    for path, reason in _SKIPPED or []:
        findings.add("SCN-001", ctx.rel(path), None, reason)
    drop_findings_shared_with_source(findings, ctx.duplicate_packages)
    items = findings.finalize()
    # Every value taken from the reviewed files (names, paths, labels) is scrubbed for output; the originals stay in
    # memory for file access and matching. Rule text written by this scanner is left as is.
    return scrub_tree({
        "scanner": {"name": SCANNER_NAME, "version": SCANNER_VERSION},
        "generated_at": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
        "scanned_path": display_path(scan_path), "repo_root": display_path(repo_root),
        "summary": summarize(items),
        "complete": bool(solutions) and not any(item["rule_id"] == "SCN-001" for item in items),
        "solutions": [inventory(ctx, sol) for sol in solutions],
        "duplicate_packages": ctx.duplicate_packages,
        "deployment_settings_files": [{"file": ctx.rel(e["file"]), "stage": e["stage"]} for e in settings],
        "pipelines": [{"file": ctx.rel(p["file"]), "imports_solution": bool(P_IMPORT.search(p["text"]))} for p in pipelines],
        "findings": items,
        "rules": {k: {"severity": v["severity"], "category": v["category"], "title": v["title"]} for k, v in RULES.items()},
    })


SCRUB_SKIP_KEYS = {"scanner", "generated_at", "summary", "rules", "rule_id", "severity", "category", "title", "why",
                   "remediation", "reference", "tags", "format", "package_type"}


def scrub_tree(node, key=None):
    if key in SCRUB_SKIP_KEYS:
        return node
    if isinstance(node, dict):
        return {k: scrub_tree(v, k) for k, v in node.items()}
    if isinstance(node, list):
        return [scrub_tree(v) for v in node]
    return scrub(node) if isinstance(node, str) else node


def scan_zip(zip_path, repo_root=None):
    return scan(zip_path, repo_root)


def find_solution_zips(folder):
    zips = []
    for path in walk_files(long_path(folder)):
        if not path.lower().endswith(".zip"):
            continue
        try:
            with open_zip(path) as archive:
                names = {n.lower() for n in archive.namelist()}
        except ZIP_ERRORS as exc:
            note_skip(path, "cannot open as a zip file ({}); not reviewed".format(exc.__class__.__name__))
            continue
        if "solution.xml" in names and "customizations.xml" in names:
            zips.append(path)
        elif "solution.xml" in names or "customizations.xml" in names:
            note_skip(path, "looks like a solution package but lacks {}; not reviewed".format(
                "customizations.xml" if "solution.xml" in names else "solution.xml"))
    return sorted(zips)


RE_CONTROL = re.compile(r"[\x00-\x1f\x7f\u2028\u2029]+")


def md(text):
    """Untrusted text (names, details) as inline Markdown: one line, control characters removed, markup escaped."""
    text = RE_CONTROL.sub(" ", "" if text is None else str(text)).strip()
    return re.sub(r"([\\`*_\[\]<>#|~!])", r"\\\1", text)


def code(text):
    """Untrusted text inside an inline code span: one line, no backticks."""
    return "`{}`".format(RE_CONTROL.sub(" ", "" if text is None else str(text)).replace("`", "'"))


def location(item):
    if not item["file"]:
        return ""
    return code("{}{}".format(item["file"], ":{}".format(item["line"]) if item["line"] else ""))


def render_markdown(result):
    out = []
    names = ", ".join("{} v{}".format(md(s_["name"]), md(s_["version"])) for s_ in result["solutions"]) or "no solution found"
    summ = result["summary"]
    out.append("# ALM REVIEW — {}".format(names))
    out.append("")
    out.append("_Automated baseline from {} scanner v{} on {}. Verify each finding before acting on it._".format(
        result["scanner"]["name"], result["scanner"]["version"], result["generated_at"]))
    out.append("")
    out.append("| Category | Count |")
    out.append("|---|---|")
    out.append("| Critical | {} |".format(summ["critical"]))
    out.append("| Warnings | {} |".format(summ["warning"]))
    out.append("| Environment-specific dependencies | {} |".format(summ["environment_specific"]))
    out.append("| Deployment blockers | {} |".format(summ["deployment_blockers"]))
    out.append("| Security | {} |".format(summ["security"]))
    out.append("| Info | {} |".format(summ["info"]))
    out.append("")

    def section(title, items):
        out.append("## {} ({})".format(title, len(items)))
        out.append("")
        if not items:
            out.append("None found.")
            out.append("")
            return
        for item in items:
            where = location(item)
            comp = " — {}".format(md(item["component"])) if item.get("component") else ""
            out.append("- **[{}] {}**{}  ".format(item["rule_id"], item["title"], comp))
            if where:
                out.append("  Where: {}  ".format(where))
            if item.get("evidence"):
                out.append("  Evidence: {}  ".format(code(item["evidence"])))
            if item.get("detail"):
                out.append("  Detail: {}  ".format(md(item["detail"])))
        out.append("")

    findings = result["findings"]
    section("Deployment blockers", [i for i in findings if TAG_BLOCKER in i["tags"] and i["severity"] != "Info"])
    section("Critical", [i for i in findings if i["severity"] == "Critical"])
    section("Warnings", [i for i in findings if i["severity"] == "Warning"])
    section("Environment-specific dependencies", [i for i in findings if TAG_ENV in i["tags"] and i["severity"] != "Info"])
    section("Info", [i for i in findings if i["severity"] == "Info"])
    out.append("## Recommended remediation")
    out.append("")
    seen = []
    for item in findings:
        if item["rule_id"] not in seen and item["severity"] != "Info":
            seen.append(item["rule_id"])
    for number, rule_id in enumerate(seen, 1):
        rule = RULES[rule_id]
        count = len([i for i in findings if i["rule_id"] == rule_id])
        out.append("{}. **[{}] {}** ({} finding{}) — {} [Docs]({})".format(number, rule_id, rule["title"], count,
                                                                           "" if count == 1 else "s", rule["fix"], rule["reference"]))
    if not seen:
        out.append("No Critical or Warning findings.")
    out.append("")
    out.append("## Inventory")
    out.append("")
    for sol in result["solutions"]:
        out.append("### {} ({})".format(md(sol["display_name"] or sol["name"]), md(sol["name"])))
        out.append("")
        out.append("- Format: {} — manifest {}".format(sol["format"].upper(), code(sol["manifest"])))
        out.append("- Version: {} — package type: {}".format(md(sol["version"]), md(sol["package_type"])))
        out.append("- Publisher: {} (prefix {})".format(md(sol["publisher"].get("unique_name")), code(sol["publisher"].get("prefix"))))
        out.append("- Root components: " + (", ".join("{} × {}".format(v, md(k)) for k, v in sol["root_components"].items()) or "none"))
        out.append("- Cloud flows: {} — canvas apps: {} — agents: {} — custom connectors: {}".format(
            len(sol["cloud_flows"]), len(sol["canvas_apps"]), len(sol["agents"]), sol["custom_connector_files"]))
        out.append("- Environment variables: {} — connection references: {} — missing dependencies: {}".format(
            len(sol["environment_variables"]), len(sol["connection_references"]), sol["missing_dependencies"]))
        out.append("- Deployment settings files: " + (", ".join(code(f["file"] if isinstance(f, dict) else f)
                                                               for f in sol["deployment_settings_files"]) or "none"))
        out.append("- Connectors used (check DLP in every target): " + (", ".join(code(c) for c in sol["connectors_used"]) or "none"))
        out.append("")
    out.append("Pipelines detected: " + (", ".join(code(p["file"]) for p in result["pipelines"]) or "none"))
    out.append("")
    if result.get("duplicate_packages"):
        out.append("Packages not scanned separately (same solution as the unpacked source): " +
                   ", ".join("{} ({})".format(code(d["file"]), md(d["solution"])) for d in result["duplicate_packages"]))
        out.append("")
    if not result.get("complete", True):
        out.append("**Scan incomplete:** see the SCN-001 findings. Files listed there were not reviewed.")
        out.append("")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Static ALM review of a source-controlled Power Platform solution.")
    parser.add_argument("path", help="Unpacked solution source (XML or YAML format), an exported solution .zip, or a folder of exported .zip files")
    parser.add_argument("--repo-root", help="Repository root used to find pipelines and deployment settings (default: nearest .git folder)")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--output", help="Write the result to this file instead of stdout")
    parser.add_argument("--fail-on", choices=("critical", "warning", "none"), default="none",
                        help="Exit with code 2 when findings at or above this severity exist (for CI)")
    args = parser.parse_args(argv)
    if not os.path.exists(args.path):
        parser.error("path not found: {}".format(args.path))
    try:
        result = scan(args.path, args.repo_root)
    except ScanError as exc:
        parser.error(str(exc))
    if not result["solutions"]:
        sys.stderr.write("No Power Platform solution found under {} (expected Other/Solution.xml, solutions/<name>/solution.yml "
                         "or an exported solution .zip).\n".format(args.path))
    payload = json.dumps(result, indent=2, ensure_ascii=False) if args.format == "json" else render_markdown(result)
    if args.output:
        try:
            write_output(args.output, payload)
        except OSError as exc:
            parser.error("cannot write {}: {}".format(args.output, exc.strerror or exc))
    else:
        stream = getattr(sys.stdout, "buffer", None)
        if stream is not None:
            stream.write(payload.encode("utf-8"))
            stream.write(b"\n")
        else:
            print(payload)
    summary = result["summary"]
    if not result["solutions"]:
        return 1  # nothing was reviewed (the report, if written, lists any coverage gaps); never a passing gate
    if not result["complete"] and args.fail_on != "none":
        sys.stderr.write("Scan incomplete (SCN-001): some input could not be scanned, so the quality gate cannot pass.\n")
        return 2
    if args.fail_on == "critical" and summary["critical"]:
        return 2
    if args.fail_on == "warning" and (summary["critical"] or summary["warning"]):
        return 2
    return 0 if result["solutions"] else 1


def write_output(path, payload):
    """Write via a new temporary file and an atomic rename, so an existing symlink at 'path' is replaced, never followed."""
    folder = os.path.dirname(os.path.abspath(path))
    handle, temp_path = tempfile.mkstemp(prefix=".alm-scan-", suffix=".tmp", dir=folder)
    try:
        with io.open(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


if __name__ == "__main__":
    sys.exit(main())
