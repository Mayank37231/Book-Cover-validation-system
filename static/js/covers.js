const coverForm = document.querySelector("#cover-form");
const coverFile = document.querySelector("#cover-file");
const coverOutput = document.querySelector("#cover-output");
const historyBody = document.querySelector("#cover-history");
const refreshButton = document.querySelector("#refresh-results");

coverForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = coverFile.files[0];
    if (!file) return;

    coverOutput.className = "cover-output";
    coverOutput.textContent = "Validating cover...";
    const formData = new FormData();
    formData.append("cover", file);

    const response = await fetch("/api/covers/validate", {
        method: "POST",
        body: formData,
    });
    const payload = await response.json();
    if (!response.ok) {
        coverOutput.innerHTML = `<p class="badge danger">${payload.error || "Validation failed"}</p>`;
        return;
    }
    renderResult(payload);
    loadHistory();
});

refreshButton.addEventListener("click", loadHistory);

function renderResult(result) {
    const statusClass = result.status === "PASS" ? "" : "warn";
    const annotation = result.annotationsUrl
        ? `<a class="annotation-link" href="${result.annotationsUrl}" target="_blank">Open annotation</a>`
        : "";
    coverOutput.innerHTML = `
        <div class="result-head">
            <span class="badge ${statusClass}">${result.status}</span>
            <strong>${Math.round(result.confidence * 100)}% confidence</strong>
        </div>
        <div class="profile-row"><span>ISBN</span><strong>${result.isbn}</strong></div>
        <div class="profile-row"><span>Issue</span><strong>${result.issueType || "None detected"}</strong></div>
        <div class="profile-row"><span>Revision</span><strong>${result.revision}</strong></div>
        <pre>${result.correctionInstructions || "All validation rules met."}</pre>
        ${annotation}
        <h2>Airtable Payload</h2>
        <pre>${escapeHtml(JSON.stringify(result.airtable, null, 2))}</pre>
        <h2>Email Preview</h2>
        <pre>${escapeHtml(result.emailPreview)}</pre>
    `;
}

async function loadHistory() {
    const response = await fetch("/api/covers/results");
    const payload = await response.json();
    historyBody.innerHTML = payload.results.map((item) => `
        <tr>
            <td>${new Date(item.createdAt).toLocaleString()}</td>
            <td>${item.isbn}</td>
            <td><span class="badge ${item.status === "PASS" ? "" : "warn"}">${item.status}</span></td>
            <td>${Math.round(item.confidence * 100)}%</td>
            <td>${item.issueType || "None"}</td>
        </tr>
    `).join("");
}

function escapeHtml(value) {
    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

loadHistory();
