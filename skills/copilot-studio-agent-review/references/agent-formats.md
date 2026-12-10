# Copilot Studio agent formats

Where the scanner (and you, during triage) finds each part of an agent. Paths are relative to the solution root or the clone
folder.

## Layouts

| Part | Solution package / XML layout | Dataverse Git YAML layout | VS Code extension clone |
|---|---|---|---|
| Agent record (authentication, access) | `bots/<schema>/bot.xml` | `bots/<schema>/bot.yml` | `settings.mcs.yml` |
| Configuration (orchestration, AI settings, channels) | `bots/<schema>/configuration.json` | `bots/<schema>/configuration.json` | `settings.mcs.yml` → `configuration` |
| Instructions, capabilities, model | `botcomponents/<schema>.gpt.default/data` | same | `agent.mcs.yml` |
| Topic | `botcomponents/<schema>.topic.<Name>/botcomponent.xml` + `data` | `.../botcomponent.yml` + `data` | `topics/<Name>.mcs.yml` |
| Tool (connector, flow, MCP, agent) | `botcomponents/<schema>.action.<Name>/…` (older: `.component.`) | same | `actions/<Name>.mcs.yml` |
| Child agent | `botcomponents/<schema>.agent.<Name>/…` | same | `agents/<Name>/agent.mcs.yml`; its own tools in `agents/<Name>/actions/` |
| Knowledge source | `botcomponents/<schema>.knowledge.<Name>/…` (older: `.topic.<site>`) | same | `knowledge/<Name>.mcs.yml` |
| Uploaded file | `botcomponents/<schema>.file.<Name>/` (component type 14) | same | `knowledge/files/<Name>.mcs.yml`, or `agents/<Child>/knowledge/files/` for a child agent (name and description only, as `mcs.metadata` or two comments; the file itself may sit next to it) |
| Global variable | `botcomponents/<schema>.GlobalVariableComponent.<Name>/…` | same | `variables/<Name>.mcs.yml` |
| Flows used by the agent | `Workflows/*.json` + `customizations.xml` `<Workflow WorkflowId>` | `modernflows/<id>/` | `workflows/<Name>-<id>/` |
| Connection references | `customizations.xml` `<connectionreference>` | `connectionreferences/<name>/connectionreference.yml` | `connectionreferences.mcs.yml` |
| Solution manifest | `solution.xml` (package) or `Other/Solution.xml` | `solutions/<name>/solution.yml` | none |

A component's `data` file and every `*.mcs.yml` file is YAML with a `kind` at the top. The scanner classifies components by
that `kind`, not by folder name.

Clones keep a component's display name and description in `mcs.metadata` (`componentName`, `description`). Older clones and
hand-written files use two leading comments instead: `# Name: <name>` and `# <description>`. A file with only these comments is
valid under `knowledge/files/` (clones describe uploaded files this way); elsewhere, and for an empty file or YAML that is
a list or a single value, it is reported as SCN-001.

## Component kinds

| `kind` | What it is | Key properties for review |
|---|---|---|
| `GptComponentMetadata` | Agent instructions and capabilities | `instructions`, `gptCapabilities` (`webBrowsing`, `searchEmails`…), `aISettings`, `conversationStarters` |
| `AdaptiveDialog` | Topic | `modelDescription` (top level), `beginDialog.kind` (trigger), `beginDialog.intent.triggerQueries`, `beginDialog.actions` |
| `TaskDialog` | Tool | `modelDisplayName`, `modelDescription`, `inputs`, `action.kind`, `action.connectionReference`, `action.connectionProperties.mode` |
| `AgentDialog` | Child agent | `beginDialog.kind: OnToolSelected`, `beginDialog.description`, `settings.instructions` |
| `KnowledgeSourceConfiguration` | Knowledge source | `source.kind` (`PublicSiteSearchSource`, `SharePointSearchSource`, `FederatedStructuredSearchSource`…), `source.site` |
| `GlobalVariableComponent` / `Variable` | Global variable | `name`, `defaultValue`, `aIVisibility`, `isExternalInitializationAllowed` |

Tool `action.kind` values: `InvokeConnectorTaskAction` (connector), `InvokeFlowTaskAction` (flow), `InvokeExternalAgentTaskAction`
with `operationDetails.kind: ModelContextProtocolMetadata` (MCP server), `InvokeConnectedAgentTaskAction` (connected agent).

Topic nodes that matter most: `BeginDialog` / `ReplaceDialog` (`dialog`), `InvokeFlowAction` (`flowId`), `InvokeConnectorAction`,
`HttpRequestAction` (`url`, `headers`, `body`), `SearchAndSummarizeContent` (generative answers: `moderationLevel`,
`webBrowsing`), `SendActivity`, `Question`, `ConditionGroup`, `GotoAction` (`actionId`), `SetVariable`, `TransferConversation*`.

## Code tables

| Field | Values |
|---|---|
| `bot.authenticationmode` / `authenticationMode` | 0 Unspecified, 1 None (no authentication), 2 Integrated (Authenticate with Microsoft), 3 Custom Entra ID (`CustomAzureActiveDirectory`), 4 Generic OAuth 2 (`GenericOAuth2`) |
| `bot.authenticationtrigger` / `authenticationTrigger` | 0 As needed, 1 Always (Require users to sign in) |
| `bot.accesscontrolpolicy` / `accessControlPolicy` | 0 Any, 1 Agent readers (`ChatbotReaders`), 2 Group membership, 3 Any multi-tenant (`AnyMultiTenant`) |
| `botcomponent.componenttype` | 0 Topic, 1 Skill, 2 Bot variable, 3 Bot entity, 9 Topic (V2), 10 Bot translations (V2), 11 Bot entity (V2), 12 Bot variable (V2), 13 Skill (V2), 14 Bot file attachment, 15 Custom GPT, 16 Knowledge source, 17 External trigger, 18 Copilot settings, 19 Test case |
| `botcomponent.statecode` | 0 Active, 1 Inactive (turned off) |
| `contentModeration` / `moderationLevel` | Copilot Studio: levels from Low to High (default High); newer agent settings also offer Minimum and Maximum. The scanner reports `Low`, `Minimum` and `Lowest` (any case) as lowered moderation (SEC-007) |

Sources: [bot table](https://learn.microsoft.com/power-apps/developer/data-platform/reference/entities/bot),
[botcomponent table](https://learn.microsoft.com/power-apps/developer/data-platform/reference/entities/botcomponent),
[Copilot Studio YAML authoring in VS Code](https://learn.microsoft.com/microsoft-copilot-studio/visual-studio-code-extension-overview).
