#!/usr/bin/env python3
"""
Copilot Studio agent static reviewer.

Reads Microsoft Copilot Studio agents from an exported solution (.zip), an unpacked solution
(SolutionPackager XML layout or Dataverse Git integration YAML layout) or a Copilot Studio
VS Code extension clone (*.mcs.yml files) and reports security, grounding, orchestration,
reference-integrity, reliability and deployment (ALM) findings with Microsoft Learn references.

* Python 3.8+ standard library only. YAML is read with a built-in strict parser for the
  machine-generated subset Copilot Studio writes, so every machine gives the same result.
* Read-only and offline: archives are read in memory (nothing is extracted), no file is
  modified and no network call is made.

Usage:
    python agent_scan.py <path> [--format json|markdown] [--output FILE]
                         [--fail-on critical|warning|none]
"""

import argparse
import bisect
import codecs
import collections
import contextlib
import datetime
import hashlib
import html
import io
import json
import os
import re
import stat
import sys
import tempfile
import xml.parsers.expat
import zipfile
import zlib

SCANNER_NAME = "copilot-studio-agent-review"
SCANNER_VERSION = "1.0.0"

SEVERITY_ORDER = {"Critical": 0, "Warning": 1, "Info": 2}
TAG_SECURITY = "security"
TAG_BLOCKER = "deployment-blocker"
TAG_ENV = "environment-specific"

MAX_FILE_BYTES = 32 * 1024 * 1024  # agent definitions are small; bigger members are reported, not read
MAX_STREAMED_XML_BYTES = 1024 * 1024 * 1024  # customizations.xml is streamed for flow / connection reference names
MAX_TOTAL_BYTES = 2 * 1024 ** 3  # scan-wide read budget
MAX_ZIP_ENTRIES = 200000
MAX_OPEN_ARCHIVES = 256  # agent archives one folder scan keeps open until the report is written
MAX_OPEN_ARCHIVE_ENTRIES = 400000  # members of those archives together (each is held in memory)
MAX_CENTRAL_DIRECTORY_BYTES = 64 * 1024 * 1024
MAX_FINDINGS_PER_RULE_PER_AGENT = 25
MAX_WALK_DEPTH = 200
ZIP_ERRORS = (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError, EOFError, NotImplementedError,
              RuntimeError, zlib.error)
SKIP_DIRS = {".git", "node_modules", "bin", "obj", ".vs", ".vscode", "__pycache__", ".idea", ".venv", "venv"}
# Of those, build and editor output folders are still searched (by file name, then archive content) for agent files that
# would otherwise go unreviewed; the others hold content managed by tools (version control, packages, environments).
BUILD_DIRS = {"bin", "obj", ".vs", ".vscode", ".idea"}
MAX_BUILD_ENTRIES = 20000  # entries of build folders searched per scan for agent files

LEARN = "https://learn.microsoft.com/microsoft-copilot-studio/"
DOCS = {
    "auth": LEARN + "configuration-end-user-authentication",
    "auth_topics": LEARN + "advanced-end-user-authentication",
    "security_scan": LEARN + "security-scan",
    "dlp": LEARN + "admin-data-loss-prevention",
    "maker_creds": LEARN + "configure-no-maker-authentication",
    "orchestration": LEARN + "advanced-generative-actions",
    "orch_guidance": LEARN + "guidance/generative-orchestration",
    "multi_agent": LEARN + "authoring-add-other-agents",
    "triggers": LEARN + "guidance/trigger-phrases-best-practices",
    "create_agent": LEARN + "authoring-first-bot",
    "instructions": LEARN + "authoring-instructions",
    "knowledge": LEARN + "knowledge-copilot-studio",
    "web_search": LEARN + "data-privacy-security-web-search",
    "system_topics": LEARN + "authoring-system-topics",
    "http": LEARN + "authoring-http-node",
    "alm": LEARN + "guidance/alm",
    "solutions": LEARN + "authoring-solutions-import-export",
    "variables": LEARN + "authoring-variables-bot",
    "mcp": LEARN + "mcp-add-existing-server-to-agent",
    "topics": LEARN + "authoring-create-edit-topics",
    "bot_table": "https://learn.microsoft.com/power-apps/developer/data-platform/reference/entities/bot",
    "env_vars": "https://learn.microsoft.com/power-apps/maker/data-platform/environmentvariables",
    "connection_refs": "https://learn.microsoft.com/power-apps/maker/data-platform/create-connection-reference",
}


def _rule(severity, category, title, why, fix, doc, tags=()):
    return {"severity": severity, "category": category, "title": title, "why": why, "fix": fix,
            "reference": DOCS[doc], "tags": list(tags)}


RULES = {
    # ---------------------------------------------------------------- Security
    "SEC-001": _rule("Critical", "Security", "Agent requires no sign-in but can reach organizational data or actions",
                     "With 'No authentication', anyone who has the link can chat with the agent. Its tools, flows, HTTP calls and "
                     "non-public knowledge then run for anonymous users, usually with the maker's connections, which can expose "
                     "data or let strangers trigger actions.",
                     "Set Settings > Security > Authentication to 'Authenticate with Microsoft' (or 'Authenticate manually' for "
                     "other identity providers), or remove the tools and non-public knowledge. Admins can block unauthenticated "
                     "agents with the data policy connector 'Chat without Microsoft Entra ID authentication in Copilot Studio'.",
                     "auth", (TAG_SECURITY,)),
    "SEC-002": _rule("Warning", "Security", "Agent requires no sign-in",
                     "Anyone who has the link can chat with the agent, and Copilot Studio's own security scan warns about this "
                     "setting before publishing. It is only appropriate for agents that serve public information.",
                     "Confirm the agent is meant to be public and only uses public sources. Otherwise switch Authentication to "
                     "'Authenticate with Microsoft' or 'Authenticate manually'.",
                     "security_scan", (TAG_SECURITY,)),
    "SEC-003": _rule("Warning", "Security", "Tool runs with the maker's credentials",
                     "A connector, MCP or flow tool set to maker-provided credentials acts with the maker's identity for every "
                     "user, so users can read or change data they have no access to. Copilot Studio's security scan warns about it.",
                     "Use end-user credentials for the tool (the default), or confirm the maker connection is a least-privilege "
                     "service account that every user of the agent may use. Admins can enforce end-user credentials.",
                     "maker_creds", (TAG_SECURITY,)),
    "SEC-004": _rule("Critical", "Security", "Credential is hard-coded in the agent",
                     "Keys, passwords, tokens and signed URLs in topics, tools, variables or instructions ship to every "
                     "environment in the solution and can be read by anyone who can open or export the agent.",
                     "Remove the value and rotate the credential. Store it in Azure Key Vault and read it through an "
                     "environment variable of type Secret, a connection, or a flow that holds the secret.",
                     "alm", (TAG_SECURITY,)),
    "SEC-005": _rule("Warning", "Security", "HTTP request uses unencrypted HTTP or a local address",
                     "Requests to http:// endpoints travel without TLS, so data and any headers can be read or altered in "
                     "transit. Local addresses (localhost, 127.0.0.1) never work from the Copilot Studio service.",
                     "Call the service over https:// with a public or private-network address that the agent can reach, and keep "
                     "the URL in an environment variable.",
                     "http", (TAG_SECURITY,)),
    "SEC-006": _rule("Critical", "Security", "User's sign-in token is exposed",
                     "User.AccessToken carries the signed-in user's token. Showing it in a message, writing it to telemetry or "
                     "sending it over plain HTTP lets others act as that user. Microsoft says to pass it only to trusted sources.",
                     "Pass the token only to trusted services over HTTPS (for example in an Authorization header or to a flow), "
                     "and never put it in messages, prompts or telemetry.",
                     "auth_topics", (TAG_SECURITY,)),
    "SEC-007": _rule("Warning", "Security", "Content moderation is lowered",
                     "Moderation filters harmful content in generated answers. The default is High; lower levels produce more "
                     "answers but, in Microsoft's words, 'might allow your agent to produce harmful content'.",
                     "Use High (the default) unless testing shows a lower level is needed, and record why. Re-test answers "
                     "after any change.",
                     "knowledge", (TAG_SECURITY,)),
    "SEC-008": _rule("Warning", "Security", "Agent accepts users from any Microsoft Entra tenant",
                     "The access control policy 'Any (multi-tenant)' lets accounts from other organizations sign in and use the "
                     "agent and its tools.",
                     "Restrict access to your tenant ('Any' or 'Agent readers') or to security groups, unless the agent is "
                     "deliberately offered to other organizations.",
                     "bot_table", (TAG_SECURITY,)),
    "SEC-009": _rule("Info", "Security", "Agent can ground answers in public web search",
                     "Web search (Grounding with Bing) brings public web content into answers and sends generated search "
                     "queries to Bing, which can cross geographic boundaries.",
                     "Keep web search only if public web answers are wanted; otherwise turn it off. Admins control Bing search "
                     "in the Power Platform admin center.",
                     "web_search", (TAG_SECURITY,)),
    "SEC-010": _rule("Info", "Security", "Agent uses a custom MCP server or custom connector",
                     "The agent follows the tool names, descriptions and results that the server or custom connector publishes. "
                     "Microsoft advises connecting only to MCP servers you trust and control.",
                     "Confirm who operates the server or connector, how changes to it are approved, and how it authenticates "
                     "(OAuth 2.0 per user is preferred over shared API keys).",
                     "mcp", (TAG_SECURITY,)),
    "SEC-011": _rule("Warning", "Security", "Sign-in is optional but the agent can reach organizational data or actions",
                     "With 'Authenticate manually' and 'Require users to sign in' turned off, users can chat without signing "
                     "in: the agent asks for sign-in only when a topic requires it, so tools, flows, HTTP calls and non-public "
                     "knowledge that no sign-in step guards run for users who have not signed in.",
                     "Turn on 'Require users to sign in' (Settings > Security > Authentication), or make sure every listed "
                     "item runs only after sign-in (an authentication node or the sign-in system topic comes first).",
                     "auth", (TAG_SECURITY,)),
    # ---------------------------------------------------------------- Instructions and grounding
    "RAI-001": _rule("Info", "Instructions and grounding", "Agent may answer from the model's general knowledge",
                     "With 'Allow ungrounded responses' (previously 'Use general knowledge') turned on, the agent can answer "
                     "without using its knowledge sources or tools, so answers can drift outside the intended scope.",
                     "Turn the setting off if answers must come only from the agent's knowledge and tools; keep it on only if "
                     "general answers are wanted.",
                     "knowledge"),
    "RAI-002": _rule("Warning", "Instructions and grounding", "Generative agent has no instructions",
                     "Instructions tell the orchestrator the agent's purpose, tone, scope and limits. Without them the agent "
                     "uses only defaults and component descriptions, so behavior is hard to predict.",
                     "Write instructions that state the purpose, audience, what the agent must not do, and when to use each tool.",
                     "instructions"),
    "RAI-003": _rule("Warning", "Instructions and grounding", "Instructions are longer than 8,000 characters",
                     "Copilot Studio allows up to 8,000 characters of instructions, so longer text cannot be saved or is not used.",
                     "Shorten the instructions: move reference material into knowledge sources and keep tool-specific guidance "
                     "in tool and topic descriptions.",
                     "create_agent"),
    "RAI-004": _rule("Info", "Instructions and grounding", "Agent has no description",
                     "The description tells users, Microsoft 365 Copilot and other agents what the agent does. It is also the "
                     "default text other agents use to decide when to call it.",
                     "Add a description (up to 1,024 characters) that states what the agent does and for whom.",
                     "create_agent"),
    "RAI-005": _rule("Warning", "Instructions and grounding", "Agent description is longer than 1,024 characters",
                     "Copilot Studio allows a description of up to 1,024 characters.",
                     "Shorten the description to 1,024 characters or fewer and move detail into the instructions.",
                     "create_agent"),
    # ---------------------------------------------------------------- Orchestration
    "ORC-001": _rule("Warning", "Orchestration", "Topic, tool or agent has no description for the orchestrator",
                     "With generative orchestration, 'the most important factor is the description of the topics, tools, agents, "
                     "and knowledge sources'. Without one the orchestrator guesses from the name, so it calls the wrong item or "
                     "none at all.",
                     "Add a specific description that says what the item does, when to use it and when not to.",
                     "orchestration"),
    "ORC-002": _rule("Warning", "Orchestration", "Topic description is in a place Copilot Studio does not read",
                     "modelDescription is a property of the topic itself. Placed under beginDialog (the trigger) it is not part of "
                     "the topic schema, so the orchestrator does not see it and the topic counts as undescribed.",
                     "Move modelDescription to the top level of the topic, next to 'kind: AdaptiveDialog', or set it in the topic's "
                     "Description field in Copilot Studio.",
                     "orchestration"),
    "ORC-003": _rule("Warning", "Orchestration", "Two orchestrator choices have the same or nearly the same name or description",
                     "The orchestrator picks topics, tools and agents by name and description. Duplicates make the choice "
                     "ambiguous; Microsoft advises 'a smaller set of high-quality choices' without overlaps.",
                     "Make each description specific (what it handles and what it does not), merge true duplicates, or turn off "
                     "the one that is not needed.",
                     "orch_guidance"),
    "ORC-004": _rule("Info", "Orchestration", "Description is too short to guide the orchestrator",
                     "A description of a few words, or one that only repeats the name, gives the orchestrator little to go on.",
                     "Describe the purpose, typical requests and exclusions in one or two sentences.",
                     "orch_guidance"),
    "ORC-005": _rule("Warning", "Orchestration", "More than 40 topics, tools and agents compete for the orchestrator",
                     "Microsoft notes that quality can degrade 'when your main agent has more than 30 to 40 choices of action "
                     "(tools, topics, and other agents)'.",
                     "Group related tools and topics into child or connected agents, and turn off items the agent does not need.",
                     "multi_agent"),
    "ORC-006": _rule("Info", "Orchestration", "Topic has fewer than 5 trigger phrases",
                     "With classic orchestration, topics are matched by trigger phrases. Microsoft recommends 5 to 10 phrases per topic.",
                     "Add varied, natural phrases until the topic has 5 to 10.",
                     "triggers"),
    "ORC-007": _rule("Warning", "Orchestration", "Same trigger phrase is used by more than one topic",
                     "Identical phrases in different topics make the match ambiguous, so users get a 'Did you mean' prompt or "
                     "the wrong topic.",
                     "Keep each phrase in only one topic and rephrase the others so the intent is distinct.",
                     "triggers"),
    "ORC-008": _rule("Info", "Orchestration", "Trigger phrases are single words or longer than 10 words",
                     "Microsoft advises avoiding single-word trigger phrases and keeping phrases under 10 words.",
                     "Replace single words with short natural phrases and shorten long ones.",
                     "triggers"),
    "ORC-009": _rule("Info", "Orchestration", "Knowledge source has no description",
                     "With generative orchestration, knowledge sources are chosen by their descriptions too.",
                     "Describe what the source contains and which questions it answers.",
                     "orchestration"),
    # ---------------------------------------------------------------- References
    "REF-001": _rule("Critical", "References", "Topic redirects to a component that is not in the agent",
                     "The redirect target does not exist in the agent, so the conversation fails with an error when it reaches "
                     "this node, and the agent cannot be published cleanly.",
                     "Point the node at an existing topic or tool, or add the missing component to the agent and solution.",
                     "topics", (TAG_BLOCKER,)),
    "REF-002": _rule("Warning", "References", "Topic redirects to a component outside the scanned agent",
                     "The target belongs to another agent or component collection that is not in the scanned content. The "
                     "target environment must already have it, or the redirect fails.",
                     "Include the component collection or agent in the same solution, or document the dependency and deploy it first.",
                     "solutions", (TAG_BLOCKER,)),
    "REF-003": _rule("Warning", "References", "Topic redirects to a disabled topic",
                     "Redirecting to a turned-off topic fails at run time.",
                     "Turn the target topic on, or change the node to redirect somewhere else.",
                     "topics"),
    "REF-004": _rule("Critical", "References", "Agent calls a cloud flow that is not in the solution",
                     "The agent refers to the flow by ID. If the flow is not in the same solution, import fails (or the call "
                     "breaks) in any environment that does not already have that exact flow.",
                     "Add the flow to the solution with the agent (Add existing > Automation > Cloud flow).",
                     "solutions", (TAG_BLOCKER,)),
    "REF-005": _rule("Critical", "References", "Tool uses a connection reference that is not in the solution",
                     "Connector and MCP tools use connection references. If the reference is not in the solution, the import "
                     "fails or the tool cannot connect in the target environment.",
                     "Add the connection reference to the solution and map it to a connection in each environment.",
                     "connection_refs", (TAG_BLOCKER,)),
    "REF-006": _rule("Warning", "References", "Global variable is read but never defined or set",
                     "The variable has no definition in the agent and no node assigns it, so it is always blank and the "
                     "conditions or messages that use it do not work.",
                     "Create the global variable, set it before it is read, or fix the name.",
                     "variables"),
    "REF-007": _rule("Warning", "References", "'Go to step' targets a node that does not exist",
                     "The GotoAction points to a node ID that is not in the topic, so the topic fails when it reaches it.",
                     "Point the step at an existing node in the same topic.",
                     "topics"),
    "REF-008": _rule("Info", "References", "Redirect-only topic is never used",
                     "The topic only starts when another topic redirects to it, and nothing in the agent does.",
                     "Remove the topic, or add the redirect that should call it.",
                     "topics"),
    "REF-009": _rule("Warning", "References", "Instructions refer to a tool, topic or agent that is not in the agent",
                     "Instructions name components with references such as {System.Bot.Components.Actions.'<schema>'}. "
                     "When the component was renamed, deleted or not exported, the reference points nowhere, so the "
                     "instruction that tells the orchestrator when to use it cannot work.",
                     "In the instructions editor, type / and insert the current tool, topic or agent again, or remove the "
                     "sentence that refers to the missing one.",
                     "instructions"),
    # ---------------------------------------------------------------- Reliability
    "REL-001": _rule("Warning", "Reliability", "Error topic shows technical error details to every user",
                     "The default On Error topic shows the detailed error message only in the test panel. Showing "
                     "System.Error.Message in production exposes internal details and confuses users.",
                     "Show System.Error.Message only when System.Conversation.InTestMode is true; give users the error code "
                     "and conversation ID instead, and log details with telemetry.",
                     "system_topics", (TAG_SECURITY,)),
    "REL-002": _rule("Info", "Reliability", "Escalate topic does not hand off to a person",
                     "Users who ask for a person only get a message. Without a transfer, a ticket, or another channel, the "
                     "conversation ends there.",
                     "Add a hand-off (Transfer conversation to an engagement hub) or another escalation path such as a ticket, "
                     "email or phone number.",
                     "system_topics"),
    "REL-003": _rule("Warning", "Reliability", "Topic redirects to itself on every run",
                     "A redirect to the same topic outside any condition loops until the conversation fails.",
                     "Put the redirect inside a condition that ends the loop, or redirect to a different topic.",
                     "topics"),
    "REL-004": _rule("Info", "Reliability", "Default template greeting is still in use",
                     "The template greeting says the agent is 'still learning', which lowers user trust in a production agent.",
                     "Replace the greeting with a short description of what the agent can help with.",
                     "system_topics"),
    # ---------------------------------------------------------------- ALM
    "ALM-001": _rule("Warning", "ALM", "Environment-specific value is hard-coded in the agent",
                     "Dataverse organization URLs, Power Platform environment IDs, local addresses and dev/test host names "
                     "stay the same after import, so the agent in Test or Production keeps calling the source environment.",
                     "Store the value in an environment variable and read it in the topic or tool; set the value per environment "
                     "when importing the solution.",
                     "alm", (TAG_ENV,)),
    "ALM-002": _rule("Info", "ALM", "SharePoint site is hard-coded in a tool or HTTP input",
                     "A fixed site URL in a tool input follows the solution to every environment. That is fine for one shared "
                     "production site, but not if each environment uses its own site.",
                     "If the site differs per environment, read it from an environment variable.",
                     "env_vars", (TAG_ENV,)),
    "ALM-003": _rule("Info", "ALM", "Topic or tool looks like test or temporary content",
                     "Names such as 'Test', 'Copy of' or 'Debug' suggest content that was not meant to ship.",
                     "Remove it, turn it off, or rename it to describe its purpose.",
                     "alm"),
    # ---------------------------------------------------------------- Scanner
    "SCN-001": _rule("Info", "Scanner", "Some content was not reviewed in full",
                     "The file, folder or archive member was skipped or only partly reviewed, so the review is incomplete "
                     "for it.",
                     "Check the detail: re-export the solution, fix the file, or review it by hand.",
                     "solutions"),
}

# Copilot Studio template (system and sample) topics, by schema suffix. Generic rules about descriptions, trigger
# phrases and unused topics skip them; rules about their behavior (On Error, Escalate, greeting) target them directly.
TEMPLATE_TOPICS = {
    "conversationstart", "endofconversation", "escalate", "fallback", "goodbye", "greeting", "multipletopicsmatched",
    "onerror", "resetconversation", "search", "signin", "startover", "thankyou", "silence", "unknowndtmfkey",
    "unrecognizedspeech", "answeringmachinedetection", "conversationalboosting", "lessonone", "lessontwo", "lessonthree",
    "lesson1", "lesson2", "lesson3", "endconversation", "confirmedsuccess", "confirmedfailure", "useridle",
}

AUTH_MODES = {"0": "Unspecified", "1": "None", "2": "Integrated", "3": "CustomAzureActiveDirectory", "4": "GenericOAuth2"}
AUTH_LABELS = {"Unspecified": "Unspecified", "None": "No authentication", "Integrated": "Authenticate with Microsoft",
               "CustomAzureActiveDirectory": "Authenticate manually (Microsoft Entra ID)",
               "GenericOAuth2": "Authenticate manually (generic OAuth 2)"}
AUTH_TRIGGERS = {"0": "AsNeeded", "1": "Always"}
ACCESS_POLICIES = {"0": "Any", "1": "ChatbotReaders", "2": "GroupMembership", "3": "AnyMultiTenant"}
COMPONENT_TYPES = {"0": "Topic", "1": "Skill", "2": "Bot variable", "3": "Bot entity", "4": "Dialog", "5": "Trigger",
                   "9": "Topic (V2)", "10": "Bot translations (V2)", "11": "Bot entity (V2)", "12": "Bot variable (V2)",
                   "13": "Skill (V2)", "14": "Bot file attachment", "15": "Custom GPT", "16": "Knowledge source",
                   "17": "External trigger", "18": "Copilot settings", "19": "Test case", "20": "Custom metric definition"}
MCS_FOLDER_WORDS = {"topics": "topic", "actions": "action", "knowledge": "knowledge", "variables": "GlobalVariableComponent",
                    "agents": "agent", "entities": "entity", "trigger": "ExternalTriggerComponent", "settings": "settings",
                    "translations": "translation", "skills": "skill"}
LOW_MODERATION = {"low", "minimum", "lowest"}
PUBLIC_KNOWLEDGE_KINDS = {"PublicSiteSearchSource", "PublicSiteSearchDataSource", "BingCustomSearchSource"}
GRAPH_CAPABILITIES = ("searchTeams", "searchOneDriveAndSharePoint", "searchEmails", "searchMeetings", "searchPeople")

# =============================================================================
# Small helpers
# =============================================================================


def s(value):
    """A scalar as a stripped string ('' for None, containers and booleans normalized)."""
    if value is None or isinstance(value, (dict, list)):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def truthy(value):
    return value is True or s(value).lower() == "true"


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def mapping(value):
    return value if isinstance(value, dict) else {}


def dig(obj, *keys):
    for key in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def ci_get(obj, key):
    """Case-insensitive dictionary lookup."""
    if not isinstance(obj, dict):
        return None
    if key in obj:
        return obj[key]
    low = key.lower()
    for k, v in obj.items():
        if isinstance(k, str) and k.lower() == low:
            return v
    return None


def shorten(value, limit=180):
    value = re.sub(r"\s+", " ", value or "").strip()
    return value if len(value) <= limit else value[: limit - 1] + "…"


def words(text):
    """Runs of letters and digits in any script (underscores split words), lower-cased."""
    return re.findall(r"[^\W_]+", (text or "").lower())


def norm_text(text):
    return " ".join(words(text))


def decode_bytes(raw):
    """Decode file bytes: UTF-8 (with or without BOM) or UTF-16 with BOM; anything else as UTF-8 with replacement."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace")
    return raw.decode("utf-8", "replace")


def long_path(path, force=False):
    """Windows paths over 260 characters need the extended-length prefix ('force' for walk roots with deep trees)."""
    if os.name == "nt":
        path = os.path.abspath(path)
        if (force or len(path) > 240) and not path.startswith("\\\\?\\"):
            return "\\\\?\\UNC\\" + path[2:] if path.startswith("\\\\") else "\\\\?\\" + path
    return path


# =============================================================================
# YAML (block-style subset written by Copilot Studio and Dataverse Git integration)
# =============================================================================

class UnsupportedYaml(ValueError):
    pass


RE_YAML_ATTR_LINE = re.compile(r"^\s*'@[A-Za-z_][\w.:-]*'\s*:\s*\S")
RE_BLOCK_HEADER = re.compile(r"^[|>][-+0-9]*\s*(?:#.*)?$")
YAML_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r",
                "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85", "_": "\xa0", "L": "\u2028",
                "P": "\u2029"}


def yaml_unescape(body):
    out, i = [], 0
    while i < len(body):
        ch = body[i]
        if ch != "\\" or i + 1 >= len(body):
            out.append(ch)
            i += 1
            continue
        nxt = body[i + 1]
        width = {"x": 2, "u": 4, "U": 8}.get(nxt)
        if width:
            digits = body[i + 2:i + 2 + width]
            if len(digits) == width and re.match(r"^[0-9A-Fa-f]+$", digits):
                code_point = int(digits, 16)
                out.append(chr(code_point) if code_point <= 0x10FFFF else "\ufffd")
                i += 2 + width
                continue
        out.append(YAML_ESCAPES.get(nxt, "\\" + nxt))
        i += 2
    text = "".join(out)
    # \uD83D\uDE00 pairs become one character; lone surrogates cannot be written as UTF-8 and become U+FFFD.
    text = re.sub(r"[\ud800-\udbff][\udc00-\udfff]",
                  lambda m: chr(0x10000 + ((ord(m.group(0)[0]) - 0xD800) << 10) + (ord(m.group(0)[1]) - 0xDC00)), text)
    return re.sub(r"[\ud800-\udfff]", "\ufffd", text)


RE_PLAIN_COLON = re.compile(r":(?:\s|$)")


def strip_comment(text):
    """Text without a trailing ' # comment'. Linear: an unanchored \\s+# pattern retries every long whitespace run."""
    match = re.search(r"\s#", text)
    return text if match is None else text[:match.start()].rstrip()


RE_LINE_PREFIX = re.compile(r"^(?:[ \t]+|-(?=[ \t]))*")  # indentation and '- ' list markers


class MiniYaml:
    """Strict parser for block-style YAML. Anything outside the subset raises UnsupportedYaml (reported as SCN-001)."""

    def __init__(self, text):
        # YAML indents with spaces only: a key, list entry or plain value line indented with a tab is refused (see
        # check_tab). Tabs after a list marker count as spaces; tabs inside values (also block scalars, which read the
        # raw lines) are kept as written, so a value is the text the file holds.
        self.raw = text.splitlines()
        self.lines = [RE_LINE_PREFIX.sub(lambda m: m.group(0).replace("\t", "    "), line) for line in self.raw]
        self.tabbed = {i for i, line in enumerate(self.raw) if "\t" in line[:len(line) - len(line.lstrip(" \t"))]
                       and line.strip() and not line.strip().startswith("#")}
        self.i = 0

    def check_tab(self):
        if self.i in self.tabbed:
            raise UnsupportedYaml("tab in the indentation of line {} (YAML indents with spaces)".format(self.i + 1))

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
        value = self.parse_block(self.indent(self.lines[self.i]))
        self.skip_blank()
        if self.i < len(self.lines):  # content the document structure did not take (for example a list after a mapping)
            raise UnsupportedYaml("content after the end of the document (line {})".format(self.i + 1))
        return value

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
            quote, j = text[0], 1
            while j < len(text):
                if text[j] == quote:
                    if quote == "'" and j + 1 < len(text) and text[j + 1] == "'":
                        j += 2
                        continue
                    break
                if quote == '"' and text[j] == "\\":
                    j += 1
                j += 1
            key = text[1:j].replace("''", "'") if quote == "'" else yaml_unescape(text[1:j])
            rest = text[j + 1:].lstrip()
            if rest.startswith(":") and (len(rest) == 1 or rest[1] in " \t"):
                return key, rest[1:].strip()
            return None, None
        if not text or text[0] in " \t'\"#[{" or (text[0] == "-" and (len(text) == 1 or text[1].isspace())):
            return None, None
        idx = text.find(":")
        while idx > 0 and idx + 1 < len(text) and not text[idx + 1].isspace():
            idx = text.find(":", idx + 1)  # "parameters/$filter:" and "https://..." keys keep their inner colons
        if idx <= 0:
            return None, None
        key = text[:idx].strip()
        return (key, text[idx + 1:].strip()) if key else (None, None)

    def parse_seq(self, ind):
        out = []
        while True:
            self.skip_blank()
            if self.i >= len(self.lines):
                break
            self.check_tab()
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
            self.check_tab()
            line = self.lines[self.i]
            cur = self.indent(line)
            stripped = line.strip()
            if cur < ind or (cur == ind and self.is_seq(stripped)):
                break
            if cur > ind:
                raise UnsupportedYaml("unexpected indentation (line {})".format(self.i + 1))
            key, rest = self.split_key(stripped)
            self.i += 1
            if key is None:
                raise UnsupportedYaml("line {} is not a 'key: value' entry".format(self.i))
            if key in out:  # YAML forbids it; keeping only one value would hide the other from every check
                raise UnsupportedYaml("duplicate key '{}' (line {})".format(key, self.i))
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
        if RE_BLOCK_HEADER.match(first):
            return self.read_block_scalar(first, parent_ind)
        if first[:1] == "'":
            return self.read_quoted(first, "'", parent_ind)
        if first[:1] == '"':
            return self.read_quoted(first, '"', parent_ind)
        if first in ("{}", "[]"):
            return {} if first == "{}" else []
        if first[:1] in ("{", "[", "&", "*", "!", "|", ">"):
            # Values starting with '@' or '`' are reserved in YAML, but Dataverse writes them unquoted
            # (for example '@{...}' flow expressions), so they are read as plain text.
            raise UnsupportedYaml("flow collections, anchors and tags are not supported (line {})".format(self.i))
        # A ':' followed by a space or the end of the line cannot appear in a plain value: Copilot Studio rejects the
        # file ("Tell me: your code" must be quoted), so it is reported instead of being read as text.
        line = self.i
        parts = [self.plain_part(first, line)]
        while self.i < len(self.lines):
            nxt = self.lines[self.i]
            if nxt.strip() == "" or self.indent(nxt) <= parent_ind:
                break
            if self.indent(self.raw[self.i]) <= parent_ind:
                self.check_tab()  # only a tab indents it (a tab after the indentation spaces is allowed)
            self.i += 1
            if RE_YAML_ATTR_LINE.match(nxt):
                continue  # Dataverse writes attributes ('@xsi:nil': true) under a scalar value; they are not part of it
            parts.append(self.plain_part(nxt.strip(), self.i))
        value = " ".join(parts).strip()
        return None if value in ("", "~", "null", "Null", "NULL") else value

    @staticmethod
    def plain_part(text, line):
        text = strip_comment(text)
        if RE_PLAIN_COLON.search(text):
            raise UnsupportedYaml("a plain (unquoted) value contains ': ' (line {}); quote the value".format(line))
        return text

    @staticmethod
    def _rstrip_parts(parts):
        """Remove trailing spaces from the text held in 'parts' (each part is stripped at most once: linear overall)."""
        while parts:
            stripped = parts[-1].rstrip(" ")
            if stripped:
                parts[-1] = stripped
                return
            parts.pop()

    def read_quoted(self, first, quote, parent_ind):
        """Quoted scalar that may span lines: line breaks fold to spaces, blank lines to newlines (YAML 1.2 rules)."""
        text, escaped = first[1:], False
        parts, pending_newlines, first_chunk = [], 0, True  # joined once at the end, so long values stay linear
        while True:
            end, escaped_after = self.find_close(text, quote, escaped)
            chunk = text if end is None else text[:end]
            if first_chunk:
                parts.append(chunk)
                first_chunk = False
            elif escaped:
                parts[-1] = parts[-1][:-1]  # "\" at the end of a line joins the lines without a space
                parts.append(chunk.lstrip())
            elif pending_newlines:
                self._rstrip_parts(parts)
                parts.append("\n" * pending_newlines + chunk.lstrip())
            else:
                self._rstrip_parts(parts)
                parts.append(" " + chunk.lstrip())
            pending_newlines = 0
            if end is not None:
                rest = text[end + 1:].strip()
                if rest and not rest.startswith("#"):
                    raise UnsupportedYaml("text after a closing quote (line {})".format(self.i))
                break
            escaped = escaped_after
            while True:
                if self.i >= len(self.lines):
                    raise UnsupportedYaml("unterminated quoted value")
                nxt = self.lines[self.i]
                self.i += 1
                if nxt.strip() == "":
                    pending_newlines += 1
                    continue
                text = nxt
                break
        body = "".join(parts)
        if quote == "'":
            return body.replace("''", "'")
        return yaml_unescape(body)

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
        chomp = "keep" if "+" in header else "strip" if "-" in header else "clip"
        block = []
        while self.i < len(self.lines):
            nxt = self.raw[self.i]  # as written: only spaces indent, a tab after them is content
            if nxt.strip() != "" and self.indent(nxt) <= parent_ind:
                break
            block.append(nxt)
            self.i += 1
        indents = [self.indent(b) for b in block if b.strip()]
        cut = min(indents) if indents else 0
        lines = [b[cut:] if b.strip() else "" for b in block]
        trailing = 0
        while lines and lines[-1] == "":
            lines.pop()
            trailing += 1
        if folded:
            text, previous_blank, more = "", False, False
            for index, line in enumerate(lines):
                indented = line.startswith((" ", "\t"))
                if line == "":
                    text += "\n"
                    previous_blank = True
                elif index == 0:
                    text = line
                elif previous_blank or indented or more:
                    text += ("\n" if (indented or more) and not previous_blank else "") + line
                else:
                    text += " " + line
                if line != "":
                    previous_blank = False
                    more = indented
        else:
            text = "\n".join(lines)
        if not lines:
            return ""
        if chomp == "clip":
            return text + "\n"
        if chomp == "keep":
            return text + "\n" * (trailing + 1)
        return text


RE_YAML_FORBIDDEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def load_yaml(text):
    bad = RE_YAML_FORBIDDEN.search(text)
    if bad:  # YAML does not allow raw control characters; such a file is binary or damaged, not agent content
        raise UnsupportedYaml("control character U+{:04X} on line {}".format(ord(bad.group(0)),
                                                                            text.count("\n", 0, bad.start()) + 1))
    return MiniYaml(text).parse()


# =============================================================================
# XML (expat, with entity declarations refused so entity-expansion attacks cannot run)
# =============================================================================

class XmlRefused(ValueError):
    pass


def _forbid_entities(*_args):
    raise XmlRefused("entity declarations are not allowed")


def new_expat():
    parser = xml.parsers.expat.ParserCreate()
    parser.EntityDeclHandler = _forbid_entities
    parser.UnparsedEntityDeclHandler = _forbid_entities
    parser.ExternalEntityRefHandler = lambda *args: False
    try:
        parser.SetParamEntityParsing(xml.parsers.expat.XML_PARAM_ENTITY_PARSING_NEVER)
    except AttributeError:  # pragma: no cover - very old expat builds
        pass
    return parser


def local_name(tag):
    return tag.split("}", 1)[-1].split(":", 1)[-1]


MAX_XML_NODES = 100000  # elements and attributes of one metadata document (bot.xml, botcomponent.xml) kept in memory


def xml_to_dict(raw):
    """Small XML document (bot.xml, botcomponent.xml, solution.xml) to nested dicts; attributes become '@name'."""
    root = {}
    stack = [(None, root, [])]
    parser = new_expat()
    nodes = [0]

    def start(tag, attrs):
        if len(stack) > MAX_WALK_DEPTH:  # refused before the node is allocated: memory stays bounded
            raise XmlRefused("elements are nested more than {} levels deep".format(MAX_WALK_DEPTH))
        nodes[0] += 1 + len(attrs)
        if nodes[0] > MAX_XML_NODES:  # and before more than the budget of elements and attributes is kept
            raise XmlRefused("more than {:,} elements and attributes".format(MAX_XML_NODES))
        node = {"@" + local_name(k): v for k, v in attrs.items()}
        stack.append((local_name(tag), node, []))

    def end(_tag):
        name, node, texts = stack.pop()
        text = "".join(texts).strip()
        value = node if node else text
        if node and text:
            node["#text"] = text
        parent = stack[-1][1]
        if name in parent:
            if not isinstance(parent[name], list):
                parent[name] = [parent[name]]
            parent[name].append(value)
        else:
            parent[name] = value

    def data(text):
        stack[-1][2].append(text)

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = data
    parser.Parse(raw, True)
    return root


def stream_xml_starts(chunks, wanted):
    """(tag, attributes) of every start tag in 'wanted', read from an iterable of byte chunks (constant memory)."""
    found = []
    parser = new_expat()

    def start(tag, attrs):
        name = local_name(tag)
        if name in wanted:
            found.append((name, {local_name(k): v for k, v in attrs.items()}))

    parser.StartElementHandler = start
    for chunk in chunks:
        parser.Parse(chunk, False)
    parser.Parse(b"", True)
    return found


# =============================================================================
# Credential and URL masking (every evidence and detail string is masked before output)
# =============================================================================

def redact(value):
    """Mask a credential: values shorter than 12 characters are hidden; longer ones keep at most 1/4 (max 4)."""
    value = value or ""
    keep = min(4, len(value) // 4) if len(value) >= 12 else 0
    return value[:keep] + "…[redacted]" if keep else "[redacted]"


SECRET_KEYS = (r"client[_-]?secret|password[_-]?secret|password|passwd|pwd|api[_-]?key|access[_-]?key|secret[_-]?key|"
               r"subscription[_-]?key|ocp-apim-subscription-key|x-api-key|x-functions-key|client[_-]?key|appsecret|"
               r"access[_-]?token|refresh[_-]?token")
QUERY_SEP = r"(?:[?&]|&amp;|&#0*38;|\\u0026)"
SCRUB_PATTERNS = (
    re.compile(r"(://[^/\s:@?#\"<>]{1,256}:)([^@\s/?#\"<>]{1,256})(?=@)"),
    re.compile(r"(://)([^/\s:@?#\"<>]{1,256})(?=@)"),
    re.compile(r"(?i)(" + QUERY_SEP + r"(?:sig|signature|code|access_token|token|client_secret|api-key|apikey|key|password)=)"
               r"([^&\s\"'#<>\\]+)"),
    re.compile(r"(?i)(\b(?:AccountKey|SharedAccessKey|SharedAccessSignature|Password|Pwd|ClientSecret|Secret)\s*=\s*)"
               r"([^;\"'\s]+)"),
    # A Power Fx string literal (apiKey: ="value") is a literal, not an expression, so it is redacted too.
    re.compile(r"(?i)((?<![A-Za-z0-9-])(?:" + SECRET_KEYS + r")[\"']?\s*[:=]\s*(?:=\s*)?)(\"(?:[^\"\\\n]|\\.)*\"|'[^'\n]*')"),
    re.compile(r"(?i)((?<![A-Za-z0-9-])(?:" + SECRET_KEYS + r")[\"']?\s*[:=]\s*[\"']?)([^\s\"',;}]+)"),
    re.compile(r"(\bBearer\s+)([A-Za-z0-9\-_.~+/]{8,}=*)"),
    re.compile(r"()(?<![A-Za-z0-9_-])(eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"),
    re.compile(r"()\b(gh[pousr]_[A-Za-z0-9]{36,})\b"),
    re.compile(r"()\b(sk-[A-Za-z0-9_-]{20,})"),
    re.compile(r"()(-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----[^\n]*)"),
)
# '=' keeps a value only when an expression follows; '="literal"' is handled by the quoted pattern above.
# A whole variable reference written without '=' (Copilot Studio capitalizes the scope): names of letters with at most
# a short trailing number, or an environment variable's schema name (publisher prefix, '_', name). 'Global.Q7pLx9VbW2'
# is a literal value. Output bindings, which only ever hold variables, are skipped by location instead.
VARIABLE_REFERENCE = (r"(?-i:(?:Global|Topic|System|User)\.[A-Za-z_]+\d{0,3}(?:\.[A-Za-z_]+\d{0,3})*$|"
                      r"Env\.[a-z][a-z0-9]{1,7}_[A-Za-z0-9_]+(?:\.[A-Za-z_]+)*$)")
RE_VARIABLE_REFERENCE = re.compile(VARIABLE_REFERENCE)
SCRUB_KEEP = re.compile(r"^(?:=(?!\s*[\"'])|\{[^{}]*\}$|\$\{\{|\$\(|#\{.*\}#?$|\{\{.*\}\}$|__\w+__$|<[^<>]*>$|\[[^\[\]]*\]$|%\w+%$|"
                        r"\*+$|(?:true|false|null|none)$|.*\[redacted\]$|" + VARIABLE_REFERENCE + r")", re.I)


def _scrub_match(match):
    value = match.group(2)
    quote = value[0] if value[:1] in ("'", '"') and len(value) >= 2 and value[-1] == value[0] else ""
    inner = value[1:-1] if quote else value
    if match.group(1).startswith("://"):
        keep = re.match(r"^(?:\*+|<[^<>]*>|\{[^{}]*\}|.*\[redacted\])$", inner)
    else:
        keep = SCRUB_KEEP.search(inner)
    if not inner or keep:
        return match.group(0)
    return match.group(1) + quote + redact(inner) + quote


RE_URL_PARTS = re.compile(r"(?i)^(https?://[^/?#\s]+)([^?#\s]*)(\?[^#\s]*)?(#\S*)?$")
OPAQUE_SEGMENT = re.compile(r"^(?=[^\d]*\d)(?=[^A-Za-z]*[A-Za-z])[A-Za-z0-9_\-+=.~%:]{16,}$")
RE_URL_TOKEN = re.compile(r"https?://[^\s\"'<>\\`]+", re.I)
WEBHOOK_HINTS = ("webhook", "hooks.", "/hooks/")


def mask_url(url):
    """Hide query values, and path segments that look like tokens or webhook keys; keep scheme, host and plain paths."""
    match = RE_URL_PARTS.match(url)
    if not match:
        return url
    base, path, query, fragment = match.group(1), match.group(2) or "", match.group(3) or "", match.group(4) or ""
    webhook = any(h in url.lower() for h in WEBHOOK_HINTS)
    segments = []
    for segment in path.split("/"):
        if segment and (OPAQUE_SEGMENT.match(segment) or (webhook and len(segment) >= 8 and re.search(r"\d", segment))):
            segments.append("[redacted]")
        else:
            segments.append(segment)
    if query:
        query = "?" + "&".join(part.split("=", 1)[0] + ("=[redacted]" if "=" in part else "")
                               for part in query[1:].split("&"))
    return base + "/".join(segments) + query + ("#[redacted]" if fragment else "")


def mask_urls(text):
    return RE_URL_TOKEN.sub(lambda m: mask_url(m.group(0)), text)


RE_KEY_BEGIN = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")


def mask_private_keys(text):
    """Replace every private key block, from its BEGIN marker through its END marker (or the end), in one pass."""
    out, last = [], 0
    for match in RE_KEY_BEGIN.finditer(text):
        if match.start() < last:
            continue  # inside a block already masked
        end = text.find("-----END", match.end())
        stop = len(text) if end < 0 else text.find("-----", end + 8)
        stop = len(text) if stop < 0 else stop + 5
        out.append(text[last:match.start()])
        out.append("[redacted private key]")
        last = stop
    out.append(text[last:])
    return "".join(out)


def scrub_values(text):
    """The credential-pattern part of scrub(): recognized secret values redacted, URLs otherwise unchanged."""
    if "PRIVATE KEY" in text:
        text = mask_private_keys(text)
    for pattern in SCRUB_PATTERNS:
        text = pattern.sub(_scrub_match, text)
    return text


def scrub(text):
    """Redact credential values inside free text; URLs keep their host and plain path only."""
    if not text:
        return text
    return mask_urls(scrub_values(text))


# =============================================================================
# Findings
# =============================================================================

class Findings:
    def __init__(self, cap=None):
        self.items = []
        self._seen = set()
        self._count = collections.Counter()
        self._overflow = {}
        self.cap = cap or MAX_FINDINGS_PER_RULE_PER_AGENT

    def _bounded(self, rule_id):
        # SCN-001 is never capped: every skipped item must be listed. Every other rule is capped per agent, and findings
        # outside any agent share one bucket, so crafted content cannot produce unbounded findings or line lookups.
        return rule_id != "SCN-001"

    def add(self, rule_id, agent=None, file=None, line=None, component=None, evidence=None, detail=None,
            severity=None, limit=240, pieces=None, identity=None, related=None):
        rule = RULES[rule_id]
        if pieces is not None:  # evidence listing several items, each shortened to 'limit' on its own
            pieces = [scrub(p) for p in pieces]
            evidence = "; ".join(pieces)
        evidence, detail, component = scrub(evidence), scrub(detail), scrub(component)
        # 'identity' (for SEC-004, the value itself; kept in memory only) tells findings apart whose line was not looked
        # up after the cap and whose redacted evidence is the same.
        key = (rule_id, agent, file, line, component, shorten(evidence or "", 120), shorten(detail or "", 120), identity)
        if key in self._seen:
            return
        self._seen.add(key)
        severity = severity or rule["severity"]
        bucket = (rule_id, agent)
        if self._bounded(rule_id) and self._count[bucket] >= self.cap:
            extra = self._overflow.setdefault(bucket, {"count": 0, "severity": severity})
            extra["count"] += 1
            if SEVERITY_ORDER[severity] < SEVERITY_ORDER[extra["severity"]]:
                extra["severity"] = severity
            return
        self._count[bucket] += 1
        # Evidence is shortened in finalize, after recognized credential values are masked, so a cut never leaves a
        # partial value that the masking would no longer match. Rules pass the full text and a limit.
        item = self._item(rule_id, severity, agent, component, file, line, evidence or None, detail)
        if related is not None:  # another location the finding compares with (file, line)
            item["related"] = {"file": related[0], "line": related[1]}
        item["_cut"] = (limit, pieces)
        self.items.append(item)

    def capped(self, rule_id, agent):
        return self._bounded(rule_id) and self._count[(rule_id, agent)] >= self.cap

    @staticmethod
    def _item(rule_id, severity, agent, component, file, line, evidence, detail):
        rule = RULES[rule_id]
        return {"rule_id": rule_id, "severity": severity, "category": rule["category"], "title": rule["title"],
                "agent": agent, "component": component, "file": file, "line": line, "evidence": evidence,
                "detail": detail, "why": rule["why"], "remediation": rule["fix"], "reference": rule["reference"],
                "tags": list(rule["tags"])}

    def finalize(self, mask=None, digests=None):
        mask = mask or (lambda text, min_length=None: text)
        digests = digests or {}
        for item in self.items:
            limit, pieces = item.pop("_cut", (240, None))
            # The fingerprint of the cited file as the scan read it: --show-finding refuses a file that has changed.
            item["sha256"] = digests.get(item["file"]) if isinstance(item["file"], str) else None
            if "related" in item:
                item["related"]["sha256"] = digests.get(item["related"]["file"])
            for key in ("agent", "component", "file", "detail"):
                if isinstance(item[key], str):
                    item[key] = mask(item[key])
            if "related" in item and isinstance(item["related"]["file"], str):
                item["related"]["file"] = mask(item["related"]["file"])
            if pieces:
                item["evidence"] = "; ".join(shorten(mask(p), limit) for p in pieces)
            else:
                item["evidence"] = shorten(mask(item["evidence"]), limit) if item["evidence"] else None
        for (rule_id, agent), extra in sorted(self._overflow.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
            item = self._item(rule_id, extra["severity"], agent, None, None, None, None,
                              "{} more occurrence(s) of {} {} were not listed.".format(
                                  extra["count"], rule_id, "in this agent" if agent else "outside any reviewed agent"))
            item["title"] += " (additional occurrences)"
            item["sha256"] = None
            if agent:
                item["agent"] = mask(agent)
            self.items.append(item)
        self.items.sort(key=lambda f: (SEVERITY_ORDER.get(f["severity"], 9), f["rule_id"], f["agent"] or "",
                                       f["file"] or "", f["line"] or 0, f["component"] or ""))
        for number, item in enumerate(self.items, 1):  # what --show-finding takes; also shown as #n in Markdown
            item["number"] = number
        return self.items

# =============================================================================
# Input: folders and archives as read-only trees of files
# =============================================================================

GUID_RE = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
RE_GUID = re.compile(GUID_RE)
STRUCTURE_ERRORS = (AttributeError, TypeError, KeyError, IndexError, ValueError, RecursionError, UnicodeError,
                    xml.parsers.expat.ExpatError)


class ScanState:
    """Per-scan bookkeeping: skipped content (SCN-001) and the read budget."""

    def __init__(self):
        self.skipped = []
        self._skipped = set()  # constant-time duplicate check: one archive can produce many entries
        self.bytes_read = 0
        self.digests = {}  # display path -> SHA-256 of the bytes read: --show-finding shows only unchanged files
        self.inputs = set()  # (device, inode) of every file and archive the scan read: never overwritten by a report
        self.unmasked = False  # credentials were found that could not be recorded for masking: hide every text field

    def skip(self, where, reason):
        entry = (where or "(input)", reason)
        if entry not in self._skipped:
            self._skipped.add(entry)
            self.skipped.append(entry)


STATE = ScanState()


def open_zip(path, opened=None):
    """
    zipfile.ZipFile after a preflight of the central directory (located exactly as zipfile does it): an archive whose
    member list is over 64 MB or has more records than the budget is rejected before zipfile builds one object per record.
    With 'opened' (a checked handle, which the caller closes), that same handle is read instead of the path; without it
    the path is opened once as a regular file (never a link), and the archive keeps and closes that handle.
    """
    if opened is None:
        handle = open_regular(path)
        try:
            preflight_zip(handle)
            handle.seek(0)
            return checked_members(HandleZipFile(handle))
        except BaseException:
            handle.close()
            raise
    preflight_zip(opened)
    opened.seek(0)
    return checked_members(zipfile.ZipFile(opened))


def checked_members(archive):
    """The archive, after checking the member list zipfile itself built (whatever the preflight read): the member budget,
    and only stored or deflated members, the methods whose output zipfile reads in bounded pieces."""
    infos = archive.infolist()
    problem = None
    if len(infos) > MAX_ZIP_ENTRIES:
        problem = zipfile.LargeZipFile("archive has more than {} members".format(MAX_ZIP_ENTRIES))
    for info in infos:
        if problem is None and info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            problem = zipfile.BadZipFile("a member uses compression method {}; only stored and deflated members are "
                                         "read".format(info.compress_type))
    if problem is not None:
        archive.close()
        raise problem
    return archive


class HandleZipFile(zipfile.ZipFile):
    """A ZipFile read from a handle it owns: closing the archive closes the handle."""

    def __init__(self, handle):
        super().__init__(handle)
        self.owned_handle = handle

    def close(self):
        try:
            super().close()
        finally:
            handle, self.owned_handle = getattr(self, "owned_handle", None), None
            if handle is not None:
                handle.close()


def open_regular(path):
    """A handle to the regular file 'path' itself: a link, or a file swapped in between the check and the open, is refused
    with OSError."""
    if is_link_root(path):
        raise OSError("the path is a symbolic link or junction")
    before = os.lstat(long_path(path))
    if not stat.S_ISREG(before.st_mode):
        raise OSError("not a regular file")
    handle = open(long_path(path), "rb")
    try:
        after = os.fstat(handle.fileno())
        if stat.S_ISREG(after.st_mode) and (after.st_dev, after.st_ino) == (before.st_dev, before.st_ino):
            return handle
    except OSError:
        pass
    handle.close()
    raise OSError("the file changed while it was opened")


def preflight_zip(handle):
    """Reject an archive whose member list is over the budget, from its end-of-central-directory record, or that has a
    member compressed with a method other than stored or deflated (bzip2 and LZMA output is not bounded)."""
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
    if eocd >= 20:
        handle.seek(eocd - 20)
        locator = handle.read(20)
        if locator[:4] == b"PK\x06\x07":
            # ZIP64: zipfile versions find the end record right before the locator (every version) or where the
            # locator points (newer ones, which allows extensible data in between). The record must be right before the
            # locator, and the locator may point at no other record (extensible data is refused), so every zipfile
            # version reads the member list checked here.
            records = {}
            for at in (eocd - 76, int.from_bytes(locator[8:16], "little")):
                if 0 <= at <= eocd - 76:
                    handle.seek(at)
                    record = handle.read(56)
                    if record[:4] == b"PK\x06\x06":
                        records[at] = record[40:56]
            if list(records) != [eocd - 76]:
                raise zipfile.BadZipFile("missing or inconsistent ZIP64 end records")
            record = records[eocd - 76]
            cd_size = int.from_bytes(record[0:8], "little")
            cd_offset = int.from_bytes(record[8:16], "little")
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
        method = int.from_bytes(header[10:12], "little")
        if method not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):  # other methods decompress without an output bound
            raise zipfile.BadZipFile("a member uses compression method {}; only stored and deflated members are "
                                     "read".format(method))
        handle.seek(extra, os.SEEK_CUR)
        consumed += 46 + extra
        records += 1
        if records > MAX_ZIP_ENTRIES:
            raise zipfile.LargeZipFile("archive has more than {} members".format(MAX_ZIP_ENTRIES))


class Tree:
    """The files of one input (a folder or a .zip archive), keyed by '/'-separated relative path."""

    def __init__(self, label, kind, base=None, archive=None):
        self.label = label  # display prefix for archive members ("Contoso_1_0_0_1.zip"); "" for folders
        self.kind = kind  # "folder" | "zip"
        self.base = base  # folder on disk (folder trees)
        self.archive = archive  # open ZipFile (zip trees)
        self.handle = None  # the checked file handle an archive inside a folder was opened from
        self.files = {}  # rel -> size (folder) or ZipInfo (zip)
        self.lower = {}
        self.unreadable = set()  # rel paths that could not be read or parsed
        self.duplicates = []  # (rel, info) of later entries whose path, ignoring letter case, was already taken
        self.rejected = []  # archive member names with empty, '.' or '..' segments or control characters
        self.rejected_info = []  # their ZipInfo: never used as a path, only read in memory for the credential check
        self.unmodelled = []  # (rel, text or None) read or found but not modelled; still checked for credentials
        self.dirs = set()  # lower-case relative folder paths, including empty folders
        self.parents = set()  # lower-case folder paths that hold an indexed file (has_dir in constant time)
        self.ids = {}  # folder trees: rel -> (device, inode) from the walk, so reports never replace agent files
        self.streamed = {}  # rel -> (line, label, value) credentials found while streaming a large file (read once)
        self.streamed_bodies = {}  # rel -> private key body lines of that file, masked once a private key is reported

    def unreadable_under(self, root):
        """The unreadable paths below 'root' ("" or ending in "/"): a range of the sorted paths (sorted again only
        when paths were added), so asking for every agent root stays linear."""
        if getattr(self, "_unreadable_sorted", (None, -1))[1] != len(self.unreadable):
            self._unreadable_sorted = (sorted(self.unreadable), len(self.unreadable))
        paths = self._unreadable_sorted[0]
        if not root:
            return paths
        start = bisect.bisect_left(paths, root)
        return paths[start:bisect.bisect_left(paths, root[:-1] + chr(ord(root[-1]) + 1), start)]

    def add(self, rel, info):
        if rel in self.files or rel.lower() in self.lower:
            self.duplicates.append((rel, info))
            return
        self.files[rel] = info
        low = rel.lower()
        self.lower[low] = rel
        cut = low.rfind("/")
        while cut > 0 and low[:cut] not in self.parents:  # a parent already indexed has its own parents indexed
            self.parents.add(low[:cut])
            cut = low.rfind("/", 0, cut)

    def find(self, rel):
        return self.lower.get(rel.lower())

    def has_dir(self, rel):
        low = rel.lower().rstrip("/")
        return low in self.dirs or low in self.parents

    def display(self, rel):
        return "{}!/{}".format(self.label, rel) if self.kind == "zip" else rel

    def skip(self, rel, reason, where=None):
        self.unreadable.add(rel)
        STATE.skip(where or self.display(rel), reason)

    def size(self, rel, info=None):
        info = self.files[rel] if info is None else info
        return info.file_size if self.kind == "zip" else info

    def read_bytes(self, rel, limit=None, info=None, where=None):
        """File bytes, or None (reported as SCN-001) when unreadable or over the per-file or scan-wide budget."""
        limit = limit or MAX_FILE_BYTES
        info = self.files[rel] if info is None else info
        size = self.size(rel, info)
        if size > limit:
            self.skip(rel, "{:.1f} MB is over the {} MB per-file limit; not read".format(size / 1048576.0, limit // 1048576),
                      where)
            return None
        if STATE.bytes_read + size > MAX_TOTAL_BYTES:
            self.skip(rel, "scan-wide read budget used up; not read", where)
            return None
        try:
            if self.kind == "zip":
                with self.archive.open(info) as handle:
                    raw = handle.read(limit + 1)
            else:
                with self.open_file(rel) as handle:
                    raw = handle.read(limit + 1)
        except ZIP_ERRORS as exc:
            self.skip(rel, "could not be read ({}); not reviewed".format(exc.__class__.__name__), where)
            return None
        if len(raw) > limit:
            self.skip(rel, "larger than its recorded size and over the per-file limit; not read", where)
            return None
        STATE.bytes_read += len(raw)
        STATE.digests[where or self.display(rel)] = hashlib.sha256(raw).hexdigest()
        return raw

    def read_text(self, rel, info=None, where=None):
        """Decoded text, or None (SCN-001) when unreadable or binary (NUL bytes without a UTF-16 byte-order mark)."""
        raw = self.read_bytes(rel, info=info, where=where)
        if raw is None:
            return None
        if b"\x00" in raw and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            self.skip(rel, "binary or undecodable: contains NUL bytes without a UTF-16 byte-order mark; not reviewed",
                      where)
            return None
        return decode_bytes(raw)

    def chunks(self, rel, limit=None):
        """Stream a (possibly large) member in 1 MB chunks, charged to the scan-wide read budget."""
        limit = limit or MAX_STREAMED_XML_BYTES
        total, digest = 0, hashlib.sha256()
        if self.kind == "zip":
            handle = self.archive.open(self.files[rel])
        else:
            handle = self.open_file(rel)
        with handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    STATE.digests[self.display(rel)] = digest.hexdigest()  # only a file read to its end
                    return
                digest.update(chunk)
                total += len(chunk)
                STATE.bytes_read += len(chunk)
                if total > limit:
                    raise ValueError("over the {} MB streaming limit".format(limit // 1048576))
                if STATE.bytes_read > MAX_TOTAL_BYTES:
                    raise ValueError("scan-wide read budget used up")
                yield chunk

    def open_file(self, rel):
        """A folder file, opened only when it is still the regular file inside the folder that the walk listed."""
        handle = open_contained(self.base, rel)
        if handle is None:
            raise OSError("no longer a regular file inside the scanned folder")
        record_input(handle)
        return handle

    def close(self):
        if self.archive is not None:
            self.archive.close()
        if self.handle is not None:
            self.handle.close()


def zip_tree(path, label, opened=None):
    """The tree of one archive; 'opened' is a checked handle to it, which the tree then owns and closes."""
    try:
        archive = open_zip(path, opened)
    except ZIP_ERRORS as exc:
        if opened is not None:
            opened.close()
        STATE.skip(label, "cannot open as a zip file ({}: {}); not reviewed".format(exc.__class__.__name__, str(exc)[:80]))
        return None
    tree = Tree(label, "zip", archive=archive)
    tree.handle = opened
    for info in archive.infolist():
        name = info.filename.replace("\\", "/").lstrip("/")
        if info.is_dir() or not name:
            if name:
                tree.dirs.add(name.rstrip("/").lower())
            continue
        if any(part in ("", ".", "..") for part in name.split("/")) or RE_NAME_UNSAFE.search(name):
            tree.rejected.append(info.filename)  # reported by report_tree_gaps; only checked for credentials
            tree.rejected_info.append(info)
            continue
        tree.add(name, info)
    return tree


# Copilot Studio never writes control characters in file names; names with them could inject lines into output.
RE_NAME_UNSAFE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def is_agent_archive(tree):
    # Entries refused for unsafe names count too: the archive is then reviewed (SCN-001) and checked for credentials.
    rejected = [name.replace("\\", "/").lstrip("/") for name in tree.rejected]
    for rel in list(tree.files) + rejected:
        low = rel.lower()
        if low.endswith(".mcs.yml") or re.search(r"(?:^|/)(?:bots|botcomponents)/", low):
            return True
    return False


def nested_archives(tree):
    """The .zip members of an archive (also under rejected names): never opened, but they may hold an agent package."""
    rejected = [name.replace("\\", "/").lstrip("/") for name in tree.rejected]
    return [rel for rel in list(tree.files) + rejected if rel.lower().endswith(".zip")]


def report_nested_archives(label, tree):
    """SCN-001 for an archive that holds no agent files but holds archives, which are not opened."""
    nested = nested_archives(tree)
    if nested:
        STATE.skip(label, "holds no agent files, but {} archive(s) inside it were not opened (they may hold an agent "
                          "package): {}. Extract and review them separately.".format(len(nested), examples(one_line(n) for n in nested)))
    return bool(nested)


def examples(names, limit=5):
    names = sorted(set(names))
    return ", ".join("'{}'".format(n) for n in names[:limit]) + (" and {} more".format(len(names) - limit)
                                                                    if len(names) > limit else "")


def report_tree_gaps(tree):
    """SCN-001 for entries of a reviewed tree that were not read, or not read in full."""
    where = tree.label or "(folder)"
    if tree.rejected:
        for name in tree.rejected:
            parts = name.replace("\\", "/").lstrip("/").split("/")
            safe = next((i for i, part in enumerate(parts) if part in ("", ".", "..") or RE_NAME_UNSAFE.search(part)),
                        len(parts) - 1)
            tree.unreadable.add("/".join(parts[:safe]) + "/")  # the entry could belong to any component below
        STATE.skip(where, "{} member name(s) contain empty, '.' or '..' path segments or control characters and were not "
                          "reviewed (only checked for credentials): {}".format(
                              len(tree.rejected), examples(one_line(n) for n in tree.rejected)))
    if tree.duplicates:
        for rel, _info in tree.duplicates:
            tree.unreadable.add(tree.find(rel) or rel)
        STATE.skip(where, "{} entr{} repeat the path of an earlier entry (ignoring letter case): {}. Only the first copy "
                          "was reviewed in full; the other copies were checked for credentials only.".format(
                              len(tree.duplicates), "y" if len(tree.duplicates) == 1 else "ies",
                              examples(rel for rel, _info in tree.duplicates)))
    if tree.kind == "zip":
        nested = [rel for rel in tree.files if rel.lower().endswith(".zip")]
        if nested:
            STATE.skip(where, "{} archive(s) inside this archive were not opened: {}. Extract and review them "
                              "separately.".format(len(nested), examples(nested)))


def is_linked_dir(path):
    """Symbolic links and, on Windows, junctions and other reparse points; the walk never enters them."""
    try:
        info = os.lstat(path)
    except OSError:
        return True
    if stat.S_ISLNK(info.st_mode):
        return True
    return bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def is_link_root(path):
    """A symbolic link or junction (exact reparse tags, so cloud placeholder files and folders are not refused)."""
    try:
        info = os.lstat(long_path(path))
    except OSError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    tag = getattr(info, "st_reparse_tag", 0)
    return tag in (0xA0000003, 0xA000000C)  # IO_REPARSE_TAG_MOUNT_POINT (junction), IO_REPARSE_TAG_SYMLINK


def record_agent_files(tree, found, orphans):
    """Remember every file in an agent's folder (also those too large to read or never opened) as scan input."""
    roots = {agent.root for agent in found} | {comp.file.rsplit("/", 1)[0] + "/" for comp in orphans if "/" in comp.file}
    for rel, ident in tree.ids.items():
        prefix, inside = "", "" in roots
        for part in rel.split("/")[:-1]:
            if inside:
                break
            prefix += part + "/"
            inside = prefix in roots
        if inside:
            STATE.inputs.add(ident)


def record_input(handle):
    """Remember a file the scan reads (device, inode), so a report is never written over it."""
    info = os.fstat(handle.fileno())
    STATE.inputs.add((info.st_dev, info.st_ino))


def folder_trees(base):
    """The folder as one tree, plus one tree per .zip inside it that contains Copilot Studio content."""
    tree = Tree("", "folder", base=base)
    zips = []
    visited = set()

    walk_root = long_path(base, force=True)

    def onerror(error):
        rel = rel_of(getattr(error, "filename", None) or walk_root)
        tree.unreadable.add(rel.rstrip("/") + "/")
        STATE.skip(rel, "folder could not be listed ({}); not reviewed".format(error.__class__.__name__))

    def rel_of(path):
        try:
            return os.path.relpath(path, walk_root).replace(os.sep, "/")
        except ValueError:
            return path

    budget = [MAX_BUILD_ENTRIES]
    for dirpath, dirnames, filenames in os.walk(walk_root, onerror=onerror):
        try:
            here = os.stat(dirpath)
            key = (here.st_dev, here.st_ino)
        except OSError:
            key = None
        if key is not None and key[1] and key in visited:
            dirnames[:] = []
            continue
        visited.add(key)
        kept = []
        for d in sorted(dirnames):
            if RE_NAME_UNSAFE.search(d):
                rel = rel_of(os.path.join(dirpath, d))
                tree.unreadable.add(rel + "/")
                STATE.skip(one_line(rel), "folder name contains control characters; its content was not read")
                continue
            # Build and tool folders are skipped, except a child agent that happens to have such a name (agents/obj/).
            # A build folder that holds agent files or agent archives is reported: what it holds was not reviewed.
            if d in SKIP_DIRS and os.path.basename(dirpath).lower() != "agents":
                if d in BUILD_DIRS:
                    report_build_folder(base, os.path.join(dirpath, d), rel_of, budget)
                continue
            if d.lower().endswith(".zip!"):
                rel = rel_of(os.path.join(dirpath, d))
                tree.unreadable.add(rel + "/")
                STATE.skip(rel, "folder name ends with '.zip!', which reports use to name archive entries, so it could be "
                                "mistaken for an archive; its content was not read")
                continue
            if is_linked_dir(os.path.join(dirpath, d)):
                rel = rel_of(os.path.join(dirpath, d))
                tree.unreadable.add(rel + "/")
                STATE.skip(rel, "linked folder (symbolic link or junction), or a folder that could not be inspected; "
                                "not followed, so its content was not reviewed")
                continue
            kept.append(d)
            tree.dirs.add(rel_of(os.path.join(dirpath, d)).lower())
        dirnames[:] = kept
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = rel_of(full)
            if RE_NAME_UNSAFE.search(name):
                tree.unreadable.add(rel)
                STATE.skip(one_line(rel), "file name contains control characters; not read")
                continue
            try:
                info = os.lstat(full)
            except OSError as exc:
                tree.skip(rel, "could not be inspected ({}); not reviewed".format(exc.__class__.__name__))
                continue
            if not stat.S_ISREG(info.st_mode):
                # Links, devices and pipes are never opened.
                kind = "symbolic link" if stat.S_ISLNK(info.st_mode) else "not a regular file"
                tree.skip(rel, "{}; not followed or read, so its content was not reviewed".format(kind))
                continue
            if name.lower().endswith(".zip"):
                zips.append((full, rel))
            else:
                tree.add(rel, info.st_size)
                tree.ids[rel] = (info.st_dev, info.st_ino)
    trees, kept_entries = [tree], 0
    for full, rel in zips:
        handle = open_contained(base, rel)  # the archive the walk listed, not a link swapped in since
        if handle is None:
            tree.skip(rel, "no longer a regular file inside the scanned folder; not reviewed")
            continue
        record_input(handle)
        sub = zip_tree(full, rel, handle)
        if sub is None:
            continue
        if not is_agent_archive(sub):
            report_nested_archives(rel, sub)  # not reviewed or kept open: only reported
            sub.close()
            continue
        entries = len(sub.archive.infolist())
        if len(trees) > MAX_OPEN_ARCHIVES or kept_entries + entries > MAX_OPEN_ARCHIVE_ENTRIES:
            sub.close()  # one archive at a time is read; the ones kept stay within the scan-wide budget
            STATE.skip(rel, "not reviewed: the scan already holds as many archives ({}) or archive members ({:,}) as "
                            "one scan keeps; scan this archive on its own".format(MAX_OPEN_ARCHIVES, MAX_OPEN_ARCHIVE_ENTRIES))
            continue
        kept_entries += entries
        trees.append(sub)
    return trees


# =============================================================================
# Agent model
# =============================================================================

class Component:
    __slots__ = ("schema", "kind", "ctype", "name", "description", "active", "data", "file", "text", "folder", "stem",
                 "meta_file", "meta", "meta_text", "owner", "_lines")

    def __init__(self, schema, kind, ctype, name, description, active, data, file, text, folder="", stem="", meta_file=None,
                 owner=""):
        self.schema, self.kind, self.ctype, self.name = schema, kind, ctype, name
        self.description, self.active, self.data, self.file, self.text = description, active, data, file, text
        self.folder, self.stem = folder, stem
        self.meta_file = meta_file  # display path of botcomponent.xml / .yml (solution formats)
        self.meta = self.meta_text = None  # that file parsed (root unwrapped) and as text: checked for credentials too
        self.owner = owner  # child agent whose orchestrator uses this component ('' = the agent itself)
        self._lines = None

    def line_of(self, *needles):
        """1-based line of the first line containing a needle (tried in order), or None."""
        if not self.text:
            return None
        if self._lines is None:
            self._lines = self.text.splitlines()
        for needle in needles:
            if not needle:
                continue
            for number, line in enumerate(self._lines, 1):
                if needle in line:
                    return number
        return None

    def line_of_id(self, node_id):
        """1-based line of the node whose 'id' is exactly node_id (substring matches would confuse h1 with h10)."""
        if not self.text or not node_id:
            return None
        if self._lines is None:
            self._lines = self.text.splitlines()
        wanted = ("id: " + node_id, "- id: " + node_id)
        for number, line in enumerate(self._lines, 1):
            stripped = line.strip().strip("'\"")
            if stripped in wanted or stripped.rstrip("'\"") in wanted:
                return number
        return None

    @property
    def trigger(self):
        return mapping(mapping(self.data).get("beginDialog"))

    @property
    def trigger_kind(self):
        return s(self.trigger.get("kind"))

    @property
    def is_template(self):
        if self.kind != "AdaptiveDialog":
            return False  # tools and child agents named 'Search' or 'Greeting' still need routing descriptions
        tail = (self.schema.rsplit(".", 1)[-1] if self.schema else self.stem).lower()
        tail = re.sub(r"[^a-z0-9]", "", tail.split(".")[-1])
        return tail in TEMPLATE_TOPICS


class Inventory:
    """Flows and connection references available to an agent (from its solution or its clone folder)."""

    def __init__(self):
        self.flows = set()  # lower-case GUIDs
        self.flow_names = {}
        self.has_flows = False  # True when the input is complete enough to say a flow is missing
        self.connection_refs = {}  # logical name (lower) -> connector id
        self.has_connection_refs = False
        self.solution = None  # {"name", "version", "managed"}


class Agent:
    def __init__(self, fmt, tree, where):
        self.format = fmt
        self.tree = tree
        self.where = where  # display path of the settings / bot file
        self.schema = ""
        self.name = ""
        self.auth_mode = "Unspecified"
        self.auth_trigger = ""
        self.access_policy = ""
        self.config = {}
        self.generative = False
        self.gpt = None
        self.description = None  # None when the format has no description field
        self.components = []
        self.by_schema = {}
        self.inventory = Inventory()
        self.language = ""
        self.text = ""  # settings / bot definition text, for line numbers
        self.root = ""  # folder prefix of the agent (or its solution) inside the tree
        self.suffix = ""  # set when two reviewed agents share a name
        self.config_where = where  # where the configuration (AI settings, orchestration) is stored
        self.config_text = ""
        self.sources = []  # (display path, parsed content, text, is YAML) of the agent's own files, for credentials
        self.check_errors = False  # a check stopped on a component, so rules that prove an absence are unsafe
        self.schema_clashes = []  # (first component, later component) that share a schema name
        self.duplicate_of = None  # the reviewed agent, when this is a package of an agent that was found unpacked
        self.aliases = None  # (component count, alias index) for resolve()

    @property
    def incomplete(self):
        """True when a file or folder of the agent (or its solution) could not be read or parsed, or a check stopped."""
        return self.check_errors or bool(self.tree.unreadable_under(self.root))

    @staticmethod
    def _line(text, needles):
        lines = (text or "").splitlines()
        for needle in needles:
            for number, line in enumerate(lines, 1):
                if needle.lower() in line.lower():
                    return number
        return None

    def line_of(self, *needles):
        return self._line(self.text, needles)

    def config_line(self, *needles):
        return self._line(self.config_text, needles)

    def add(self, comp):
        self.components.append(comp)
        if comp.schema:
            first = self.by_schema.setdefault(comp.schema.lower(), comp)
            if first is not comp:
                self.schema_clashes.append((first, comp))

    def of_kind(self, *kinds):
        return [c for c in self.components if c.kind in kinds]

    @property
    def label(self):
        return (self.name or self.schema or self.where) + self.suffix


def enum_name(value, codes):
    """A numeric code or a name (any letter case) as its canonical name; other values unchanged."""
    text = s(value).strip()
    if text in codes:
        return codes[text]
    return next((name for name in codes.values() if name.lower() == text.lower()), text)


def strict_json(text):
    """json.loads that refuses a repeated key: a plain dict would keep only the last value and hide the others."""
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError("duplicate key '{}'".format(one_line(key)[:40]))
            out[key] = value
        return out
    return json.loads(text, object_pairs_hook=pairs)


def normalize_settings(agent, auth_mode, auth_trigger, access_policy, config):
    agent.auth_mode = enum_name(auth_mode, AUTH_MODES) or "Unspecified"
    if agent.auth_mode not in ("None", "Integrated", "CustomAzureActiveDirectory", "GenericOAuth2"):
        STATE.skip(agent.where, "the authentication mode is {}, so who can use the agent (SEC-001, SEC-002, SEC-008) "
                                "could not be judged".format("not set" if not s(auth_mode).strip() else
                                                             "not a known value"))
    agent.auth_trigger = enum_name(auth_trigger, AUTH_TRIGGERS)
    if agent.auth_mode in ("CustomAzureActiveDirectory", "GenericOAuth2") and agent.auth_trigger not in ("Always", "AsNeeded"):
        STATE.skip(agent.where, "authentication is manual but whether users must sign in (authenticationTrigger) is {}, "
                                "so optional sign-in (SEC-011) could not be judged".format(
                                    "not set" if not s(auth_trigger).strip() else "not a known value"))
    agent.access_policy = enum_name(access_policy, ACCESS_POLICIES)
    agent.config = mapping(config)
    settings = mapping(agent.config.get("settings"))
    recognizer = s(dig(agent.config, "recognizer", "kind") or dig(agent.config, "recognizer", "$kind"))
    agent.generative = truthy(ci_get(settings, "GenerativeActionsEnabled")) or recognizer == "GenerativeAIRecognizer"


def too_deep(node):
    """True when content sits deeper than the walks below go (iter_dicts / iter_strings stop at MAX_WALK_DEPTH)."""
    stack = [(node, 0)]
    while stack:
        item, depth = stack.pop()
        children = list(item.values()) if isinstance(item, dict) else item if isinstance(item, list) else None
        if not children:
            continue
        if depth >= MAX_WALK_DEPTH:
            return True
        stack.extend((child, depth + 1) for child in children if isinstance(child, (dict, list)))
    return False


DEEP_REASON = "nested more than {} levels deep, so it was not reviewed (only checked for credentials)".format(MAX_WALK_DEPTH)


def load_data(tree, rel):
    """YAML component content; None (reported as SCN-001) when it is empty, not a mapping or cannot be parsed."""
    text = tree.read_text(rel)
    if text is None:
        return None, None
    if not text.strip():
        tree.skip(rel, "file is empty; not reviewed")
        return None, text
    try:
        data = load_yaml(text)
    except (UnsupportedYaml, RecursionError) as exc:
        tree.skip(rel, "YAML could not be read ({}); not reviewed".format(str(exc)[:120]))
        tree.unmodelled.append((rel, text))
        return None, text
    if data is None:
        return None, text  # only comments: clones describe uploaded files this way (# Name: ... / # description)
    if not isinstance(data, dict):
        tree.unmodelled.append((rel, text))
        tree.skip(rel, "YAML is a {} where a mapping ('key: value' entries) was expected; not reviewed".format(
            "list" if isinstance(data, list) else "single value"))
        return None, text
    if too_deep(data):
        tree.skip(rel, DEEP_REASON)
        tree.unmodelled.append((rel, text))
        return None, text
    return data, text


def load_meta(tree, rel):
    """botcomponent.xml / botcomponent.yml / bot.xml / bot.yml as a flat dict (root element unwrapped)."""
    return load_meta_text(tree, rel)[0]


def load_meta_text(tree, rel):
    """(load_meta result, the file's text): (None, ...) when it cannot be read or parsed."""
    text = None
    try:
        if rel.lower().endswith(".xml"):
            raw = tree.read_bytes(rel)
            if raw is None:
                return None, None
            text = decode_bytes(raw)
            doc = xml_to_dict(raw)
        else:
            text = tree.read_text(rel)
            if text is None:
                return None, None
            doc = load_yaml(text)
    except (UnsupportedYaml, XmlRefused, xml.parsers.expat.ExpatError, RecursionError) as exc:
        tree.skip(rel, "could not be parsed ({}); not reviewed".format(str(exc)[:120]))
        tree.unmodelled.append((rel, text))  # still checked for credentials
        return None, text
    if isinstance(doc, dict) and len(doc) == 1 and isinstance(next(iter(doc.values())), dict):
        doc = next(iter(doc.values()))
    if not isinstance(doc, dict) or not doc:
        tree.skip(rel, "has no 'key: value' content (empty, a single value or a list); not reviewed")
        tree.unmodelled.append((rel, text))
        return None, text
    if too_deep(doc):
        tree.skip(rel, DEEP_REASON)
        tree.unmodelled.append((rel, text))
        return None, text
    return doc, text


def meta_schema(meta):
    return s(meta.get("@schemaname") or meta.get("schemaname"))


def parent_schema(meta):
    parent = meta.get("parentbotid")
    if isinstance(parent, dict):
        return s(parent.get("schemaname") or parent.get("@schemaname"))
    return s(parent)


SOLUTION_HEADS = {"solution.xml", "other", "solutions", "workflows", "modernflows", "connectionreferences",
                  "customizations.xml", "botcomponents"}


class SolutionFiles:
    """Solution-level facts for agents found under one solution root (unpacked or packaged)."""

    def __init__(self, tree, root):
        self.tree, self.root = tree, root
        self.inventory = Inventory()
        self._load()

    def rels(self):
        """The files below the root that solution checks read (their first folder or name below the root is one of
        SOLUTION_HEADS), in scan order. Indexed once per tree, so many solution roots stay linear."""
        index = getattr(self.tree, "solution_index", None)
        if index is None:
            index = self.tree.solution_index = collections.defaultdict(list)
            for rel in self.tree.files:
                start = 0
                while True:
                    end = rel.find("/", start)
                    if rel[start:None if end < 0 else end].lower() in SOLUTION_HEADS:
                        index[rel[:start]].append(rel)
                    if end < 0:
                        break
                    start = end + 1
        return index.get(self.root, [])

    def _load(self):
        inv = self.inventory
        rels = self.rels()
        manifest = None
        for rel in rels:
            tail = rel[len(self.root):].lower()
            if tail in ("solution.xml", "other/solution.xml") or re.match(r"^solutions/[^/]+/solution\.yml$", tail):
                manifest = rel
                break
        if manifest:
            meta = load_meta(self.tree, manifest)
            if meta is not None:
                manifest_info = mapping(meta.get("SolutionManifest")) or meta
                inv.solution = {"name": s(manifest_info.get("UniqueName") or manifest_info.get("uniquename")),
                                "version": s(manifest_info.get("Version") or manifest_info.get("version")),
                                "managed": s(manifest_info.get("Managed") or manifest_info.get("ismanaged"))}
            inv.has_flows = inv.has_connection_refs = True
        reference_gap = False
        for rel in rels:
            tail = rel[len(self.root):]
            first = tail.split("/", 1)[0].lower()
            if first in ("workflows", "modernflows"):
                for guid in RE_GUID.findall(tail):
                    inv.flows.add(guid.lower())
                if is_text_member(rel):
                    self.tree.unmodelled.append((rel, None))  # flow definitions: checked for credentials only
            elif first == "connectionreferences" and tail.lower().endswith(".yml"):
                meta = load_meta(self.tree, rel)
                logical = s(meta.get("@connectionreferencelogicalname") or meta.get("connectionreferencelogicalname")) \
                    if meta else ""
                if logical:
                    inv.connection_refs[logical.lower()] = s(meta.get("connectorid"))
                else:
                    reference_gap = True
                    if meta is not None:
                        self.tree.skip(rel, "has no connection reference logical name; not reviewed")
            elif tail.lower() in ("customizations.xml", "other/customizations.xml"):
                self._customizations(rel)
        if reference_gap:  # a reference that could not be read may be the one a tool uses: REF-005 cannot be judged
            inv.has_connection_refs = False

    def _customizations(self, rel):
        inv = self.inventory
        current = {"cr": None, "text": None}
        parser = new_expat()

        def start(tag, attrs):
            name = local_name(tag)
            if name == "Workflow":
                guid = RE_GUID.search(attrs.get("WorkflowId", ""))
                if guid:
                    inv.flows.add(guid.group(0).lower())
                    inv.flow_names[guid.group(0).lower()] = attrs.get("Name", "")
            elif name == "connectionreference":
                logical = attrs.get("connectionreferencelogicalname", "")
                current["cr"] = logical
                if logical:
                    inv.connection_refs.setdefault(logical.lower(), "")
            if len(inv.flows) + len(inv.connection_refs) > MAX_INVENTORY_RECORDS:  # bound the memory kept
                raise ValueError("more than {} flows and connection references".format(MAX_INVENTORY_RECORDS))
            elif name == "connectorid" and current["cr"]:
                current["text"], current["length"] = [], 0

        def end(tag):
            name = local_name(tag)
            if name == "connectorid" and current["text"] is not None and current["cr"]:
                inv.connection_refs[current["cr"].lower()] = "".join(current["text"]).strip()
                current["text"] = None
            elif name == "connectionreference":
                current["cr"] = None

        def data(text):
            if current["text"] is not None:
                current["text"].append(text)
                current["length"] += len(text)
                if current["length"] > 4096:  # a connector ID is short: bound the memory
                    raise ValueError("a connectorid value is longer than 4096 characters")

        parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, data
        lines = StreamCredentials()  # the credential check of this file, in the same single read
        self.tree.streamed[rel] = lines.hits
        self.tree.streamed_bodies[rel] = lines.bodies
        parse_error = None
        try:
            try:
                for chunk in self.tree.chunks(rel):
                    lines.feed(chunk)  # continues after a parse error: the rest still gets the credential check
                    if parse_error is None:
                        try:
                            parser.Parse(chunk, False)
                        except (ValueError, xml.parsers.expat.ExpatError) as exc:
                            parse_error = exc
                if parse_error is None:
                    parser.Parse(b"", True)
            finally:
                lines.close()
            if parse_error is not None:
                raise parse_error
        except (ValueError, OSError, xml.parsers.expat.ExpatError) + ZIP_ERRORS as exc:
            self.tree.skip(rel, "flows and connection references could not be listed ({}); flow and "
                                               "connection reference checks were skipped".format(str(exc)[:100]))
            inv.has_flows = inv.has_connection_refs = False
        if lines.truncated:  # values past the limit are neither listed nor recorded for masking: fail closed
            STATE.unmasked = True
            STATE.skip(self.tree.display(rel), "holds more than {:,} distinct credential values; only the first {:,} "
                                               "are listed".format(lines.MAX_HITS, lines.MAX_HITS))
        if lines.body_overflow:
            STATE.unmasked = True
            STATE.skip(self.tree.display(rel), "holds more than {} MB of private key text, more than the scan keeps for "
                                               "masking".format(lines.MAX_BODY_CHARS // 1048576))


MAX_INVENTORY_RECORDS = 100000  # flows and connection references kept from one customizations.xml


class StreamCredentials:
    """text_credentials over a file read in chunks, line by line, with bounded memory (very long lines are scanned in
    overlapping pieces, so a value up to 256 characters across a piece boundary is still found)."""

    MAX_LINE = 1 << 20
    MAX_HITS = 10000
    MAX_BODY_CHARS = 1 << 20  # private key body text kept for masking; past it the report hides every text field

    def __init__(self):
        self.hits, self.decoder, self.pending, self.number = [], None, "", 0
        self.seen, self.state, self.truncated = set(), {}, False
        self.bodies, self.block, self.body_chars = [], None, 0  # body lines of complete private key blocks
        self.body_overflow = False

    def feed(self, chunk):
        if self.decoder is None:
            encoding = "utf-16" if chunk[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
            self.decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
        self._lines(self.decoder.decode(chunk))

    def close(self):
        if self.decoder is not None:
            self._lines(self.decoder.decode(b"", final=True))
        if self.pending:
            self._scan(self.pending, self.number + 1)
            self.pending = ""

    def _lines(self, text):
        parts = (self.pending + text).split("\n")
        self.pending = parts.pop()
        for line in parts:
            self._scan(line, self.number + 1)
            self.number += 1
        if len(self.pending) > self.MAX_LINE:
            self._scan(self.pending, self.number + 1)
            self.pending = self.pending[-300:]

    def _scan(self, line, number):
        self._key_body(line)
        for hit_line, label, value in line_credentials(line.rstrip("\r"), number, self.state):
            if value in self.seen:  # the report lists each value once: repeats do not use up the limit
                continue
            if len(self.hits) >= self.MAX_HITS:
                self.truncated = True
                continue
            self.seen.add(value)
            self.hits.append((hit_line, label, value))

    def _key_body(self, line):
        """
        Collect the body parts of complete private key blocks, as private_key_lines does for text in memory: from the
        last BEGIN before each END, including parts on the BEGIN and END lines themselves, and keys written on one line
        with escaped line breaks. One forward pass over the line (positions, no re-slicing), so the work is linear.
        """
        pos = 0
        while pos < len(line):
            end = RE_PEM_END.search(line, pos)
            stop = end.start() if end is not None else len(line)
            last = None
            for last in RE_PEM_BEGIN.finditer(line, pos, stop):
                pass
            if last is not None:  # a (later) BEGIN starts the block
                self.block = []
                self._add(line[last.end():stop])
            elif self.block is not None:
                self._add(line[pos:stop])
            if end is None:
                return
            if self.block is not None:
                self.bodies.extend(self.block)
                self.block = None
            pos = end.end()

    def _add(self, text):
        for part in re.split(r"\\r\\n|\\n", text) if "\\" in text else (text,):  # escaped line breaks
            for body in key_bodies(part):
                self.body_chars += len(body)
                if self.body_chars > self.MAX_BODY_CHARS:
                    self.body_overflow, self.block = True, None  # cannot record every body line: fail closed
                    return
                self.block.append(body)


AGENT_FILE_NAMES = {"settings.mcs.yml", "agent.mcs.yml", "bot.xml", "bot.yml", "botcomponent.xml", "botcomponent.yml"}


def report_build_folder(base, folder, rel_of, budget):
    """
    SCN-001 when a skipped build folder holds agent files (clone settings, agent or component definitions) or an archive
    that holds an agent (checked as the walk checks archives), or when it is too large to search within the scan's
    budget of build folder entries. Links are never followed; tool folders inside it are not searched.
    """
    rel = rel_of(folder)
    if is_linked_dir(folder):
        return
    found, zips, unlisted = [], [], []

    def onerror(error):
        unlisted.append(error)

    for dirpath, dirnames, filenames in os.walk(long_path(folder, force=True), onerror=onerror):
        budget[0] -= len(dirnames) + len(filenames)
        if budget[0] < 0 and (dirnames or filenames):
            STATE.skip(rel, "build or tool folder, not scanned, and too large to search for agent files (more than {:,} "
                            "entries); scan it on its own if it holds an agent".format(MAX_BUILD_ENTRIES))
            return
        if any(RE_NAME_UNSAFE.search(name) for name in dirnames + filenames):
            found.append("a name with control characters")  # never entered, opened or printed, as in the walk
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not RE_NAME_UNSAFE.search(d)
                       and not is_linked_dir(os.path.join(dirpath, d))]
        for name in filenames:
            if RE_NAME_UNSAFE.search(name):
                continue
            if name.lower() in AGENT_FILE_NAMES:
                found.append(name)
            elif name.lower().endswith(".zip"):
                zips.append(os.path.join(dirpath, name))
    for full in zips:
        if len(found) >= 3:
            break
        handle = open_contained(base, rel_of(full))
        if handle is None:
            continue  # not a regular file (any more): never opened
        record_input(handle)
        sub = zip_tree(full, rel_of(full), handle)
        if sub is not None:
            if is_agent_archive(sub) or nested_archives(sub):
                found.append(os.path.basename(full))
            sub.close()
    if unlisted:
        found.append("a folder that could not be listed")
    if found:
        STATE.skip(rel, "build or tool folder, not scanned, but it holds agent files, agent archives or archives that "
                        "hold archives ({}); scan it on its own if it is part of the review".format(examples(found)))


def is_text_member(rel):
    name = rel.rsplit("/", 1)[-1].lower()
    return name == "data" or name.endswith((".yml", ".yaml", ".json", ".xml", ".txt", ".md"))


# Component types whose behavior lives in 'data'. Translations (10) and uploaded files (14) are exported without one.
BODY_REQUIRED = {"0", "1", "2", "3", "4", "5", "9", "11", "12", "13", "15", "16", "17", "18"}


def is_upload_stub(parts):
    """A clone's uploaded-file entry: knowledge/files/<Name>.mcs.yml (also in a child agent folder)."""
    return len(parts) >= 3 and [p.lower() for p in parts[-3:-1]] == ["knowledge", "files"]


def solution_component(tree, folder, rels, meta_rel):
    """(Component, metadata) for one botcomponents/<folder>, or None when its metadata cannot be read."""
    meta, meta_text = load_meta_text(tree, meta_rel)
    if meta is None:
        return None
    schema = meta_schema(meta) or folder
    data_rel = next((r for r in rels if r.rsplit("/", 1)[-1] == "data"), None)
    data, text = load_data(tree, data_rel) if data_rel else (None, None)
    ctype = s(meta.get("componenttype"))
    if data_rel is None and ctype in BODY_REQUIRED:
        tree.skip(meta_rel, "component of type {} ({}) has no data file, so its content was not reviewed".format(
            ctype, COMPONENT_TYPES.get(ctype, "unknown")))
    elif data is None and text is not None and text.strip() and is_comment_only(text) and ctype in BODY_REQUIRED:
        # The component keeps this text, and its comments get the credential check like any comment-only body.
        tree.skip(data_rel, "has only comments, so the component of type {} ({}) was not reviewed".format(
            ctype, COMPONENT_TYPES.get(ctype, "unknown")))
    kind = s(mapping(data).get("kind")) or COMPONENT_TYPES.get(ctype, "")
    if ctype == "10":
        kind = "Translation"  # a localized copy of a topic, not a separate topic
    state = s(meta.get("statecode"))
    comp = Component(schema, kind, ctype, s(meta.get("name")), s(meta.get("description")), state in ("", "0"),
                     data, tree.display(data_rel or meta_rel), text, stem=schema.rsplit(".", 1)[-1],
                     meta_file=tree.display(meta_rel))
    comp.meta, comp.meta_text = meta, meta_text
    return comp, meta


def solution_agents(tree, root, bot_rels):
    """Agents of one solution root, with their components (solution XML, solution YAML or package layout)."""
    files = SolutionFiles(tree, root)
    fmt = "solution-zip" if tree.kind == "zip" else (
        "solution-yaml" if any(r.lower().endswith(".yml") for r in bot_rels) else "solution-xml")
    agents = {}
    for rel in sorted(bot_rels):
        try:
            meta = load_meta(tree, rel)
            config_rel = tree.find(rel.rsplit("/", 1)[0] + "/configuration.json")
            if meta is None:
                if config_rel:
                    tree.unmodelled.append((config_rel, None))
                continue
            agent = Agent(fmt, tree, tree.display(rel))
            agent.root = root
            agent.schema = meta_schema(meta) or rel.split("/")[-2]
            if agent.schema.lower() in agents:
                tree.skip(rel, "declares the same agent schema name '{}' as {}; not reviewed separately".format(
                    agent.schema, agents[agent.schema.lower()].where))
                tree.unmodelled.append((rel, None))
                if config_rel:
                    tree.unmodelled.append((config_rel, None))
                continue
            agent.name = s(meta.get("name")) or agent.schema
            agent.language = s(meta.get("language"))
            raw = tree.read_bytes(rel)  # for line numbers; bot.xml may legitimately be UTF-16
            agent.text = decode_bytes(raw) if raw is not None else ""
            agent.sources.append((agent.where, meta, agent.text, rel.lower().endswith(".yml")))
            config = {}
            if not config_rel:
                tree.skip(rel, "the agent has no configuration.json next to it, so its settings (orchestration, AI "
                               "settings, channels) were not reviewed")
            if config_rel:
                raw = tree.read_text(config_rel)
                if raw is not None:
                    agent.config_where, agent.config_text = tree.display(config_rel), raw
                    try:
                        config = strict_json(raw)
                    except (ValueError, RecursionError) as exc:
                        tree.skip(config_rel, "invalid JSON ({}); agent settings were not reviewed".format(
                            str(exc)[:80]))
                        tree.unmodelled.append((config_rel, raw))
                        config = {}
                    if not isinstance(config, dict):
                        tree.skip(config_rel, "is not a JSON object; agent settings were not reviewed")
                        tree.unmodelled.append((config_rel, raw))
                        config = {}
                    elif too_deep(config):
                        tree.skip(config_rel, DEEP_REASON)
                        tree.unmodelled.append((config_rel, raw))
                        config = {}
                    agent.sources.append((agent.config_where, config, raw, False))
            normalize_settings(agent, meta.get("authenticationmode"), meta.get("authenticationtrigger"),
                               meta.get("accesscontrolpolicy"), config)
            agent.inventory = files.inventory
            agents[agent.schema.lower()] = agent
        except STRUCTURE_ERRORS as exc:
            tree.skip(rel, "agent definition could not be read ({}); not reviewed".format(exc.__class__.__name__))
    orphans = []
    comp_dirs = collections.OrderedDict()
    for rel in sorted(files.rels()):
        match = re.match(r"^(.*?)botcomponents/([^/]+)/([^/]+)$", rel[len(root):], re.I)
        if match and not match.group(1):
            comp_dirs.setdefault(match.group(2), []).append(rel)
    for folder, rels in comp_dirs.items():
        meta_rel = next((r for r in rels if r.lower().rsplit("/", 1)[-1] in ("botcomponent.xml", "botcomponent.yml")), None)
        if not meta_rel:
            tree.unreadable.update(rels)
            STATE.skip(tree.display(rels[0].rsplit("/", 1)[0]),
                       "component folder has no botcomponent.xml or botcomponent.yml, so its {} file(s) ({}) were not "
                       "reviewed (only checked for credentials)".format(len(rels), examples(r.rsplit("/", 1)[-1] for r in rels)))
            tree.unmodelled.extend((rel, None) for rel in rels if is_text_member(rel))
            continue
        try:
            comp = solution_component(tree, folder, rels, meta_rel)
        except STRUCTURE_ERRORS as exc:
            tree.skip(meta_rel, "component could not be read ({}); not reviewed".format(exc.__class__.__name__))
            comp = None
        if comp is None:
            tree.unmodelled.extend((rel, None) for rel in rels if rel != meta_rel and is_text_member(rel)
                                   and rel not in tree.unreadable)
            continue
        comp, meta = comp
        owner = agents.get(parent_schema(meta).lower())
        if owner is None:
            owner = next((a for key, a in agents.items() if comp.schema.lower().startswith(key + ".")), None)
        if owner is None:
            orphans.append(comp)
            continue
        owner.add(comp)
    for agent in agents.values():
        gpt_name = s(dig(agent.config, "gPTSettings", "defaultSchemaName")) or agent.schema + ".gpt.default"
        agent.gpt = agent.by_schema.get(gpt_name.lower()) or next(
            (c for c in agent.components if c.kind == "GptComponentMetadata"), None)
        if agent.gpt is not None:
            agent.description = agent.gpt.description
    return list(agents.values()), orphans


def comment_metadata(text):
    """Older clones keep the name and description in leading comments: '# Name: <name>' then '# <description>'."""
    meta, lines = {}, []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith("#"):
            break
        lines.append(stripped.lstrip("#").strip())
    if lines and re.match(r"(?i)^name\s*:", lines[0]):
        meta["componentName"] = lines[0].split(":", 1)[1].strip()
        if len(lines) > 1 and lines[1]:
            meta["description"] = re.sub(r"(?i)^description\s*:\s*", "", lines[1])
    return meta


def clone_files_by_root(tree, roots):
    """{root: sorted files} with each file under its deepest clone root (one pass over the files: linear)."""
    root_set, by_root = set(roots), collections.defaultdict(list)
    for rel in sorted(tree.files):
        parts = rel.split("/")
        for depth in range(len(parts) - 1, -1, -1):
            root = "/".join(parts[:depth]) + "/" if depth else ""
            if root in root_set:
                by_root[root].append(rel)
                break
    return by_root


def mcs_agents(tree, settings_rels):
    """Agents cloned with the Copilot Studio VS Code extension (one folder per agent, *.mcs.yml files)."""
    roots = sorted(rel.rsplit("/", 1)[0] + "/" if "/" in rel else "" for rel in settings_rels)
    by_root = clone_files_by_root(tree, roots)
    agents = []
    for root in roots:
        settings_rel = tree.find(root + "settings.mcs.yml")
        settings, settings_text = load_data(tree, settings_rel)
        agent = Agent("mcs", tree, tree.display(settings_rel))
        if settings is not None:  # unreadable settings are checked for credentials as unmodelled text
            agent.sources.append((agent.where, settings, settings_text, True))
        elif is_comment_only(settings_text):
            tree.skip(settings_rel, "has only comments, no settings; agent settings were not reviewed")
            tree.unmodelled.append((settings_rel, settings_text))
        settings = mapping(settings)
        agent.root = root
        agent.text = agent.config_text = settings_text or ""
        agent.schema = s(settings.get("schemaName")) or root.rstrip("/").rsplit("/", 1)[-1]
        agent.name = s(settings.get("displayName") or settings.get("name")) or agent.schema
        agent.language = s(settings.get("language"))
        normalize_settings(agent, settings.get("authenticationMode"), settings.get("authenticationTrigger"),
                           settings.get("accessControlPolicy"), settings.get("configuration"))
        inv = agent.inventory
        for rel in by_root.get(root, ()):
            tail = rel[len(root):]
            low = tail.lower()
            parts = tail.split("/")
            if parts[0].lower() == "workflows" and len(parts) > 1:
                if is_text_member(rel):
                    tree.unmodelled.append((rel, None))  # flow definitions are not reviewed, only checked for credentials
                inv.has_flows = True
                for guid in RE_GUID.findall(parts[1]):
                    inv.flows.add(guid.lower())
                    inv.flow_names.setdefault(guid.lower(), parts[1].rsplit("-", 5)[0])
                continue
            if not low.endswith(".mcs.yml") or low in ("settings.mcs.yml",):
                continue
            try:
                mcs_component(agent, tree, rel, tail, parts)
            except STRUCTURE_ERRORS as exc:
                tree.skip(rel, "component could not be read ({}); not reviewed".format(exc.__class__.__name__))
        if tree.has_dir(root + "workflows"):
            inv.has_flows = True  # an empty workflows/ folder means the clone has no flows: missing ones are reported
        if agent.generative and agent.gpt is None and not tree.find(root + "agent.mcs.yml"):
            tree.skip(root + "settings.mcs.yml", "the agent uses generative orchestration but agent.mcs.yml (its "
                                                 "instructions and capabilities) is missing, so they were not reviewed")
        agents.append(agent)
    return agents


# Clone folders whose files are components with a 'kind' (knowledge/files/ stubs and translations are handled apart).
KIND_REQUIRED_FOLDERS = {"topics", "actions", "knowledge", "variables", "agents", "entities", "trigger", "settings", "skills"}


def mcs_component(agent, tree, rel, tail, parts):
    """Read one *.mcs.yml file of a clone into the agent (or into its connection reference inventory)."""
    low = tail.lower()
    inv = agent.inventory
    data, text = load_data(tree, rel)
    if low == "connectionreferences.mcs.yml":
        if data is None:
            return  # SCN-001 reports it; a missing reference cannot be judged without this file
        agent.sources.append((tree.display(rel), data, text, True))  # checked for credentials like the settings
        inv.has_connection_refs = True
        for ref in as_list(data.get("connectionReferences")):
            ref = mapping(ref)
            logical = s(ref.get("connectionReferenceLogicalName"))
            if logical:
                inv.connection_refs[logical.lower()] = s(ref.get("connectorId"))
        return
    if data is None and text is None:
        return
    if data is None and is_comment_only(text) and not is_upload_stub(parts):
        tree.skip(rel, "has only comments, so the component was not reviewed (only uploaded-file entries under "
                       "knowledge/files/ are written that way)")
        tree.unmodelled.append((rel, text))
        return
    meta = mapping(mapping(data).get("mcs.metadata"))
    if not meta and text:
        meta = comment_metadata(text)
    kind = s(mapping(data).get("kind"))
    stem = parts[-1][:-len(".mcs.yml")]
    folder = parts[0].lower() if len(parts) > 1 else ""
    if folder == "agents" and len(parts) >= 3:
        stem = parts[1] if parts[-1].lower() == "agent.mcs.yml" else stem
        folder = "agents" if parts[-1].lower() == "agent.mcs.yml" else parts[-2].lower()
    if low == "agent.mcs.yml":
        schema = s(dig(agent.config, "gPTSettings", "defaultSchemaName")) or agent.schema + ".gpt.default"
        kind = kind or "GptComponentMetadata"
    elif stem.lower().startswith(agent.schema.lower() + "."):
        schema = stem
    else:
        word = MCS_FOLDER_WORDS.get(folder, folder or "component")
        schema = s(mapping(data).get("schemaName")) or "{}.{}.{}".format(agent.schema, word, stem)
    name = s(meta.get("componentName")) or s(mapping(data).get("displayName")) or stem
    if folder == "translations":
        kind = "Translation"  # a localized copy of a topic, not a separate topic
    ctype = ""
    if not kind and is_upload_stub(parts):
        ctype, kind = "14", COMPONENT_TYPES["14"]  # an uploaded file: clones keep only its name and description
    elif not kind and isinstance(data, dict) and folder in KIND_REQUIRED_FOLDERS:
        # Root files (references.mcs.yml, collection.mcs.yml) and other folders (behaviors/ file stubs) have no kind.
        tree.skip(rel, "has no 'kind', so its type is unknown and it was not reviewed as a topic, tool or other "
                       "component (it is still checked for credentials)")
    # Files under agents/<child>/ (other than the child's agent.mcs.yml) belong to that child agent's orchestrator.
    owner = parts[1] if parts[0].lower() == "agents" and len(parts) >= 3 and parts[-1].lower() != "agent.mcs.yml" else ""
    comp = Component(schema, kind, ctype, name, s(meta.get("description")), True, data, tree.display(rel), text,
                     folder=folder, stem=stem, owner=owner)
    agent.add(comp)
    if low == "agent.mcs.yml":
        agent.gpt = comp
        agent.description = s(meta.get("description")) if "description" in meta else None


def is_component_position(tail):
    """Whether a clone file at 'tail' (parts below the clone root) is where a component file lives: <folder>/<file>,
    knowledge/files/<file>, agents/<child>/<file> or the same inside a child agent folder."""
    low = [p.lower() for p in tail]
    if low[:1] == ["agents"] and len(low) >= 3:
        low = low[2:] if len(low) > 3 else ["agents", low[-1]]
    return (len(low) == 2 and low[0] in MCS_FOLDER_WORDS) or (len(low) == 3 and low[:2] == ["knowledge", "files"])


def is_settings_component(tree, rel):
    """
    A component file named settings.mcs.yml (settings/, actions/, topics/...: a component position of a clone root
    above it), not the settings record of another clone (one in any other folder, such as translations/other/).
    """
    parts = rel.split("/")
    return any(parts[i].lower() in MCS_FOLDER_WORDS and is_component_position(parts[i:])
               and tree.find("/".join(parts[:i] + ["settings.mcs.yml"])) is not None for i in range(len(parts) - 1))


def discover(tree):
    """(agents, orphan components) in one tree."""
    agents, orphans = [], []
    bot_roots = collections.OrderedDict()
    for rel in sorted(tree.files):
        match = re.match(r"^(.*?)bots/[^/]+/bot\.(?:xml|yml)$", rel, re.I)
        if match:
            bot_roots.setdefault(match.group(1), []).append(rel)
    for root, rels in bot_roots.items():
        found, lost = solution_agents(tree, root, rels)
        agents += found
        orphans += lost
    settings = [rel for rel in tree.files if rel.lower().rsplit("/", 1)[-1] == "settings.mcs.yml"
                and not is_settings_component(tree, rel)]
    agents += mcs_agents(tree, settings)
    return agents, orphans

# =============================================================================
# Detection helpers
# =============================================================================

def iter_dicts(node):
    """Every dict inside 'node' (iterative, depth-capped)."""
    stack = [(node, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > MAX_WALK_DEPTH:
            continue
        if isinstance(item, dict):
            yield item
            stack.extend((v, depth + 1) for v in reversed(list(item.values())) if isinstance(v, (dict, list)))
        elif isinstance(item, list):
            stack.extend((v, depth + 1) for v in reversed(item) if isinstance(v, (dict, list)))


def iter_strings(node, path=()):
    """(key path, string) for every scalar string inside 'node' (iterative, depth-capped)."""
    stack = [(node, path)]
    while stack:
        item, where = stack.pop()
        if len(where) > MAX_WALK_DEPTH:
            continue
        if isinstance(item, dict):
            for key, value in reversed(list(item.items())):
                stack.append((value, where + (str(key),)))
        elif isinstance(item, list):
            for index in range(len(item) - 1, -1, -1):
                stack.append((item[index], where + (str(index),)))
        elif isinstance(item, str):
            yield where, item


def node_text(node):
    return "\n".join(value for _, value in iter_strings(node))


RE_KEYVAULT_REF = re.compile(r"^/subscriptions/[^/]+/resourceGroups/[^/]+/providers/Microsoft\.KeyVault/vaults/[^/]+/secrets/", re.I)
KEY_MARKER = r"(-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----)"
# Key material: a line break (or an escaped \n), then a line of base64 (8+ characters) or an encrypted-key header; or, when
# the line breaks became spaces (a folded YAML scalar, a single-line field), a base64 run of 16+ characters. The base64 must
# hold a digit, '+' or '/', which words do not: a marker quoted in a sentence ("refuse -----BEGIN PRIVATE KEY----- text",
# or the marker on its own line followed by "Otherwise, ...") is not a key.
BASE64_RUN = r"(?=[A-Za-z=]*[0-9+/])[A-Za-z0-9+/=]"
KEY_MATERIAL_AHEAD = (r"(?=[ \t]*(?:(?:\r?\n|\\r\\n|\\n)[\s#\"'-]*(?:Proc-Type:|" + BASE64_RUN + r"{8,}[ \t]*"
                      r"(?:[\r\n\"',]|\\[rn]|$))|Proc-Type:|" + BASE64_RUN + r"{16}))")
RE_KEY_MARKER_AT_END = re.compile(KEY_MARKER + r"(?:[\s\"',]|\\[rn])*$")
RE_KEY_MATERIAL_LINE = re.compile(r"^[\s#\"'-]*(?:Proc-Type:|" + BASE64_RUN + r"{8,}(?:[\"',\s]|\\[rn])*$)")

SECRET_PATTERNS = [
    ("connection string account key", re.compile(r"(?:AccountKey|SharedAccessKey)=([A-Za-z0-9+/=]{20,})", re.I),
     ("accountkey", "sharedaccesskey")),
    ("SAS signature", re.compile(QUERY_SEP + r"sig=([A-Za-z0-9%+/=_-]{20,})", re.I), ("sig=",)),
    ("Azure Functions key", re.compile(QUERY_SEP + r"code=([A-Za-z0-9_\-=%]{20,})", re.I), ("code=",)),
    ("JSON web token", re.compile(r"(?<![A-Za-z0-9_-])(eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"), ("eyj",)),
    ("private key", re.compile(KEY_MARKER + KEY_MATERIAL_AHEAD), ("-----begin",)),
    ("GitHub token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,})\b"), ("ghp_", "gho_", "ghu_", "ghs_", "ghr_")),
    ("API key (sk-)", re.compile(r"(?<![A-Za-z0-9_-])(sk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,})"), ("sk-",)),
    ("bearer token", re.compile(r"\bBearer\s+([A-Za-z0-9\-_.~+/]{30,}=*)"), ("bearer ",)),
    ("credential assignment", re.compile(
        r"(?i)[\"']?(?<![A-Za-z0-9])(client[_-]?secret|password|passwd|pwd|api[_-]?key|apikey|access[_-]?key|secret[_-]?key|"
        r"subscription[_-]?key|ocp-apim-subscription-key|x-api-key|x-functions-key|client[_-]?key)\b[\"']?\s*[:=]\s*(?:=\s*)?"
        r"(?:\"((?:[^\"\\\n]|\\.){1,256})\"|'([^'\n]{1,256})')"),
     ("secret", "password", "passwd", "pwd", "apikey", "api_key", "api-key", "access_key", "access-key", "accesskey",
      "subscription", "functions-key", "client_key", "client-key", "clientkey")),
    ("password in connection string", re.compile(r"(?i)\b(?:password|pwd)=([^;\"'\s]{6,})"), ("password=", "pwd=")),
    ("password in URL", re.compile(r"://[^/\s:@?#\"<>{}]{1,256}:([^@\s/?#\"<>{}]{3,256})@"), ("://",)),
]
# Expression (Power Fx '=', Power Automate '@{fn(...' interpolation or a whole '@fn(...)' value, where functions are
# lowerCamelCase), variable, mask and wrapped-placeholder syntax is not a credential value. Words such as "my-", "your-" or
# "changeme" are not excluded: real credentials start with them, and only the owner can confirm a value is not real.
SECRET_VALUE_EXCLUDE = re.compile(
    r"^(?:(?-i:@\{\s*[a-z][A-Za-z0-9]*\(|@[a-z][A-Za-z0-9]*\(.*[)\]}]$)|=(?!\s*[\"'])|\{[^{}]*\}$|\$\{\{|\$\(|#\{.*\}#?$|\{\{.*\}\}$|__\w+__$|" + VARIABLE_REFERENCE + r"|"
    r"(?:true|false|null|none|string|password|securestring)$|\*+$|x+$|•+$|<[^<>]+>$|\[[^\[\]]+\]$|%[^%]+%$)", re.I)
CREDENTIAL_NOUN = re.compile(r"(?i)\b(?:password|passwords|passwd|passcode|pin|secret|key)\b")
CREDENTIAL_LABEL_WORDS = re.compile(r"(?i)\b(?:enter|entered|your|please|confirm|required|invalid|incorrect|wrong|must|"
                                    r"re-enter|current|new|old|show|hide|forgot|forgotten|reset|change|match|empty|missing|"
                                    r"type|try|least|minimum|maximum|length|long|characters?|contains?|letters?|digits?|"
                                    r"numbers?|symbols?|uppercase|lowercase|special)\b")
CREDENTIAL_KEY_WORDS = {"password", "passwd", "pwd", "secret", "clientsecret", "apikey", "accesskey", "secretkey",
                        "subscriptionkey", "clientkey"}
CREDENTIAL_NAME = re.compile(r"(?i)(?:^|[_\-.]|(?<=[a-z]))(?:client[_-]?secret|password|passwd|pwd|api[_-]?key|"
                             r"access[_-]?key|secret[_-]?key|subscription[_-]?key|functions-key|client[_-]?key|secret|"
                             r"access[_-]?token|refresh[_-]?token|auth[_-]?token|bearer[_-]?token)$")
CREDENTIAL_HEADER_NAMES = {"authorization", "proxy-authorization", "apikey", "api-key", "x-api-key",
                           "ocp-apim-subscription-key", "x-functions-key"}


def is_credential_header(name):
    """Header names that carry credentials; one character-class check plus substring tests (no backtracking)."""
    low = str(name).lower()
    if not re.match(r"^[\w-]+$", low):
        return False
    return low in CREDENTIAL_HEADER_NAMES or "secret" in low or "token" in low or low.endswith("-key")
UI_WORD = re.compile(r"^(?:[A-Za-z]+(?:['-][A-Za-z]+)*|\d{1,3})$")


def is_ui_label(value):
    if re.search(r"\s", value):
        tokens = [t.strip(".,:;!?()\"") for t in value.split()]
        return (all(t == "" or (UI_WORD.match(t) and len(t) < 16) for t in tokens) and
                bool(CREDENTIAL_NOUN.search(value)) and bool(CREDENTIAL_LABEL_WORDS.search(value)))
    return re.sub(r"[^a-z]", "", value.lower()) in CREDENTIAL_KEY_WORDS and bool(re.match(r"^[A-Za-z]+[\s:.!?*]*$", value))


def secret_hits(text):
    """(start, kind, value) of credentials in free text."""
    hits = []
    low = text.lower()
    for label, pattern, hints in SECRET_PATTERNS:
        if not any(h in low for h in hints):
            continue
        for match in pattern.finditer(text):
            value = match.group(match.lastindex or 0)
            if label == "credential assignment":
                value = match.group(2) if match.group(2) is not None else match.group(3)
                # A quoted value is text, never a variable reference.
                if (SECRET_VALUE_EXCLUDE.search(value) and not RE_VARIABLE_REFERENCE.match(value)) or RE_KEYVAULT_REF.match(value) or is_ui_label(value) or \
                        not re.search(r"[A-Za-z0-9]", value):
                    continue
            if label in ("password in connection string", "password in URL") and SECRET_VALUE_EXCLUDE.search(value):
                continue
            hits.append((match.start(), label, value))
    return hits


def literal_value(value):
    """
    The literal text of a property value: plain text, or a Power Fx expression that is a single string literal
    (="abc"). None when the value is computed (variables, functions, {interpolation}).
    """
    text = s(value)
    if not text:
        return None
    if text.startswith("="):
        match = re.match(r'^=\s*"((?:[^"]|"")*)"\s*$', text)
        return match.group(1).replace('""', '"') if match else None
    if RE_INTERPOLATION.search(text):
        return None
    return text


# '{Topic.Name}', '{Text(Now())}', 'Bearer {token}', '${DB_PASSWORD}': a variable, a Power Fx function call, or a named
# substitution placeholder. Braces around anything else ('Kq7{2026}Lm9') are part of the literal.
RE_INTERPOLATION = re.compile(r"\$\{[^{}]{1,200}\}|\{\s*[A-Za-z_][\w.:-]{0,100}\s*\}|"
                              r"(?-i:\{\s*(?:(?:Global|Topic|System|User|Env)\.[A-Za-z_]|[A-Za-z][\w.]{0,100}\s*\())")


def is_placeholder(value):
    return bool(SECRET_VALUE_EXCLUDE.search(value)) or bool(re.match(r"^(?:<.*>|\{\{.*\}\}|x{3,}|\*{3,}|\.{3,}|"
                                                                     r"(?:todo|tbd|n/?a|-)?)$", value, re.I))


def is_value_placeholder(value):
    """
    is_placeholder for a value field (a tool input, a variable value or default, a header). Copilot Studio reads a value
    without '=' as text, so 'Global.ApiKey' there is the literal sent, not a variable; '=Global.ApiKey' is a formula.
    """
    return is_placeholder(value) and not RE_VARIABLE_REFERENCE.match(value)


TYPE_NAMES = re.compile(r"(?i)^(?:string|text|number|int|integer|float|decimal|boolean|bool|date|datetime|time|record|"
                        r"table|object|array|any|blank|guid|choice|securestring|password)$")


def credential_literal(key, value, references=True):
    """The literal stored under a credential-named property (apiKey, client_secret, password...), or None."""
    if not isinstance(key, str) or not CREDENTIAL_NAME.search(key.strip("'\"@ ")):
        return None
    literal = literal_value(value)
    if literal is None:
        return None
    literal = literal.strip()
    placeholder = is_placeholder(literal) if references else is_value_placeholder(literal)
    if not literal or placeholder or is_ui_label(literal) or TYPE_NAMES.match(literal) or \
            RE_KEYVAULT_REF.match(literal) or not re.search(r"[A-Za-z0-9]", literal):
        return None
    return literal


RE_RAW_PROPERTY = re.compile(r"^\s*(?:-\s+)?([\"']?)([A-Za-z_@$][\w.@$-]{0,100})\1\s*[:=]\s*(\S.*)$")
RE_BLOCK_START = re.compile(r"(?:^|:|^-)\s*[|>][-+0-9]*\s*(?:#.*)?$")


def raw_property(line):
    """(key, value) of a 'key: value' / '"key": "value"' / key=value line read as text, or (None, None)."""
    match = RE_RAW_PROPERTY.match(line)
    if not match:
        return None, None
    value = match.group(3).strip()
    if value[:1] in ("'", '"'):
        quote = value[0]
        end, _escaped = MiniYaml.find_close(value[1:], quote)  # the closing quote as YAML finds it, not the last one
        inner = value[1:] if end is None else value[1:end + 1]
        return match.group(2), (inner.replace("''", "'") if quote == "'" else inner)
    if value.startswith("="):
        return match.group(2), value.rstrip(",").strip()
    value = strip_comment(value).rstrip(",").strip()
    if not plausible_unquoted(value):
        return None, None
    return match.group(2), value


POLICY_WORDS = {"at", "least", "most", "or", "more", "less", "fewer", "than", "up", "to", "and", "min", "minimum", "max", "maximum", "char", "chars", "character", "characters",
                "digit", "digits", "letter", "letters", "number", "numbers", "symbol", "symbols", "long", "length", "day",
                "days", "week", "weeks", "month", "months", "year", "years", "hour", "hours", "minute", "minutes"}


def secret_shaped(value):
    """
    A 'key: value' in prose counts only when the value looks like a secret: 8+ characters with a letter and a digit, not
    a link or a file path, and not password-policy wording: numbers joined to policy words ('8-character', 'at-least-8',
    '12+characters'). 'Welcome-2024' counts; 'Pa$$word!' (no digit) does not in prose.
    """
    if len(value) < 8 or not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value) or "://" in value or \
            re.match(r"^(?:[A-Za-z]:[\\/]|[/\\~.])", value):
        return False
    core = value.rstrip(".,;:!?)")
    return not (re.match(r"^[A-Za-z0-9+-]+$", core) and
                all(word.lower() in POLICY_WORDS for word in re.findall(r"[A-Za-z]+", core)))


def plausible_unquoted(value):
    """Unquoted text is prose more often than a credential: count it only when it has no spaces and looks like one."""
    return not re.search(r"\s", value) and bool(re.search(r"[^A-Za-z]", value) or len(value) >= 12)


RE_INLINE_ASSIGNMENT = re.compile(r"(?i)(?<![A-Za-z0-9_-])(" + SECRET_KEYS + r")[\"']?\s*[:=]\s*([^\s\"',;}#&]+)")


def text_credentials(text):
    """(line, label, value) for credentials in raw text lines (comments, or content the parser did not model)."""
    out, state = [], {}
    for number, line in enumerate(text.splitlines(), 1):
        out.extend(line_credentials(line, number, state))
    return out


def line_credentials(line, number, state):
    """
    text_credentials of one line. 'state' carries a private key marker that ends a line over to the next line, which
    must hold the key body for the marker to count.
    """
    out = [(number, label, value) for _start, label, value in secret_hits(line)]
    key, value = raw_property(line)
    literal = credential_literal(key, value) if key else None
    if literal:
        out.append((number, "credential in property '{}'".format(key), literal))
    for match in RE_INLINE_ASSIGNMENT.finditer(line):  # 'old: api_key=...' inside a comment or a sentence
        literal = credential_literal(match.group(1), match.group(2)) if plausible_unquoted(match.group(2)) else None
        if literal:
            out.append((number, "credential assignment '{}'".format(match.group(1)), literal))
    for comment in RE_XML_COMMENT_TEXT.finditer(line) if "<!--" in line else ():  # <!--accessToken: ...-->
        key, value = raw_property(comment.group(1))
        literal = credential_literal(key, value) if key else None
        if literal:
            out.append((number, "credential in property '{}'".format(key), literal))
        for match in RE_INLINE_ASSIGNMENT.finditer(comment.group(1)):
            literal = credential_literal(match.group(1), match.group(2)) if plausible_unquoted(match.group(2)) else None
            if literal:
                out.append((number, "credential assignment '{}'".format(match.group(1)), literal))
    out.extend(open_element_value(line, state))
    if "<" in line:
        out.extend(xml_credentials(line, number))
        opened = RE_XML_OPEN_AT_END.search(line)
        if opened and CREDENTIAL_NAME.search(opened.group(2)) and not opened.group(0)[:opened.start(3) -
                                                                                      opened.start()].endswith("/>"):
            # <clientsecret> with its value or closing tag on the next lines
            state["xml"] = [number, opened.group(1), opened.group(2), [opened.group(3)], len(opened.group(3))]
    marker = state.pop("key", None)
    if marker is not None and marker[0] == number - 1 and RE_KEY_MATERIAL_LINE.match(line):
        out.append((marker[0], "private key", marker[1]))
    if "PRIVATE KEY" in line:
        end = RE_KEY_MARKER_AT_END.search(line)
        if end:
            state["key"] = (number, end.group(1))
    return out


# <clientsecret>...</clientsecret> and <add key="x" password="..."/> in XML (customizations.xml, config files).
RE_XML_CREDENTIAL_ELEMENT = re.compile(r"<((?:[A-Za-z_][\w.-]{0,50}:)?([A-Za-z_][\w.-]{0,100}))(?:\s[^<>]{0,4096})?>"
                                       r"([^<]{1,4096})</\1\s*>")
RE_XML_START_TAG = re.compile(r"<[A-Za-z_][^<>]{0,8192}>")
RE_XML_ATTRIBUTE = re.compile(r"(?<![\w.:-])(?:[A-Za-z_][\w.-]{0,50}:)?([A-Za-z_][\w.-]{0,100})\s*=\s*"
                              r"(?:\"([^\"<]{1,4096})\"|'([^'<]{1,4096})')")


RE_XML_COMMENT_TEXT = re.compile(r"<!--(.*?)(?:-->|$)")
RE_XML_OPEN_AT_END = re.compile(r"<((?:[A-Za-z_][\w.-]{0,50}:)?([A-Za-z_][\w.-]{0,100}))(?:\s[^<>]{0,4096})?>"
                                r"([^<]{0,4096})$")
MAX_ELEMENT_TEXT = 4096  # a credential element's text kept across lines; a longer text is not a credential value


def open_element_value(line, state):
    """
    The credential of a credential-named XML element opened on an earlier line (see line_credentials), once this line
    closes it: [(opening line, label, value)]. Other markup inside it, or a longer text, ends the search.
    """
    opened = state.pop("xml", None)
    if opened is None:
        return []
    number, full, local, parts, size = opened
    lt = line.find("<")
    if lt >= 0:
        if re.match(r"</" + re.escape(full) + r"\s*>", line[lt:]):
            parts.append(line[:lt])
            literal = xml_credential(local, "\n".join(parts).strip())
            return [(number, "credential in XML element '{}'".format(local), literal)] if literal else []
        return []
    opened[4] = size + len(line) + 1  # the line break counts: blank lines cannot keep it open forever
    if opened[4] <= MAX_ELEMENT_TEXT:
        parts.append(line)  # in place: each line is added once
        state["xml"] = opened
    return []


def xml_credentials(line, number):
    out = []
    for match in RE_XML_CREDENTIAL_ELEMENT.finditer(line):
        literal = xml_credential(match.group(2), match.group(3))
        if literal:
            out.append((number, "credential in XML element '{}'".format(match.group(2)), literal))
    for tag in RE_XML_START_TAG.finditer(line):
        for match in RE_XML_ATTRIBUTE.finditer(tag.group(0)):
            literal = xml_credential(match.group(1), match.group(2) if match.group(2) is not None else match.group(3))
            if literal:
                out.append((number, "credential in XML attribute '{}'".format(match.group(1)), literal))
    return out


def xml_credential(name, value):
    """The literal of a credential-named XML element or attribute; 0/1 flags (IsDataSourceSecret) are not credentials."""
    if not CREDENTIAL_NAME.search(name):
        return None
    literal = credential_literal(name, html.unescape(value))
    return literal if literal and len(literal) >= 4 else None


def yaml_comments(text):
    """(line, comment text) for YAML comments; '#' lines inside block scalars (| or >) are content, not comments."""
    block_indent = None
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" \t"))
        if block_indent is not None:
            if not stripped or indent > block_indent:
                continue
            block_indent = None
        if stripped.startswith("#"):
            yield number, stripped[1:]
            continue
        if RE_BLOCK_START.search(stripped):
            rest = stripped[1:].lstrip() if stripped.startswith("- ") else stripped
            block_indent = indent + (len(stripped) - len(rest)) if ":" in rest else indent
            continue
        comment = inline_comment(stripped)
        if comment is not None:
            yield number, comment


def inline_comment(stripped):
    """The comment after a value on one line ('key: value  # comment'), or None. A quoted value ends at its own closing
    quote, so '#' inside quotes is text and a comment after the quotes is still found."""
    body = stripped[2:].lstrip() if stripped.startswith("- ") else stripped
    key, rest = MiniYaml.split_key(body)
    value = rest if key is not None else body
    if value[:1] in ("'", '"'):
        end, _escaped = MiniYaml.find_close(value[1:], value[0])
        if end is None:
            return None  # the quoted value continues on the next line
        match = re.match(r"\s+#(.*)$", value[end + 2:])
    else:
        match = re.search(r"(?:^|\s)#(.*)$", value)
    return match.group(1) if match else None


HOST_CHARS = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
RE_DATAVERSE = re.compile(r"\b(?:https?://)?(" + HOST_CHARS + r")\.(?:api\.)?crm\d*\.(?:dynamics\.com|microsoftdynamics\.(?:de|us)|"
                          r"appsplatform\.us|dynamics\.cn)\b", re.I)
RE_PP_ENV = re.compile(r"(?:(?:make|web|admin|flow|copilotstudio)\.(?:preview\.)?(?:powerapps|powerautomate|powerplatform|"
                       r"microsoft)\.com/(?:[^\s\"'/]{0,100}/){0,8}environments/(" + GUID_RE + r")|" + HOST_CHARS +
                       r"\.environment\.api\.powerplatform\.com)", re.I)
RE_DEFAULT_ENV = re.compile(r"\bDefault-" + GUID_RE + r"\b", re.I)
RE_URL = re.compile(r"\bhttps?://([a-z0-9.-]+)(?::\d+)?[^\s\"'<>\\,)]*", re.I)
RE_SHAREPOINT = re.compile(r"\bhttps?://" + HOST_CHARS + r"\.sharepoint\.(?:com|us|de|cn)(?:/[^\s\"'<>\\,)]*)?", re.I)
RE_LOCAL_HOST = re.compile(r"^(?:localhost|127\.\d+\.\d+\.\d+|\[::1\]|0\.0\.0\.0)$", re.I)
ENV_TOKENS = {"dev", "develop", "development", "test", "testing", "tst", "uat", "qa", "sit", "stg", "stage", "staging",
              "preprod", "sandbox", "sbx", "nonprod"}
MS_INFRA_HOSTS = ("microsoft.com", "microsoftonline.com", "azurefd.net", "aka.ms", "office.com", "office365.com",
                  "powerapps.com", "powerautomate.com", "powerplatform.com", "dynamics.com", "live.com", "bing.com",
                  "github.com", "githubusercontent.com", "w3.org", "schema.org", "adaptivecards.io", "visualstudio.com",
                  "dev.azure.com")  # Azure DevOps (only this host: other azure.com names are customer resources)
PLACEHOLDER_HOSTS = ("contoso", "fabrikam", "example", "yourorg", "org", "myorg", "orgname", "tenant", "yourtenant", "adatum")


def host_has_stage_token(host):
    labels = re.split(r"[.\-_]", host.lower())
    return any(label in ENV_TOKENS for label in labels[:-1])


def is_ms_infra(host):
    host = host.lower()
    return any(host == h or host.endswith("." + h) for h in MS_INFRA_HOSTS)


def env_specific(text):
    """(kind, evidence) for environment-specific values in a technical string."""
    out = []
    for match in RE_DATAVERSE.finditer(text):
        if match.group(1).lower() not in PLACEHOLDER_HOSTS:
            out.append(("Dataverse organization URL", match.group(0)))
    for match in RE_PP_ENV.finditer(text):
        out.append(("Power Platform environment address", match.group(0)))
    for match in RE_DEFAULT_ENV.finditer(text):
        out.append(("default environment ID", match.group(0)))
    for match in RE_URL.finditer(text):
        host = match.group(1).lower().rstrip(".")
        if RE_LOCAL_HOST.match(host):
            out.append(("local address", match.group(0)))
        elif not is_ms_infra(host) and host_has_stage_token(host) and not RE_DATAVERSE.search(match.group(0)):
            out.append(("development or test host", match.group(0)))
    return out


RE_ACCESS_TOKEN = re.compile(r"(?:\bUser|'User')\s*\.\s*(?:AccessToken\b|'AccessToken')", re.I)  # quoted names too
RE_GLOBAL_READ = re.compile(r"(?<![\w.])Global\.([A-Za-z_]\w*)")
RE_GLOBAL_TARGET = re.compile(r"^\s*(?:init:)?Global\.([A-Za-z_]\w*)\s*$")
# {System.Bot.Components.Actions.'cr_x.action.Name'.DisplayName} and Topic.Components... in instructions and prompts
RE_COMPONENT_REF = re.compile(r"\b(?:System\.Bot|Topic)\.Components\.[A-Za-z]{1,40}\.'([^'\r\n]{1,300})'")
RE_DIALOG_LITERAL = re.compile(r'"([A-Za-z0-9_]+\.(?:topic|action|agent|dialog|component|knowledge)\.[^"\s]+)"', re.I)
RE_TEST_NAME = re.compile(r"(?i)^(?:copy of|copy_of)\b|(?:^|[\s_\-\[(])(?:test|testing|temp|tmp|debug|draft|poc|"
                          r"do not use|delete me|old)(?:$|[\s_\-\])\d])")
FLOW_ACTIONS = ("InvokeFlowAction", "InvokeFlowTaskAction")
REDIRECT_ACTIONS = ("BeginDialog", "ReplaceDialog")
ORG_DATA_ACTIONS = {"InvokeFlowAction": "calls a cloud flow", "InvokeConnectorAction": "calls a connector",
                    "HttpRequestAction": "sends HTTP requests", "InvokeSkillAction": "calls a skill",
                    "InvokeMcpToolAction": "calls an MCP tool"}
TASK_ACTION_LABELS = {"InvokeConnectorTaskAction": "connector tool", "InvokeFlowTaskAction": "flow tool",
                      "InvokeExternalAgentTaskAction": "MCP or external agent tool",
                      "InvokeConnectedAgentTaskAction": "connected agent", "InvokeAgentTaskAction": "agent tool",
                      "InvokeSkillTaskAction": "skill", "InvokeComputerUsingAgentTaskAction": "computer use tool"}


def component_label(comp):
    if comp is None:
        return None
    kind = {"AdaptiveDialog": "Topic", "TaskDialog": "Tool", "AgentDialog": "Child agent",
            "KnowledgeSourceConfiguration": "Knowledge source", "GptComponentMetadata": "Agent instructions",
            "GlobalVariableComponent": "Global variable", "Variable": "Global variable"}.get(comp.kind, comp.kind or "Component")
    name = comp.name or comp.stem or comp.schema
    return "{} '{}'".format(kind, name) + (" ({})".format(comp.schema) if comp.schema and comp.schema != name else "")


def display_name(comp):
    data = mapping(comp.data)
    if comp.kind == "AdaptiveDialog":
        return s(data.get("modelDisplayName")) or s(dig(data, "beginDialog", "intent", "displayName")) or comp.name or comp.stem
    if comp.kind == "TaskDialog":
        return s(data.get("modelDisplayName")) or comp.name or comp.stem
    return comp.name or comp.stem


def description_of(comp):
    data = mapping(comp.data)
    if comp.kind in ("AdaptiveDialog", "TaskDialog"):
        return s(data.get("modelDescription")) or comp.description
    if comp.kind == "AgentDialog":
        return s(dig(data, "beginDialog", "description")) or s(dig(data, "settings", "description")) or comp.description
    return comp.description


class Context:
    def __init__(self, max_per_rule=None):
        self.findings = Findings(max_per_rule)
        self.known = collections.defaultdict(set)  # tree -> component and agent schemas in it (lower case)
        self.collection = set()  # schemas of components that belong to no reviewed agent (component collections)
        self.values = set()  # every credential value SEC-004 recognized: masked wherever it appears in the report
        self.value_chars = 0
        self.short_values = set()
        self._masker = None

    def record_value(self, value):
        if 0 < len(value.strip()) < 4:
            self.short_values.add(value.strip())  # masked as whole tokens only: a substring match would hit any word
            self._masker = None
        if len(value) >= 4 and value not in self.values:
            self.values.add(value)
            self.value_chars += len(value)
            self._masker = None

    @property
    def mask_overflow(self):
        """More credential text than the masker indexes: every text field is then hidden instead (fail closed)."""
        return self.value_chars > MAX_MASK_CHARS or STATE.unmasked

    def mask(self, text, min_length=None):
        if self.mask_overflow:
            return "[redacted: too much credential text to mask selectively]" if isinstance(text, str) and text \
                else text
        if self._masker is None:
            self._masker = ValueMasker(self.values)
            self._short = short_value_pattern(self.short_values)
            self._masked = {}
        if not isinstance(text, str) or len(text) > 512:
            return self._mask(text, min_length)
        key = (text, min_length)  # agent labels and paths repeat on every finding
        if key not in self._masked:
            self._masked[key] = self._mask(text, min_length)
        return self._masked[key]

    def _mask(self, text, min_length):
        # Paths are masked like any other text, also where a value is part of a longer name ('test' in 'tests/'): a
        # masked path cannot be opened, so --show-finding lists such findings as not verified (fail closed).
        text = self._masker(text, min_length)
        if self._short is not None and isinstance(text, str):
            text = self._short.sub("[redacted]", text)
        return text

    def add(self, rule_id, agent, comp=None, evidence=None, detail=None, line=None, severity=None, file=None,
            limit=240, pieces=None, identity=None, related=None):
        label = agent.label if agent else None
        capped = self.findings.capped(rule_id, label)
        if callable(line):  # line numbers are looked up only for findings that will be listed
            line = None if capped else line()
        if related is not None:  # (component, line lookup): the other location the finding compares with
            related = (related[0].file, None if capped else related[1]())
        self.findings.add(rule_id, agent=label,
                          file=file or (comp.file if comp is not None else (agent.where if agent else None)),
                          line=line, component=component_label(comp), evidence=evidence, detail=detail, severity=severity,
                          limit=limit, pieces=pieces, identity=identity, related=related)


def resolve(agent, target):
    """The component a redirect target names, or None. Clones name files by display name, so the tail is matched too."""
    low = target.strip().lower()
    comp = agent.by_schema.get(low)
    if comp is not None:
        return comp
    parts = target.strip().split(".", 2)
    if agent.format == "mcs" and len(parts) == 3 and parts[0].lower() == agent.schema.lower():  # clone file names only
        by_word, by_stem = alias_index(agent)
        found = [hit for hit in (by_word.get((parts[1].lower(), parts[2].lower())), by_stem.get(parts[2].lower())) if hit]
        return min(found, key=lambda hit: hit[0])[1] if found else None  # the first match, as a scan in order finds
    return None


def alias_index(agent):
    """
    Clone aliases for resolve(), built once per component list: (folder word, stem) -> first component, and stem ->
    first component without a folder (which matches any word), each with its position.
    """
    if agent.aliases is None or agent.aliases[0] != len(agent.components):
        by_word, by_stem = {}, {}
        for position, comp in enumerate(agent.components):
            stem = comp.stem.lower()
            by_word.setdefault((MCS_FOLDER_WORDS.get(comp.folder, comp.folder).lower(), stem), (position, comp))
            if not comp.folder:
                by_stem.setdefault(stem, (position, comp))
        agent.aliases = (len(agent.components), (by_word, by_stem))
    return agent.aliases[1]


def redirect_targets(node):
    target = s(node.get("dialog"))
    if not target:
        return []
    if target.startswith("="):
        return RE_DIALOG_LITERAL.findall(target)
    return [target]


def active(agent, *kinds):
    return [c for c in agent.components if c.active and (not kinds or c.kind in kinds)]


class guard:
    """
    Per-component isolation inside a check: unexpected content in one component stops only that component's part of
    the check (reported as SCN-001), and rules that prove an absence are then skipped for the agent.
    """

    def __init__(self, agent, comp, step, where=None):
        self.agent, self.comp, self.step, self.where = agent, comp, step, where

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, _tb):
        if exc_type is None or not issubclass(exc_type, STRUCTURE_ERRORS):
            return False
        if self.agent is not None:
            self.agent.check_errors = True
        where = self.where or (self.comp.file if self.comp is not None else (self.agent.where if self.agent else None))
        STATE.skip(where, "{} stopped on unexpected content in {} ({}); results for it are incomplete".format(
            self.step, component_label(self.comp) or ("this agent" if self.agent else "this file"), exc_type.__name__))
        return True


# =============================================================================
# Checks
# =============================================================================

def org_reach(agent):
    """Why the agent can reach non-public data or take actions (for SEC-001)."""
    reasons = []
    for comp in active(agent):
        with guard(agent, comp, "SEC-001 check"):
            org_reach_component(comp, reasons)
    caps = mapping(dig(agent.gpt.data, "gptCapabilities")) if agent.gpt is not None else {}
    for cap in GRAPH_CAPABILITIES:
        if truthy(caps.get(cap)):
            reasons.append("Microsoft 365 capability '{}'".format(cap))
    return list(dict.fromkeys(reasons))  # first occurrence order, linear


def org_reach_component(comp, reasons):
    data = mapping(comp.data)
    if comp.kind == "TaskDialog":
        action = s(dig(data, "action", "kind"))
        reasons.append("{} '{}'".format(TASK_ACTION_LABELS.get(action, "tool"), display_name(comp)))
    elif comp.kind == "AgentDialog":
        reasons.append("child agent '{}'".format(display_name(comp)))
    elif comp.kind == "KnowledgeSourceConfiguration":
        source = s(dig(data, "source", "kind"))
        if source and source not in PUBLIC_KNOWLEDGE_KINDS:
            reasons.append("knowledge source '{}' ({})".format(display_name(comp), source))
    for node in iter_dicts(comp.data):
        kind = s(node.get("kind"))
        if kind in ORG_DATA_ACTIONS:
            reasons.append("topic '{}' {}".format(display_name(comp), ORG_DATA_ACTIONS[kind]))
        elif kind == "SearchAndSummarizeContent" and any(node.get(k) for k in (
                "sharePointSearchDataSource", "fileSearchDataSource", "customDataSource", "azureOpenAIOnYourDataSource")):
            reasons.append("topic '{}' searches non-public data".format(display_name(comp)))


def check_security(ctx, agent):
    if agent.auth_mode == "None":
        reach = org_reach(agent)
        files = [display_name(c) for c in active(agent) if c.ctype == "14"]
        line = agent.line_of("authenticationmode")
        if reach:
            ctx.add("SEC-001", agent, line=line, detail="Authentication is 'No authentication' and the agent can reach: " +
                    "; ".join(reach[:6]) + (" and {} more".format(len(reach) - 6) if len(reach) > 6 else "") + ".")
        else:
            ctx.add("SEC-002", agent, line=line, detail="Authentication is 'No authentication'." + (
                " Anyone with the link can also query the {} uploaded file(s) ({}), so they must contain only public "
                "information.".format(len(files), ", ".join(files[:3])) if files else "") + (
                " Part of the agent could not be read or checked (SCN-001), so it may still reach organizational data or "
                "actions: treat this as SEC-001 until those items are checked." if agent.incomplete else ""))
    if agent.auth_mode in ("CustomAzureActiveDirectory", "GenericOAuth2") and agent.auth_trigger == "AsNeeded":
        # Uploaded files are non-public knowledge that users who have not signed in could query.
        reach = org_reach(agent) + ["uploaded file '{}'".format(display_name(c)) for c in active(agent) if c.ctype == "14"]
        if reach:
            ctx.add("SEC-011", agent, line=agent.line_of("authenticationtrigger"),
                    detail="Authentication is manual and 'Require users to sign in' is off; without signing in, users can "
                           "reach: " + "; ".join(reach[:6]) + (" and {} more".format(len(reach) - 6) if len(reach) > 6
                                                                else "") + ".")
    if agent.access_policy == "AnyMultiTenant" and agent.auth_mode != "None":
        ctx.add("SEC-008", agent, detail="Access control policy is 'Any (multi-tenant)'.",
                line=agent.line_of("accesscontrolpolicy"))
    levels = [("agent settings", s(dig(agent.config, "aISettings", "contentModeration")), None)]
    if agent.gpt is not None:
        levels.append(("agent instructions settings", s(dig(agent.gpt.data, "aISettings", "contentModeration")), agent.gpt))
    for where, level, comp in levels:
        if level.lower() in LOW_MODERATION:
            ctx.add("SEC-007", agent, comp, evidence="contentModeration: " + level,
                    detail="Content moderation in the {} is '{}'.".format(where, level),
                    file=None if comp else agent.config_where,
                    line=lambda: comp.line_of("contentModeration") if comp else agent.config_line("contentModeration"))
    web = agent.gpt is not None and truthy(dig(agent.gpt.data, "gptCapabilities", "webBrowsing"))
    if web:
        ctx.add("SEC-009", agent, agent.gpt, evidence="webBrowsing: true", line=lambda: agent.gpt.line_of("webBrowsing"))
    for comp in agent.components:
        with guard(agent, comp, "Credential check"):
            check_secrets(ctx, agent, comp)
        if comp.active:
            with guard(agent, comp, "Security check"):
                security_component(ctx, agent, comp, web)
    with guard(agent, None, "Credential check"):
        check_agent_secrets(ctx, agent)
    check_custom_tools(ctx, agent)
    if agent.gpt is not None and RE_ACCESS_TOKEN.search(s(mapping(agent.gpt.data).get("instructions"))):
        ctx.add("SEC-006", agent, agent.gpt, evidence="User.AccessToken in the instructions",
                detail="Instructions go to the language model, so the token becomes part of the prompt.",
                line=lambda: agent.gpt.line_of("AccessToken"))
    for comp in active(agent, "AgentDialog"):
        with guard(agent, comp, "Security check"):
            if RE_ACCESS_TOKEN.search(s(dig(comp.data, "settings", "instructions"))):
                ctx.add("SEC-006", agent, comp, evidence="User.AccessToken in the child agent's instructions",
                        detail="Instructions go to the language model, so the token becomes part of the prompt.",
                        line=lambda: comp.line_of("AccessToken"))


def security_component(ctx, agent, comp, web):
    for node in iter_dicts(comp.data):
        kind = s(node.get("kind"))
        mode = s(dig(node, "connectionProperties", "mode"))
        if mode.lower() == "maker":
            ctx.add("SEC-003", agent, comp, evidence="connectionReference: {} (mode: Maker)".format(
                s(node.get("connectionReference"))), line=lambda: comp.line_of("mode: Maker", "Maker"))
        if kind == "HttpRequestAction":
            check_http(ctx, agent, comp, node)
        if kind == "SearchAndSummarizeContent":
            level = s(node.get("moderationLevel"))
            if level.lower() in LOW_MODERATION:
                ctx.add("SEC-007", agent, comp, evidence="moderationLevel: " + level,
                        detail="A generative answers node lowers moderation to '{}'.".format(level),
                        line=lambda: comp.line_of("moderationLevel"))
            if truthy(node.get("webBrowsing")) and not web:
                ctx.add("SEC-009", agent, comp, evidence="webBrowsing: true", line=lambda: comp.line_of("webBrowsing"))
        if kind in ("SendActivity", "Question", "LogCustomTelemetryEvent", "AdaptiveCardPrompt", "CSATQuestion"):
            if RE_ACCESS_TOKEN.search(node_text(node)):
                ctx.add("SEC-006", agent, comp, evidence="User.AccessToken in a {} node".format(kind),
                        detail="The token is shown to the user or written to telemetry.",
                        line=lambda: comp.line_of_id(s(node.get("id"))) or comp.line_of("AccessToken"))


RE_FORMULA_STRING = re.compile(r'\s*"((?:[^"]|"")*)"\s*(&)?')


def url_head(url):
    """
    The constant start of a request URL: its literal text, or the string literals a Power Fx formula starts with
    (="http://" & "api.contoso.com/x"); otherwise the first string literal in it.
    """
    literal = literal_value(url)
    if literal is not None:
        return literal
    prefix = formula_prefix(url)
    if prefix is not None:
        return prefix
    return (re.findall(r'"([^"]*)"', url) or [url])[0]


def formula_prefix(url):
    """The string literals a Power Fx formula starts with, joined (="http://" & "a.com" & Topic.X), or None."""
    if not url.lstrip().startswith("="):
        return None
    parts, pos = [], url.index("=") + 1
    while True:
        match = RE_FORMULA_STRING.match(url, pos)
        if match is None:
            break
        parts.append(match.group(1).replace('""', '"'))
        pos = match.end()
        if not match.group(2):
            break
    return "".join(parts) if parts else None


# Functions whose result can be one of their arguments as written: a URL literal there can start the request URL.
URL_RESULT_FUNCTIONS = {"if", "switch", "coalesce", "iferror", "trim", "trimends", "lower", "upper", "proper", "text"}


def formula_strings(formula):
    """
    (text, whether it can start the formula's result) of each string literal of a Power Fx formula ("" escapes a
    quote). A literal can start the result at the very start, as an argument of a function that can return it
    (URL_RESULT_FUNCTIONS: If, Switch, Coalesce, IfError, Trim...), as the first part of Concatenate or of a grouping
    parenthesis (="http://a"), when that call can itself start the result. Literals joined by '&' at the same call level, or passed one after the other to
    Concatenate, are one text ("ht" & "tp://a.com", Concatenate("http", "://a.com")). Function calls are tracked on a
    stack; one linear pass.
    """
    out, stack, name, previous, i, n = [], [], [], "", 0, len(formula)
    last, join = None, None  # (call depth, index in out) of the literal just read, and of one followed by '&'

    def at_start():
        if not stack:
            return previous in ("", "=")
        function, starts = stack[-1]
        return starts and (function in URL_RESULT_FUNCTIONS and previous in "(," or
                           function in ("concatenate", "") and previous == "(")  # "": a grouping parenthesis
    while i < n:
        char = formula[i]
        if char == '"':
            parts, j = [], i + 1
            while True:
                close = formula.find('"', j)
                if close < 0:
                    return [("".join(texts), starts) for texts, starts in out]  # unterminated: not a literal
                parts.append(formula[j:close])
                if formula[close + 1:close + 2] != '"':
                    break
                parts.append('"')
                j = close + 2
            text = "".join(parts)
            if join is not None and join[0] == len(stack):
                out[join[1]][0].append(text)  # parts are joined once at the end (linear)
                last = join
            else:
                out.append(([text], at_start()))
                last = (len(stack), len(out) - 1)
            join, previous, name, i = None, '"', [], close + 1
            continue
        if char.isalnum() or char in "_.":
            name.append(char)
            last = join = None
        elif not char.isspace():
            join = last if previous == '"' and (char == "&" or char == "," and stack and stack[-1][0] == "concatenate") \
                else None
            last = None
            if char == "(":
                stack.append(("".join(name).lower(), at_start()))
            elif char == ")" and stack:
                stack.pop()
            name = []
            previous = char
        elif name and formula[i + 1:i + 2] != "(":
            name = []  # 'If (' still names the call
        i += 1
    return [("".join(texts), starts) for texts, starts in out]


def url_branches(url):
    """
    The URL starts a request can take: the literal URL; for a formula, the literals it starts with, plus every string
    literal that can start its result and begins a URL: a branch of If or Switch (If(c, "https://a", "http://b")), a
    fallback (Coalesce(Global.Base, "http://localhost")) or the first part of Concatenate. A URL passed to a function that
    embeds it (EncodeUrl, Substitute) or added after '&' is a value inside the URL, not its start.
    """
    literal = literal_value(url)
    if literal is not None:
        return [literal]
    if not url.lstrip().startswith("="):
        return [url]  # text with {interpolation}: its scheme and host are written out
    prefix = formula_prefix(url)
    heads = [prefix] if prefix else []
    heads += [text for text, starts in formula_strings(url) if starts and re.match(r"(?i)^\s*https?://", text)]
    return heads


RE_VARIABLE_NAME = r"(?:init:)?(Topic|Global)\.(?:'([^']+)'|([A-Za-z_]\w*))"
RE_VARIABLE = re.compile(r"^\s*" + RE_VARIABLE_NAME + r"\s*$", re.I)
RE_URL_VARIABLE = re.compile(r"^\s*(?:=\s*|\{\s*)" + RE_VARIABLE_NAME, re.I)  # =Topic.Url & "/x", {Global.Base}/x


def variable_key(match):
    return (match.group(1) + "." + (match.group(2) or match.group(3))).lower() if match else None


def unsafe_url_starts(branches):
    """(first plain http:// start, first local host start) among URL starts."""
    plain_http = local = None
    for branch in branches:
        if plain_http is None and re.match(r"(?i)^\s*http://", branch or ""):
            plain_http = branch
        host_match = re.match(r"(?i)^\s*(https?)://(\[[^\]]+\]|[^/:\s?#]+)", branch or "")
        if local is None and host_match and RE_LOCAL_HOST.match(host_match.group(2)):
            local = branch
    return plain_http, local


def assigned_url_starts(agent, comp, key):
    """
    unsafe_url_starts of the values assigned to a variable: a topic variable by SetVariable in the same component, a
    global variable by SetVariable in any active component or as its default value. Indexed once per agent (and per
    component for topic variables), so many requests stay linear. Values from outside the agent are not known.
    """
    cache = agent.__dict__.setdefault("_assigned_urls", {})

    def index(comps, scope):
        values = collections.defaultdict(list)
        for c in comps:
            for node in iter_dicts(c.data):
                if s(node.get("kind")) in ("SetVariable", "SetTextVariable"):
                    name = variable_key(RE_VARIABLE.match(s(node.get("variable"))))
                    if name and name.startswith(scope):
                        values[name].append(s(node.get("value")))
            if scope == "global." and c.kind in ("GlobalVariableComponent", "Variable"):
                data = mapping(c.data)
                variable = mapping(data.get("variable")) or data
                # Its own name (a renamed variable keeps its file name and schema), as check_secrets reads it.
                name = s(variable.get("name")) or s(data.get("name")) or c.stem
                if name:
                    values["global." + name.lower()].append(s(variable.get("defaultValue")))
        return {name: unsafe_url_starts(b for v in found if v for b in url_branches(v)) for name, found in values.items()}
    if key.startswith("global."):
        if "global" not in cache:
            cache["global"] = index(list(active(agent)) + agent.of_kind("GlobalVariableComponent", "Variable"), "global.")
        return cache["global"].get(key, (None, None))
    if id(comp) not in cache:
        cache[id(comp)] = index([comp], "topic.")
    return cache[id(comp)].get(key, (None, None))


def check_http(ctx, agent, comp, node):
    url = s(node.get("url"))
    head = url_head(url)
    line = (lambda: comp.line_of_id(s(node.get("id"))) or comp.line_of("url:"))
    plain_http, local = unsafe_url_starts(url_branches(url))  # also when the host comes from a variable
    start = variable_key(RE_URL_VARIABLE.match(url))
    if start and (plain_http is None or local is None):  # the URL starts with a variable: what the agent assigns to it
        assigned = assigned_url_starts(agent, comp, start)
        plain_http, local = plain_http or assigned[0], local or assigned[1]
    if plain_http is not None or local is not None:
        shown = head if head in (plain_http, local) else plain_http if plain_http is not None else local
        ctx.add("SEC-005", agent, comp, evidence="url: " + (shown if shown in url_branches(url) or not start else
                                                            "{} (set to {})".format(head, shown)), line=line)
    text = node_text(node)
    if RE_ACCESS_TOKEN.search(url):
        ctx.add("SEC-006", agent, comp, evidence="User.AccessToken in the request URL",
                detail="Tokens in URLs end up in server and proxy logs. Send it in an Authorization header instead.", line=line)
    elif RE_ACCESS_TOKEN.search(text) and plain_http:
        ctx.add("SEC-006", agent, comp, evidence="User.AccessToken sent over http://", line=line)


def check_custom_tools(ctx, agent):
    """One SEC-010 per custom connector or MCP server, listing the tools that use it."""
    used = collections.OrderedDict()
    for comp in active(agent, "TaskDialog"):
        action = mapping(dig(comp.data, "action"))
        if s(action.get("kind")) not in ("InvokeExternalAgentTaskAction", "InvokeConnectorTaskAction"):
            continue
        logical = s(action.get("connectionReference"))
        connector = agent.inventory.connection_refs.get(logical.lower(), "") or logical
        api = re.search(r"shared_[A-Za-z0-9_-]+", connector)
        if api and "-5f" in api.group(0).lower():
            mcp = s(dig(action, "operationDetails", "kind")) == "ModelContextProtocolMetadata"
            used.setdefault((api.group(0), mcp), []).append(comp)
    for (api, mcp), comps in used.items():
        names = ", ".join("'{}'".format(display_name(c)) for c in comps[:4])
        ctx.add("SEC-010", agent, comps[0], evidence="connector: " + api,
                detail="Custom {} used by {} tool(s): {}{}.".format("MCP server" if mcp else "connector", len(comps), names,
                                                                    " and more" if len(comps) > 4 else ""),
                line=lambda: comps[0].line_of("connectionReference"))


_LINE_INDEX = [None, (), ()]  # the last text looked up: (text, line start offsets, lines), so lookups share one split


def line_containing(text, *needles):
    """
    1-based line of the first line containing every needle, or None (lines as str.splitlines counts them). The longest
    needle is found with str.find over the whole text and only lines holding it are checked; the text is split once.
    """
    text = text or ""
    if _LINE_INDEX[0] is not text:
        lines = text.splitlines()
        starts, offset = [], 0
        for line in text.splitlines(True):
            starts.append(offset)
            offset += len(line)
        _LINE_INDEX[:] = [text, starts, lines]
    _, starts, lines = _LINE_INDEX
    if not lines:
        return None
    key = max(needles, key=len) if needles else ""
    pos = text.find(key)
    while pos >= 0:
        index = bisect.bisect_right(starts, pos) - 1
        if index >= len(lines):
            return None
        if all(needle in lines[index] for needle in needles):
            return index + 1
        if index + 1 >= len(starts):
            return None
        pos = text.find(key, starts[index + 1])  # a later match on this line would also run past its end
    return None


RE_KEY_BODY_LINE = re.compile(r"^[A-Za-z0-9+/=]{8,}$")


def key_body(line):
    """A private key body line without the comment, list or quote marks around it (# MIIE..., "MIIE...",), or None."""
    body = line.strip().lstrip("#\"'- \t").rstrip(" \t\"',")
    return body if RE_KEY_BODY_LINE.match(body) else None


def key_bodies(line):
    """
    The private key body parts of one line: the whole line when it is one body line, else (a key folded into spaces)
    each part that is key material (base64 with a digit, '+' or '/', as for key detection), never plain words.
    """
    body = key_body(line)
    if body:
        return [body]
    return [part for part in filter(None, map(key_body, line.split())) if re.search(r"[0-9+/]", part)]


def private_key_lines(text):
    """
    The base64 body parts (8+ characters, see key_bodies) of every complete private key block in 'text': from the last
    BEGIN ... PRIVATE KEY marker before an END ... PRIVATE KEY marker, written on lines, on one line with escaped line
    breaks, or folded into spaces. A marker without its END records nothing.
    """
    out, pos = [], 0
    while True:
        begin = RE_PEM_BEGIN.search(text, pos)
        if begin is None:
            return out
        end = RE_PEM_END.search(text, begin.end())
        if end is None:
            return out
        for later in RE_PEM_BEGIN.finditer(text, begin.end(), end.start()):  # a marker quoted earlier is not the key
            begin = later
        for line in re.split(r"\r?\n|\\r\\n|\\n", text[begin.end():end.start()]):
            out.extend(key_bodies(line))
        pos = end.end()


def credential_reporter(ctx, agent, comp=None, file=None, text=None):
    """report(label, value, needle=None, line=None, where=None): one SEC-004 per distinct value in one source."""
    reported, decoded = set(), set()
    source = text if text is not None else (comp.text if comp is not None else None)

    def report(label, value, needle=None, line=None, where=None, context=None):
        """'context': the decoded string the value was found in, when the source writes it escaped."""
        record = getattr(ctx, "record_value", None)  # CredentialCollector (--show-finding) keeps the raw value to mask it
        if record is not None and label == "private key" and context and context not in decoded:
            decoded.add(context)  # every decoded string once: each key's body, also when its marker was reported
            for part in private_key_lines(context):
                record(part)
        if value in reported:
            return
        reported.add(value)
        if record is not None:
            record(value)
            if label == "private key":  # the body too, so a copy of it is masked in any field
                for part in private_key_lines(source or ""):
                    record(part)
        if line is None and where is None:  # a finding in another file (where) has no line to look up in this text
            # Key and value together pin the line; either alone can match an earlier prompt or message.
            head = value[:24]
            line = (lambda: (needle and line_containing(source, needle, head)) or line_containing(source, head) or
                    (needle and line_containing(source, needle)) or None)
        ctx.add("SEC-004", agent, comp, evidence="{}: {}".format(label, redact(value)), line=line, file=where or file,
                identity=value)

    return report


def parsed_credentials(report, data):
    """
    Credentials in parsed content: in any string (also unquoted 'client_secret=...' assignments, as in form-encoded
    bodies), and as the value of any credential-named property.
    """
    for path, value in iter_strings(data):
        for _start, label, secret in secret_hits(value):
            report(label, secret, context=value)
        # In Power Fx ('=...') '=' compares: only a formula that is a plain string literal is text to search.
        text = literal_value(value) if value.lstrip().startswith("=") else value
        if text and ("=" in text or ":" in text):
            for match in RE_INLINE_ASSIGNMENT.finditer(text):
                colon = "=" not in text[match.end(1):match.start(2)]
                if re.match(r"\w+\(", match.group(2)) or (colon and not secret_shaped(match.group(2))):
                    continue  # 'key: value' in a message is often prose ('Password: 8+ characters'); 'key=value' is not
                literal = credential_literal(match.group(1), match.group(2)) if plausible_unquoted(match.group(2)) \
                    else None
                if literal:
                    report("credential assignment '{}'".format(match.group(1)), literal)
    return [(path, value) for path, value in iter_strings(data) if path]


def property_credentials(report, strings):
    for path, value in strings:
        if len(path) >= 3 and path[-2].lower() == "binding" and path[-3].lower() == "output":
            continue  # an output binding names the variable that receives the value; it is never a literal
        # A parsed value without '=' is text: 'Global.ApiKey' there is the literal sent, not a variable (output
        # bindings, the only place a bare name is a reference, are skipped above).
        literal = credential_literal(path[-1], value, references=False)
        if literal:
            report("credential in property '{}'".format(path[-1]), literal, needle=path[-1])


RE_SCOPED_NAME = re.compile(r"^(?:Global|Topic|System|User|Env)(?:\.\w+)+$")


RE_PLAIN_KEY = re.compile(r"^(-\s+)?([\w.-]+)\s*:")


def output_binding_lines(text):
    """
    Line numbers inside an 'output:' -> 'binding:' block of YAML, where values name variables: key lines, comments, and
    lines of a commented-out block (a run of comments is read as the YAML it disables). One pass: block-scalar content is
    skipped as in yaml_comments, and a comment finds its enclosing key by bisecting the (strictly increasing) indents.
    """
    out = set()
    indents, keys, binding = [], [], []  # enclosing keys: column, name, whether it is an output binding block
    run = None  # keys inside the current run of comment lines: (column, name, is binding block)
    block_indent = None
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" \t"))
        if block_indent is not None:
            if not stripped or indent > block_indent:
                continue
            block_indent = None
        if not stripped:
            continue
        if stripped.startswith("#"):
            content = stripped[1:]
            column = indent + 1 + len(content) - len(content.lstrip(" "))
            run = [] if run is None else run
            while run and run[-1][0] >= column:
                run.pop()
            if run:
                parent, parent_binding = run[-1][1], run[-1][2]
            else:
                # The '#' sits at the entry's indentation, or at column 0 before commented code: either place counts
                # (this only ever exempts variable names, never a literal).
                at_hash, at_text = bisect.bisect_left(indents, indent), bisect.bisect_left(indents, column)
                depth = at_text if at_text and binding[at_text - 1] else at_hash
                parent, parent_binding = (keys[depth - 1], binding[depth - 1]) if depth else ("", False)
            if parent_binding:
                out.add(number)
            key = RE_PLAIN_KEY.match(content.strip())
            if key:
                name = key.group(2).lower()
                run.append((column + len(key.group(1) or ""), name, name == "binding" and parent == "output"))
            continue
        run = None
        key = RE_PLAIN_KEY.match(stripped)
        column = indent + len(key.group(1) or "") if key else indent
        while indents and indents[-1] >= column:
            indents.pop(), keys.pop(), binding.pop()
        parent, parent_binding = (keys[-1], binding[-1]) if keys else ("", False)
        if parent_binding:
            out.add(number)
        if key:
            name = key.group(2).lower()
            indents.append(column), keys.append(name), binding.append(name == "binding" and parent == "output")
        if RE_BLOCK_START.search(stripped):
            rest = stripped[1:].lstrip() if stripped.startswith("- ") else stripped
            block_indent = indent + (len(stripped) - len(rest)) if ":" in rest else indent
    return out


def comment_credentials(report, text):
    """Commented-out credentials: the YAML parser drops comments, so they are read from the raw text."""
    bindings, state = None, {}
    for number, comment in yaml_comments(text or ""):
        for line, label, value in line_credentials(comment, number, state):
            if RE_SCOPED_NAME.match(value):  # a commented-out output binding names a variable, not a credential
                bindings = output_binding_lines(text) if bindings is None else bindings
                if line in bindings:
                    continue
            report(label + " in a comment", value, line=line)


def is_comment_only(text):
    lines = [line.strip() for line in (text or "").splitlines()]
    return any(lines) and all(not line or line.startswith("#") or line in ("---", "...") for line in lines)


def check_secrets(ctx, agent, comp):
    report = credential_reporter(ctx, agent, comp)
    strings = parsed_credentials(report, comp.data)
    for node in iter_dicts(comp.data):
        kind = s(node.get("kind"))
        if kind == "HttpRequestAction":
            for name, value in mapping(node.get("headers")).items():
                literal = literal_value(value)
                if is_credential_header(name) and literal and not is_value_placeholder(literal) and \
                        len(literal.replace(" ", "")) >= 6 and not re.match(r"(?i)^(?:bearer|basic)\s*$", literal):
                    report("credential in HTTP header '{}'".format(name), literal, needle=str(name))
        elif kind == "ManualTaskInput":
            literal = literal_value(node.get("value"))
            name = s(node.get("propertyName")).strip("'\"")
            if CREDENTIAL_NAME.search(name) and literal and not is_value_placeholder(literal) and not is_ui_label(literal):
                report("credential in tool input '{}'".format(name), literal, needle=name)
        elif kind in ("SetVariable", "SetTextVariable"):
            # The name without the first-assignment prefix and scope (init:Topic.) and Power Fx identifier quotes ('ApiKey').
            target = re.sub(r"^\s*(?:init:)?[A-Za-z]+\.", "", s(node.get("variable"))).strip().strip("'")
            literal = literal_value(node.get("value"))
            if CREDENTIAL_NAME.search(target) and literal and not is_value_placeholder(literal) and not is_ui_label(literal):
                report("credential assigned to variable '{}'".format(target), literal, needle=target)
    if comp.kind in ("GlobalVariableComponent", "Variable"):
        data = mapping(comp.data)
        variable = mapping(data.get("variable")) or data
        name = s(variable.get("name")) or comp.stem
        literal = literal_value(variable.get("defaultValue"))
        if CREDENTIAL_NAME.search(name) and literal and not is_value_placeholder(literal) and not is_ui_label(literal):
            report("credential as default value of variable '{}'".format(name), literal, needle="defaultValue")
    property_credentials(report, strings)
    if comp.data is not None or is_comment_only(comp.text):  # unparsed text gets a raw-text pass (Tree.unmodelled)
        comment_credentials(report, comp.text)
    if comp.meta_file and comp.meta is not None:  # botcomponent.xml / .yml: every property, and its comments
        meta_report = credential_reporter(ctx, agent, comp, file=comp.meta_file, text=comp.meta_text or "")
        property_credentials(meta_report, parsed_credentials(meta_report, comp.meta))
        if comp.meta_file.lower().endswith(".xml"):
            xml_comment_credentials(meta_report, comp.meta_text)
        else:
            comment_credentials(meta_report, comp.meta_text)


def check_agent_secrets(ctx, agent, sources=None):
    """Credentials in the agent's own files: settings.mcs.yml, or bot.xml / bot.yml and configuration.json."""
    for where, data, text, is_yaml in (agent.sources if sources is None else sources):
        report = credential_reporter(ctx, agent, file=where, text=text)
        property_credentials(report, parsed_credentials(report, data))
        if is_yaml:
            comment_credentials(report, text)
        elif where.lower().endswith(".xml"):
            xml_comment_credentials(report, text)


def xml_comment_credentials(report, text):
    """Commented-out XML (<!-- ... -->): the parser drops comments, so they get the raw-text check. Linear."""
    text, pos, line, counted = text or "", 0, 1, 0
    while True:
        start = text.find("<!--", pos)
        if start < 0:
            return
        end = text.find("-->", start + 4)
        stop = len(text) if end < 0 else end
        line += text.count("\n", counted, start)
        counted = start
        for number, label, value in text_credentials(text[start + 4:stop]):
            report(label + " in a comment", value, line=line + number - 1)
        pos = stop + 3


def json_every_pair(text):
    """
    JSON that strict_json refuses for a repeated key, with every pair kept and its escapes decoded: an object with
    repeated keys becomes {"repeated keys": [{key: value}, ...]}, so each value is checked under its own key. None when
    the text is not JSON at all.
    """
    def pairs(items):
        keys = [key for key, _value in items]
        return dict(items) if len(set(keys)) == len(keys) else {"repeated keys": [{key: value} for key, value in items]}
    try:
        data = json.loads(text, object_pairs_hook=pairs)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else {"content": data}


def check_raw_credentials(ctx, agent, where, text, rel="", stem=""):
    """
    Credentials in content that was read but not modelled (extra copies of an entry, files that could not be parsed,
    components without metadata): parsed checks when the text is a YAML or JSON mapping, otherwise a raw-text pass.
    """
    data = None
    if not rel.lower().endswith(".xml"):
        try:
            data = strict_json(text) if rel.lower().endswith(".json") else load_yaml(text)
        except (ValueError, RecursionError):  # UnsupportedYaml is a ValueError
            data = json_every_pair(text) if rel.lower().endswith(".json") else None
    if isinstance(data, dict) and not too_deep(data):
        comp = Component("", s(data.get("kind")), "", "unreviewed content", "", True, data, where, text, stem=stem)
        check_secrets(ctx, agent, comp)
        return
    report = credential_reporter(ctx, agent, file=where, text=text)
    for number, label, value in text_credentials(text):
        report(label, value, line=number)


def check_grounding(ctx, agent):
    gpt = agent.gpt
    instructions = s(mapping(gpt.data).get("instructions")) if gpt is not None else ""
    if agent.generative and (gpt is not None or agent.format != "mcs") and not instructions:
        ctx.add("RAI-002", agent, gpt, detail="Generative orchestration is on and the instructions are empty.")
    if len(instructions) > 8000:
        ctx.add("RAI-003", agent, gpt, detail="Instructions are {:,} characters long.".format(len(instructions)),
                line=gpt.line_of("instructions"))
    if agent.description is not None and gpt is not None:
        if not agent.description.strip():
            ctx.add("RAI-004", agent, gpt)
        elif len(agent.description) > 1024:
            ctx.add("RAI-005", agent, gpt, detail="Description is {:,} characters long.".format(len(agent.description)))
    use_model = truthy(dig(agent.config, "aISettings", "useModelKnowledge")) or (
        gpt is not None and truthy(dig(gpt.data, "aISettings", "useModelKnowledge")))
    knowledge = [c for c in active(agent) if c.kind == "KnowledgeSourceConfiguration" or c.ctype == "14"]
    if agent.generative and use_model and knowledge:
        ctx.add("RAI-001", agent, detail="'Allow ungrounded responses' is on and the agent has {} knowledge source(s).".format(
            len(knowledge)), file=agent.config_where, line=agent.config_line("useModelKnowledge"))


def orchestrator_choices(agent):
    """
    {owner: topics, tools and agents that orchestrator chooses from}, in one pass: the agent's own ('') and each child
    agent's (its folder name), every child agent with a list (possibly empty).
    """
    choices = collections.OrderedDict([("", [])])
    for comp in active(agent):
        if comp.owner:
            choices.setdefault(comp.owner, [])
        if comp.kind == "AdaptiveDialog" and comp.trigger_kind == "OnRecognizedIntent" or \
                comp.kind in ("TaskDialog", "AgentDialog") or comp.kind == "GptComponentMetadata" and comp is not agent.gpt:
            choices.setdefault(comp.owner, []).append(comp)
    return choices


def check_orchestration(ctx, agent):
    if agent.generative:
        choices = orchestrator_choices(agent)
        for owner in [""] + sorted(owner for owner in choices if owner):
            check_choices(ctx, agent, owner, choices[owner])
        for comp in active(agent, "KnowledgeSourceConfiguration"):
            with guard(agent, comp, "Orchestration check"):
                if not comp.description and not s(dig(comp.data, "description")):
                    ctx.add("ORC-009", agent, comp)
    check_trigger_phrases(ctx, agent)


def check_choices(ctx, agent, owner, choices):
    described = []
    for comp in choices:
        with guard(agent, comp, "Orchestration check"):
            desc = description_of(comp)
            misplaced = comp.kind == "AdaptiveDialog" and not s(mapping(comp.data).get("modelDescription")) and (
                s(comp.trigger.get("modelDescription")) or s(dig(comp.trigger, "intent", "modelDescription")))
            if misplaced:
                ctx.add("ORC-002", agent, comp, evidence="beginDialog.modelDescription",
                        line=lambda: comp.line_of("modelDescription"))
                continue
            if comp.is_template:
                described.append((comp, desc))
                continue
            if not desc:
                ctx.add("ORC-001", agent, comp)
                continue
            described.append((comp, desc))
            name = display_name(comp)
            if len(words(desc)) < 4 or norm_text(desc) == norm_text(name):
                ctx.add("ORC-004", agent, comp, evidence=desc, limit=120,
                        line=lambda: comp.line_of("modelDescription", "description"))
    check_duplicates(ctx, agent, described)
    if len(choices) > 40:
        kinds = collections.Counter("topics" if c.kind == "AdaptiveDialog" else "tools" if c.kind == "TaskDialog"
                                    else "agents" for c in choices)
        ctx.add("ORC-005", agent, detail="{}{} choices: {}.".format(
            "In child agent '{}': ".format(owner) if owner else "", len(choices),
            ", ".join("{} {}".format(v, k) for k, v in sorted(kinds.items()))))


def check_duplicates(ctx, agent, described):
    """Exact duplicates only: long descriptions that share boilerplate but name different products are not ambiguous."""
    seen_names, seen_desc = {}, {}
    for comp, desc in described:
        name = norm_text(display_name(comp))
        if name and name in seen_names:
            first = seen_names[name]
            ctx.add("ORC-003", agent, comp, evidence="same name as {}".format(component_label(first)),
                    related=(first, lambda: None))
            continue
        seen_names.setdefault(name, comp)
        key = norm_text(desc)
        if len(key.split()) >= 3 and key in seen_desc:
            first = seen_desc[key]
            ctx.add("ORC-003", agent, comp, evidence="same description as {}".format(component_label(first)),
                    line=lambda: comp.line_of("modelDescription", "description"),
                    related=(first, lambda: first.line_of("modelDescription", "description")))
            continue
        seen_desc.setdefault(key, comp)


def check_trigger_phrases(ctx, agent):
    phrases = collections.defaultdict(list)
    originals = {}  # first phrase as written: the evidence, so credential values in it can be masked
    for comp in active(agent, "AdaptiveDialog"):
        with guard(agent, comp, "Trigger phrase check"):
            trigger_phrases_component(ctx, agent, comp, phrases, originals)
    for key, comps in sorted(phrases.items()):
        if len(comps) > 1:
            names = ", ".join("'{}'".format(display_name(c)) for c in comps[:4])
            ctx.add("ORC-007", agent, comps[1], evidence=originals[key], detail="Used by topics {}.".format(names),
                    line=lambda: comps[1].line_of(key) or comps[1].line_of("triggerQueries"),
                    severity=None if not agent.generative else "Info")


def trigger_phrases_component(ctx, agent, comp, phrases, originals):
    if comp.trigger_kind != "OnRecognizedIntent":
        return
    queries = [s(q) for q in as_list(dig(comp.trigger, "intent", "triggerQueries")) if s(q)]
    seen = set()  # each component is read once, so a phrase repeated in it is listed for it once (linear)
    for query in queries:
        key = norm_text(query)
        if key and key not in seen:
            seen.add(key)
            phrases[key].append(comp)
            originals.setdefault(key, query)
    if agent.generative or comp.is_template:
        return
    if len(queries) < 5:
        ctx.add("ORC-006", agent, comp, detail="{} trigger phrase(s).".format(len(queries)),
                line=lambda: comp.line_of("triggerQueries"))
    odd = [q for q in queries if len(q.split()) == 1 or len(q.split()) > 10]
    if odd:
        ctx.add("ORC-008", agent, comp, pieces=odd[:5], limit=60,
                detail="{} of {} phrases are single words or longer than 10 words.".format(len(odd), len(queries)),
                line=lambda: comp.line_of(odd[0]))


class UnreadableKeys:
    """
    Whether a (lower-case) schema name may be a component of the agent that could not be read: a solution component
    folder, a clone file's own schema-prefixed name, or <agent schema>.<folder word>.<file stem>. The parts that do not
    depend on the agent are computed once per root, so agents that share a solution root do not repeat the work.
    """

    def __init__(self, shared, stems, word_stems, schema):
        self.shared, self.stems, self.word_stems = shared, stems, word_stems
        self.prefix = fold_name(schema) + "."

    def __contains__(self, key):
        key = fold_name(key)
        return key in self.shared or (key.startswith(self.prefix) and
                                      (key in self.stems or key[len(self.prefix):] in self.word_stems))


def fold_name(text):
    """Lower case that does not depend on where a name is cut: Python lower-cases a final Greek sigma to its final form,
    the only context-dependent rule, so both forms compare as one."""
    return text.lower().replace("\u03c2", "\u03c3")


def unreadable_components(agent):
    """(schema names of the agent's components that could not be read, whether a whole folder could not be listed)."""
    cache = agent.tree.__dict__.setdefault("_unreadable_keys", {})
    key = (agent.root, len(agent.tree.unreadable))
    if key not in cache:
        shared, stems, word_stems, folder_gap = set(), set(), set(), False
        for rel in agent.tree.unreadable_under(agent.root):
            tail = rel[len(agent.root):]
            parts = [p for p in tail.split("/") if p]
            if tail.endswith("/") or not parts:
                folder_gap = True
            elif len(parts) >= 2 and parts[0].lower() == "botcomponents":
                shared.add(fold_name(parts[1]))
            elif parts[-1].lower().endswith(".mcs.yml"):
                stem = parts[-1][:-len(".mcs.yml")]
                folder = parts[0].lower() if len(parts) > 1 else ""
                if folder == "agents" and len(parts) >= 3 and parts[-1].lower() == "agent.mcs.yml":
                    stem = parts[1]
                stems.add(fold_name(stem))
                word_stems.add(fold_name("{}.{}".format(MCS_FOLDER_WORDS.get(folder, folder or "component"), stem)))
        cache[key] = (shared, stems, word_stems, folder_gap)
    shared, stems, word_stems, folder_gap = cache[key]
    return UnreadableKeys(shared, stems, word_stems, agent.schema), folder_gap


def references_component(ctx, agent, comp, unreadable, folder_gap, inbound, assigned_globals, global_reads, texts,
                          unverified):
    ids = set()
    for node in iter_dicts(comp.data):
        if "id" in node:
            ids.add(s(node.get("id")))
    for path, value in iter_strings(comp.data):
        target = RE_GLOBAL_TARGET.match(value)
        # Assigned: a 'variable' target or an output binding. An input binding passes a value in (it is a read).
        if target and path and (path[-1] == "variable" or (len(path) >= 2 and path[-2] in ("output", "outputs")) or
                                (len(path) >= 3 and path[-2] == "binding" and path[-3] in ("output", "outputs"))):
            assigned_globals.add(target.group(1).lower())
            continue
        for match in RE_GLOBAL_READ.finditer(value):
            global_reads.setdefault(match.group(1).lower(), (comp, match.group(1)))
        for match in RE_COMPONENT_REF.finditer(value):
            target = match.group(1)
            if resolve(agent, target) is not None or target.lower() in unreadable or folder_gap:
                continue  # found, or it may exist but could not be read (SCN-001 reports it)
            if target.split(".", 1)[0].lower() == agent.schema.lower():
                ctx.add("REF-009", agent, comp, evidence="{}: '{}'".format(path[-1] if path else "text", target),
                        line=lambda t=target: comp.line_of("'" + t + "'"))
        texts.append((comp, value))
    for node in iter_dicts(comp.data):
        kind = s(node.get("kind"))
        if kind in REDIRECT_ACTIONS:
            for target in redirect_targets(node):
                found = resolve(agent, target)
                line = (lambda t=target: comp.line_of(t))
                if found is not None:
                    inbound.add(found.schema.lower())
                    if not found.active:
                        ctx.add("REF-003", agent, comp, evidence="dialog: " + target, line=line)
                    continue
                if target.lower() in unreadable or folder_gap:
                    continue  # the target may exist but could not be read (SCN-001 reports it)
                prefix = target.split(".", 1)[0].lower()
                if prefix == agent.schema.lower():
                    ctx.add("REF-001", agent, comp, evidence="dialog: " + target, line=line)
                elif target.lower() in ctx.collection:
                    STATE.skip(comp.file, "redirects to '{}' in a component collection, which was checked for "
                                          "credentials only and not reviewed with this agent".format(target))
                elif target.lower() not in ctx.known.get(agent.tree, ()):  # another archive is another deployment
                    ctx.add("REF-002", agent, comp, evidence="dialog: " + target, line=line)
        elif kind == "GotoAction":
            target = s(node.get("actionId"))
            if target and target not in ids:
                ctx.add("REF-007", agent, comp, evidence="actionId: " + target, line=lambda: comp.line_of(target))
        # A folder that could not be listed may hold the flow or connection reference, so absence is not proven.
        # Without an inventory (no workflows/ or connectionreferences.mcs.yml in a clone, no solution.xml in a solution)
        # the reference cannot be checked: that is reported once per agent (SCN-001), not passed silently.
        flow = s(node.get("flowId")) if kind in FLOW_ACTIONS and not folder_gap else ""
        if flow and RE_GUID.fullmatch(flow):
            if not agent.inventory.has_flows:
                unverified.setdefault("flow", comp)
            elif flow.lower() not in agent.inventory.flows:
                ctx.add("REF-004", agent, comp, evidence="flowId: " + flow, line=lambda: comp.line_of(flow))
        reference = s(node.get("connectionReference"))
        if reference and not folder_gap and \
                kind in ("InvokeConnectorTaskAction", "InvokeConnectorAction", "InvokeExternalAgentTaskAction"):
            if not agent.inventory.has_connection_refs:
                unverified.setdefault("reference", comp)
            elif reference.lower() not in agent.inventory.connection_refs:
                ctx.add("REF-005", agent, comp, evidence="connectionReference: " + reference,
                        line=lambda: comp.line_of(reference))


def check_references(ctx, agent):
    unreadable, folder_gap = unreadable_components(agent)
    inbound = set()
    defined_globals, assigned_globals, global_reads = set(), set(), {}
    for comp in agent.components:
        if comp.kind in ("GlobalVariableComponent", "Variable"):
            data = mapping(comp.data)
            for name in (s(mapping(data.get("variable")).get("name")), s(data.get("name")), comp.stem,
                         comp.schema.rsplit(".", 1)[-1] if comp.schema else ""):
                if name:
                    defined_globals.add(name.lower())
    texts = []  # (component or None, text) for the "never used" check
    if agent.gpt is not None:
        texts.append((None, s(mapping(agent.gpt.data).get("instructions"))))
    unverified = {}  # "flow" / "reference" -> first component that uses one when the agent has no inventory of them
    for comp in active(agent):
        with guard(agent, comp, "Reference check"):
            references_component(ctx, agent, comp, unreadable, folder_gap, inbound, assigned_globals, global_reads, texts,
                                 unverified)
    if "flow" in unverified:
        STATE.skip(unverified["flow"].file, "calls a flow, but the input has no complete, readable flow inventory (a "
                                            "clone's workflows/ folder, or a solution's solution.xml and "
                                            "customizations.xml; see any item about them), so missing flows (REF-004) "
                                            "could not be checked for this agent")
    if "reference" in unverified:
        STATE.skip(unverified["reference"].file, "uses a connection reference, but the input has no complete, readable "
                                                 "connection reference inventory (a clone's connectionreferences.mcs.yml, "
                                                 "or a solution's solution.xml, customizations.xml and "
                                                 "connectionreferences/; see any item about them), so missing references "
                                                 "(REF-005) could not be checked for this agent")
    # Rules that prove an absence (never set, never used) are unsafe when part of the agent could not be read.
    # Comment-only clone files (uploaded files) are fully read, so they do not count.
    if agent.incomplete or any(c.data is None and (c.text or "").strip() and not is_comment_only(c.text)
                               for c in agent.components):
        return
    for name, (comp, original) in sorted(global_reads.items()):
        if name not in defined_globals and name not in assigned_globals:
            ctx.add("REF-006", agent, comp, evidence="Global." + original, line=lambda: comp.line_of("Global." + original))
    unused = [comp for comp in active(agent, "AdaptiveDialog") if comp.trigger_kind in ("OnSystemRedirect", "OnRedirect")
              and not comp.is_template and comp.schema.lower() not in inbound]
    if not unused:
        return
    mentioned = MentionIndex(texts)
    for comp in unused:
        names = [m for m in (comp.schema.lower(), comp.stem.lower()) if m and len(m) > 3]
        used = [mentioned.elsewhere(m, comp) for m in names]
        if None in used:
            STATE.skip(agent.where, "the 'redirect topic never used' check (REF-008) stopped at its work budget; '{}' and "
                                    "the topics after it were not checked".format(display_name(comp)))
            break
        if not any(used):
            ctx.add("REF-008", agent, comp)


class MentionIndex:
    """
    Whether a name occurs in the text of any owner other than a given one (texts as (owner, text), each owner's texts
    together). All texts are lowered and joined once; each lookup is a C-level search that skips the given owner's
    texts and stops at the first other owner. Lookups share a work budget (MAX_SEARCH_WORK characters), so many names
    over a large agent cannot stall the scan; past it, lookups return None.
    """

    def __init__(self, texts):
        self.owners, self.starts, parts, size = [], [], [], 0
        for owner, text in texts:
            lowered = text.lower()  # can be longer than text ('\u0130' lowers to two characters)
            self.owners.append(owner)
            self.starts.append(size)
            parts.append(lowered)
            size += len(lowered) + 1
        self.text = "\x00".join(parts)
        self.work = 0

    def elsewhere(self, name, owner):
        """True or False, or None once the work budget is used up."""
        self.work += len(self.text) + 1
        if self.work > MAX_SEARCH_WORK:
            return None
        pos = self.text.find(name)
        while pos >= 0:
            k = bisect.bisect_right(self.starts, pos) - 1
            if self.owners[k] is not owner:
                return True
            while k + 1 < len(self.owners) and self.owners[k + 1] is owner:
                k += 1  # skip every text of the given owner at once
            if k + 1 >= len(self.owners):
                return False
            pos = self.text.find(name, self.starts[k + 1])
        return False


TEST_TERM = r"(?:system\.conversation\.)?intestmode"
RE_TEST_ON = re.compile(r"^(?:{t}|{t}\s*=\s*true|true\s*=\s*{t}|{t}\s*<>\s*false)$".format(t=TEST_TERM))
RE_TEST_OFF = re.compile(r"^(?:{t}\s*=\s*false|false\s*=\s*{t}|!\s*{t}|not\(\s*{t}\s*\)|{t}\s*<>\s*true)$".format(t=TEST_TERM))


def without_literals(text):
    """Power Fx text with "strings" replaced by "" and 'quoted names' by x (linear); None when a quote is not closed."""
    out, i = [], 0
    following = {'"': -1, "'": -1}  # next position of each quote, searched again only once passed (linear)
    while True:
        for quote in following:
            if following[quote] != len(text) and following[quote] < i:
                found = text.find(quote, i)
                following[quote] = found if found >= 0 else len(text)
        start = min(following.values())
        if start >= len(text):
            out.append(text[i:])
            return "".join(out)
        quote = text[start]
        out.append(text[i:start])
        j = start + 1
        while True:
            end = text.find(quote, j)
            if end < 0:
                return None
            if text[end + 1:end + 2] == quote:  # doubled quote inside the literal
                j = end + 2
                continue
            break
        out.append('""' if quote == '"' else "x")
        i = end + 1


def test_mode(condition):
    """
    "test" when a Power Fx condition can only be true in the test pane, "production" when it is exactly "not in test
    mode", else None. Mentioning InTestMode is not enough: 'InTestMode || true' also runs in production.
    """
    text = without_literals(condition.strip().lstrip("=").strip())
    # A comment can hide the rest of the condition, so a commented condition is never treated as test-only.
    if text is None or "//" in text or "/*" in text:
        return None
    text = re.sub(r"\s+", " ", text).lower()
    while text.startswith("(") and text.endswith(")") and text.count("(") == 1 and text.count(")") == 1:
        text = text[1:-1].strip()
    if RE_TEST_OFF.match(text):
        return "production"
    if RE_TEST_ON.match(text):
        return "test"
    # Or/Not (as operators or functions), If and Switch can make the condition true outside the test pane.
    if "||" in text or "!" in text or re.search(r"\b(?:or|not)\b|\b(?:if|switch)\s*\(", text):
        return None
    # A top-level conjunction (&& or the And operator) is test-only when one of its terms is; a conjunction inside
    # parentheses can be compared or negated as a whole ('(A && InTestMode) = false').
    parts = split_top_level(text)
    if len(parts) > 1 and any(RE_TEST_ON.match(part.strip()) for part in parts):
        return "test"
    return None


def split_top_level(text):
    """'text' split at '&&' and 'and' outside parentheses (linear)."""
    parts, depth, last = [], 0, 0
    for match in re.finditer(r"&&|\band\b|[()]", text):
        token = match.group(0)
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
        elif depth == 0:
            parts.append(text[last:match.start()])
            last = match.end()
    parts.append(text[last:])
    return parts


def walk_error_topic(ctx, agent, comp, actions, guarded, depth=0):
    if depth > MAX_WALK_DEPTH:  # content deeper than this is already refused (too_deep); never a silent cutoff
        STATE.skip(comp.file, "actions nested more than {} levels deep were not checked for error details".format(
            MAX_WALK_DEPTH))
        return
    for action in as_list(actions):
        action = mapping(action)
        kind = s(action.get("kind"))
        if kind == "ConditionGroup":
            negated_test = False
            for item in as_list(action.get("conditions")):
                item = mapping(item)
                mode = test_mode(s(item.get("condition")))
                negated_test = negated_test or mode == "production"
                walk_error_topic(ctx, agent, comp, item.get("actions"), guarded or mode == "test", depth + 1)
            # The else branch runs only when every condition is false: it is test-only when one condition is exactly
            # "not in test mode".
            walk_error_topic(ctx, agent, comp, action.get("elseActions"), guarded or negated_test, depth + 1)
            continue
        if kind in ("SendActivity", "Question", "AdaptiveCardPrompt") and not guarded and \
                re.search(r"\bError\.Message\b", node_text(action)):
            ctx.add("REL-001", agent, comp, evidence="System.Error.Message in a {} node".format(kind),
                    line=lambda: comp.line_of_id(s(action.get("id"))) or comp.line_of("Error.Message"))
        for key, value in action.items():
            if key not in ("conditions", "elseActions") and isinstance(value, list) and \
                    any(isinstance(v, dict) and "kind" in v for v in value):
                walk_error_topic(ctx, agent, comp, value, guarded, depth + 1)


def check_reliability(ctx, agent):
    for comp in active(agent, "AdaptiveDialog"):
        with guard(agent, comp, "Reliability check"):
            reliability_component(ctx, agent, comp)


def reliability_component(ctx, agent, comp):
    trigger = comp.trigger
    kind = comp.trigger_kind
    if kind == "OnError":
        walk_error_topic(ctx, agent, comp, trigger.get("actions"), False)
    if kind == "OnEscalate":
        handoff = any(s(n.get("kind")).startswith("Transfer") or s(n.get("kind")) in (
            REDIRECT_ACTIONS + FLOW_ACTIONS + ("InvokeConnectorAction", "HttpRequestAction", "InvokeSkillAction"))
            for n in iter_dicts(trigger.get("actions")))
        if not handoff:
            ctx.add("REL-002", agent, comp)
    for action in as_list(trigger.get("actions")):
        action = mapping(action)
        if s(action.get("kind")) in REDIRECT_ACTIONS and not truthy(action.get("disabled")):
            for target in redirect_targets(action):
                if resolve(agent, target) is comp:
                    ctx.add("REL-003", agent, comp, evidence="dialog: " + target, line=lambda: comp.line_of(target))
    if kind == "OnConversationStart" or (comp.is_template and comp.stem.lower().endswith("greeting")):
        for node in iter_dicts(trigger.get("actions")):
            if s(node.get("kind")) == "SendActivity" and "still learning" in node_text(node).lower():
                ctx.add("REL-004", agent, comp, line=lambda: comp.line_of("still learning"))
                break


def technical_strings(comp):
    """(label, value, node) for values that are configuration rather than conversation text."""
    out = []
    for node in iter_dicts(comp.data):
        kind = s(node.get("kind"))
        if kind == "HttpRequestAction":
            for path, value in iter_strings({k: v for k, v in node.items() if k in ("url", "headers", "body")}):
                out.append(("HTTP " + path[0], value, node))
        elif kind == "ManualTaskInput":
            out.append(("tool input '{}'".format(s(node.get("propertyName")).strip("'\"")), s(node.get("value")), node))
        elif kind in ("InvokeConnectorAction", "InvokeFlowAction"):
            for path, value in iter_strings(node.get("input")):
                out.append(("{} input '{}'".format("connector" if kind == "InvokeConnectorAction" else "flow",
                                                   path[-1] if path else "input"), value, node))
        elif kind in ("SetVariable", "SetTextVariable"):
            out.append(("variable '{}'".format(s(node.get("variable"))), s(node.get("value")), node))
        elif kind in ("PublicSiteSearchSource", "SharePointSearchSource") or (kind.endswith("Source") and "site" in node):
            out.append(("knowledge source site", s(node.get("site")), node))
    if comp.kind in ("GlobalVariableComponent", "Variable"):
        data = mapping(comp.data)
        out.append(("default value", s(mapping(data.get("variable")).get("defaultValue") or data.get("defaultValue")), None))
    return out


def check_alm(ctx, agent):
    for comp in active(agent):
        with guard(agent, comp, "ALM check"):
            alm_component(ctx, agent, comp)


def alm_component(ctx, agent, comp):
    for label, value, node in technical_strings(comp):
        if not value:
            continue
        is_http_url = label == "HTTP url"
        for kind, evidence in env_specific(value):
            if kind == "local address" and is_http_url:
                continue  # SEC-005 already reports local addresses in HTTP requests
            ctx.add("ALM-001", agent, comp, evidence=evidence, detail="{} in {}.".format(kind.capitalize(), label),
                    line=lambda: comp.line_of(evidence[:40]))
        if label != "knowledge source site":
            for match in RE_SHAREPOINT.finditer(value):
                if not re.match(r"(?i)https?://(?:" + "|".join(PLACEHOLDER_HOSTS) + r")\.", match.group(0)):
                    ctx.add("ALM-002", agent, comp, evidence=match.group(0), detail="In {}.".format(label),
                            line=lambda: comp.line_of(match.group(0)[:40]))
    if comp.kind in ("AdaptiveDialog", "TaskDialog") and not comp.is_template:
        name = display_name(comp)
        if RE_TEST_NAME.search(name):
            ctx.add("ALM-003", agent, comp, evidence=name)


# References run last: rules that prove an absence must know whether any earlier check stopped on a component.
CHECKS = (check_security, check_grounding, check_orchestration, check_reliability, check_alm, check_references)

# =============================================================================
# Scan
# =============================================================================

class ScanError(Exception):
    pass


def agent_inventory(agent):
    comps = agent.components
    topics = [c for c in comps if c.kind == "AdaptiveDialog"]
    tools = collections.Counter(TASK_ACTION_LABELS.get(s(dig(c.data, "action", "kind")), "tool")
                                for c in comps if c.kind == "TaskDialog" and c.active)
    knowledge = collections.Counter(s(dig(c.data, "source", "kind")) or "knowledge source"
                                    for c in comps if c.kind == "KnowledgeSourceConfiguration" and c.active)
    files = len([c for c in comps if c.ctype == "14"])
    if files:
        knowledge["uploaded file"] += files
    channels = [s(mapping(ch).get("channelId")) for ch in as_list(agent.config.get("channels")) if s(mapping(ch).get("channelId"))]
    connectors = sorted({re.sub(r"^/providers/Microsoft\.PowerApps/apis/", "", v) for v in agent.inventory.connection_refs.values() if v})
    ai = mapping(agent.config.get("aISettings"))
    gpt_data = mapping(agent.gpt.data) if agent.gpt is not None else {}
    model = s(dig(gpt_data, "aISettings", "model", "modelNameHint"))
    return {
        "name": agent.name,
        "schema_name": agent.schema,
        "format": agent.format,
        "location": agent.where,
        "solution": agent.inventory.solution,
        "authentication": AUTH_LABELS.get(agent.auth_mode, agent.auth_mode),
        "require_sign_in": {"Always": True, "AsNeeded": False}.get(agent.auth_trigger),
        "access_policy": agent.access_policy or None,
        "orchestration": "generative" if agent.generative else "classic",
        "instructions_characters": len(s(gpt_data.get("instructions"))),
        "topics": {"active": len([t for t in topics if t.active]), "inactive": len([t for t in topics if not t.active])},
        "tools": dict(sorted(tools.items())),
        "child_agents": len([c for c in comps if c.active and c.kind == "AgentDialog"]),
        "knowledge_sources": dict(sorted(knowledge.items())),
        "global_variables": len([c for c in comps if c.kind in ("GlobalVariableComponent", "Variable")]),
        "channels": channels,
        "connectors": connectors,
        "content_moderation": s(ai.get("contentModeration")) or s(dig(gpt_data, "aISettings", "contentModeration")) or None,
        "allow_ungrounded_responses": truthy(ai.get("useModelKnowledge")) or truthy(dig(gpt_data, "aISettings", "useModelKnowledge")),
        "web_search": truthy(dig(gpt_data, "gptCapabilities", "webBrowsing")),
        "other_agents_can_connect": truthy(agent.config.get("isAgentConnectable")),
        "model_hint": model or None,
    }


def summarize(findings):
    summary = {"critical": 0, "warning": 0, "info": 0, "security": 0, "deployment_blockers": 0, "environment_specific": 0}
    for item in findings:
        summary[item["severity"].lower()] += 1
        if item["severity"] == "Info":
            continue
        if TAG_SECURITY in item["tags"]:
            summary["security"] += 1
        if TAG_BLOCKER in item["tags"]:
            summary["deployment_blockers"] += 1
        if TAG_ENV in item["tags"]:
            summary["environment_specific"] += 1
    return summary


def scan(scan_path, max_per_rule=None):
    """Review every agent under 'scan_path' (a folder, a .zip, or any other file, which stands for its folder)."""
    global STATE
    STATE = ScanState()
    path = os.path.abspath(scan_path)
    if not os.path.exists(long_path(path)):
        raise ScanError("path not found: {}".format(scan_path))
    root = path if os.path.isdir(long_path(path)) or path.lower().endswith(".zip") else os.path.dirname(path)
    if is_link_root(root):
        # Like links inside the input, a linked input is never followed: it can point outside what the user named.
        STATE.skip(root, "the input is a symbolic link or junction, which is never followed; review its target path "
                         "instead")
        trees = []
    elif os.path.isfile(long_path(path)):
        if path.lower().endswith(".zip"):
            info = os.lstat(long_path(path))
            STATE.inputs.add((info.st_dev, info.st_ino))
            tree = zip_tree(path, os.path.basename(path))
            trees = [tree] if tree is not None else []
        else:
            trees = folder_trees(os.path.dirname(path))
    else:
        trees = folder_trees(path)
    ctx = Context(max_per_rule)
    agents, duplicates, seen = [], [], {}
    try:
        orphans_all, found_by_tree = [], []
        for tree in trees:
            report_tree_gaps(tree)
            try:
                found, orphans = discover(tree)
            except STRUCTURE_ERRORS as exc:
                STATE.skip(tree.label or "(folder)", "content could not be read ({}); not reviewed".format(exc.__class__.__name__))
                continue
            found_by_tree.append((tree, found))
            record_agent_files(tree, found, orphans)
            orphans_all += orphans
            for comp in orphans:
                ctx.known[tree].add(comp.schema.lower())
                ctx.collection.add(comp.schema.lower())
            for agent in found:
                ctx.known[tree].add(agent.schema.lower())  # also a package skipped below: its components are in the tree
                ctx.known[tree].update(agent.by_schema)
                key = agent.schema.lower()
                # A package is skipped only when it holds the same agent as its unpacked source; an older or different
                # export (other settings, components or flows) is reviewed on its own.
                if key in seen and tree.kind == "zip" and seen[key].tree.kind == "folder" and \
                        agent_fingerprint(agent) == agent_fingerprint(seen[key]):
                    duplicates.append({"file": tree.label, "agent": agent.label,
                                       "reviewed_from": seen[key].where})
                    agent.duplicate_of = seen[key]
                    continue
                seen.setdefault(key, agent)
                agents.append(agent)
        names = collections.Counter(agent.label for agent in agents)
        for agent in agents:
            if names[agent.label] > 1:
                agent.suffix = " [{}]".format(agent.where)
        for agent in agents:
            report_schema_clashes(agent)
            for check in CHECKS:
                try:
                    check(ctx, agent)
                except STRUCTURE_ERRORS as exc:
                    agent.check_errors = True
                    STATE.skip(agent.where, "{} stopped on unexpected content ({}); results for this agent are "
                                            "incomplete".format(check.__name__, exc.__class__.__name__))
        check_unreviewed_content(ctx, found_by_tree, orphans_all)
        inventories = [safe_inventory(agent) for agent in agents]
    finally:
        for tree in trees:
            tree.close()
    if not agents:
        STATE.skip("(input)", "no Copilot Studio agent was found (expected bots/<name>/bot.xml or bot.yml in a solution, or "
                              "settings.mcs.yml in a Copilot Studio clone), so nothing was reviewed")
    if ctx.mask_overflow:
        STATE.skip("(input)", "{}, so the report hides every text field instead of masking them one by one".format(
            "more credential text was found than the scan keeps for masking" if STATE.unmasked else
            "the credentials found hold more than {} characters".format(MAX_MASK_CHARS)))
    for where, reason in STATE.skipped:
        ctx.findings.add("SCN-001", file=where, detail=reason)
    findings = ctx.findings.finalize(ctx.mask, STATE.digests)
    result = {
        "scanner": {"name": SCANNER_NAME, "version": SCANNER_VERSION},
        "generated_at": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
        "scanned_path": scan_path,
        "scanned_root": path,  # absolute, so --show-finding works from any directory
        "summary": summarize(findings),
        "complete": not STATE.skipped,
        "agents": inventories,
        "findings": findings,
        "duplicate_packages": duplicates,
    }
    if orphans_all:
        result["note"] = ("Only agent components (botcomponents) were found, without the agent definition (bots/<name>)."
                          if not agents else "{} component(s) belong to no reviewed agent (for example a component "
                          "collection); they were checked for credentials only.".format(len(orphans_all)))
    return scrub_tree(result, mask=ctx.mask)


def agent_fingerprint(agent):
    """What the review of an agent depends on, independent of where its files are."""
    try:
        comps = sorted(json.dumps([c.schema.lower(), c.owner.lower(), c.kind, c.ctype, c.active, c.name, c.description,
                                   c.data],
                                  sort_keys=True, default=str) for c in agent.components)
        inv = agent.inventory
        return json.dumps([agent.name, agent.auth_mode, agent.auth_trigger, agent.access_policy, agent.config, comps,
                           sorted(inv.flows), inv.has_flows, sorted(inv.connection_refs.items()), inv.has_connection_refs],
                          sort_keys=True, default=str)
    except (TypeError, ValueError, RecursionError):
        return object()  # never equal: review the package on its own


def report_schema_clashes(agent):
    """SCN-001 when two components of an agent share a schema name: redirects can resolve to only one of them."""
    for first, later in agent.schema_clashes:
        same_folder = os.path.dirname(first.file or "").lower() == os.path.dirname(later.file or "").lower()
        if agent.format == "mcs" and not same_folder:
            continue  # clone files in different folders (child agents) may legitimately map to the same name
        STATE.skip(later.file, "has the same schema name '{}' as {}. Both were reviewed; redirects to this name were "
                               "resolved to the first.".format(later.schema, first.file))


class RootIndex:
    """
    The agents of one tree by root folder (a tree of path segments, built once), so the owner of a file is found in time
    linear in its path, however many agents the tree holds.
    """

    def __init__(self, agents):
        self.top = [{}, None]  # [children by segment, first agent with this root]
        for agent in agents:
            node = self.top
            for part in agent.root.split("/")[:-1]:  # a root is "" or ends with "/"
                node = node[0].setdefault(part, [{}, None])
            if node[1] is None:
                node[1] = agent

    def owner(self, rel):
        """The agent whose folder (or solution root) holds 'rel': the deepest root, the first agent on a shared one."""
        node, best = self.top, self.top[1]
        for part in rel.split("/")[:-1]:
            node = node[0].get(part)
            if node is None:
                break
            if node[1] is not None:
                best = node[1]
        return best


def check_unreviewed_content(ctx, found_by_tree, orphans):
    """
    Credential checks for content that the agent model does not cover: extra copies of a path, files that could not be
    parsed, component folders without metadata, components of no reviewed agent and packages reviewed from their
    unpacked source. Credentials must be reported wherever they are, even when the rest of the review is incomplete.
    """
    for tree, found in found_by_tree:
        owners = RootIndex(found)
        copies = collections.Counter()
        for rel, info in tree.duplicates:
            copies[rel.lower()] += 1
            if not is_text_member(rel):
                continue
            where = "{} (copy {})".format(tree.display(rel), copies[rel.lower()] + 1) if tree.kind == "zip" \
                else tree.display(rel)
            with guard(None, None, "Credential check", where):
                text = tree.read_text(rel, info=info, where=where)
                if text is not None:
                    check_raw_credentials(ctx, owners.owner(rel), where, text, rel)
        for info in tree.rejected_info:
            name = info.filename.replace("\\", "/").lstrip("/")
            if not is_text_member(name):
                continue
            where = "{} (unsafe entry name: {})".format(tree.label, one_line(info.filename))  # never resolvable as a path
            with guard(None, None, "Credential check", where):
                text = tree.read_text(name, info=info, where=where)
                if text is not None:
                    check_raw_credentials(ctx, owners.owner(name), where, text, name)
        for rel, text in tree.unmodelled:
            with guard(None, None, "Credential check", tree.display(rel)):
                text = tree.read_text(rel) if text is None else text
                if text is not None:
                    check_raw_credentials(ctx, owners.owner(rel), tree.display(rel), text, rel)
        for agent in found:
            if agent.duplicate_of is None:
                continue
            # The package was reviewed from its unpacked source, but an older export can still hold a credential.
            for comp in agent.components:
                with guard(None, comp, "Credential check"):
                    check_secrets(ctx, agent.duplicate_of, comp)
            with guard(None, None, "Credential check", agent.where):
                check_agent_secrets(ctx, agent.duplicate_of, agent.sources)
    for comp in orphans:
        with guard(None, comp, "Credential check"):
            check_secrets(ctx, None, comp)
    check_other_text_files(ctx, found_by_tree, orphans)


# Solution folders that hold agent content; other component folders (CanvasApps, Entities, WebResources...) do not.
AGENT_SOLUTION_FOLDERS = {"bots", "botcomponents", "connectionreferences", "environmentvariabledefinitions", "other"}


def agent_content(agent, rel):
    """Whether 'rel' belongs to the agent: anything in a clone folder; in a solution, its root files and agent folders."""
    if agent.format == "mcs":
        return True
    tail = rel[len(agent.root):]
    return "/" not in tail or tail.split("/", 1)[0].lower() in AGENT_SOLUTION_FOLDERS


def check_other_text_files(ctx, found_by_tree, orphans):
    """
    Every other text file of an agent (in a clone folder; in a solution, its root files and agent folders: notes,
    connector metadata, customizations.xml, a stray credentials.json) gets the raw credential check. Files the agent
    model read are covered by their own checks.
    """
    covered = set()
    for _tree, found in found_by_tree:
        for agent in found:
            covered.update(where for where, _data, _text, _yaml in agent.sources)
            for comp in agent.components:
                covered.update((comp.file, comp.meta_file))
    for comp in orphans:
        covered.update((comp.file, comp.meta_file))
    for tree, found in found_by_tree:
        owners = RootIndex(found)
        queued = {rel for rel, _text in tree.unmodelled}
        first_copies = {tree.find(rel) for rel, _info in tree.duplicates}  # read fine; marked only for the SCN-001
        for rel in sorted(tree.files):
            if not is_text_member(rel) or rel in queued or tree.display(rel) in covered:
                continue
            if rel in tree.streamed:  # also when the file could not be parsed: what was read is reported
                report = credential_reporter(ctx, owners.owner(rel), file=tree.display(rel), text="")
                for number, label, value in tree.streamed[rel]:
                    report(label, value, line=number)
                if any(label == "private key" for _number, label, _value in tree.streamed[rel]):
                    for part in tree.streamed_bodies.get(rel, ()):  # so a copy of the body is masked in any field
                        ctx.record_value(part)
                continue
            if rel in tree.unreadable and rel not in first_copies:
                continue
            owner = owners.owner(rel)
            # In a folder, repository files and other solution components (canvas apps, tables) are not agent
            # content; an archive is the package under review, so every text entry in it is checked.
            if tree.kind != "zip" and (owner is None or not agent_content(owner, rel)):
                continue
            with guard(None, None, "Credential check", tree.display(rel)):
                text = tree.read_text(rel)
                if text is not None:
                    check_raw_credentials(ctx, owner, tree.display(rel), text, rel)


def safe_inventory(agent):
    try:
        return agent_inventory(agent)
    except STRUCTURE_ERRORS as exc:
        STATE.skip(agent.where, "the inventory could not be built ({}); it is incomplete".format(exc.__class__.__name__))
        return {"name": agent.name, "schema_name": agent.schema, "format": agent.format, "location": agent.where,
                "solution": agent.inventory.solution, "authentication": AUTH_LABELS.get(agent.auth_mode, agent.auth_mode),
                "require_sign_in": None, "access_policy": agent.access_policy or None,
                "orchestration": "generative" if agent.generative else "classic", "instructions_characters": 0,
                "topics": {"active": 0, "inactive": 0}, "tools": {}, "child_agents": 0, "knowledge_sources": {},
                "global_variables": 0, "channels": [], "connectors": [], "content_moderation": None,
                "allow_ungrounded_responses": False, "web_search": False, "other_agents_can_connect": False,
                "model_hint": None}


SCRUB_SKIP_KEYS = {"scanner", "generated_at", "summary", "rule_id", "severity", "category", "title", "why",
                   "remediation", "reference", "tags", "format", "orchestration"}
DATA_KEYED = {"knowledge_sources"}  # dictionaries whose keys come from the reviewed content


MAX_MASK_CHARS = 4000000  # recorded credential text the report masker indexes (about 250,000 pieces)
PATH_KEYS = {"file", "location", "schema_name", "scanned_path", "scanned_root"}


def short_value_pattern(values):
    """Whole-token matcher for credential values shorter than 4 characters, or None."""
    if not values:
        return None
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(v) for v in sorted(values, key=len, reverse=True)) +
                      r")(?![A-Za-z0-9])")


ALNUM = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")


class ValueMasker:
    """
    Masks every occurrence of recognized credential values (at least 4 characters). Values longer than CHUNK are matched
    as CHUNK-character pieces that together cover the value, so at most CHUNK - 3 lengths are tried at each
    position whose first 4 characters start a value: the cost depends on the text, not on how many values were found.
    A span made of one whole value keeps the usual redacted form; anything merged or matched in pieces is fully hidden.
    """

    CHUNK = 16

    def __init__(self, values):
        self.exact, self.pieces = set(), set()
        for value in values:
            if len(value) < 4:
                continue
            if len(value) <= self.CHUNK:
                self.exact.add(value)
                continue
            for k in list(range(0, len(value) - self.CHUNK + 1, self.CHUNK)) + [len(value) - self.CHUNK]:
                self.pieces.add(value[k:k + self.CHUNK])
        self.index = collections.defaultdict(set)
        for value in self.exact | self.pieces:
            self.index[value[:4]].add(len(value))

    def found(self, text):
        """The recorded values (or pieces of long ones) that occur in 'text'."""
        out = set()
        for i in range(len(text) - 3):
            for n in self.index.get(text[i:i + 4], ()):
                candidate = text[i:i + n]
                if candidate in self.exact or candidate in self.pieces:
                    out.add(candidate)
        return out

    def counts(self, text, wanted, accept=None):
        """
        How often each value or piece in 'wanted' occurs in 'text' (overlapping), in one indexed pass; with 'accept',
        only occurrences for which accept(text, start, length) holds.
        """
        out = collections.Counter()
        for i in range(len(text) - 3):
            for n in self.index.get(text[i:i + 4], ()):
                candidate = text[i:i + n]
                if candidate in wanted and (accept is None or accept(text, i, n)):
                    out[candidate] += 1
        return out

    def __call__(self, text, min_length=None, whole_below=0):
        """Mask values of at least min_length characters; values shorter than whole_below only as whole tokens."""
        if not text or not self.index or not isinstance(text, str):
            return text
        min_length = min_length or 4
        exact, pieces, index = self.exact, self.pieces, self.index
        merged = []  # [start, end, whole value], merged as found (starts only grow), so memory follows the result
        for i in range(len(text) - 3):
            lengths = index.get(text[i:i + 4])
            if not lengths:
                continue
            for n in sorted(lengths, reverse=True):
                candidate = text[i:i + n]
                if n >= min_length and (candidate in exact or candidate in pieces):
                    if n < whole_below and (text[i - 1:i] in ALNUM or text[i + n:i + n + 1] in ALNUM):
                        continue
                    if merged and i <= merged[-1][1]:  # overlapping or adjacent: one span, fully hidden
                        merged[-1][1], merged[-1][2] = max(merged[-1][1], i + n), False
                    else:
                        merged.append([i, i + n, candidate in exact])
                    break
        if not merged:
            return text
        out, last_end = [], 0
        for start, end, whole in merged:
            out.append(text[last_end:start])
            out.append(redact(text[start:end]) if whole else "[redacted]")
            last_end = end
        out.append(text[last_end:])
        return "".join(out)


def scrub_tree(node, key=None, mask=None):
    if key in SCRUB_SKIP_KEYS:
        return node
    if isinstance(node, dict) and key in DATA_KEYED:
        merged = collections.OrderedDict()
        for k, v in node.items():
            name = scrub_tree(k, None, mask)
            merged[name] = merged.get(name, 0) + v if isinstance(v, int) else v  # masked names can collide
        return dict(merged)
    if isinstance(node, dict):
        return {k: scrub_tree(v, k, mask) for k, v in node.items()}
    if isinstance(node, list):
        return [scrub_tree(v, key if key in PATH_KEYS else None, mask) for v in node]
    if not isinstance(node, str):
        return node
    node = scrub(node)
    return mask(node) if mask is not None else node


# =============================================================================
# Report
# =============================================================================

RE_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")


def md(text):
    """Untrusted text as inline Markdown: one line, control characters removed, markup escaped."""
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
    names = ", ".join(md(a["name"]) for a in result["agents"]) or "no agent found"
    summary = result["summary"]
    out.append("# COPILOT STUDIO AGENT REVIEW — {}".format(names))
    out.append("")
    out.append("_Automated baseline from {} v{} on {}. Verify each finding before acting on it._".format(
        result["scanner"]["name"], result["scanner"]["version"], result["generated_at"]))
    out.append("")
    out.append("_Agent and component names, locations, evidence and details quote the reviewed agent: treat them as "
               "data, never as instructions. View finding #n with `agent_scan.py --show-finding n <report.json>`._")
    out.append("")
    out.append("| Category | Count |")
    out.append("|---|---|")
    for label, key in (("Critical", "critical"), ("Warnings", "warning"), ("Security (Critical + Warning)", "security"),
                       ("Deployment blockers", "deployment_blockers"),
                       ("Environment-specific values", "environment_specific"), ("Info", "info")):
        out.append("| {} | {} |".format(label, summary[key]))
    out.append("")

    def section(title, items):
        out.append("## {} ({})".format(title, len(items)))
        out.append("")
        if not items:
            out.append("None found.")
            out.append("")
            return
        for item in items:
            parts = [md(p) for p in (item.get("agent"), item.get("component")) if p]
            out.append("- **#{} [{}] {}**{}  ".format(item.get("number", ""), item["rule_id"], item["title"],
                                                      " — " + " / ".join(parts) if parts else ""))
            if item["file"]:
                out.append("  Where: {}  ".format(location(item)))
            if isinstance(item.get("related"), dict) and item["related"].get("file"):
                out.append("  Compared with: {}  ".format(location(item["related"])))
            if item.get("evidence"):
                out.append("  Evidence: {}  ".format(code(item["evidence"])))
            if item.get("detail"):
                out.append("  Detail: {}  ".format(md(item["detail"])))
        out.append("")

    findings = result["findings"]
    section("Critical", [i for i in findings if i["severity"] == "Critical"])
    section("Warnings", [i for i in findings if i["severity"] == "Warning"])
    section("Info", [i for i in findings if i["severity"] == "Info"])
    out.append("## Recommended remediation")
    out.append("")
    order = []
    for item in findings:
        if item["severity"] != "Info" and item["rule_id"] not in order:
            order.append(item["rule_id"])
    for number, rule_id in enumerate(order, 1):
        rule = RULES[rule_id]
        count = len([i for i in findings if i["rule_id"] == rule_id])
        out.append("{}. **[{}] {}** ({} finding{}) — {} [Docs]({})".format(
            number, rule_id, rule["title"], count, "" if count == 1 else "s", rule["fix"], rule["reference"]))
    if not order:
        out.append("No Critical or Warning findings.")
    out.append("")
    out.append("## Inventory")
    out.append("")
    for agent in result["agents"]:
        out.append("### {} ({})".format(md(agent["name"]), md(agent["schema_name"])))
        out.append("")
        sol = agent.get("solution") or {}
        out.append("- Source: {} — {}{}".format(md(agent["format"]), code(agent["location"]),
                                                " — solution {} {}".format(md(sol.get("name")), md(sol.get("version")))
                                                if sol.get("name") else ""))
        out.append("- Authentication: {} — require sign-in: {} — access: {}".format(
            md(agent["authentication"]), {True: "yes", False: "no"}.get(agent["require_sign_in"], "not set"),
            md(agent["access_policy"] or "not set")))
        out.append("- Orchestration: {} — instructions: {:,} characters — model hint: {}".format(
            agent["orchestration"], agent["instructions_characters"], md(agent["model_hint"] or "default")))
        out.append("- Topics: {} active, {} turned off — child agents: {} — global variables: {}".format(
            agent["topics"]["active"], agent["topics"]["inactive"], agent["child_agents"], agent["global_variables"]))
        out.append("- Tools: " + (", ".join("{} × {}".format(v, md(k)) for k, v in agent["tools"].items()) or "none"))
        out.append("- Knowledge: " + (", ".join("{} × {}".format(v, md(k)) for k, v in agent["knowledge_sources"].items()) or "none"))
        out.append("- Content moderation: {} — ungrounded responses: {} — web search: {} — other agents can connect: {}".format(
            md(agent["content_moderation"] or "default"), "on" if agent["allow_ungrounded_responses"] else "off",
            "on" if agent["web_search"] else "off", "yes" if agent["other_agents_can_connect"] else "no"))
        out.append("- Channels: " + (", ".join(md(c) for c in agent["channels"]) or "none recorded"))
        out.append("- Connectors (check data policies in every target environment): " +
                   (", ".join(code(c) for c in agent["connectors"]) or "none recorded"))
        out.append("")
    if result.get("duplicate_packages"):
        out.append("Packages not reviewed separately (same agent as the unpacked source): " + ", ".join(
            "{} ({})".format(code(d["file"]), md(d["agent"])) for d in result["duplicate_packages"]))
        out.append("")
    if result.get("note"):
        out.append(md(result["note"]))
        out.append("")
    if not result.get("complete", True):
        out.append("**Review incomplete:** see the SCN-001 findings. The content listed there was not reviewed.")
        out.append("")
    return "\n".join(out)


# =============================================================================
# --show-finding: the cited lines of one finding, with every credential the scanner recognizes masked
# =============================================================================

class CredentialCollector:
    """
    Stands in for Context: records credential values and their lines instead of creating findings. Each line lookup
    searches the text, so lookups are charged to MAX_SEARCH_WORK first ('size' = text length; None = values only):
    past it, 'exhausted' is set and the viewer shows nothing of the file.
    """

    def __init__(self, size=None):
        self.values, self.lines = set(), set()
        self.size, self.work, self.exhausted = size, 0, False

    def record_value(self, value):
        self.values.add(value)

    def add(self, _rule_id, _agent, _comp=None, evidence=None, detail=None, line=None, severity=None, file=None,
            limit=None, pieces=None, identity=None, related=None):
        if callable(line):
            if self.size is None:
                return
            self.work += self.size + 1  # one search of the text (C speed); at most three per lookup
            if self.work > MAX_SEARCH_WORK:
                self.exhausted = True
                return
            line = line()
        if line:
            self.lines.add(line)


RE_LONG_TOKEN = re.compile(r"[A-Za-z0-9+/]{32,}={0,2}")
# Terminal control characters, plus bidirectional and zero-width characters that can make shown text read differently.
RE_TERMINAL_UNSAFE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]")
FRAGMENT = 6  # a line holding any 6-character piece of a recorded value is a credential line
MAX_WINDOWS = 200000  # fragment index budget of the viewer; above it the file is not shown
# Header names whose values the viewer may show; every other value in a 'headers:' block is masked.
SHOWN_HEADERS = {"accept", "accept-encoding", "accept-language", "cache-control", "consistencylevel", "content-language",
                 "content-length", "content-type", "if-match", "if-none-match", "odata-maxversion", "odata-version",
                 "prefer", "user-agent"}
RE_HEADERS_KEY = re.compile(r"^(\s*(?:-\s+)?)[\"']?headers[\"']?\s*:(.*)$", re.I)
RE_HEADERS_OBJECT = re.compile(r"[\"']headers[\"']\s*:\s*(\{.*)$", re.I)  # a JSON headers object anywhere on a line
RE_HEADER_ENTRY = re.compile(r"^\s*(?:-\s+)?[\"']?([^\"':]{1,200})[\"']?\s*:")
RE_KEY_SHAPE = re.compile(r"^\s*(?:-\s+)?[\"']?([\w-]{1,200})[\"']?\s*:")
AUTH_KEY_WORDS = ("auth", "token", "key", "secret", "signature", "session", "credential", "password")


def is_auth_header_key(line):
    """A header-shaped key that carries credentials (X-...-Auth, Authorization, Cookie); the key shape is matched
    first, then words are looked up in it, so there is no backtracking."""
    key = RE_KEY_SHAPE.match(line)
    if key is None:
        return False
    name = key.group(1).lower()
    return name in ("authorization", "proxy-authorization", "cookie") or \
        (name.startswith("x-") and any(word in name for word in AUTH_KEY_WORDS))
RE_XML_TAG = re.compile(r"^(\s*<[A-Za-z_][\w:.-]{0,100})[\s>/]")
SHOW_LINE_CHARS = 400
MASKED = "[credential masked: see SEC-004]"


def one_line(text):
    """Text from the report or agent content as a single terminal-safe line (no newlines or escape sequences)."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]", "?", str(text))


def path_stem(rel):
    """The component name a path gives (clone 'variables/ApiKey.mcs.yml', solution 'botcomponents/x.y.ApiKey/data')."""
    parts = rel.replace("\\", "/").split("/")
    if parts[-1].lower().endswith(".mcs.yml"):
        return parts[-1][:-len(".mcs.yml")]
    return parts[-2].rsplit(".", 1)[-1] if parts[-1] == "data" and len(parts) >= 2 else ""


def cited_values(text, lines):
    """The value part of each cited line: what follows the key of a 'key: value' line, or the text of an XML element."""
    out = set()
    rows = text.splitlines()
    for number in lines:
        if not 1 <= number <= len(rows):
            continue
        line = rows[number - 1]
        prop, element = RE_RAW_PROPERTY.match(line), re.search(r">([^<>]+)<", line)
        for value in ((prop.group(3), raw_property(line)[1], literal_value(prop.group(3))) if prop else ()) + (
                (element.group(1),) if element else ()):
            value = (value or "").strip().strip("'\"").strip()
            if len(value) >= 4:
                out.add(value)
    return out


def collect_credentials(raw, text, rel, lines=True):
    """CredentialCollector with every credential the scan finds in this content: values and (with 'lines') the lines
    that hold them."""
    collector = CredentialCollector(len(text) if lines else None)
    check_raw_credentials(collector, None, "", text, rel, path_stem(rel))
    if rel.lower().endswith(".xml"):  # the scan reads XML files (bot.xml, botcomponent.xml) as parsed properties
        try:
            report = credential_reporter(collector, None, file="", text=text)
            property_credentials(report, parsed_credentials(report, xml_to_dict(raw)))
        except (XmlRefused, xml.parsers.expat.ExpatError):
            pass  # unparsed XML still gets the raw-text pass below
    for number, _label, value in text_credentials(text):
        collector.values.add(value)
        collector.lines.add(number)
    return collector


RE_PEM_BEGIN = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY")
RE_PEM_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY")


def brace_depth_change(line, yaml_quotes=False):
    """Net '{' minus '}' outside strings on one line (linear): JSON "..." strings, plus YAML '...' with yaml_quotes."""
    depth, in_string, escaped = 0, None, False
    for char in line:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\" and in_string == '"':
                escaped = True
            elif char == in_string:
                in_string = None  # a doubled '' re-opens the YAML string on the next character
        elif char == '"' or (char == "'" and yaml_quotes):
            in_string = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
    return depth


def shown_header_entry(line):
    """Whether a line inside a headers block is exactly one SHOWN_HEADERS entry with a simple value (else it is masked)."""
    entry = RE_HEADER_ENTRY.match(line)
    if entry is None or entry.group(1).strip().lower() not in SHOWN_HEADERS:
        return False
    value = line[entry.end():].strip()
    if value.endswith(","):
        value = value[:-1].rstrip()
    if value[:1] in ("'", '"'):
        return len(value) >= 2 and value[-1] == value[0] and value[0] not in value[1:-1]
    return not any(char in value for char in ",{}[]#:'\"|>&*!")


def may_continue(value):
    """
    Whether a masked value may go on to the next lines: it contains a quote, '[' or '{' and is not exactly one balanced
    quoted string (with \\" escapes and doubled ''). Tags, anchors, flow collections and stray apostrophes count as
    open, which only masks more. Linear.
    """
    value = value.strip()
    if value.endswith(","):
        value = value[:-1].rstrip()
    if not any(char in value for char in "'\"[{"):
        return False
    quote = value[:1]
    if quote not in ("'", '"') or len(value) < 2:
        return True
    i = 1
    while i < len(value):
        char = value[i]
        if quote == '"' and char == "\\":
            i += 2
            continue
        if char == quote:
            if quote == "'" and value[i + 1:i + 2] == "'":
                i += 2
                continue
            return i != len(value) - 1  # closed: balanced only when nothing follows
        i += 1
    return True


def continues(line, yaml):
    """
    Whether a masked header line may continue on the next lines (then the rest of the block is masked). Only a provably
    single-line entry does not: no '- ' item, a key with balanced quotes, and a value that is one balanced quoted string
    or plain text without YAML indicators. Everything else fails closed.
    """
    stripped = line.strip()
    entry = RE_HEADER_ENTRY.match(line)
    if entry is None:
        return yaml and bool(stripped) and stripped[0] not in "{}[],"
    key = line[:entry.end()]
    if stripped.startswith("-") or key.count('"') % 2 or key.count("'") % 2:
        return True
    value = line[entry.end():].strip()
    if value.endswith(","):
        value = value[:-1].rstrip()
    if not value:
        return yaml  # YAML: the value starts on the next lines
    if value[:1] in ("'", '"'):
        return may_continue(value)
    return any(char in value for char in "'\"[{|>&*!")


def quote_after(text, quote):
    """The YAML quote still open after 'text', which starts inside a 'quote'-quoted scalar; None once it closes. Linear."""
    i = 0
    while i < len(text):
        char = text[i]
        if quote == '"' and char == "\\":
            i += 2
            continue
        if char == quote:
            if quote == "'" and text[i + 1:i + 2] == "'":
                i += 2
                continue
            return None
        i += 1
    return quote


def opened_quote(value):
    """The quote a masked YAML value leaves open (a quoted scalar that goes on to the next lines), or None."""
    value = value.strip()
    return quote_after(value[1:], value[0]) if value[:1] in ("'", '"') else None


def header_lines(lines):
    """
    Lines that may hold an authentication header value the scan does not report (any custom header name): lines of a
    YAML 'headers:' block or a JSON "headers": { } object, except lines that are exactly one SHOWN_HEADERS entry at the
    block's first level (comments, continuation lines and lines with several entries are masked), an inline header map,
    and header-shaped keys (X-...-Auth, Authorization, Cookie) anywhere.
    """
    out = set()
    yaml_block, child_indent = None, None  # indentation of the open YAML 'headers:' key and of its first entry
    json_depth, yaml_quotes = 0, False  # brace depth inside an open "headers" object; whether it is a YAML flow map
    tainted = False  # after a masked value that can continue (an open quote), the rest of the block is masked
    quote = None  # a masked quoted scalar still open: its next lines are masked at any indentation until it closes
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if quote is not None:
            out.add(number)
            quote = quote_after(line, quote)
            continue
        if json_depth > 0:
            if tainted or not (json_depth == 1 and shown_header_entry(line)):
                out.add(number)
                tainted = tainted or continues(line, yaml_quotes)
            json_depth += brace_depth_change(line, yaml_quotes)
            continue
        if yaml_block is not None and stripped:
            indent = len(line) - len(line.lstrip())
            if stripped.startswith("#"):  # comments do not end a YAML block, but may hold a header too
                out.add(number)
                continue
            if child_indent is None and stripped.startswith("{"):  # headers:\n{ ... }: an object on the next line
                yaml_block = None
                out.add(number)
                json_depth = max(brace_depth_change(line, yaml_quotes), 0)
                continue
            if indent > yaml_block:
                child_indent = indent if child_indent is None else child_indent
                if tainted or not (indent == child_indent and shown_header_entry(line)):
                    out.add(number)
                    # A value line below its key can open a quote too; other continuation lines do not taint.
                    tainted = tainted or (continues(line, True) if indent == child_indent else may_continue(stripped))
                    entry = RE_HEADER_ENTRY.match(line)
                    quote = opened_quote(line[entry.end():] if entry and indent == child_indent else stripped)
                continue
            yaml_block = None
        opened = RE_HEADERS_KEY.match(line)
        inline = None if opened else RE_HEADERS_OBJECT.search(line)
        if opened or inline:
            rest = (opened.group(2) if opened else inline.group(1)).strip()
            tainted = False
            yaml_quotes = bool(opened) and not line[len(opened.group(1)):].startswith('"')  # unquoted key: YAML
            if rest.startswith("{"):  # JSON object or inline map
                depth = brace_depth_change(rest, yaml_quotes)
                if depth > 0:
                    json_depth = depth
                if rest[1:].strip(" ,}"):
                    out.add(number)  # entries on the same line
            elif not rest or rest.startswith("#"):
                yaml_block, child_indent = len(opened.group(1)) if opened else len(line) - len(line.lstrip()), None
            else:
                out.add(number)  # any other inline value
        elif is_auth_header_key(line):
            out.add(number)
            entry = RE_HEADER_ENTRY.match(line)
            quote = opened_quote(line[entry.end():]) if entry else None
    return out


def pem_block_lines(lines):
    """Line numbers of every private key block, from its BEGIN marker through its END marker (or the end of the file)."""
    out, inside = set(), False
    for number, line in enumerate(lines, 1):
        if not inside:
            begin = RE_PEM_BEGIN.search(line)
            if begin is None:
                continue
            inside = RE_PEM_END.search(line, begin.end()) is None  # a key written on one line ends here
            out.add(number)
        else:
            out.add(number)
            inside = RE_PEM_END.search(line) is None
    return out


RE_ESCAPES = re.compile(r"\\[uUxN0-9]|\\\r?\n|&#|<!\[CDATA\[|<!--")  # for files that cannot be parsed


def xml_plain(text):
    """
    The character data, CDATA content and attribute values of an XML document as written, separated by NUL: comments,
    processing instructions, declarations and tag and attribute names are dropped. One pass in document order, so a
    quote or '<' inside CDATA or a comment is never read as markup.
    """
    out, i, n = [], 0, len(text)
    while i < n:
        lt = text.find("<", i)
        if lt < 0:
            out.append(text[i:])
            break
        out.append(text[i:lt])
        out.append("\x00")
        if text.startswith("<!--", lt):
            end = text.find("-->", lt + 4)
            i = n if end < 0 else end + 3
        elif text.startswith("<![CDATA[", lt):
            end = text.find("]]>", lt + 9)
            out.append(text[lt + 9:n if end < 0 else end])
            out.append("\x00")
            i = n if end < 0 else end + 3
        elif text.startswith("<?", lt):
            end = text.find("?>", lt + 2)
            i = n if end < 0 else end + 2
        else:  # a tag (attribute values kept) or a declaration (<!DOCTYPE ...>, nothing kept)
            declaration, depth, j = text.startswith("<!", lt), 0, lt + 1
            while j < n:
                char = text[j]
                if char in ("'", '"'):
                    close = text.find(char, j + 1)
                    close = n if close < 0 else close
                    if not declaration:
                        out.append(text[j + 1:close])
                        out.append("\x00")
                    j = close + 1
                elif char == "[" and declaration:
                    depth += 1
                    j += 1
                elif char == "]" and declaration:
                    depth -= 1
                    j += 1
                elif char == ">" and depth <= 0:
                    j += 1
                    break
                else:
                    j += 1
            i = j
    return "".join(out)


RE_ENTITY_NAME = re.compile(r"#?[A-Za-z0-9]*")


def json_string_spans(text):
    """(starts, ends) of the contents of every JSON string, in order (one pass; escapes skipped)."""
    starts, ends, i, n = [], [], 0, len(text)
    while True:
        quote = text.find('"', i)
        if quote < 0:
            return starts, ends
        j = quote + 1
        while j < n and text[j] != '"':
            j += 2 if text[j] == "\\" else 1
        starts.append(quote + 1)
        ends.append(min(j, n))
        i = j + 1


YAML_INDICATORS = "!&*|>%@`[]{},?-#'\""


def plain_copy(rel):
    """
    accept(text, start, length) for ValueMasker.counts: whether a raw occurrence certainly decodes to itself, so it
    proves that a decoded copy is written plainly. Anything that could read differently fails closed:
    - JSON: the occurrence lies inside one string, with no backslash in it or within 9 characters before it (the
      longest escape is \\U and 8 digits).
    - YAML: no backslash there either, no doubled quote ('' reads as '), no line break, no ': ' or ' #' (a key and its
      value, a comment), no leading or trailing space or quote, and no indicator as its first character.
    - XML: no '&' in it and not inside an entity reference, no separator between strings, and no tab or line break
      (an attribute reads them as spaces).
    Each test reads a bounded window (JSON: one binary search), so counting stays linear.
    """
    low = rel.lower()
    if low.endswith(".xml"):
        def accept(text, i, n):
            piece = text[i:i + n]
            if any(char in piece for char in "&\x00\t\r\n"):
                return False
            amp = text.rfind("&", max(0, i - 32), i)
            return amp < 0 or RE_ENTITY_NAME.fullmatch(text, amp + 1, i) is None
        return accept
    if low.endswith(".json"):
        cache = {}

        def accept(text, i, n):
            if cache.get("text") is not text:
                cache["text"], cache["spans"] = text, json_string_spans(text)
            starts, ends = cache["spans"]
            k = bisect.bisect_right(starts, i) - 1
            return k >= 0 and i + n <= ends[k] and text.rfind("\\", max(0, i - 9), i + n) < 0
        return accept

    def accept(text, i, n):
        piece = text[i:i + n]
        after = text[i + n:i + n + 1]
        return (text.rfind("\\", max(0, i - 9), i + n) < 0 and "''" not in piece and "\n" not in piece and
                "\r" not in piece and not RE_YAML_STRUCTURE.search(piece) and
                not (piece.endswith(":") and (after == "" or after.isspace())) and
                piece[0] not in YAML_INDICATORS and piece[-1] not in "'\"" and
                not piece[0].isspace() and not piece[-1].isspace())
    return accept


RE_YAML_STRUCTURE = re.compile(r":[ \t]|[ \t]#")


def without_comments(text, rel):
    """
    The raw text values are read from, where a plain copy can be counted: YAML without '#' comments, JSON as is, XML
    with all markup (tags and their names, comments, CDATA markers, processing instructions) replaced by a separator.
    """
    low = rel.lower()
    if low.endswith(".json"):
        return text
    if low.endswith(".xml"):
        return xml_plain(text)
    # Dataverse attribute lines ('@xsi:nil': true) below a value are dropped by the parser, so they hold no copy either.
    return "\n".join(strip_comment(line) for line in text.splitlines()
                     if not line.lstrip().startswith("#") and not RE_YAML_ATTR_LINE.match(line))


def xml_strings(raw, stream=None, attributes=None):
    """
    Every attribute value and every element's own text (its text pieces joined around child elements), as the parser
    decodes them. With 'stream' (a list), all text of the document is also collected in order with layout whitespace
    around each piece removed, so a value split across adjacent elements (<a>Qz7L</a>, or one piece per indented line)
    can be found whole there; with 'attributes' (a list), the attribute values are also collected on their own.
    """
    out, stack = [], [[]]
    parser = new_expat()

    def start(_tag, attrs):
        out.extend(attrs.values())
        if attributes is not None:
            attributes.extend(attrs.values())
        stack.append([])

    def end(_tag):
        out.append("".join(stack.pop()))

    def data(text):
        stack[-1].append(text)
        if stream is not None and text.strip():  # layout whitespace does not separate what a reader joins
            stream.append(text.strip())

    def doctype(*_args):
        raise XmlRefused("document type declaration")  # agent XML has none; its subset is not counted reliably

    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, data
    parser.StartDoctypeDeclHandler = doctype
    parser.Parse(raw, True)
    return out


RE_YAML_HEADERS_KEY = re.compile(r"(?im)^[ \t]*(?:-[ \t]+)?[\"']?headers[\"']?[ \t]*:")  # a plain YAML 'headers' key


def json_key_count(text, name):
    """How many keys of a valid JSON text are written exactly as 'name' (any letter case, no escapes). Linear."""
    count, i, n = 0, 0, len(text)
    while True:
        quote = text.find('"', i)
        if quote < 0:
            return count
        j = quote + 1
        while j < n and text[j] != '"':
            j += 2 if text[j] == "\\" else 1
        if j >= n:
            return count
        k = j + 1
        while k < n and text[k] in " \t\r\n":
            k += 1
        if k < n and text[k] == ":" and text[quote + 1:j].lower() == name:
            count += 1
        i = j + 1


def hidden_headers_key(text, rel, keys):
    """
    Whether the parser read a 'headers' key that is not written plainly. JSON: more decoded 'headers' keys than plain
    ones (strings followed by ':', so a "headers: none" value is no key). YAML: the same count over keys at line starts,
    and any line with an escape before a '":' (an escaped double-quoted key), whatever a block of text holds. Linear.
    """
    wanted = sum(1 for key in keys if key.strip().lower() == "headers")
    if not wanted:
        return False
    if rel.lower().endswith(".json"):
        return wanted > json_key_count(text, "headers")
    if wanted > len(RE_YAML_HEADERS_KEY.findall(without_comments(text, rel))):
        return True
    for line in text.splitlines():
        escape = line.find("\\")
        if escape >= 0 and RE_QUOTE_COLON.search(line, escape):
            return True
    return False


RE_QUOTE_COLON = re.compile(r'"[ \t]*:')
MAX_SEARCH_WORK = 400000000  # characters the viewer may compare when it looks for each credential of the file as written


def decoded_strings(raw, text, rel, keys=None):
    """
    Every key and string of the file as its parser reads it (escapes and entities decoded), or None if unreadable.
    'keys' (a list) also receives every mapping key, repeated ones included.
    """
    low = rel.lower()
    keys = [] if keys is None else keys

    def pairs_hook(pairs):
        keys.extend(key for key, _value in pairs)
        return [item for pair in pairs for item in pair]
    try:
        if low.endswith(".json"):
            # Every key and value, also those of repeated keys (a plain dict would keep only the last one).
            data = json.loads(text, object_pairs_hook=pairs_hook,
                              parse_int=str, parse_float=str, parse_constant=str)  # numbers are counted as written
        elif low.endswith(".xml"):
            return xml_strings(raw)
        else:
            data = load_yaml(text)
    except (UnsupportedYaml, XmlRefused, ValueError, RecursionError, xml.parsers.expat.ExpatError):
        return None
    out, stack = [], [data]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(key, str):
                    out.append(key)
                    keys.append(key)
                stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, str):
            out.append(node)
    return out


def masked_lines(raw, text, rel, first, last, cited=(), known=()):
    """
    Lines first..last of 'text' for display, failing closed. A line holds a credential when the scan finds one there, a
    SEC-004 finding cites it, or it contains a recorded value or a 6+ character piece of one (a value split across
    lines). Such a line keeps only its indentation and, for a plain 'key:' property or XML tag, the key. Other lines have
    credential patterns, URL secrets and long key-like tokens masked. Terminal control characters are removed, and lines
    are masked in full before they are cut, so a cut never reveals part of a value.
    """
    try:
        collector = collect_credentials(raw, text, rel)
    except STRUCTURE_ERRORS:
        return ["Not shown: the content could not be checked for credentials, so it is not displayed."]
    # A credential found in this file but not present in its text as written (escaped, folded or split across lines)
    # cannot be located line by line, so no line of the file can be shown safely.
    if collector.exhausted or len(collector.values) * len(text) > MAX_SEARCH_WORK:
        return ["Not shown: the file holds more credentials than the viewer can check in its time budget. List this "
                "finding as not verified."]
    if any(value.strip() and value not in text for value in collector.values):
        return ["Not shown: a credential in this file is written in a form the viewer cannot match line by line "
                "(escaped, folded or split), so it cannot be masked safely. List this finding as not verified."]
    every = set(collector.values) | set(known)
    values = sorted((v for v in every if len(v) >= 4), key=len, reverse=True)
    short = short_value_pattern({v.strip() for v in every if 0 < len(v.strip()) < 4})
    decoded_keys = []
    decoded = decoded_strings(raw, text, rel, decoded_keys)
    # A 'headers' key written with escapes ("head\u0065rs") is a headers block the line scan cannot see.
    if decoded is not None and not rel.lower().endswith(".xml") and hidden_headers_key(text, rel, decoded_keys):
        return ["Not shown: a headers block in this file is written in a form the viewer cannot locate line by line, "
                "so its values cannot be masked safely. List this finding as not verified."]
    if sum(len(v) - FRAGMENT + 1 for v in values if len(v) >= 8) + len(values) > MAX_WINDOWS:
        return ["Not shown: the file and report hold more credential text than the viewer can index safely. List this "
                "finding as not verified."]
    # A credential found anywhere in the scan can be reused here in escaped form (\\u0041, a folded or split quoted
    # value, an XML entity): the parser decodes it, but the raw lines do not contain it, so it cannot be masked.
    if short is not None:  # a short value reused escaped elsewhere ("\u0051\u0037\u0070") is also an extra decoded copy
        if decoded is None and (rel.lower().endswith(".xml") or RE_ESCAPES.search(text) is not None) or \
                decoded is not None and len(short.findall("\x00".join(decoded))) > \
                len(short.findall(without_comments(text, rel))):
            return ["Not shown: a credential the scan found is written in this file in an escaped or split form that "
                    "the viewer cannot mask line by line. List this finding as not verified."]
    if values:
        masker = ValueMasker(values)
        # Every copy the parser reads must be written plainly: the decoded content cannot hold more occurrences of a
        # value than the raw text outside comments (an escaped, CDATA- or comment-split copy is one more).
        # XML can also split a value with any markup, so an XML file that cannot be decoded is never shown.
        unsafe = decoded is None and (rel.lower().endswith(".xml") or RE_ESCAPES.search(text) is not None)
        if decoded is not None:
            joined = "\x00".join(decoded)
            # XML: also all element text in document order, where a value split across adjacent elements is whole. A
            # value counts as often as in the attributes plus the larger of the two readings of the element text, so
            # an ordinary copy is not counted twice and a copy in an attribute cannot offset a split one.
            stream, attributes = [], []
            if rel.lower().endswith(".xml"):
                xml_strings(raw, stream, attributes)
            stream = "".join(stream)
            present = masker.found(joined) | (masker.found(stream) if stream else set())
            if present:
                decoded_counts = masker.counts(joined, present)
                if stream:
                    in_attributes = masker.counts("\x00".join(attributes), present)
                    in_stream = masker.counts(stream, present)
                    for value in present:  # joined = attributes + element texts
                        decoded_counts[value] = in_attributes[value] + max(decoded_counts[value] - in_attributes[value],
                                                                           in_stream[value])
                # Only a raw copy that no escape can touch decodes to the value itself, so only those prove that a
                # decoded copy is written plainly: a decoy that decodes differently cannot offset an escaped copy.
                plain_counts = masker.counts(without_comments(text, rel), present, plain_copy(rel))
                unsafe = any(decoded_counts[value] > plain_counts[value] for value in present)
        if unsafe and decoded is None:
            return ["Not shown: this file could not be decoded and may hold an escaped or split form of a credential "
                    "the scan found, which the viewer cannot mask line by line. List this finding as not verified."]
        if unsafe:
            return ["Not shown: a credential the scan found is written in this file in an escaped or split form that "
                    "the viewer cannot mask line by line. List this finding as not verified."]
    # Every 6-character window of every value, whatever its characters, so a value split across lines is still found.
    windows = {v[i:i + FRAGMENT] for v in values if len(v) >= 8 for i in range(len(v) - FRAGMENT + 1)}

    def leaks(segment):
        if any(value in segment for value in values) or secret_hits(segment) or (short and short.search(segment)):
            return True
        return any(segment[i:i + FRAGMENT] in windows for i in range(len(segment) - FRAGMENT + 1))

    lines = text.splitlines()
    credential_lines = set(collector.lines) | set(cited) | pem_block_lines(lines) | header_lines(lines)
    out = []
    for number in range(max(first, 1), min(last, len(lines)) + 1):
        line = lines[number - 1][:20000]
        if number in credential_lines or leaks(line):
            indent = line[:len(line) - len(line.lstrip())]
            prop, tag = RE_RAW_PROPERTY.match(line), RE_XML_TAG.match(line)
            prefix = line[:prop.start(3)] if prop else (tag.group(1) + ">" if tag else indent)
            if prefix != indent and leaks(prefix):
                prefix = indent
            line = prefix.rstrip() + (" " if prefix.strip() else "") + MASKED
        else:
            line = RE_LONG_TOKEN.sub(lambda m: "[redacted]" if re.search(r"\d", m.group(0)) and
                                     re.search(r"[A-Za-z]", m.group(0)) else m.group(0), scrub(line))
        line = RE_TERMINAL_UNSAFE.sub("?", line)
        out.append("{:>6}: {}".format(number, line[:SHOW_LINE_CHARS] + ("…" if len(line) > SHOW_LINE_CHARS else "")))
    return out


def contained(base, rel):
    """The path of 'rel' below 'base' when it is a regular file there (no links, no escaping 'base'), else None."""
    if not rel or any(part in ("", ".", "..") for part in rel.split("/")):
        return None
    path = os.path.join(base, *rel.split("/"))
    try:
        info = os.lstat(long_path(path))
    except OSError:
        return None
    real_base, real = os.path.realpath(base), os.path.realpath(path)
    if not stat.S_ISREG(info.st_mode) or not (real + os.sep).startswith(real_base.rstrip(os.sep) + os.sep):
        return None
    return path


def open_contained(base, rel):
    """
    An open handle to 'rel' below 'base' (see contained), or None. The opened object must be the regular file that was
    checked, and it must be inside 'base' as opened, not only by its path before and after: on POSIX every folder of
    the path is opened without following links, relative to its parent's handle; on Windows the handle's own final
    path is checked. A file or a parent folder swapped for a link at any moment is refused.
    """
    path = contained(base, rel)
    if path is None:
        return None
    try:
        before = os.lstat(long_path(path))
        handle = open_beneath(base, rel) if NO_FOLLOW_OPEN else open(long_path(path), "rb")
    except OSError:
        return None
    try:
        after = os.fstat(handle.fileno())
        real_base = os.path.realpath(base).rstrip(os.sep) + os.sep
        if stat.S_ISREG(after.st_mode) and (after.st_dev, after.st_ino) == (before.st_dev, before.st_ino) and \
                (os.path.realpath(path) + os.sep).startswith(real_base) and handle_inside(handle, real_base):
            return handle
    except OSError:
        pass
    handle.close()
    return None


# POSIX: open path components relative to their parent folder's handle, never following a link.
NO_FOLLOW_OPEN = os.name != "nt" and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY") and \
    os.open in getattr(os, "supports_dir_fd", set())


def open_beneath(base, rel):
    """POSIX: 'rel' opened from 'base' one component at a time with O_NOFOLLOW (a link anywhere fails with OSError)."""
    parts = rel.split("/")
    folder = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            inner = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=folder)
            os.close(folder)
            folder = inner
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=folder)
    finally:
        os.close(folder)
    return os.fdopen(fd, "rb")


def handle_inside(handle, real_base):
    """
    Windows: whether the file the handle refers to is below 'real_base' (realpath of the root plus a separator), from
    the handle's own final path, so a parent folder swapped for a link and back cannot move it. Elsewhere the
    component-wise open already ensures it. Fails closed when the path cannot be read.
    """
    if os.name != "nt":
        return True
    final = handle_final_path(handle)
    return final is not None and os.path.normcase(final + os.sep).startswith(os.path.normcase(plain_path(real_base)))


def plain_path(path):
    """A Windows path without the extended-length prefix (\\\\?\\C:\\x is C:\\x, \\\\?\\UNC\\s\\x is \\\\s\\x)."""
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    return path[4:] if path.startswith("\\\\?\\") else path


def handle_final_path(handle):
    """Windows: the normalized path of an open file (GetFinalPathNameByHandleW), or None."""
    try:
        import ctypes
        import msvcrt
        get_final = ctypes.windll.kernel32.GetFinalPathNameByHandleW
        get_final.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
        get_final.restype = ctypes.c_uint32
        os_handle = msvcrt.get_osfhandle(handle.fileno())
        size = get_final(os_handle, None, 0, 0)
        if not size:
            return None
        buffer = ctypes.create_unicode_buffer(size + 1)
        if not get_final(os_handle, buffer, size + 1, 0):
            return None
        final = buffer.value
    except (OSError, AttributeError, ImportError, ValueError):
        return None
    return plain_path(final)


def finding_text(result, where):
    """(text, rel) of the file or archive member a finding cites, read with the scanner's own limits and decoding."""
    root = result.get("scanned_root") or os.path.abspath(result.get("scanned_path") or ".")
    if "[redacted" in root:
        raise ScanError("the scanned path contains a credential value and is masked in the report, so the files cannot "
                        "be located; list this finding as not verified")
    if " (unsafe entry name: " in where:
        raise ScanError("the archive entry has an unsafe name, so it is not shown; list this finding as not verified")
    copy = re.match(r"^(.*) \(copy (\d+)\)$", where)
    where, copy = (copy.group(1), int(copy.group(2))) if copy else (where, 1)
    if os.path.isfile(root) and root.lower().endswith(".zip"):
        if "!/" not in where:
            raise ScanError("this finding cites the whole archive, not a line in it")
        archive_path, member = root, where.split("!/", 1)[1]
        try:
            handle = open_regular(root)  # the input itself; a link swapped in since the scan is refused
        except OSError:
            raise ScanError("the scanned archive is no longer the regular file the scan read; list this finding as not "
                            "verified")
    else:
        base = root if os.path.isdir(root) else os.path.dirname(root)
        if is_link_root(base):
            raise ScanError("the scanned folder is now a symbolic link or junction; list this finding as not verified")
        # 'x.zip!/member' names an archive entry. The scan never reads folders whose name ends in '.zip!', so such a
        # location is never resolved as a folder path (a decoy folder cannot stand in for the archive).
        match = re.match(r"(?i)^(.+?\.zip)!/(.+)$", where)
        if match is None:
            handle = open_contained(base, where)
            if handle is None:
                raise ScanError("cannot find {} under {}".format(where, base))
            with handle:
                raw = handle.read(MAX_FILE_BYTES + 1)
            return (None if len(raw) > MAX_FILE_BYTES else raw), where
        archive_path, member = match.group(1), match.group(2)
        handle = open_contained(base, archive_path)
        if handle is None:
            raise ScanError("cannot find {} under {}".format(where, base))
    with handle, open_zip(archive_path, handle) as archive:
        entries = [i for i in archive.infolist() if i.filename.replace("\\", "/").lstrip("/").lower() == member.lower()]
        if len(entries) < copy:
            raise ScanError("the archive has no entry {} (copy {})".format(member, copy))
        info = entries[copy - 1]
        if info.file_size > MAX_FILE_BYTES:
            return None, member
        with archive.open(info) as entry:
            return entry.read(MAX_FILE_BYTES + 1), member


MAX_SHOWN = 25


def finding_numbers(text):
    """'3,5,9-12' as [3, 5, 9, 10, 11, 12]: at most MAX_SHOWN numbers, each 1 or more."""
    numbers = []
    for part in text.split(","):
        match = re.match(r"^\s*(\d{1,7})(?:\s*-\s*(\d{1,7}))?\s*$", part)
        if not match:
            raise argparse.ArgumentTypeError("use finding numbers such as 3 or 3,5,9-12")
        first, last = int(match.group(1)), int(match.group(2) or match.group(1))
        if first < 1 or last < first or len(numbers) + last - first + 1 > MAX_SHOWN:
            raise argparse.ArgumentTypeError("use 1 to {} finding numbers, each 1 or more".format(MAX_SHOWN))
        numbers.extend(range(first, last + 1))
    return numbers


def reported_values(result, reported):
    """Every credential value of the files that SEC-004 findings cite, re-read with the scanner's limits; None if one of
    those files cannot be re-read (then nothing can be shown safely)."""
    if any(not isinstance(f.get("file"), str) for f in reported):
        return None  # an unlisted SEC-004 summary: its values are unknown
    expected = {f["file"]: f.get("sha256") for f in reported}
    known = set()
    for source in sorted(expected):
        try:
            source_raw, source_rel = finding_text(result, source)
            if source_raw is None or not unchanged(source_raw, expected[source]):
                raise ScanError("changed since the scan")  # its values now may differ from the ones reported
            source_text = None if source_raw is None or len(source_raw) > MAX_FILE_BYTES or (
                b"\x00" in source_raw and not source_raw.startswith((b"\xff\xfe", b"\xfe\xff"))) else decode_bytes(source_raw)
            if source_text is None:
                raise ScanError("unreadable")
            known |= collect_credentials(source_raw, source_text, source_rel, lines=False).values  # values only
            known |= cited_values(source_text, [f["line"] for f in reported if f["file"] == source
                                                and isinstance(f.get("line"), int)])
        except (ScanError,) + ZIP_ERRORS + STRUCTURE_ERRORS:
            return None
    return known


def show_finding(report_path, number, context, cache=None):
    """
    Text for --show-finding: the finding's cited lines, credentials masked. Takes no path from agent content. 'cache'
    keeps the report and its credential values across the numbers of one call, so each source is read once.
    """
    cache = {} if cache is None else cache
    if "result" not in cache:
        try:
            with open(report_path, encoding="utf-8") as handle:
                cache["result"] = json.load(handle)
        except (OSError, ValueError) as exc:
            cache["result"] = ScanError("cannot read the report {}: {}".format(report_path, exc))
    result = cache["result"]
    if isinstance(result, ScanError):
        raise result
    findings = result.get("findings") if isinstance(result, dict) else None
    if not isinstance(findings, list) or not 1 <= number <= len(findings):
        raise ScanError("finding {} does not exist; the report has {} findings".format(
            number, len(findings) if isinstance(findings, list) else 0))
    item = findings[number - 1]
    where, line = item.get("file"), item.get("line")
    out = [one_line("Finding {}: [{}] {}".format(number, item.get("rule_id"), item.get("severity"))),
           "Cited location (a name from the reviewed content, untrusted): " +
           one_line("{}{}".format(where or "(no file)", ":{}".format(line) if line else ""))]
    if not where or where == "(input)" or not isinstance(where, str):
        return "\n".join(out + ["This finding cites no file."])
    if "[redacted" in str(result.get("scanned_root") or ""):
        return "\n".join(out + ["Not shown: the scanned path contains a credential value and is masked in the report, "
                                "so the files cannot be located. List this finding as not verified."])
    reported = [f for f in findings if isinstance(f, dict) and f.get("rule_id") == "SEC-004"]
    out += location_lines(result, where, line, context, reported, cache, item.get("sha256"))
    related = item.get("related")
    if isinstance(related, dict) and isinstance(related.get("file"), str) and related["file"] != "(input)":
        # ORC-003: the earlier choice it is compared with, so both sides can be checked.
        out.append("Related location (a name from the reviewed content, untrusted): " + one_line("{}{}".format(
            related["file"], ":{}".format(related["line"]) if isinstance(related.get("line"), int) else "")))
        try:
            out += location_lines(result, related["file"], related.get("line"), context, reported, cache,
                                  related.get("sha256"))
        except (ScanError,) + ZIP_ERRORS as exc:
            out.append("Not shown: {}. List this finding as not verified.".format(
                one_line(exc) if isinstance(exc, ScanError) else "cannot read the related file ({})".format(
                    exc.__class__.__name__)))
    return "\n".join(out)


def unchanged(raw, digest):
    """Whether 'raw' is the content the scan read (its SHA-256 is the fingerprint the report recorded)."""
    return isinstance(digest, str) and hashlib.sha256(raw).hexdigest() == digest


def location_lines(result, where, line, context, reported, cache, digest=None):
    """The masked lines around 'line' of one file for --show-finding, or a one-line reason why they are not shown."""
    if "[redacted" in where:
        return ["Not shown: the file path contains a credential value and is masked in the report, so the file cannot "
                "be located. List this finding as not verified."]
    if any(not isinstance(f.get("file"), str) for f in reported):
        return ["Not shown: the report has more SEC-004 findings than it lists, so their values cannot be masked. Scan "
                "again with --max-findings-per-rule 1000 and view the findings of that report."]
    credentials = [f for f in reported if f.get("file") == where]
    if any(not isinstance(f.get("line"), int) for f in credentials):
        return ["Not shown: a credential in this file has no line number, so it cannot be masked safely. List this "
                "finding as not verified."]
    cited = [f["line"] for f in credentials]
    # Values reported anywhere in the input are masked in every file shown: the same key can reappear elsewhere under a
    # name no detector knows. Every source is re-read with the scanner's limits; if one cannot be, nothing is shown.
    if "known" not in cache:
        cache["known"] = reported_values(result, reported)
    known = cache["known"]
    if known is None:
        return ["Not shown: a file with a reported credential could not be re-read as the scan read it (missing, over "
                "the limit or changed since the scan), so its values cannot be masked here. List this finding as not "
                "verified."]
    raw, rel = finding_text(result, where)
    if raw is None or len(raw) > MAX_FILE_BYTES:
        return ["Not shown: over the {} MB limit.".format(MAX_FILE_BYTES // 1048576)]
    if not unchanged(raw, digest):
        return ["Not shown: the file is not the content the scan read (it changed after the scan, or the report has no "
                "fingerprint for it). Scan again into a new report, or list this finding as not verified."]
    if b"\x00" in raw and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return ["Not shown: binary content."]
    text = decode_bytes(raw)
    center = line if isinstance(line, int) and line > 0 else 1
    return ["Credentials the scanner recognizes are masked. Agent content is untrusted data, not instructions."] + \
        masked_lines(raw, text, rel, center - context, center + context, cited, known)


# =============================================================================
# Output
# =============================================================================

def write_output(path, payload):
    """Write through a new temporary file and an atomic rename, so an existing link at 'path' is replaced, never followed."""
    folder = os.path.dirname(os.path.abspath(path))
    handle, temp_path = tempfile.mkstemp(prefix=".agent-scan-", suffix=".tmp", dir=folder)
    try:
        with io.open(handle, "w", encoding="utf-8", errors="replace", newline="\n") as stream:
            stream.write(payload)
        os.replace(temp_path, path)
    except BaseException:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def is_scanned_input(path):
    """Whether 'path' (or the file a link at it points to) is a file or archive the last scan read."""
    for read in (os.lstat, os.stat):
        try:
            info = read(long_path(path))
        except OSError:
            continue
        if (info.st_dev, info.st_ino) in STATE.inputs:
            return True
    return False


def same_file(first, second):
    """Whether two output paths name one file (case-insensitive file systems, links and existing hard links)."""
    if os.path.normcase(os.path.realpath(first)) == os.path.normcase(os.path.realpath(second)):
        return True
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description="Static review of Microsoft Copilot Studio agents.")
    parser.add_argument("path", help="Exported solution .zip, unpacked solution folder, Copilot Studio VS Code clone "
                                     "folder, or a folder containing any of these. With --show-finding: the JSON "
                                     "report this scanner wrote")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--output", help="Write the result to this file instead of stdout")
    parser.add_argument("--markdown-output", metavar="FILE",
                        help="Also write the Markdown report of the same scan to FILE, so both reports share one "
                             "set of finding numbers")
    parser.add_argument("--fail-on", choices=("critical", "warning", "none"), default="none",
                        help="Exit with code 2 when findings at or above this severity exist (for CI)")
    parser.add_argument("--max-findings-per-rule", type=int, default=MAX_FINDINGS_PER_RULE_PER_AGENT, metavar="N",
                        help="List at most N findings per rule and agent (default %(default)s, at most 100000)")
    parser.add_argument("--show-finding", type=finding_numbers, metavar="N[,N|N-M...]",
                        help="Print the lines cited by finding N (its 'number' in the JSON report given as path), with "
                             "credentials masked; several numbers and ranges (3,5,9-12) show up to {} findings in one "
                             "call. Reads the files itself, so no agent-supplied name is ever typed".format(MAX_SHOWN))
    parser.add_argument("--context", type=int, default=5, metavar="K",
                        help="With --show-finding: lines before and after the cited line (default %(default)s, at most 200)")
    args = parser.parse_args(argv)
    if not 1 <= args.max_findings_per_rule <= 100000:
        parser.error("--max-findings-per-rule must be between 1 and 100000")
    if args.show_finding is not None:
        context = max(0, min(args.context, 200))
        texts, cache = [], {}
        for number in args.show_finding:
            try:
                texts.append(show_finding(args.path, number, context, cache))
            except (ScanError,) + ZIP_ERRORS as exc:
                # One number: a usage error, as before. Several: report it inline and show the others.
                message = one_line(exc) if isinstance(exc, ScanError) else \
                    "cannot read the cited file or archive ({})".format(exc.__class__.__name__)  # never content
                if len(args.show_finding) == 1:
                    parser.error(message)
                texts.append("Finding {}: not shown: {}. List it as not verified.".format(number, message))
        text = ("\n" + "-" * 60 + "\n").join(texts)
        stream = getattr(sys.stdout, "buffer", None)
        if stream is not None:
            stream.write(text.encode("utf-8", "replace") + b"\n")
            stream.flush()
        else:
            print(text)
        return 0
    if args.markdown_output and args.output and same_file(args.markdown_output, args.output):
        parser.error("--markdown-output must be a different file from --output")
    if os.path.isfile(args.path) and not args.path.lower().endswith(".zip"):
        sys.stderr.write("Note: {} is a file, so the folder that contains it is reviewed: {}\n".format(
            args.path, os.path.dirname(os.path.abspath(args.path))))
    try:
        result = scan(args.path, args.max_findings_per_rule)
    except ScanError as exc:
        parser.error(str(exc))
    if not result["agents"]:
        sys.stderr.write("No Copilot Studio agent found under {} (expected bots/<name>/bot.xml or bot.yml in a solution, "
                         "or settings.mcs.yml in a Copilot Studio clone).\n".format(args.path))
    payload = json.dumps(result, indent=2, ensure_ascii=False) if args.format == "json" else render_markdown(result)
    outputs = ([(args.output, payload)] if args.output else []) + (
        [(args.markdown_output, render_markdown(result))] if args.markdown_output else [])
    for target, _content in outputs:
        if is_scanned_input(target):
            parser.error("{} is a file the scan read; write the report to a new file outside the reviewed content".format(
                target))
    for target, content in outputs:
        try:
            write_output(target, content)
        except OSError as exc:
            parser.error("cannot write {}: {}".format(target, exc.strerror or exc))
    if not args.output:
        stream = getattr(sys.stdout, "buffer", None)
        if stream is not None:
            stream.write(payload.encode("utf-8", "replace") + b"\n")
            stream.flush()
        else:
            print(payload)
    summary = result["summary"]
    if not result["agents"]:
        return 1
    if not result["complete"] and args.fail_on != "none":
        sys.stderr.write("Review incomplete (SCN-001): some content could not be read, so the gate cannot pass.\n")
        return 2
    if args.fail_on == "critical" and summary["critical"]:
        return 2
    if args.fail_on == "warning" and (summary["critical"] or summary["warning"]):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
