/* FACTVERSE Protected Admin Dashboard */

import { escapeAttr, escapeHtml } from "./visuals.js";

const adminState = {
  authenticated: false,
  overview: null,
  statusFilter: "all",
  search: "",
  editingId: null,
};

function getCookie(name) {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : "";
}

async function adminFetch(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.method && options.method !== "GET") {
    headers["Content-Type"] = "application/json";
    const csrf = getCookie("csrftoken");
    if (csrf) headers["X-CSRFToken"] = csrf;
  }
  const resp = await fetch(url, { ...options, headers, credentials: "same-origin" });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const err = new Error(data.error || `Request failed (${resp.status})`);
    err.status = resp.status;
    throw err;
  }
  return data;
}

function showAdminToast(msg) {
  const el = document.getElementById("admin-toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("is-visible");
  clearTimeout(showAdminToast._t);
  showAdminToast._t = setTimeout(() => el.classList.remove("is-visible"), 3200);
}

function formatTime(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

async function loadOverview() {
  try {
    const params = new URLSearchParams({
      status: adminState.statusFilter,
      q: adminState.search,
    });
    const data = await adminFetch(`/api/admin/overview/?${params.toString()}`);
    adminState.authenticated = true;
    adminState.overview = data;
    document.getElementById("admin-login-view").style.display = "none";
    document.getElementById("admin-app-view").style.display = "block";
    renderOverview(data);
  } catch (err) {
    if (err.status === 401) {
      adminState.authenticated = false;
      document.getElementById("admin-login-view").style.display = "block";
      document.getElementById("admin-app-view").style.display = "none";
    } else {
      showAdminToast(err.message);
    }
  }
}

function renderOverview(data) {
  const stats = data.stats || {};
  const refresh = data.refresh_status || {};
  document.getElementById("admin-stats-grid").innerHTML = `
    <div class="glass-card" style="padding:1rem;">
      <span class="meta-label">Total Facts</span>
      <strong style="font-size:1.6rem;">${stats.total_facts ?? 0}</strong>
    </div>
    <div class="glass-card" style="padding:1rem;">
      <span class="meta-label">Approved &amp; Live</span>
      <strong style="font-size:1.6rem;color:var(--emerald);">${stats.approved_facts ?? 0}</strong>
    </div>
    <div class="glass-card" style="padding:1rem;">
      <span class="meta-label">Pending / Flagged</span>
      <strong style="font-size:1.6rem;color:var(--amber);">${(stats.pending_review ?? 0) + (stats.flagged_facts ?? 0)}</strong>
    </div>
    <div class="glass-card" style="padding:1rem;">
      <span class="meta-label">Last Update</span>
      <div style="font-size:0.9rem;font-weight:600;margin-top:0.25rem;">${escapeHtml(formatTime(refresh.last_updated_at))}</div>
      <div style="font-size:0.76rem;color:var(--text-muted);">Status: ${escapeHtml(refresh.last_status || "unknown")}</div>
    </div>
  `;

  // Populate category select in Add/Edit form
  const catSelect = document.getElementById("admin-fact-category");
  if (catSelect && data.categories) {
    const prev = catSelect.value;
    catSelect.innerHTML = data.categories
      .map((c) => `<option value="${escapeAttr(c.slug)}">${escapeHtml(c.name)}</option>`)
      .join("");
    if (prev) catSelect.value = prev;
  }

  // Render Facts Table
  const factsBody = document.getElementById("admin-facts-tbody");
  factsBody.innerHTML = (data.facts || [])
    .map(
      (f) => `
    <tr>
      <td>
        <div style="font-weight:600;">${escapeHtml(f.headline)}</div>
        <div style="font-size:0.78rem;color:var(--text-muted);">
          ${escapeHtml(f.category.name)} · <a href="${escapeAttr(f.source_url)}" target="_blank" rel="noopener noreferrer" style="color:var(--cyan);">${escapeHtml(f.source_name)}</a>
          ${f.flag_count ? `· <span style="color:var(--rose);">Flags: ${f.flag_count}</span>` : ""}
        </div>
      </td>
      <td><span class="badge badge-category">${escapeHtml(f.approval_label)}</span></td>
      <td style="font-size:0.82rem;">${escapeHtml(f.certainty_label)}</td>
      <td style="font-size:0.82rem;">${f.view_count}v / ${f.like_count}♥</td>
      <td>
        <div style="display:flex;flex-wrap:wrap;gap:0.35rem;">
          ${f.approval_status !== "approved" ? `<button class="btn-icon" data-admin-action="approve" data-id="${f.id}" type="button">Approve</button>` : ""}
          ${f.approval_status !== "rejected" ? `<button class="btn-icon" data-admin-action="reject" data-id="${f.id}" type="button">Reject</button>` : ""}
          <button class="btn-icon ${f.is_daily_pick ? "is-active" : ""}" data-admin-action="daily" data-id="${f.id}" type="button">Daily</button>
          <button class="btn-icon" data-admin-action="edit" data-id="${f.id}" type="button">Edit</button>
          <button class="btn-icon" data-admin-action="delete" data-id="${f.id}" type="button" style="color:#fda4af;">Del</button>
        </div>
      </td>
    </tr>`
    )
    .join("");

  // Render Categories management
  const catsBody = document.getElementById("admin-categories-list");
  catsBody.innerHTML = (data.categories || [])
    .map(
      (c) => `
    <div class="glass-card" style="padding:0.9rem;display:flex;justify-content:space-between;align-items:center;gap:1rem;">
      <div>
        <strong style="color:${escapeAttr(c.accent_color)};">${escapeHtml(c.name)}</strong>
        <span style="font-size:0.78rem;color:var(--text-muted);margin-left:0.5rem;">(${c.fact_count} facts)</span>
        <div style="font-size:0.82rem;color:var(--text-secondary);">${escapeHtml(c.description)}</div>
      </div>
      <button class="btn-icon" data-admin-cat-edit="${c.id}" type="button">Edit Desc</button>
    </div>`
    )
    .join("");

  // Render Refresh Logs
  const logsBody = document.getElementById("admin-logs-tbody");
  logsBody.innerHTML = (data.refresh_logs || [])
    .map(
      (log) => `
    <tr>
      <td style="font-size:0.82rem;">${escapeHtml(formatTime(log.started_at))}</td>
      <td><span class="badge ${log.status === "failed" ? "badge-certainty is-unexplained" : "badge-certainty"}">${escapeHtml(log.status_label)}</span></td>
      <td style="font-size:0.82rem;">${escapeHtml(log.triggered_by)}</td>
      <td style="font-size:0.82rem;">${escapeHtml(log.provider)}</td>
      <td style="font-size:0.82rem;">+${log.facts_approved} ok / +${log.facts_pending} pend / ${log.duplicates_skipped} dup</td>
      <td style="font-size:0.78rem;color:#fda4af;max-width:260px;word-break:break-word;">${escapeHtml(log.error_message || "—")}</td>
    </tr>`
    )
    .join("");
}

function populateFormForEdit(factId) {
  const fact = (adminState.overview?.facts || []).find((f) => f.id === factId);
  if (!fact) return;
  adminState.editingId = fact.id;
  document.getElementById("admin-form-title").textContent = `Edit Fact #${fact.id}`;
  document.getElementById("admin-fact-category").value = fact.category.slug;
  document.getElementById("admin-fact-headline").value = fact.headline;
  document.getElementById("admin-fact-text").value = fact.fact_text;
  document.getElementById("admin-fact-explanation").value = fact.explanation;
  document.getElementById("admin-fact-source-name").value = fact.source_name;
  document.getElementById("admin-fact-source-url").value = fact.source_url;
  document.getElementById("admin-fact-certainty").value = fact.certainty_level;
  document.getElementById("admin-fact-obscurity").value = fact.obscurity_score;
  document.getElementById("admin-cancel-edit-btn").style.display = "inline-flex";
  document.getElementById("admin-fact-form").scrollIntoView({ behavior: "smooth" });
}

function resetForm() {
  adminState.editingId = null;
  document.getElementById("admin-form-title").textContent = "Add Verified Fact";
  document.getElementById("admin-fact-form").reset();
  document.getElementById("admin-fact-obscurity").value = "85";
  document.getElementById("admin-cancel-edit-btn").style.display = "none";
}

function wireAdminEvents() {
  document.getElementById("admin-login-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const username = document.getElementById("admin-username").value.trim();
    const password = document.getElementById("admin-password").value;
    try {
      await adminFetch("/api/admin/login/", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      await loadOverview();
      showAdminToast("Signed in to FACTVERSE Admin.");
    } catch (err) {
      showAdminToast(err.message);
    }
  });

  document.getElementById("admin-logout-btn")?.addEventListener("click", async () => {
    await adminFetch("/api/admin/logout/", { method: "POST", body: "{}" });
    loadOverview();
  });

  document.getElementById("admin-force-refresh-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    btn.textContent = "Running Sync...";
    try {
      const res = await adminFetch("/api/admin/refresh/", { method: "POST", body: "{}" });
      showAdminToast(`Refresh finished: ${res.refresh_status?.refresh_outcome || "done"}`);
      await loadOverview();
    } catch (err) {
      showAdminToast(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "↻ Force Live Refresh";
    }
  });

  document.getElementById("admin-status-filter")?.addEventListener("change", (e) => {
    adminState.statusFilter = e.target.value;
    loadOverview();
  });

  let timer = null;
  document.getElementById("admin-search-input")?.addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      adminState.search = e.target.value.trim();
      loadOverview();
    }, 220);
  });

  document.getElementById("admin-cancel-edit-btn")?.addEventListener("click", resetForm);

  document.getElementById("admin-fact-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      category_slug: document.getElementById("admin-fact-category").value,
      headline: document.getElementById("admin-fact-headline").value.trim(),
      fact_text: document.getElementById("admin-fact-text").value.trim(),
      explanation: document.getElementById("admin-fact-explanation").value.trim(),
      source_name: document.getElementById("admin-fact-source-name").value.trim(),
      source_url: document.getElementById("admin-fact-source-url").value.trim(),
      certainty_level: document.getElementById("admin-fact-certainty").value,
      obscurity_score: Number(document.getElementById("admin-fact-obscurity").value || 85),
    };

    try {
      if (adminState.editingId) {
        await adminFetch(`/api/admin/facts/${adminState.editingId}/`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        showAdminToast("Fact updated.");
      } else {
        await adminFetch("/api/admin/facts/", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showAdminToast("New verified fact published.");
      }
      resetForm();
      await loadOverview();
    } catch (err) {
      showAdminToast(err.message);
    }
  });

  document.addEventListener("click", async (e) => {
    const actionBtn = e.target.closest("[data-admin-action]");
    if (actionBtn) {
      const action = actionBtn.dataset.adminAction;
      const id = Number(actionBtn.dataset.id);
      try {
        if (action === "approve") {
          await adminFetch(`/api/admin/facts/${id}/`, {
            method: "PATCH",
            body: JSON.stringify({ approval_status: "approved" }),
          });
          showAdminToast("Fact approved.");
        } else if (action === "reject") {
          await adminFetch(`/api/admin/facts/${id}/`, {
            method: "PATCH",
            body: JSON.stringify({ approval_status: "rejected" }),
          });
          showAdminToast("Fact rejected.");
        } else if (action === "daily") {
          await adminFetch(`/api/admin/facts/${id}/`, {
            method: "PATCH",
            body: JSON.stringify({ is_daily_pick: true }),
          });
          showAdminToast("Set as Fact of the Day.");
        } else if (action === "edit") {
          populateFormForEdit(id);
          return;
        } else if (action === "delete") {
          if (!window.confirm("Delete this fact permanently?")) return;
          await adminFetch(`/api/admin/facts/${id}/`, { method: "DELETE" });
          showAdminToast("Fact deleted.");
        }
        await loadOverview();
      } catch (err) {
        showAdminToast(err.message);
      }
      return;
    }

    const catBtn = e.target.closest("[data-admin-cat-edit]");
    if (catBtn) {
      const catId = Number(catBtn.dataset.adminCatEdit);
      const cat = (adminState.overview?.categories || []).find((c) => c.id === catId);
      if (!cat) return;
      const newDesc = window.prompt(`Update description for ${cat.name}:`, cat.description);
      if (!newDesc || !newDesc.trim()) return;
      try {
        await adminFetch(`/api/admin/categories/${catId}/`, {
          method: "PATCH",
          body: JSON.stringify({ description: newDesc.trim() }),
        });
        showAdminToast("Category updated.");
        await loadOverview();
      } catch (err) {
        showAdminToast(err.message);
      }
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  wireAdminEvents();
  loadOverview();
});
