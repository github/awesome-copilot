import people, { portrait } from "./staff.mjs";

const $ = id => document.getElementById(id);
const byId = new Map(people.map(person => [person.id, person]));
const nameOf = id => id === "you" ? "You" : byId.get(id).name;
const still = matchMedia("(prefers-reduced-motion: reduce)");
const plain = () => $("plain").checked;
const clock = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });

let state;
let openId = null;
let delivered = null;
let shown = null;

function element(tag, text, className) {
    const made = document.createElement(tag);
    if (text !== undefined) made.textContent = text;
    if (className) made.className = className;
    return made;
}

for (const person of people) {
    const desk = element("li");
    desk.id = `desk-${person.id}`;
    desk.title = `${person.name}, ${person.title}`;
    desk.innerHTML = portrait(person);
    desk.append(element("span", person.name));
    $("desks").append(desk);
}

/** An envelope crosses the room. Mail to everyone flies to three desks, which is enough to get the idea. */
function fly(email) {
    if (still.matches || document.hidden || !$("floor").offsetParent) return;
    const floor = $("floor").getBoundingClientRect();
    const middle = id => {
        const desk = $(`desk-${id}`)?.getBoundingClientRect();
        // Your desk is upstairs.
        return desk ? [desk.x - floor.x + desk.width / 2 - 11, desk.y - floor.y + desk.height / 2 - 8] : [floor.width / 2, -20];
    };
    const [x, y] = middle(email.from);
    for (const to of email.to.slice(0, 3)) {
        const envelope = element("i", undefined, email.problem ? "envelope problem" : "envelope");
        const [endX, endY] = middle(to);
        $("floor").append(envelope);
        envelope.animate([
            { transform: `translate(${x}px, ${y}px) scale(.6)` },
            { transform: `translate(${(x + endX) / 2}px, ${(y + endY) / 2 - 18}px) scale(1.15)` },
            { transform: `translate(${endX}px, ${endY}px) scale(.6)` },
        ], { duration: 900, easing: "ease-in-out" }).finished.catch(() => {}).then(() => envelope.remove());
    }
}

function row(email) {
    const item = element("li");
    const button = element("button", undefined, [email.problem && "problem", email.urgent && "urgent"].filter(Boolean).join(" "));
    button.type = "button";
    button.dataset.id = email.id;
    if (email.id === openId) button.setAttribute("aria-current", "true");
    if (!plain()) button.append(element("b", nameOf(email.from)));
    button.append(element("span", plain() ? email.fact : email.subject, "subject"), element("time", clock.format(email.at)));
    item.append(button);
    return item;
}

function drawList() {
    const list = $("list");
    const focused = list.contains(document.activeElement) ? document.activeElement.dataset.id : null;
    const top = list.scrollTop;
    const height = list.scrollHeight;
    list.replaceChildren(...state.emails.toReversed().map(row));
    if (!state.emails.length) list.append(element("li", "No mail yet. Ask Copilot for something and the office will get to work.", "empty"));
    // New mail goes on top, so somebody reading further down keeps their place.
    if (top > 0) list.scrollTop = top + list.scrollHeight - height;
    if (focused) list.querySelector(`[data-id="${focused}"]`)?.focus({ preventScroll: true });
}

function drawReader() {
    const email = state.emails.find(({ id }) => id === openId);
    // Leave an email alone while it's being read, so that selected text stays selected.
    const showing = JSON.stringify([email, plain()]);
    if (showing === shown) return;
    shown = showing;
    if (!email) return $("reader").replaceChildren();
    const to = email.to.length > 4 ? "Everyone" : email.to.map(nameOf).join(", ");
    const fact = element("p", undefined, email.problem ? "fact problem" : "fact");
    if (plain()) {
        fact.append(email.fact);
        return $("reader").replaceChildren(fact);
    }
    fact.append(element("b", "What really happened"), email.fact);
    $("reader").replaceChildren(element("h2", email.subject),
        element("p", `From ${nameOf(email.from)}, ${byId.get(email.from).title}. To ${to}.${email.files ? ` Attached: ${email.files.join(", ")}` : ""}`, "route"),
        element("p", email.body, `body from-${email.from}`), fact);
}

function drawFiles() {
    $("file-count").textContent = state.files.length ? `(${state.files.length})` : "";
    if (!state.files.length) return $("files").replaceChildren(element("p", "Nothing has been saved to the S: drive. Files that Copilot changes with its editing tools turn up here.", "empty"));
    const table = element("table");
    const head = element("tr");
    for (const title of plain() ? ["File", "Changes"] : ["What it's called now", "What it's really called", "Changes"]) {
        const cell = element("th", title);
        cell.scope = "col";
        head.append(cell);
    }
    table.createTHead().append(head);
    const body = table.createTBody();
    for (const { name, path, edits, created, deleted } of state.files) {
        const line = body.insertRow();
        const changes = [edits, created && "new", deleted && "deleted"].filter(Boolean).join(", ");
        for (const text of plain() ? [path, changes] : [name, path, changes]) line.insertCell().textContent = text;
    }
    $("files").replaceChildren(table);
}

function draw() {
    document.body.classList.toggle("plain", plain());
    $("status").textContent = plain() ? state.status.fact : state.status.text;
    $("status").classList.toggle("waiting", Boolean(state.status.waiting));
    $("request").textContent = state.request ? `${state.request.id}${state.request.open ? "" : ", done"}` : "";
    for (const person of people) $(`desk-${person.id}`).classList.toggle("busy", state.busy.includes(person.id));
    document.body.classList.toggle("meeting", Boolean(state.meeting));
    $("room").hidden = !state.meeting;
    $("topic").textContent = state.meeting?.topic ?? "";
    drawList();
    drawReader();
    drawFiles();
}

function receive(next) {
    const reopened = state?.stream !== next.stream;
    if (!reopened && next.revision < state.revision) return;
    // Follow the newest email, unless an older one is being read.
    const following = reopened || openId === null || openId === state.emails.at(-1)?.id;
    state = next;
    if (following || !state.emails.some(({ id }) => id === openId)) openId = state.emails.at(-1)?.id ?? null;
    draw();
    const newest = state.emails.at(-1)?.id ?? 0;
    if (!reopened) state.emails.filter(({ id }) => id > delivered).slice(-4).forEach(fly);
    delivered = newest;
}

function choose(id) {
    openId = id;
    for (const button of $("list").querySelectorAll("button")) {
        if (Number(button.dataset.id) === id) button.setAttribute("aria-current", "true");
        else button.removeAttribute("aria-current");
    }
    drawReader();
}

$("list").addEventListener("click", event => {
    const button = event.target.closest("button");
    if (button) choose(Number(button.dataset.id));
});
$("list").addEventListener("keydown", event => {
    const step = { ArrowDown: "nextElementSibling", ArrowUp: "previousElementSibling" }[event.key];
    const next = step && event.target.closest("li")?.[step]?.querySelector("button");
    if (!next) return;
    event.preventDefault();
    next.focus();
    choose(Number(next.dataset.id));
});

const tabs = [$("tab-inbox"), $("tab-files")];
function show(tab) {
    for (const each of tabs) {
        each.setAttribute("aria-selected", String(each === tab));
        each.tabIndex = each === tab ? 0 : -1;
        $(each.getAttribute("aria-controls")).hidden = each !== tab;
    }
}
for (const tab of tabs) {
    tab.addEventListener("click", () => show(tab));
    tab.addEventListener("keydown", event => {
        if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
        const other = tabs.find(each => each !== tab);
        show(other);
        other.focus();
    });
}
$("plain").addEventListener("change", () => state && draw());

const events = new EventSource("events");
events.onmessage = ({ data }) => receive(JSON.parse(data));
events.onerror = () => { $("status").textContent = "The phones are down. Trying again…"; };
