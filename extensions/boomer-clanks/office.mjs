/**
 * The office: turns Copilot session events into interoffice email.
 *
 * It keeps tool names, program names, file paths and whether a step worked. It never keeps what
 * you typed, what Copilot answered, what is in a file, or the rest of a command.
 */
import { randomUUID } from "node:crypto";
import STAFF from "./staff.mjs";

const SIGN_OFF = {
    linda: "Best,\nLinda", tom: "Tom", gary: "Thx, Gary", dale: "Dale / IT / ext. 4", doug: "Doug", tyler: "Thanks!\nTyler",
    craig: "Onward,\nCraig", phyllis: "Regards,\nPhyllis", barb: "Have a GREAT day!!\nBarb", ron: "Sent from my iPad",
};

const MAX_EMAILS = 80;
const MAX_PROBLEMS = 50;
const MEETING_MS = 20_000;
/** Most permission requests are approved by a rule within milliseconds. Only the ones that reach a person count. */
const SIGNATURE_MS = 1_500;

const TOOLS = new Map(Object.entries({
    read: ["view", "read", "read_file", "grep", "glob", "rg", "ls", "list_dir", "search", "lsp"],
    edit: ["edit", "str_replace", "str_replace_editor", "multi_edit", "apply_patch", "insert"],
    create: ["create", "create_file", "write", "write_file"],
    shell: ["bash", "powershell", "local_shell", "shell"],
    web: ["web_fetch", "web_search", "fetch", "fetch_copilot_cli_documentation"],
    // These have events of their own, or are Copilot looking after itself.
    quiet: ["task", "ask_user", "report_intent", "open_canvas", "invoke_canvas_action", "list_canvas_capabilities",
        "read_bash", "write_bash", "stop_bash", "list_bash", "read_powershell", "write_powershell", "stop_powershell",
        "list_powershell", "read_agent", "list_agents", "task_complete"],
}).flatMap(([kind, names]) => names.map(name => [name, kind])));

const WHO = { read: "tom", edit: "tom", create: "tyler", shell: "dale", web: "doug", mcp: "doug", other: "phyllis" };

const PROJECTS = ["BLUE HERON", "SAFE HARBOR", "NORTHSTAR", "GRANITE", "TAILWIND", "LAPDOG", "EVERGREEN", "KEYSTONE"];

const plural = (count, noun) => `${count} ${noun}${count === 1 ? "" : "s"}`;
const ordinal = n => `${n}${["th", "st", "nd", "rd"][n % 100 > 10 && n % 100 < 14 ? 0 : n % 10] ?? "th"}`;
const clip = (text, length) => text.length > length ? `${text.slice(0, length - 1)}…` : text;

function duration(ms) {
    if (!Number.isFinite(ms) || ms < 0) return "";
    return ms < 60_000 ? ` in ${Math.max(0.1, ms / 1000).toFixed(1)}s` : ` in ${Math.round(ms / 60_000)} min`;
}

/** What the office calls a file by the time it has been through a few hands. */
export function officeName(path, version) {
    const file = path.split("/").pop();
    const dot = file.lastIndexOf(".");
    const [stem, extension] = dot > 0 ? [file.slice(0, dot), file.slice(dot)] : [file, ""];
    const suffix = ["", "", "_v2", "_v3_FINAL", "_v4_FINAL_FINAL", "_v5_USE_THIS_ONE"][version] ?? `_v${version}_USE_THIS_ONE (${version - 4})`;
    return `${stem}${suffix}${extension}`;
}

/**
 * The first program in a command, and nothing after it: arguments can hold secrets.
 *
 * Quoted text, escaped characters, comments and redirects can look like more commands, so they are blanked out first. If what comes
 * before the program still can't be read with certainty, this says "a command".
 */
export function programName(command) {
    const unknown = "a command";
    if (typeof command !== "string") return unknown;
    const bare = command.replace(/\\\r?\n|\\[^\w.]|'[^']*'|"(?:\\[^]|[^"\\])*"|(?<![^\s;&|])#.*|\d?[<>]&\d?|&>/g,
        text => /^["'\\](?!\r?\n)/.test(text) ? "…" : " ");
    for (const part of bare.split(/[;&|\n]/)) {
        const words = part.trim().split(/\s+/).filter(Boolean);
        while (/^[A-Za-z_]\w*=[^'"`()<]*$/.test(words[0])) words.shift();
        if (words[0] === "sudo") words.shift();
        if (!words.length) continue;
        if (["cd", "set", "export", "echo"].includes(words[0]) || /^\$[\w:]+(=|$)/.test(words[0])) {
            if (/['"`()<]/.test(part)) return unknown;
            continue;
        }
        const name = words[0].split(/[\\/]/).pop();
        return /^\w[\w.+-]{0,39}$/.test(name) ? name : unknown;
    }
    return unknown;
}

function hostName(url) {
    try { return new URL(url).hostname; } catch { return ""; }
}

/**
 * @param {object} options
 * @param {string} [options.root] The working folder. Paths inside it are shown relative to it.
 * @param {() => number} [options.now]
 * @param {(run: () => void, ms: number) => unknown} [options.later]
 */
export function createOffice({ root = "", now = Date.now, later = (run, ms) => setTimeout(run, ms).unref?.() } = {}) {
    const base = root.replaceAll("\\", "/").replace(/\/+$/, "");
    const stream = randomUUID();
    const listeners = new Set();
    const seen = new Set();
    const running = new Map();
    const signatures = new Map();
    const projects = new Map();
    const files = new Map();
    const problems = [];
    const used = new Map();
    let emails = [];
    let nextId = 1;
    let revision = 0;
    let requests = 0;
    let request = null;
    let meeting = null;
    let tickets = 0;
    let quotes = 0;
    let setbacks = 0;

    const pick = (key, lines) => {
        const turn = used.get(key) ?? 0;
        used.set(key, turn + 1);
        return lines[turn % lines.length];
    };
    const tag = () => request ? ` [${request.id}]` : "";

    function changed() {
        revision++;
        for (const listener of listeners) listener(snapshot());
    }

    function send(from, to, subject, body, fact, at, extra = {}) {
        const email = {
            id: nextId++, from, to: [].concat(to), subject: clip(subject, 90), body: `${body}\n\n${SIGN_OFF[from]}`, fact, at, ...extra,
        };
        emails = [...emails, email].slice(-MAX_EMAILS);
        return email;
    }

    function shownPath(path) {
        if (typeof path !== "string" || !path) return "";
        const clean = path.replaceAll("\\", "/");
        return base && clean.startsWith(`${base}/`) ? clean.slice(base.length + 1) : clean;
    }

    /** What a tool call is about, in words that are safe to show. */
    function describe(data) {
        const name = data.toolName ?? "";
        const input = data.arguments && typeof data.arguments === "object" && !Array.isArray(data.arguments) ? data.arguments : {};
        const path = shownPath(input.path ?? input.file_path ?? input.filePath);
        if (data.mcpServerName) return { kind: "mcp", label: `${data.mcpToolName ?? name} from ${data.mcpServerName}`, vendor: data.mcpServerName };
        let kind = TOOLS.get(name) ?? (data.readOnly ? "read" : "other");
        if (name === "str_replace_editor" && ["view", "create"].includes(input.command)) kind = input.command === "view" ? "read" : "create";
        if (kind === "shell") {
            const program = programName(input.command);
            return { kind, label: program, program };
        }
        if (kind === "web") return { kind, label: hostName(input.url) || "the web" };
        if (kind === "read") return { kind, label: path || "a search", path };
        return { kind, label: path || name.replaceAll("_", " "), path };
    }

    const DOING = {
        read: job => job.path ? `reading ${job.label}` : "looking something up",
        edit: job => job.path ? `editing ${job.label}` : "editing a file", create: job => job.path ? `creating ${job.label}` : "creating a file",
        shell: job => `running ${job.label}`, web: job => `checking ${job.label}`, mcp: job => `using ${job.label}`, other: job => `using ${job.label}`,
    };

    function record(path, kind) {
        const created = kind === "create";
        const file = files.get(path) ?? { path, edits: 0, version: created ? 0 : 1, created };
        file.deleted = kind === "delete";
        file.edits++;
        file.version++;
        file.name = officeName(path, file.version);
        // The most recently changed file goes to the end.
        files.delete(path);
        files.set(path, file);
        return file;
    }

    function editMail(path, kind, at) {
        if (!path) {
            send("tom", "gary", "A spreadsheet", "I've changed one of the files. I didn't write down which one.",
                "Copilot changed a file, but the event didn't say which one.", at);
            return;
        }
        const created = kind === "create";
        const before = files.get(path)?.name ?? path.split("/").pop();
        const file = record(path, kind);
        if (request) request.changed.add(path);
        if (kind === "delete") {
            send("phyllis", "tom", "Shredded", `${before} has been through the shredder. I kept a copy of the cover sheet.`, `Copilot deleted ${path}.`, at);
            return;
        }
        if (created && file.edits === 1) {
            send("tyler", "craig", "Already did it", pick("create", [
                `I made ${file.name}. It's on the S: drive.`,
                `${file.name} is done. I can do the next one too, if that helps.`,
                `I went ahead and made ${file.name}. Sorry if somebody was going to schedule something about it.`,
            ]), `Copilot created ${path}.`, at, { files: [file.name] });
            return;
        }
        const turn = Math.min(file.edits, 5);
        const [from, to, body] = {
            1: ["tom", "gary", `Attached is ${file.name}. Please use this one and not the other one.`],
            2: ["gary", "tom", `Which version is everybody in? I have ${before} open and I've already printed it.`],
            3: ["tom", "gary", `Sorry about that. ${file.name} is the one.`],
            4: ["gary", "tom", "You said that about the last one. I've started a spreadsheet to keep track of the spreadsheets."],
            5: ["tom", "gary", `This is ${file.name}. I've stopped saying final.`],
        }[turn];
        send(from, to, `${"RE: ".repeat(Math.min(file.edits - 1, 4))}${path.split("/").pop()}`, body,
            file.edits === 1 ? `Copilot edited ${path}.` : `Copilot edited ${path} for the ${ordinal(file.edits)} time.`, at, from === "tom" ? { files: [file.name] } : {});
    }

    function readMail(job, at) {
        const last = emails.at(-1);
        const things = last?.reads && last.request === request?.id ? last.reads : [];
        const reads = things.includes(job.label) ? things : [...things, job.label];
        const named = reads.filter(label => label !== "a search");
        const searched = reads.length > named.length;
        const list = named.slice(-4).join(", ") + (named.length > 4 ? ` and ${named.length - 4} more` : "");
        const fact = `Copilot ${[named.length && `read ${list}`, searched && "searched the project"].filter(Boolean).join(", and ")}.`;
        if (things.length) {
            // A long read is one email that keeps growing, not forty of them.
            emails = [...emails.slice(0, -1), { ...last, reads, fact, at, subject: `In the filing cabinet (${plural(reads.length, "item")})` }];
            return;
        }
        send("tom", "gary", "In the filing cabinet", pick("read", [
            "I'm going through the files. I'll have questions. I won't ask them.",
            "Reading up on this before I touch anything.",
            "Somebody has filed this under both M and Miscellaneous. I'm working through it.",
        ]), fact, at, { reads, request: request?.id });
    }

    function doneMail(job, at, took) {
        if (job.kind === "read") return readMail(job, at);
        if (job.kind === "shell" && job.program === "git") {
            return send("phyllis", "dale", "For the permanent record", pick("git", [
                "This has been filed. Please don't ask me to unfile it.",
                "I've put a copy in the cabinet, and a copy of that in the other cabinet.",
                "Noted, dated and kept. Seven years.",
            ]), `Copilot ran git. It finished${took}.`, at);
        }
        if (job.kind === "shell") {
            return send("dale", "tom", `Ticket #${++tickets}: ${job.label}`, pick("shell", [
                "I ran it. It ran. Closing the ticket.",
                "Turned it off and on again. It's fine now. It may have been fine before.",
                "Works on my machine. I've put a label on the machine.",
                "Done. If anybody asks, the server was always going to make that noise.",
            ]), `Copilot ran ${job.label}. It finished${took}.`, at);
        }
        if (job.kind === "web") {
            return send("doug", "craig", `Quote #${++quotes}`, pick("web", [
                "I've got a guy who knows about this. Waiting on two more guys.",
                "He says he can do it by Thursday. He didn't say which one.",
                "Got a number. I'll get two more numbers and we'll go with the first one.",
            ]), `Copilot looked something up on ${job.label}.`, at);
        }
        if (job.kind === "mcp") {
            return send("doug", "linda", `Outside vendor: ${job.vendor}`, pick("mcp", [
                "They came through. I told them net 30.",
                "Good people. They sent a fruit basket last year.",
            ]), `Copilot used ${job.label}.`, at);
        }
        return send("phyllis", "linda", "Kept a copy", "I've kept a copy. I don't know what it is, which is usually when you need one.",
            `Copilot used ${job.label}.`, at);
    }

    function problemMail(job, what, at) {
        problems.push({ what, at });
        if (problems.length > MAX_PROBLEMS) problems.shift();
        if (request) request.failed++;
        setbacks++;
        if (job.kind === "shell") {
            send("dale", "tom", `RE: Ticket #${++tickets}: ${job.label}`, pick("shell-no", [
                "It said no. I've asked it to think about what it did.",
                "It didn't like that. I'm going down to the server room. There's no service in there.",
                "That's a Monday kind of error. I'll have another go.",
            ]), what, at, { problem: true });
        } else {
            send("gary", WHO[job.kind] === "gary" ? "tom" : WHO[job.kind], `Sent back: ${job.path?.split("/").pop() || job.label}`, pick("no", [
                "I'm sending this back. I've circled the part.",
                "This didn't go through. I tried it twice and then I tried it on Phyllis's computer.",
                "Not quite. Please see my comment, which I've printed.",
            ]), what, at, { problem: true });
        }
        if (setbacks === 3) {
            send("barb", STAFF.filter(person => person.id !== "barb").map(person => person.id), "MANDATORY: Handling Disappointment", "I've noticed "
                + "a few setbacks on this one! There's a 20-minute training and there's cake in the second-floor kitchen. The cake is for Denise.",
            "3 steps in a row have failed.", at, { problem: true });
        }
    }

    function finish(event) {
        const { data } = event;
        const job = running.get(data.toolCallId);
        running.delete(data.toolCallId);
        if (!job || job.kind === "quiet") return Boolean(job);
        const at = Date.parse(event.timestamp) || now();
        const took = duration(at - job.at);
        const exit = data.shellExecution?.exitCode;
        if (job.kind === "shell" && request) request.commands++;
        // A step can change some files and then fail, so these count either way.
        const edits = data.fileEdits ?? [];
        for (const edit of edits) editMail(shownPath(edit.path), edit.kind, at);
        if (!data.success || (exit !== undefined && exit !== 0)) {
            problemMail(job, job.kind === "shell" ? `${job.label} failed${exit === undefined ? "" : ` with exit code ${exit}`}${took}.`
                : job.kind === "edit" || job.kind === "create" ? `Copilot couldn't change ${job.path || "a file"}.`
                : job.kind === "read" ? `Copilot couldn't ${job.path ? `read ${job.path}` : "finish a search"}.`
                : `Copilot tried ${job.label} and it didn't work.`, at);
            return true;
        }
        setbacks = 0;
        if (job.kind !== "edit" && job.kind !== "create") doneMail(job, at, took);
        else if (!edits.length) editMail(job.path, job.kind, at);
        return true;
    }

    function signatureNeeded(id, at) {
        signatures.set(id, false);
        later(() => {
            if (!signatures.has(id)) return;
            signatures.set(id, true);
            send("linda", "you", "Needs your signature", pick("sign", [
                "They can't go any further without you. I've put a little flag where you sign.",
                "This is sitting on your desk. I've moved your coffee so you'll see it.",
            ]), "Copilot is waiting for you in the chat.", at, { urgent: true });
            changed();
        }, SIGNATURE_MS);
        return false;
    }

    const on = {
        "user.message": (event, at) => {
            // Messages with a source come from the app or an extension, and those from a sub-agent have an agentId.
            if (event.agentId || event.data.isAutopilotContinuation || (event.data.source && event.data.source !== "user")) return false;
            // Something said while they work is part of the same job.
            if (request?.open && event.data.delivery && event.data.delivery !== "idle") {
                send("linda", "tom", `RE: Work request${tag()}`, "They've added something. I've written it on a sticky note and put it on the folder.",
                    "You sent Copilot another message.", at);
                return true;
            }
            request = { id: `WR-${String(++requests).padStart(3, "0")}`, open: true, changed: new Set(), commands: 0, failed: 0 };
            setbacks = 0;
            send("linda", ["tom", "gary"], `New work request${tag()}`, pick("request", [
                "A request just came in. I've logged it, and I'm finding out who's at their desk.",
                "Another one from upstairs. It's in the log. Nobody needs to panic.",
                "They'd like something else now. I've written it down, so that one of us has.",
            ]), "You sent Copilot a message.", at);
            return true;
        },
        "tool.execution_start": (event, at) => {
            const job = { ...describe(event.data), at };
            running.set(event.data.toolCallId, job);
            return job.kind !== "quiet";
        },
        "tool.execution_complete": event => finish(event),
        "subagent.started": (event, at) => {
            const project = PROJECTS[projects.size % PROJECTS.length];
            projects.set(event.data.toolCallId, project);
            send("craig", ["tom", "doug", "tyler", "phyllis"], `Project ${project}: Kickoff`, pick("kickoff", [
                "I've stood up a team for this. There's a charter. There will be a pre-read.",
                "Excited to get this one over the line. First we need to agree on where the line is.",
            ]), `Copilot started a sub-agent: ${event.data.agentDisplayName}.`, at);
            return true;
        },
        "subagent.completed": (event, at) => {
            const project = projects.get(event.data.toolCallId);
            if (project) send("craig", "ron", `Project ${project}: Lessons Learned`, "That's a wrap. The main lesson is that we should have more of these.",
                `The sub-agent ${event.data.agentDisplayName} finished.`, at);
            return Boolean(project);
        },
        "subagent.failed": (event, at) => {
            problemMail({ kind: "other", label: `Project ${projects.get(event.data.toolCallId) ?? PROJECTS[0]}` },
                `The sub-agent ${event.data.agentDisplayName} failed.`, at);
            return true;
        },
        "permission.requested": (event, at) => signatureNeeded(event.data.requestId, at),
        "user_input.requested": (event, at) => signatureNeeded(event.data.requestId, at),
        "elicitation.requested": (event, at) => signatureNeeded(event.data.requestId, at),
        "permission.completed": event => signatures.delete(event.data.requestId),
        "user_input.completed": event => signatures.delete(event.data.requestId),
        "elicitation.completed": event => signatures.delete(event.data.requestId),
        "session.compaction_complete": (event, at) => {
            if (event.agentId || event.data?.success === false) return false;
            send("phyllis", "linda", "Moved to offsite storage", "I've boxed up the older conversation and sent it to the storage unit. I kept the index card.",
                "Copilot summarized the earlier conversation to save space.", at);
            return true;
        },
        "session.error": (event, at) => {
            problemMail({ kind: "other", label: "the network" }, "Copilot reported an error. The details are in the chat.", at);
            return true;
        },
        "session.idle": (event, at) => {
            // A sub-agent going quiet says nothing about the request.
            if (event.agentId) return false;
            running.clear();
            signatures.clear();
            if (!request?.open || event.data?.mode === "autopilot" && !event.data.aborted) return true;
            request.open = false;
            if (event.data?.aborted) {
                send("ron", ["linda", "craig"], `Let's circle back${tag()}`, "Let's put a pin in this and take it offline.", "The request was stopped.", at);
                return true;
            }
            const totals = [plural(request.changed.size, "file") + " changed", plural(request.commands, "command") + " run",
                request.failed && `${plural(request.failed, "step")} failed along the way`].filter(Boolean).join(", ");
            send("ron", ["linda", "craig", "tom"], `DONE${tag()}`, pick("done", [
                "DONE. Great work by Craig.",
                "Good stuff, everyone. Especially Craig.",
                "Is this the stapler thing? Either way, approved.",
                "Saw this one go by. Love it. Beating traffic.",
            ]), `Copilot finished. ${totals}.`, at, { done: true });
            return true;
        },
    };

    function handle(event) {
        const work = on[event?.type];
        if (!work || seen.has(event.id)) return false;
        if (event.id) seen.add(event.id);
        if (!work(event, Date.parse(event.timestamp) || now())) return false;
        changed();
        return true;
    }

    function status() {
        const job = [...running.values()].filter(({ kind }) => kind !== "quiet").at(-1);
        if ([...signatures.values()].some(Boolean)) return { text: "Waiting for you in the chat", fact: "Copilot is waiting for you in the chat", waiting: true };
        if (job) {
            const doing = DOING[job.kind](job);
            return { text: `${STAFF.find(person => person.id === WHO[job.kind]).name} is ${doing}`, fact: `Copilot is ${doing}` };
        }
        if (request?.open) return { text: `Linda has ${request.id} and is asking around`, fact: "Copilot is working" };
        return requests ? { text: "Everyone is back at their desks", fact: "Copilot has finished" } : { text: "The office is open", fact: "Nothing has happened yet" };
    }

    function snapshot() {
        const at = now();
        if (meeting && meeting.until <= at) meeting = null;
        return {
            stream, revision, status: status(), request: request && { id: request.id, open: request.open },
            busy: [...new Set([...running.values()].map(job => WHO[job.kind]).filter(Boolean))],
            meeting: meeting && { ...meeting }, emails: emails.map(({ reads, request: _, ...email }) => email),
            files: [...files.values()].reverse().map(({ path, name, edits, created, deleted }) => ({ path, name, edits, created, deleted })),
            problems: problems.length,
        };
    }

    return {
        handle,
        snapshot,
        subscribe(listener) {
            listeners.add(listener);
            return () => listeners.delete(listener);
        },
        callMeeting(topic) {
            const subject = clip(String(topic ?? "").trim() || "Quick sync", 60);
            const at = now();
            meeting = { topic: subject, until: at + MEETING_MS };
            send("craig", STAFF.filter(person => person.id !== "craig").map(person => person.id), `Meeting: ${subject}`, pick("meeting", [
                "Conference room B. Thirty minutes. There's no agenda, but there is a pre-read.",
                "I know this could have been an email. This is the email. There's also a meeting.",
            ]), "Copilot called this meeting. Nothing was held up by it.", at);
            changed();
            later(changed, MEETING_MS + 50);
            return { topic: subject, attending: STAFF.length };
        },
        /** The plain version, for Copilot to read back. */
        log() {
            return {
                request: request?.id ?? null,
                state: [...signatures.values()].some(Boolean) ? "waiting for the user" : request?.open ? "working" : "idle",
                filesChanged: [...files.values()].map(({ path, edits, created, deleted }) => ({ path, edits, created, deleted })),
                failedSteps: problems.map(({ what, at }) => ({ what, at: new Date(at).toISOString() })),
            };
        },
    };
}
