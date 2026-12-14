# Bridges and MCP Servers for After Effects

How a process outside After Effects gets work done inside it, and how to put
an MCP server in front of that safely. The ExtendScript each bridge runs is
covered by the adobe-after-effects-scripting skill.

## The four bridges

### 1. Command line

- Windows: `AfterFX.exe -r <file>` runs a script "in the existing instance";
  `-s "<code>"` runs a string.
- macOS: AppleScript `DoScriptFile` or `DoScript`, which needs the calling
  app to have Automation permission for After Effects.
- Nothing comes back on stdout. `app.exitCode` is returned on the command
  line on Windows and as the `DoScript` result on macOS; anything richer goes
  through a file. The SDK guide notes `AfterFX.com` as the way to get console
  feedback on Windows.
- Third-party tools report that instances started with `-m` do not receive
  `-r` scripts, and that a modal dialog blocks every script until it closes.

Good for a pipeline step that runs a known script. Poor for a conversation of
many small calls, because each one starts a process.

### 2. File mailbox

A ScriptUI panel or a `Startup` script polls a folder:

```jsx
/* Inside After Effects. ES3; JSON comes from json2.js. */
var acmeMailbox = new Folder(Folder.temp.fsName + "/acme-ae-bridge");
/* Scripts share one global namespace, and a ScriptUI panel's script runs again
   each time the panel opens: keep an earlier run's reply, and replace its task. */
var acmeUnsent;                   /* a reply the client has not collected yet */
var acmeTaskId;
if (acmeTaskId) { app.cancelTask(acmeTaskId); }
acmeTaskId = 0;
if (app.preferences.getPrefAsLong("Main Pref Section", "Pref_SCRIPTING_FILE_NETWORK_SECURITY") === 1) {
    acmeTaskId = app.scheduleTask("acmeCheckMailbox()", 1000, true);
} else {
    writeLn("Acme bridge not started: turn on Allow Scripts To Write Files And Access Network.");
}

function acmeCheckMailbox() {
    try {
        /* One request at a time: no new command until the last reply is out. */
        if (acmeUnsent) {
            if (!acmePublish(acmeUnsent)) { return; }
            acmeUnsent = null;
        }
        /* Claim the command by renaming it before reading it. The rename and the
           client's delete cannot both succeed, so a withdrawn command never runs,
           and a newer command.json is never touched. */
        var command = new File(acmeMailbox.fsName + "/command.json");
        var claimName = "working-" + new Date().getTime() + ".json";
        if (!command.exists || !command.rename(claimName)) { return; }
        var claimed = new File(acmeMailbox.fsName + "/" + claimName);
        claimed.encoding = "UTF-8";
        var request = null, problem = "Could not read it.", reply;
        if (claimed.open("r")) {
            var text = claimed.read();
            claimed.close();
            try { request = JSON.parse(text); } catch (parseErr) { problem = parseErr.toString(); }
        }
        if (!request) {
            reply = { ok: false, error: "The command was not run. " + problem };
        } else {
            try {
                reply = acmeRun(request);     /* a known command, inside an undo group */
            } catch (err) {
                reply = { ok: false, error: err.toString(), line: err.line };
            }
        }
        /* Kept through the run, so a crash leaves a record of the command. Only
           this bridge uses the name, so a file that will not go is harmless. */
        claimed.remove();
        reply.id = request ? request.id : null;
        acmeUnsent = JSON.stringify(reply);
        if (acmePublish(acmeUnsent)) { acmeUnsent = null; }
    } catch (fileErr) {
        /* Most often a file call: the preference was turned off, or the folder
           is not writable. Stop, rather than throw again on every poll. */
        app.cancelTask(acmeTaskId);
        writeLn("Acme bridge stopped: " + fileErr.toString());
    }
}

/* Write result.json.tmp, then rename it to result.json. Returns false, to try
   again on the next poll, while the client has not yet collected (deleted) the
   last result.json, or when a step fails. */
function acmePublish(text) {
    var target = new File(acmeMailbox.fsName + "/result.json");
    if (target.exists) { return false; }
    var temp = new File(acmeMailbox.fsName + "/result.json.tmp");
    temp.encoding = "UTF-8";
    var written = temp.open("w") && temp.write(text);
    var closed = temp.close();
    return written && closed && temp.rename(target.name);
}
```

`acmeRun` is the bridge's own lookup from command name to function, and
returns a reply object.

- Pure ExtendScript, no listening port. Needs **Allow Scripts To Write Files
  And Access Network**: without it `remove`, `write` and `rename` throw rather
  than return `false`, so check the preference before polling starts.
- Write every file under a temporary name and rename it into place, on both
  sides, so neither reads half a file. `File` calls report most failures by
  returning `false`; check every one.
- **Claim, then read.** After Effects renames `command.json` to a name only it
  uses before reading it, so it never deletes a file by a name the client can
  reuse. On a timeout, the client deletes `command.json`: if that succeeds,
  the command never runs. If the file is already gone, or the delete fails,
  After Effects may have claimed it: report After Effects as busy until the
  reply with that ID arrives.
- **The client collects each reply** by reading `result.json` and then
  deleting it, including one left from an earlier session. After Effects
  never replaces or deletes it, so it never touches a file the client is
  reading: a new reply waits until the last one is collected, and no new
  command is claimed meanwhile.
- Answer a request that fails to parse or run with an error reply. Nothing
  may escape the scheduled task: an exception there leaves the client without
  a reply.
- Give each request an ID and echo it in every reply, errors included, so a
  slow reply is never mistaken for the answer to a newer request.
- If After Effects quits while it runs a command, that reply never comes. The
  `working-*.json` left in the folder names the command, which may have run in
  part: check the project before sending it again.
- Latency is the polling interval; `app.cancelTask(acmeTaskId)` stops it.
- Dispatch only to known commands. A mailbox that evaluates whatever it is
  handed lets any process able to write the folder run code in After
  Effects.

### 3. Server in a CEP panel

Node.js in a CEP panel listens on loopback and answers each request with
`evalScript`:

- Bind to `127.0.0.1`, never `0.0.0.0`.
- Require a long random token, generated per session and handed to the
  client out of band.
- Refuse requests that carry an `Origin` or `Referer` header, so a web page in
  a browser cannot reach the server through the user's machine.
- Serialize arguments as JSON and parse them in the host script, which
  dispatches to a known function. Never `evalScript` text taken from a
  request.
- CEP is scheduled to be off by default in After Effects from December 2028
  and removed at the end of 2029, so plan a UXP or native successor.

### 4. AEGP

A C++ plugin runs a socket on its own thread and hands each request to the
main thread, where all of its After Effects work happens. Fastest and needs
no panel, at the cost of native builds per platform.

- **Threads.** "AEGP supports no threading at all": the one call safe from
  another thread is `AEGP_CauseIdleRoutinesToBeCalled()`. Suite lookups are
  not thread-safe either, so acquire `AEGP_UtilitySuite6` on the main thread
  and save that function pointer for the socket thread.
- **Queues.** The socket thread pushes each request onto a mutex-guarded queue
  and calls `AEGP_CauseIdleRoutinesToBeCalled()`. The idle hook pops one
  request, releases the mutex, and only then runs it with
  `AEGP_ExecuteScript`, so a long script never stalls the socket thread; it
  calls `AEGP_CauseIdleRoutinesToBeCalled()` again while requests remain.
  Replies go back through a second mutex-guarded queue for the socket thread
  to send, so the main thread never blocks on the network. On a timeout, the
  socket thread takes the request back out of the queue under the mutex; if
  the idle hook has already popped it, it runs, so wait for its reply.
- **Commands.** Map each request to a known command. `AEGP_ExecuteScript`
  takes only script text, so build it from a fixed call, such as
  `acmeRun(JSON.parse("..."))`, with the arguments as one JSON string escaped
  by a single, tested function. ExtendScript has no native `JSON`, so load
  `json2.js` and the command functions once at startup, for example with one
  `AEGP_ExecuteScript` call that runs `$.evalFile`. A socket that runs any
  script it receives lets whoever can reach it run code in After Effects.
- **Socket.** Secure it like the CEP panel server: `127.0.0.1` only, a
  per-session token, and, over HTTP, no requests that carry an `Origin` or
  `Referer` header.
- **Shutdown.** Close the socket and join the thread in a death hook
  (`AEGP_RegisterDeathHook`), which After Effects calls when it quits.

## An MCP server in front

### Protocol

- Servers expose **tools** (model-controlled), **resources**
  (application-controlled) and **prompts** (user-controlled).
- Transports are **stdio** and **Streamable HTTP**. A stdio server writes
  nothing to stdout except valid MCP messages; logs go to stderr.
- The specification's current revision is **2026-07-28**. It changed sessions
  and the HTTP transport, so examples written for 2025-11-25 and earlier may
  be legacy. Let the SDK handle the protocol, and check which revision it
  implements.
- SDKs: TypeScript (v2 packages `@modelcontextprotocol/server` and
  `@modelcontextprotocol/client`; v1's `@modelcontextprotocol/sdk` receives
  fixes for at least six months after v2's July 2026 release) and Python
  (`mcp` on PyPI).

### Security

From the specification and its security best practices:

- Prefer **stdio** for a local server: only the client that started it can
  talk to it.
- Over HTTP, "Servers MUST validate the Origin header on all incoming
  connections to prevent DNS rebinding attacks", should bind only to
  `127.0.0.1`, and should authenticate every connection, with a token or a
  local IPC channel.

For After Effects in particular:

- **Specific tools over a run-anything tool.** `create_composition`,
  `add_layer`, `set_property`, `queue_render` and `describe_project` each
  check their arguments. A tool that runs arbitrary ExtendScript is code
  execution in an application that may be allowed to write files and reach
  the network; if it exists, keep it off unless the user turns it on, and say
  so in its description.
- **No string building.** Send arguments as data, parse them inside After
  Effects, and never splice model output into a script.
- **One request at a time.** All work lands on After Effects' main thread.
  Queue, time out, and return "After Effects is busy" when a render or a
  dialog holds it. A request that timed out can still run later, so never
  resend it automatically: withdraw it if the bridge allows that, and
  otherwise wait for its reply.
- **Undo groups per tool call**, named after the tool, so a person can undo
  an agent's change.
- **Structured errors.** Return the ExtendScript error message and line, not
  just "failed".
- **Paths:** resolve any path a tool receives against an allowed folder, and
  refuse anything outside it.

## Open-source servers, for reference

These are what their READMEs described as of November 2026. Read the current
code before reusing any of it.

| Project | How it reaches After Effects |
| --- | --- |
| `Dakkshin/after-effects-mcp` | Installs a ScriptUI panel (`Window > mcp-bridge-auto.jsx`) that polls a command file with `app.scheduleTask` and writes a result file: the file mailbox. |
| `solomondivyananth/aftereffects-mcp` | stdio to a Node.js server, HTTP on a loopback port to a CEP panel, then `evalScript`. Loopback only, a 256-bit token, and requests with an `Origin` or `Referer` refused. |
| `JUNKDOGE-JOE/after-effects-mcp` | The MCP server runs in the CEP panel's Node.js host on a loopback HTTP port, with a stdio connector for clients. |
| `kumoproductions/mcp-aftereffects` | No panel by default: runs scripts with `-r` launches (Automation permission on macOS), with an optional `Startup` script that polls a mailbox in the temp folder. |
