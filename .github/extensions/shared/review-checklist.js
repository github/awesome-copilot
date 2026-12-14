function renderReviewChecklist(checks, onChange, onError) {
    const list = document.createElement("ul");
    list.className = "review-checklist";
    for (const check of checks) {
        const row = document.createElement("li");
        const input = document.createElement("input");
        const text = renderReviewMarkdown(check.text);
        const labelId = `review-check-text-${check.id}`;
        text.id = labelId;
        input.type = "checkbox";
        input.checked = check.checked;
        input.dataset.checkId = check.id;
        input.setAttribute("aria-labelledby", labelId);
        let saving = false;
        input.addEventListener("change", async () => {
            if (saving) {
                input.checked = !input.checked;
                return;
            }
            saving = true;
            try {
                await onChange({ checkId: check.id, expectedRevision: check.revision, checked: input.checked });
            } catch (error) {
                input.checked = check.checked;
                onError(error);
            } finally {
                saving = false;
            }
        });
        row.append(input, text);
        list.append(row);
    }
    return list;
}
