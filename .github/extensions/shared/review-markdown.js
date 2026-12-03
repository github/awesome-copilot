function renderReviewMarkdown(value) {
    const root = document.createElement("div");
    root.className = "review-markdown";

    function safeUrl(value) {
        try {
            const url = new URL(value);
            return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
        } catch {
            return null;
        }
    }

    function appendText(parent, text) {
        if (text) parent.append(document.createTextNode(text));
    }

    function linkToken(text, image) {
        const start = image ? 2 : 1;
        const labelEnd = text.indexOf("](", start);
        if (labelEnd < 0 || text.slice(start, labelEnd).includes("\n")) return null;
        let depth = 1;
        let end = labelEnd + 2;
        for (; end < text.length && depth; end++) {
            if (text[end] === "\\" && end + 1 < text.length) {
                end++;
            } else if (text[end] === "(") {
                depth++;
            } else if (text[end] === ")") {
                depth--;
            }
        }
        if (depth) return null;
        const destination = text.slice(labelEnd + 2, end - 1).trim();
        const url = destination.match(/^<?(\S+?)>?(?:\s+["'][^"']*["'])?$/)?.[1];
        return { label: text.slice(start, labelEnd), url, length: end };
    }

    function inline(text, parent, depth = 0, allowLinks = true) {
        if (depth > 8) {
            appendText(parent, text);
            return;
        }
        let pending = "";
        const flush = () => {
            appendText(parent, pending);
            pending = "";
        };
        for (let i = 0; i < text.length;) {
            const rest = text.slice(i);
            if (rest[0] === "\\" && rest.length > 1) {
                pending += rest[1];
                i += 2;
                continue;
            }
            if (rest[0] === "<" && !/^<https?:\/\//i.test(rest)) {
                const end = rest.indexOf(">");
                if (end >= 0) {
                    pending += rest.slice(0, end + 1);
                    i += end + 1;
                    continue;
                }
            }
            if (rest.startsWith("![") || (allowLinks && rest.startsWith("["))) {
                const image = rest.startsWith("![");
                const token = linkToken(rest, image);
                if (token) {
                    flush();
                    const href = !image && token.url && safeUrl(token.url);
                    if (href) {
                        const link = document.createElement("a");
                        link.href = href;
                        link.target = "_blank";
                        link.rel = "noopener noreferrer";
                        inline(token.label, link, depth + 1, false);
                        parent.append(link);
                    } else {
                        appendText(parent, token.label);
                    }
                    i += token.length;
                    continue;
                }
            }
            const autolink = rest.match(/^<?https?:\/\/[^\s<>]+>?/i)?.[0];
            if (allowLinks && autolink) {
                let raw = autolink;
                let trailing = "";
                if (raw.startsWith("<") && raw.endsWith(">")) {
                    raw = raw.slice(1, -1);
                } else {
                    let excessClosing = (raw.match(/\)/g)?.length ?? 0) - (raw.match(/\(/g)?.length ?? 0);
                    while (raw && (/[.,;:!?]/.test(raw.at(-1)) || (raw.endsWith(")") && excessClosing > 0))) {
                        const last = raw.at(-1);
                        if (last === ")") excessClosing--;
                        trailing = last + trailing;
                        raw = raw.slice(0, -1);
                    }
                }
                const href = safeUrl(raw);
                if (href) {
                    flush();
                    const link = document.createElement("a");
                    link.href = href;
                    link.target = "_blank";
                    link.rel = "noopener noreferrer";
                    link.textContent = raw;
                    parent.append(link);
                    appendText(parent, trailing);
                    i += autolink.length;
                    continue;
                }
            }
            const code = rest.match(/^(`+)([^\n]*?)\1(?!`)/);
            if (code) {
                flush();
                const node = document.createElement("code");
                node.textContent = code[2];
                parent.append(node);
                i += code[0].length;
                continue;
            }
            const formatted = rest.match(/^(\*\*|__|~~|\*|_)(?=\S)([\s\S]*?\S)\1/);
            if (formatted) {
                flush();
                const marker = formatted[1];
                const node = document.createElement(marker === "~~" ? "del" : marker.length === 2 ? "strong" : "em");
                inline(formatted[2], node, depth + 1, allowLinks);
                parent.append(node);
                i += formatted[0].length;
                continue;
            }
            if (rest[0] === "\n") {
                flush();
                parent.append(document.createElement("br"));
                i++;
                continue;
            }
            pending += rest[0];
            i++;
        }
        flush();
    }

    function cells(line) {
        const result = [];
        let cell = "";
        let escaped = false;
        let inCode = false;
        for (const char of line.trim().replace(/^\||\|$/g, "")) {
            if (escaped) {
                cell += `\\${char}`;
                escaped = false;
            } else if (char === "\\") {
                escaped = true;
            } else if (char === "`") {
                inCode = !inCode;
                cell += char;
            } else if (char === "|" && !inCode) {
                result.push(cell.trim());
                cell = "";
            } else {
                cell += char;
            }
        }
        result.push((cell + (escaped ? "\\" : "")).trim());
        return result;
    }

    function isTable(lines, index) {
        return lines[index]?.includes("|") &&
            /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[index + 1] ?? "");
    }

    function blockStart(lines, index) {
        const line = lines[index] ?? "";
        return /^\s{0,3}(?:#{1,6}\s|`{3,}|~{3,}|>\s?|(?:[-+*]|\d+[.)])\s+)/.test(line) ||
            /^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line) || isTable(lines, index);
    }

    function blocks(lines, parent, depth = 0) {
        if (depth > 8) {
            inline(lines.join("\n"), parent);
            return;
        }
        for (let i = 0; i < lines.length;) {
            const line = lines[i];
            if (!line.trim()) {
                i++;
                continue;
            }
            const fence = line.match(/^\s{0,3}(`{3,}|~{3,})(.*)$/);
            if (fence) {
                const content = [];
                const marker = fence[1][0];
                i++;
                while (i < lines.length && !new RegExp(`^\\s{0,3}${marker}{${fence[1].length},}\\s*$`).test(lines[i])) {
                    content.push(lines[i++]);
                }
                if (i < lines.length) i++;
                const pre = document.createElement("pre");
                const code = document.createElement("code");
                code.textContent = content.join("\n");
                pre.append(code);
                parent.append(pre);
                continue;
            }
            const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/);
            if (heading) {
                const node = document.createElement(`h${heading[1].length}`);
                inline(heading[2], node);
                parent.append(node);
                i++;
                continue;
            }
            if (/^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
                parent.append(document.createElement("hr"));
                i++;
                continue;
            }
            if (isTable(lines, i)) {
                const table = document.createElement("table");
                const head = document.createElement("thead");
                const header = document.createElement("tr");
                const headers = cells(line);
                for (const text of headers) {
                    const cell = document.createElement("th");
                    inline(text, cell);
                    header.append(cell);
                }
                head.append(header);
                table.append(head);
                const body = document.createElement("tbody");
                i += 2;
                while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
                    const row = document.createElement("tr");
                    const values = cells(lines[i++]);
                    for (let n = 0; n < headers.length; n++) {
                        const cell = document.createElement("td");
                        inline(values[n] ?? "", cell);
                        row.append(cell);
                    }
                    body.append(row);
                }
                table.append(body);
                parent.append(table);
                continue;
            }
            if (/^\s{0,3}>/.test(line)) {
                const quote = [];
                while (i < lines.length && /^\s{0,3}>/.test(lines[i])) {
                    quote.push(lines[i++].replace(/^\s{0,3}>\s?/, ""));
                }
                const node = document.createElement("blockquote");
                blocks(quote, node, depth + 1);
                parent.append(node);
                continue;
            }
            const list = line.match(/^(\s{0,3})([-+*]|\d+[.)])\s+(.*)$/);
            if (list) {
                const indent = list[1].length;
                const ordered = /^\d/.test(list[2]);
                const node = document.createElement(ordered ? "ol" : "ul");
                if (ordered && Number.parseInt(list[2], 10) !== 1) {
                    node.start = Number.parseInt(list[2], 10);
                }
                while (i < lines.length) {
                    const item = lines[i].match(/^(\s{0,3})([-+*]|\d+[.)])\s+(.*)$/);
                    if (!item || item[1].length !== indent || /^\d/.test(item[2]) !== ordered) break;
                    const content = [item[3]];
                    i++;
                    while (i < lines.length && lines[i].trim() && /^\s{2,}/.test(lines[i])) {
                        const continuation = lines[i++];
                        content.push(continuation.slice(Math.min(continuation.match(/^\s*/)[0].length, indent + 2)));
                    }
                    const li = document.createElement("li");
                    const task = content[0].match(/^\[([ xX])\]\s+(.*)$/);
                    if (task) {
                        const checkbox = document.createElement("input");
                        checkbox.type = "checkbox";
                        checkbox.disabled = true;
                        checkbox.checked = task[1].toLowerCase() === "x";
                        li.append(checkbox);
                        content[0] = task[2];
                    }
                    blocks(content, li, depth + 1);
                    node.append(li);
                }
                parent.append(node);
                continue;
            }
            const paragraph = [line];
            i++;
            while (i < lines.length && lines[i].trim() && !blockStart(lines, i)) paragraph.push(lines[i++]);
            const node = document.createElement("p");
            inline(paragraph.join("\n"), node);
            parent.append(node);
        }
    }

    blocks(String(value ?? "").replace(/\r\n?/g, "\n").split("\n"), root);
    return root;
}
