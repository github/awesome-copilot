# Rule catalog

Every rule the scanner applies, how it detects the problem, and how to verify a finding before reporting it. Rule wording,
remediation and the Microsoft Learn reference also appear in each JSON finding (`why`, `remediation`, `reference`).

Severity: **C** Critical, **W** Warning, **I** Info. Tags: `sec` security, `blk` deployment blocker, `env` environment-specific.

## Security

| ID | Sev | Detection | Verify / common false positives |
|---|---|---|---|
| SEC-001 | C `sec` | Authentication is *No authentication* (`authenticationmode` 1 / `None`) and the agent has an active tool, child agent, flow, connector or HTTP call, a non-public knowledge source, a generative answers node over non-public data, or a Microsoft 365 capability (`searchEmails`, `searchTeams`…). The detail lists what it can reach. | Confirm the setting in `bot.xml`/`bot.yml`/`settings.mcs.yml`. Check whether each listed item really exposes non-public data or actions (a flow that only reads public data lowers the risk but the finding stays), with the item's own finding or the owner's confirmation. The detail names at most six items ("and N more"): dismiss or downgrade only when the owner confirms the complete reach, the unnamed items too; without that evidence mark the reach not verified (SKILL.md step 3), never dismiss. |
| SEC-002 | W `sec` | *No authentication* and nothing non-public reachable. Uploaded files are named in the detail. When part of the agent could not be read or checked (SCN-001), the detail says so: it may still reach non-public data. | Acceptable only for deliberately public agents with public content. Uploaded files must contain only public information. Treat it as SEC-001 until every SCN-001 item for the agent is checked. |
| SEC-003 | W `sec` | A tool or connector node has `connectionProperties.mode: Maker` (maker-provided credentials). | Confirm the connection is a least-privilege service account that every user may use; otherwise switch to end-user credentials. |
| SEC-004 | C `sec` | A literal credential: a recognized secret pattern in any string, the literal value of a credential-named property, XML element, header, tool input or variable, also in comments and in content the review did not model. See [SEC-004 detection](#sec-004-detection). One finding per distinct value per component, at its first line. | Verify with `--show-finding` only, without printing the value (see SKILL.md); never search raw files. The same value can occur again later in the component: tell the owner to remove every occurrence and re-scan. Never downgrade because the value "looks fake". |
| SEC-005 | W `sec` | `HttpRequestAction.url` starts with `http://` or targets `localhost`, `127.x.x.x`, `[::1]` or `0.0.0.0`. | Expressions are judged by every URL they can start with: the string literals they start with (`="http://" & "api.contoso.com"`), each literal URL that a function can return (`If(c, "https://a", "http://b")`, `Coalesce(Global.Base, "http://localhost")`, `Trim`, `IfError`) and the first part of `Concatenate`. Literals joined by `&`, or passed one after the other to `Concatenate`, count as one literal, also inside a function (`If(c, "ht" & "tp://a")` and `Concatenate("http", "://a")` start with `http://`). Grouping parentheses do not hide a start (`=("http://a")`). A URL that starts with a variable (`=Topic.Endpoint & "/x"`, `{Global.Base}/x`) is judged by the values the agent assigns to it: `SetVariable` in the same topic for a topic variable, in any active component or as the default for a global variable; the evidence then reads `(set to ...)`. A value from outside the agent (an environment variable, a flow output) is not known: check it by hand. A URL embedded by another function (`Substitute`, `EncodeUrl`) or added after `&` is not a start. Check computed URLs by hand. |
| SEC-006 | C `sec` | `User.AccessToken` (also written with quoted names, `User.'AccessToken'`) appears in a message, question, adaptive card, survey or telemetry node, in the agent or a child agent's instructions, in an HTTP request URL, or anywhere in an HTTP request to an `http://` URL. Passing it in a header over HTTPS is not reported. | Confirm the node is reachable. Tokens in URLs are logged by servers and proxies even over HTTPS. |
| SEC-007 | W `sec` | `aISettings.contentModeration` (agent or instructions settings) or a generative answers node's `moderationLevel` is `Low`, `Minimum` or `Lowest`. | Ask whether the lower level was chosen deliberately after testing; record the reason if so. |
| SEC-008 | W `sec` | `accesscontrolpolicy` 3 / `AnyMultiTenant` on an authenticated agent. | Valid only for agents deliberately offered to other organizations. |
| SEC-009 | I `sec` | `gptCapabilities.webBrowsing: true`, or `webBrowsing: true` on a generative answers node. | Promote to Warning when answers must come only from internal sources. |
| SEC-010 | I `sec` | A tool uses a custom connector or custom MCP server (connector API name contains `-5f`, the encoding custom connectors use). One finding per connector, listing its tools. | Ask who operates the server, how it authenticates and how changes are approved. |
| SEC-011 | W `sec` | *Authenticate manually* with *Require users to sign in* off (`authenticationTrigger` 0 / `AsNeeded`) and the agent can reach the same items as SEC-001 or has uploaded files; the detail lists them. Not reported for *Authenticate with Microsoft*, which has no such setting. | Users can chat without signing in until a topic asks for sign-in. Confirm each listed item runs only after sign-in (an authentication node or the sign-in system topic first), with its own finding or the owner's confirmation, or turn the setting on. The detail names at most six items ("and N more"): dismiss or downgrade only when the owner confirms the complete reach; without that evidence mark it not verified. Uploaded files can be queried before sign-in too. |

### SEC-004 detection

Recognized patterns, in any string:

- Key, secret and password assignments: `apiKey: "..."`, a Power Fx literal `apiKey: ="..."`, form-encoded
  `client_secret=...`. In prose (instructions, messages) a `key: value` counts only when the value looks like a secret:
  8+ characters with a letter and a digit (`Welcome-2024`, `P@ssw0rd1`), not a link or a file path, and not
  password-policy wording made of numbers and policy words (`8-character`, `at-least-8`, `12+characters`).
- Bearer tokens (30+ characters), JWTs, SAS `sig=`, Azure Functions `code=`, account keys, GitHub tokens, `sk-` API keys,
  passwords in URLs or connection strings.
- Private keys (their body lines are masked wherever they are reused, also for a key written on one line or folded into
  spaces): a `BEGIN ... PRIVATE KEY` marker followed by key material (a base64 line that holds a digit, `+` or `/`,
  or an encrypted-key header). The marker quoted in a sentence is not a key.

Credential-named values:

- The literal value of any credential-named property in any node (`client_secret`, `apiKey`, `password`, `pwd`,
  `subscriptionKey`, `accessToken`, `refreshToken`…, for example inside an HTTP body).
- Credential-named XML elements and attributes (`<clientsecret>...</clientsecret>`, also with the value or closing tag
  on later lines, and `accessToken="..."`), in XML files and in `customizations.xml`. Values shorter than 4 characters
  (0/1 flags such as `IsDataSourceSecret`) are ignored.
- Literal values in credential-named HTTP headers (`Authorization`, `x-api-key`, `*-key`, `*token*`, `*secret*`), tool
  inputs, `SetVariable` targets (also quoted Power Fx names such as `Topic.'ApiKey'`) and global variable defaults.
- Copilot Studio reads a value without `=` as text, so a bare or quoted variable name (the text `Global.ApiKey`, with or
  without quotes, as the value of an `apiKey` property) in any of these places or in a credential-named property is
  reported; only `=Global.ApiKey` is a reference. Output bindings,
  which name the variable that receives a value, are skipped.

Also checked: YAML and XML comments (commented-out lines), the agent's own files (`settings.mcs.yml`,
`bot.xml`/`bot.yml`, `configuration.json`), every property of solution component metadata (`botcomponent.xml`/`.yml`),
and content the review did not model (extra copies of
an archive entry, files that could not be parsed, component folders without metadata, components of no reviewed agent,
packages reviewed from their unpacked source).

Ignored:

- Expressions (`=Global.Key`) and interpolation: a variable (`{Topic.Key}`), a Power Fx call (`{Text(Now())}`), `${VAR}`
  or a named placeholder (`Bearer {token}`). Other braces are part of the literal (`Kq7{2026}Lm9` is reported).
- Variable names in comments and unparsed text, type names, Key Vault references, wrapped placeholders
  (`<your-key>`, `{{key}}`, `{your-key}`, `xxx`, `***`) and form labels ("Enter your password"). Words such as `my-`,
  `your-` or `changeme` do not make a value a placeholder.
- In comments and unparsed text an unquoted value counts only when it has no spaces and contains a digit or symbol or is
  12+ characters, so prose is not reported; assignments inside a comment (`# old: api_key=...`) and comments after a
  quoted value are checked too.

## Instructions and grounding

| ID | Sev | Detection | Verify / common false positives |
|---|---|---|---|
| RAI-001 | I | Generative orchestration, `useModelKnowledge: true` ("Allow ungrounded responses", previously "Use general knowledge") and at least one knowledge source or uploaded file (component type 14, or `knowledge/files/` and `agents/<child>/knowledge/files/` in a clone). | Promote to Warning when answers must be limited to the agent's sources. |
| RAI-002 | W | Generative orchestration and the instructions are empty (or, in a solution, the agent has no instructions component). | Older agents created before instructions existed also trigger this; they still benefit from instructions. |
| RAI-003 | W | Instructions longer than 8,000 characters. | Count includes whitespace. |
| RAI-004 | I | The instructions component of a solution-format agent has an empty description. | Clones only report it when the description field is present. |
| RAI-005 | W | Description longer than 1,024 characters. | |

## Orchestration

Generative-orchestration rules apply only when `GenerativeActionsEnabled` is true or the recognizer is `GenerativeAIRecognizer`.
"Choices" are active topics with an `OnRecognizedIntent` trigger, tools (`TaskDialog`), child agents (`AgentDialog`) and extra
instruction components. In a clone, tools in a child agent's folder (`agents/<child>/actions/`) are choices of that child
agent, not of the main agent: ORC-003 and ORC-005 compare and count each agent's choices separately (solution formats do not
record this, so there every choice counts for the main agent). Copilot Studio template topics (Greeting, Goodbye, Escalate,
Fallback, On Error, Start Over…) are not asked for descriptions; tools and child agents with those names are. Translations of topics are not choices.

| ID | Sev | Detection | Verify / common false positives |
|---|---|---|---|
| ORC-001 | W | Generative: a choice has no `modelDescription` (topics, tools), no trigger `description` (child agents) and no component description. | Check the component in Copilot Studio: the Description field is what the orchestrator reads. |
| ORC-002 | W | Generative: a topic has `modelDescription` under `beginDialog` (or its `intent`) instead of at the topic's top level. The schema defines it only on the topic. | Common in hand-written YAML. Moving it to the top level fixes both this and ORC-001. |
| ORC-003 | W | Generative: two choices have the same name, or exactly the same description (3+ words), after normalizing case and punctuation. The finding cites the later choice and gives the earlier one as *Compared with* (`related` in JSON); `--show-finding` shows both. | Descriptions that share wording but name different products are not reported. |
| ORC-004 | I | Generative: a non-template choice's description has fewer than 4 words or only repeats the name. | |
| ORC-005 | W | Generative: more than 40 choices for one orchestrator (the agent or a child agent): active topics with an `OnRecognizedIntent` trigger, tools, and child or connected agents. The item cites the agent definition (`settings.mcs.yml` or `bot.xml`/`bot.yml`); the detail gives the count by kind and names the child agent when it is one. | Microsoft's guidance cites degradation above 30 to 40; treat 30–40 as a judgement call. The viewer does not list the choices: confirm the count with the owner (the orchestrator's Topics, Tools and Agents pages); without that, keep the finding and mark the count not verified (SKILL.md step 3), never dismiss. |
| ORC-006 | I | Classic: a non-template topic has fewer than 5 trigger phrases. | |
| ORC-007 | W (I under generative) | The same normalized trigger phrase is used by two or more active topics. | Under generative orchestration descriptions matter more, so it is Info there. |
| ORC-008 | I | Classic: a non-template topic has single-word phrases or phrases longer than 10 words. | |
| ORC-009 | I | Generative: a knowledge source has no description (component description, `mcs.metadata.description` or the clone's leading `#` comment). | |

## References

| ID | Sev | Detection | Verify / common false positives |
|---|---|---|---|
| REF-001 | C `blk` | A `BeginDialog`/`ReplaceDialog` target (literal, or string literals inside a `=` expression) that starts with the agent's schema name matches no component. Clone files are matched by file name too. Not reported when the target's file exists but could not be read (SCN-001 reports it). | Check whether the component exists in Copilot Studio but was not exported or cloned. |
| REF-002 | W `blk` | A redirect target with another schema prefix that no agent or component collection in the same scanned folder or archive contains (a component in another archive is another deployment, so it does not resolve the target). | Scan the solution that holds the component collection together with the agent (unpacked in the same folder, or in the same package) to resolve it. A target found in a scanned collection is checked for credentials only and reported as SCN-001 (not reviewed with this agent). |
| REF-003 | W | A redirect target exists but is turned off (`statecode` 1). | |
| REF-004 | C `blk` | `InvokeFlowAction`/`InvokeFlowTaskAction` `flowId` is not among the flows of the scanned solution (`Workflows/`, `modernflows/`, `customizations.xml`) or the clone's `workflows/` folder. Only checked when the input is a complete solution (has a manifest) or the clone has a `workflows/` folder, and skipped when a folder of the agent or solution could not be listed. An agent that calls a flow without such an inventory, or with one that could not be read in full, gets SCN-001 (not checked). | Dataverse lists the same flow in `missingdependencies` when it is missing. |
| REF-005 | C `blk` | A tool's `connectionReference` is not in the solution (`customizations.xml`, `connectionreferences/`) or the clone's `connectionreferences.mcs.yml`. Only checked when that inventory exists and every file of it could be read, and skipped when a folder could not be listed. An agent whose tools use a connection reference without such an inventory, or with one that could not be read in full, gets SCN-001 (not checked). | |
| REF-006 | W | `Global.<Name>` is read but no global variable defines it and no node assigns it (`variable:`, output bindings). Skipped when any file of the agent could not be read or a check stopped on one of its components. | Names are compared case-insensitively. |
| REF-007 | W | A `GotoAction.actionId` matches no node `id` in the same topic. | |
| REF-008 | I | An active non-template topic with an `OnRedirect`/`OnSystemRedirect` trigger is never the target of a redirect and its name appears nowhere else in the agent. Skipped when any file could not be read or a check stopped on a component; stops with SCN-001 past its work budget. | Topics called from another agent or a component collection that was not scanned are reported too. |
| REF-009 | W | Any string of an active component (agent or child agent instructions, prompts, messages) contains `System.Bot.Components.<Kind>.'<schema>'` or `Topic.Components.<Kind>.'<schema>'` whose schema starts with the agent's schema name and matches no component (clone files are matched by file name too). Not reported when the target may exist but could not be read. | Check whether the component was renamed or removed in Copilot Studio; re-insert it in the instructions editor with /. |

## Reliability

| ID | Sev | Detection | Verify / common false positives |
|---|---|---|---|
| REL-001 | W `sec` | In an `OnError` topic, a message, question or card shows `System.Error.Message` outside a branch whose condition requires `System.Conversation.InTestMode` to be true. A condition counts as test-only when it is `InTestMode` (`= true`, `<> false`) alone or joined to other terms only by `&&`/`And`; a condition with `\|\|`, `Or`, `Not`, `!`, `If(` or `Switch(` does not, because it can be true in production. | Branches with `InTestMode = false` (or `!`/`Not(`) are production branches. If a condition that really is test-only is reported, rewrite it in the plain form. |
| REL-002 | I | An active `OnEscalate` topic contains no transfer, redirect, flow, connector, HTTP or skill node. | Acceptable when the agent deliberately tells users how to reach people (for example a phone number). |
| REL-003 | W | A topic's top-level actions redirect to the topic itself (not inside a condition). | |
| REL-004 | I | A conversation start or greeting message still contains the template text "still learning". | English template text only. |

## ALM

Only configuration values are checked: HTTP request URL, headers and body, tool inputs, connector and flow inputs, `SetVariable`
values, global variable defaults and knowledge source sites. Conversation text (messages, questions) is not.

| ID | Sev | Detection | Verify / common false positives |
|---|---|---|---|
| ALM-001 | W `env` | Dataverse organization URLs (`*.crm*.dynamics.com`), Power Platform environment addresses or IDs (`/environments/<id>`, `*.environment.api.powerplatform.com`, `Default-<id>`), local addresses outside HTTP URLs, and hosts whose name contains a stage token (`dev`, `test`, `uat`, `qa`, `stg`…); Microsoft service hosts such as `dev.azure.com` (Azure DevOps) are not stage hosts. A Dataverse URL whose organization name is exactly a placeholder (`contoso`, `fabrikam`, `example`…) is ignored; other hosts are not, so `contosodev.crm.dynamics.com` and `payroll-uat.contoso.com` are reported. | A production URL that is correct in every environment is still better in an environment variable, but can be accepted. |
| ALM-002 | I `env` | A SharePoint site URL in a tool, connector, flow or HTTP input (knowledge sources excluded). | Fine when one production site serves all environments. |
| ALM-003 | I | An active non-template topic or tool named like test content (`Copy of`, `Test`, `Temp`, `Debug`, `Draft`, `POC`, `Old`…). | |

## Scanner

| ID | Sev | Detection | Verify / common false positives |
|---|---|---|---|
| SCN-001 | I | Content that was not reviewed in full, or a setting the review needs that is missing. See [SCN-001 conditions](#scn-001-conditions). Sets `complete: false`, so `--fail-on` always fails. | List every SCN-001 item under limitations; the verdict cannot be *Ready* while any remains. |

### SCN-001 conditions

Content that could not be read in full:

- Invalid YAML, JSON or XML (including XML with entity declarations, which are refused, and YAML or JSON that repeats a
  key), empty files, content nested more than 200 levels deep, XML metadata (`bot.xml`, `botcomponent.xml`) with more than
  100,000 elements and attributes, YAML that is a list or a single value instead of
  `key: value` entries, YAML with content after the end of its top-level block, an unquoted value that contains `: ` (for
  example `activity: Tell me: your code`, which must be quoted), YAML indented with tabs (YAML indents with spaces; tabs
  inside values are kept).
- Binary text (NUL bytes without a UTF-16 byte-order mark) or YAML with raw control characters, files over 32 MB or past
  the 2 GB scan budget, damaged archives, archives with a member compressed by a method other than stored or deflated
  (bzip2 and LZMA output cannot be bounded), archives inside archives (also inside a `.zip` in a scanned folder that
  holds no agent files: the inner archives may hold an agent package; that archive is not otherwise reviewed).

Archive and file system:

- Archive entries that repeat a path (every copy is still checked for credentials), archive member names with empty, `.`
  or `..` segments or control characters (also when they are an archive's only agent entries), file and folder names with
  control characters, folders whose name ends in `.zip!` (it could be mistaken for an archive entry).
- Symbolic links, junctions and other non-regular files (never followed, including an input path that is itself a link), a
  file that is no longer the same regular file when it is read, and folders that cannot be listed.

Agent structure and settings:

- Component folders without `botcomponent.xml`/`.yml`, a topic, action, agent or other reviewable component without its
  `data` file or with only comments in it (uploaded files and translations have none), two components or agents with the
  same schema name, a redirect into a component collection (its topics are checked for credentials only).
- A generative clone without `agent.mcs.yml`, a solution agent without its `configuration.json`, an authentication mode
  that is not set or not a known value (who can use the agent cannot be judged), manual authentication without a known
  *Require users to sign in* setting (`authenticationTrigger`, so SEC-011 cannot be judged), a clone component without
  `kind` in a component folder (`topics/`, `actions/`...), flow calls or connection references without a complete,
  readable inventory to check them against (REF-004, REF-005), a check that stopped on unexpected content in one component, and an input with
  no agent at all.

Limits:

- A `customizations.xml` listing more than 100,000 flows and connection references, or holding more than 10,000 distinct
  credential values (the report then hides every text field).
- More recognized credential text than the report can mask selectively (every text field is then hidden).
- More agent archives in one scanned folder than one scan keeps open (256 archives or 400,000 archive members together):
  the archives past the limit are not reviewed; scan them on their own.
- More agent text than the REF-008 check can search for every unused redirect topic within its work budget (the topic
  named in the item and the topics after it are not checked).

Content not reviewed in full is still checked for credentials, and so is every other text file of an agent (flow
definitions, notes, connector metadata, `customizations.xml`) and every text entry of an archive. Build and tool folders
(`.git`, `node_modules`, `bin`, `obj`, `.vs`, `.vscode`, `__pycache__`, `.idea`, `.venv`, `venv`) are not scanned, except a
child agent folder with such a name under `agents/`. Version control, package and environment folders hold content
managed by tools and are not searched. Build and editor output folders (`bin`, `obj`, `.vs`, `.vscode`, `.idea`) are
searched: one that holds agent files (`settings.mcs.yml`, `agent.mcs.yml`, `bot.xml`, `bot.yml`, `botcomponent.xml`/`.yml`)
or an archive that holds an agent or other archives is SCN-001 (scan it on its own when it is part of the review), and so is one too large
to search (more than 20,000 entries across the scan's build folders). A clone file with only `#` comments is valid under `knowledge/files/`
(uploaded files are described that way) and is not reported; anywhere else it is SCN-001, because the component it stands
for could not be reviewed.

## Manual review checklist

The scanner sees the agent definition only. Check these with the user or in Copilot Studio and report what you can evidence,
labeled **(manual review)**:

1. **Sharing and access**: who the agent is shared with (security groups vs everyone), and whether `accessControlPolicy` matches
   the intended audience. Copilot Studio's security scan warns when an agent is shared with everyone in the organization.
2. **Data policies**: the connectors in the inventory (`connectors`), HTTP requests, knowledge sources and channels are allowed by
   the data policy of every target environment. Admins can block unauthenticated agents, HTTP requests and channels there.
3. **Channels**: which channels are published (Teams and Microsoft 365, web, Direct Line, custom). For web and Direct Line,
   confirm secured access (token exchange) instead of an embedded secret.
4. **Knowledge permissions**: SharePoint, OneDrive and Dataverse sources answer with the user's permissions only when the agent
   uses end-user authentication; uploaded files are visible to every user of the agent.
5. **Tools that change data**: tools that send, create, update or delete should ask the user to confirm before running, and
   should use end-user credentials.
6. **Connected and child agents**: each connected agent's own authentication and sharing; whether this agent allows other agents
   to connect (`other_agents_can_connect`) on purpose.
7. **Sensitive data**: questions that capture personal or payment data use sensitive variables so values are not logged, and
   Application Insights does not log sensitive activity properties.
8. **Testing and monitoring**: evaluation test sets or test transcripts exist for the main scenarios, analytics or Application
   Insights is configured, and someone owns the agent after go-live.
9. **ALM**: the agent lives in a solution with its flows, connection references and environment variables, and reaches Test and
   Production as a managed solution through a pipeline.
