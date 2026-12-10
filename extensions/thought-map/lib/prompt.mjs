export const SYNC_TAG = "[thought-map]";

const WRAPPER_BLOCKS = /<(system_notification|system_reminder|canvas-context|app_user_message_source_json|forwarded_user_message_source_json|current_datetime|reminder|attachments?)\b[^>]*>[\s\S]*?<\/\1>/gi;

const clip = (s, n) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

// Separates what the user actually said from app wrappers, notifications and agent-to-agent messages.
// Returns { isUser, gist } for user turns, { isUser: false, internal: "facilitator" | "reminder" } for
// the extension's own prompts, and { isUser: false, background } for other non-user prompts worth noting.
export function readPrompt(raw) {
    const text = String(raw || "");
    const head = text.slice(0, 4000);
    if (/\[thought-map\] (SYNC|FIX|BRIEF|ASK|CHAT)\b/.test(head)) return { isUser: false, internal: "facilitator" };
    if (text.startsWith(SYNC_TAG)) return { isUser: false, internal: "reminder" };
    if (/<cross_session_message\b/i.test(text)) {
        const body = text.replace(/<cross_session_message\b[^>]*>[\s\S]*?<\/cross_session_message>/i, "").replace(WRAPPER_BLOCKS, "").trim();
        return { isUser: false, background: body ? `Message from another session: ${clip(body, 3000)}` : "" };
    }
    let rest = text.replace(WRAPPER_BLOCKS, "").trim();
    if (!rest) {
        const note = (text.match(/<system_notification\b[^>]*>([\s\S]*?)<\/system_notification>/i)?.[1] || "").replace(/<[^>]+>[\s\S]*?<\/[^>]+>/g, "").trim();
        return { isUser: false, background: note ? `Notification: ${clip(note, 400)}` : "" };
    }
    const spawn = rest.match(/^\[SPAWN REQUEST\][\s\S]*?Additional instructions from the user:\s*([\s\S]*)$/i);
    if (spawn) rest = `/spawn: ${spawn[1].trim()}`;
    else if (/^\[[A-Z ]+REQUEST\]/.test(rest)) rest = rest.split("\n")[0];
    return { isUser: true, gist: rest };
}
