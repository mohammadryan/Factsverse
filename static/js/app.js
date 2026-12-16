/* FACTVERSE Interactive Frontend Application */

import {
  escapeAttr,
  escapeHtml,
  getCategoryIconSvg,
  initCosmicCanvas,
  renderFactVisual,
} from "./visuals.js";

const STORAGE = {
  CLIENT_ID: "factverse_client_id",
  SURPRISE_SEEN: "factverse_surprise_seen",
  LAST_SURPRISE_CAT: "factverse_last_surprise_cat",
  STREAK: "factverse_daily_streak",
};

const state = {
  clientId: "",
  categories: [],
  featuredFact: null,
  dailyFact: null,
  trendingFacts: [],
  recentFacts: [],
  explorerFacts: [],
  bookmarkedFacts: [],
  likedIds: new Set(),
  bookmarkedIds: new Set(),
  surpriseSeen: [],
  lastSurpriseCat: "",
  currentTab: "all", // all | trending | recent | saved
  filters: {
    q: "",
    category: "all",
    certainty: "all",
    sort: "obscure",
  },
  refreshStatus: null,
  currentModalFact: null,
};

function getCookie(name) {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : "";
}

function getOrCreateClientId() {
  let id = localStorage.getItem(STORAGE.CLIENT_ID);
  if (!id) {
    id = "fv-" + (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
    localStorage.setItem(STORAGE.CLIENT_ID, id);
  }
  return id;
}

function loadSurpriseMemory() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE.SURPRISE_SEEN) || "[]");
    state.surpriseSeen = Array.isArray(raw) ? raw.slice(-40) : [];
  } catch {
    state.surpriseSeen = [];
  }
  state.lastSurpriseCat = localStorage.getItem(STORAGE.LAST_SURPRISE_CAT) || "";
}

function recordSurpriseSeen(fact) {
  if (!fact) return;
  state.surpriseSeen = [...state.surpriseSeen.filter((id) => id !== fact.id), fact.id].slice(-40);
  state.lastSurpriseCat = fact.category?.slug || "";
  localStorage.setItem(STORAGE.SURPRISE_SEEN, JSON.stringify(state.surpriseSeen));
  localStorage.setItem(STORAGE.LAST_SURPRISE_CAT, state.lastSurpriseCat);
}

function updateDailyStreak() {
  const today = new Date().toISOString().slice(0, 10);
  const yesterday = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
  let data = { count: 1, lastDate: today };
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE.STREAK) || "null");
    if (saved && saved.lastDate) {
      if (saved.lastDate === today) {
        data = saved;
      } else if (saved.lastDate === yesterday) {
        data = { count: Number(saved.count || 1) + 1, lastDate: today };
      } else {
        data = { count: 1, lastDate: today };
      }
    }
  } catch {
    data = { count: 1, lastDate: today };
  }
  localStorage.setItem(STORAGE.STREAK, JSON.stringify(data));
  const pill = document.getElementById("streak-pill");
  if (pill) {
    pill.textContent = `Day ${data.count} Discovery Streak`;
  }
}

async function apiFetch(url, options = {}) {
  const headers = {
    "X-Client-Id": state.clientId,
    ...(options.headers || {}),
  };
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
    err.payload = data;
    throw err;
  }
  return data;
}

function showToast(message) {
  const toast = document.getElementById("toast");
  if (!toast) return;
  toast.textContent = message;
  toast.classList.add("is-visible");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => toast.classList.remove("is-visible"), 3200);
}

function formatDate(iso) {
  if (!iso) return "Just now";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function certaintyBadgeClass(level) {
  if (level === "scientific_theory") return "badge-certainty is-theory";
  if (level === "unexplained_phenomenon") return "badge-certainty is-unexplained";
  return "badge-certainty";
}

function renderRefreshTelemetry(status) {
  state.refreshStatus = status;
  const dot = document.getElementById("sync-dot");
  const text = document.getElementById("sync-status-text");
  const timeEl = document.getElementById("sync-timestamp");
  const countEl = document.getElementById("hero-fact-count");

  if (countEl && typeof status?.total_approved_facts === "number") {
    countEl.textContent = `${status.total_approved_facts}+`;
  }
  if (!dot || !text || !timeEl || !status) return;

  dot.classList.remove("is-refreshing", "is-fallback");
  if (status.is_refreshing) {
    dot.classList.add("is-refreshing");
    text.textContent = "Syncing verified external feeds (NASA, Wikipedia, OpenAlex)...";
  } else if (status.last_status === "failed") {
    dot.classList.add("is-fallback");
    text.textContent = "External feeds offline — serving verified cached & archived knowledge base";
  } else if (status.last_is_live) {
    text.textContent = "Verified knowledge synced with live external feeds";
  } else {
    text.textContent = "Verified knowledge base active (cache-protected)";
  }

  timeEl.textContent = status.last_updated_at
    ? `Last updated: ${formatDate(status.last_updated_at)}`
    : "Last updated: Initialized";
}

function renderHeroFeatured(fact) {
  const container = document.getElementById("hero-featured-card");
  if (!container) return;
  if (!fact) {
    container.innerHTML = `<div class="empty-state">Loading featured discovery...</div>`;
    return;
  }
  const liked = state.likedIds.has(fact.id);
  const saved = state.bookmarkedIds.has(fact.id);

  container.innerHTML = `
    <div class="card-visual-banner">${renderFactVisual(fact)}</div>
    <div class="badge-row">
      <span class="badge badge-category">${escapeHtml(fact.category.name)}</span>
      <span class="badge ${certaintyBadgeClass(fact.certainty_level)}">${escapeHtml(fact.certainty_label)}</span>
      ${fact.is_live_fetched ? `<span class="badge badge-live">Live Source</span>` : ""}
    </div>
    <h2 class="fact-card-title" style="font-size:1.25rem;">${escapeHtml(fact.headline)}</h2>
    <p class="fact-card-body" style="margin-bottom:1rem;">${escapeHtml(fact.fact_text)}</p>
    <div class="fact-card-footer">
      <span class="source-chip">Source: ${escapeHtml(fact.source_name)}</span>
      <div class="card-actions">
        <button class="btn-icon is-liked ${liked ? "is-active" : ""}" data-action="like" data-slug="${escapeAttr(fact.slug)}" type="button" aria-label="Like fact">
          ♥ <span>${fact.like_count}</span>
        </button>
        <button class="btn-icon ${saved ? "is-active" : ""}" data-action="bookmark" data-slug="${escapeAttr(fact.slug)}" type="button" aria-label="Save fact">
          ★ <span>${saved ? "Saved" : "Save"}</span>
        </button>
        <button class="btn btn-primary btn-sm" data-action="open" data-slug="${escapeAttr(fact.slug)}" type="button">
          Read Context →
        </button>
      </div>
    </div>
  `;
}

function renderDailyDiscovery(fact) {
  const container = document.getElementById("daily-discovery-container");
  if (!container) return;
  if (!fact) {
    container.innerHTML = `<div class="empty-state">Daily Discovery will appear momentarily.</div>`;
    return;
  }
  const liked = state.likedIds.has(fact.id);
  const saved = state.bookmarkedIds.has(fact.id);

  container.innerHTML = `
    <article class="glass-card glass-card--featured daily-card">
      <div class="daily-visual">${renderFactVisual(fact)}</div>
      <div>
        <div class="badge-row">
          <span class="badge badge-live">Fact of the Day</span>
          <span class="badge badge-category">${escapeHtml(fact.category.name)}</span>
          <span class="badge ${certaintyBadgeClass(fact.certainty_level)}">${escapeHtml(fact.certainty_label)}</span>
        </div>
        <h3 class="daily-headline">${escapeHtml(fact.headline)}</h3>
        <p class="fact-statement">${escapeHtml(fact.fact_text)}</p>
        <p class="fact-explanation">${escapeHtml(fact.explanation)}</p>
        <div class="fact-card-footer" style="border-top:none;padding-top:0;">
          <a href="${escapeAttr(fact.source_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm">
            Verify Source: ${escapeHtml(fact.source_name)} ↗
          </a>
          <div class="card-actions">
            <button class="btn-icon is-liked ${liked ? "is-active" : ""}" data-action="like" data-slug="${escapeAttr(fact.slug)}" type="button">
              ♥ <span>${fact.like_count}</span>
            </button>
            <button class="btn-icon ${saved ? "is-active" : ""}" data-action="bookmark" data-slug="${escapeAttr(fact.slug)}" type="button">
              ★ <span>${saved ? "Saved" : "Save"}</span>
            </button>
            <button class="btn btn-primary btn-sm" data-action="open" data-slug="${escapeAttr(fact.slug)}" type="button">
              Full Details
            </button>
          </div>
        </div>
      </div>
    </article>
  `;
}

function renderCategories() {
  const grid = document.getElementById("categories-grid");
  const select = document.getElementById("filter-category");
  if (!grid) return;

  grid.innerHTML = state.categories
    .map((cat) => {
      const selected = state.filters.category === cat.slug;
      return `
        <button
          type="button"
          class="category-card ${selected ? "is-selected" : ""}"
          style="--cat-accent:${escapeAttr(cat.accent_color)};"
          data-category-slug="${escapeAttr(cat.slug)}"
        >
          <div class="category-icon">${getCategoryIconSvg(cat.icon_name)}</div>
          <div class="category-name">${escapeHtml(cat.name)}</div>
          <div class="category-meta">${cat.fact_count} verified facts</div>
        </button>
      `;
    })
    .join("");

  if (select) {
    const current = state.filters.category;
    select.innerHTML = `<option value="all">All 10 Categories</option>` +
      state.categories
        .map((cat) => `<option value="${escapeAttr(cat.slug)}">${escapeHtml(cat.name)} (${cat.fact_count})</option>`)
        .join("");
    select.value = current;
  }
}

function renderFactCardHtml(fact) {
  const liked = state.likedIds.has(fact.id);
  const saved = state.bookmarkedIds.has(fact.id);
  return `
    <article class="fact-card" data-action="open" data-slug="${escapeAttr(fact.slug)}" tabindex="0" role="button" aria-label="Open fact: ${escapeAttr(fact.headline)}">
      <div class="fact-card-visual">${renderFactVisual(fact)}</div>
      <div class="badge-row">
        <span class="badge badge-category">${escapeHtml(fact.category.name)}</span>
        ${fact.is_live_fetched ? `<span class="badge badge-live">Live</span>` : ""}
      </div>
      <h3 class="fact-card-title">${escapeHtml(fact.headline)}</h3>
      <p class="fact-card-body">${escapeHtml(fact.fact_text)}</p>
      <div class="fact-card-footer">
        <span class="source-chip" title="${escapeAttr(fact.source_name)}">${escapeHtml(fact.source_name)}</span>
        <div class="card-actions">
          <button class="btn-icon is-liked ${liked ? "is-active" : ""}" data-action="like" data-slug="${escapeAttr(fact.slug)}" type="button" aria-label="Like">
            ♥ <span>${fact.like_count}</span>
          </button>
          <button class="btn-icon ${saved ? "is-active" : ""}" data-action="bookmark" data-slug="${escapeAttr(fact.slug)}" type="button" aria-label="Bookmark">
            ★
          </button>
          <button class="btn-icon" data-action="share" data-slug="${escapeAttr(fact.slug)}" type="button" aria-label="Share">
            ↗
          </button>
        </div>
      </div>
    </article>
  `;
}

function renderFactsGrid(containerId, facts, emptyMessage) {
  const container = document.getElementById(containerId);
  if (!container) return;
  if (!facts || facts.length === 0) {
    container.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">${escapeHtml(emptyMessage)}</div>`;
    return;
  }
  container.innerHTML = facts.map(renderFactCardHtml).join("");
}

function renderExplorerSkeletons() {
  const grid = document.getElementById("explorer-grid");
  if (!grid) return;
  grid.innerHTML = Array.from({ length: 6 })
    .map(
      () => `
      <div class="skeleton-card">
        <div class="skeleton" style="height:148px;margin-bottom:1rem;"></div>
        <div class="skeleton" style="height:18px;width:45%;margin-bottom:0.75rem;"></div>
        <div class="skeleton" style="height:22px;width:90%;margin-bottom:0.65rem;"></div>
        <div class="skeleton" style="height:56px;width:100%;"></div>
      </div>`
    )
    .join("");
}

async function loadExplorerFacts() {
  renderExplorerSkeletons();

  if (state.currentTab === "saved") {
    try {
      const data = await apiFetch("/api/bookmarks/");
      state.bookmarkedFacts = data.facts || [];
      renderFactsGrid(
        "explorer-grid",
        state.bookmarkedFacts,
        "You haven't bookmarked any facts yet. Click ★ on any discovery to save it here."
      );
      updateExplorerCount(state.bookmarkedFacts.length, "Saved Bookmarks");
    } catch {
      renderFactsGrid("explorer-grid", [], "Unable to load saved bookmarks right now.");
    }
    return;
  }

  if (state.currentTab === "trending" && !state.filters.q && state.filters.category === "all" && state.filters.certainty === "all") {
    renderFactsGrid("explorer-grid", state.trendingFacts, "No trending facts yet.");
    updateExplorerCount(state.trendingFacts.length, "Trending Discoveries");
    return;
  }

  if (state.currentTab === "recent" && !state.filters.q && state.filters.category === "all" && state.filters.certainty === "all") {
    renderFactsGrid("explorer-grid", state.recentFacts, "No recently discovered facts yet.");
    updateExplorerCount(state.recentFacts.length, "Recently Discovered");
    return;
  }

  const params = new URLSearchParams({
    q: state.filters.q,
    category: state.filters.category,
    certainty: state.filters.certainty,
    sort: state.currentTab === "trending" ? "trending" : state.currentTab === "recent" ? "newest" : state.filters.sort,
    limit: "30",
  });

  try {
    const data = await apiFetch(`/api/facts/?${params.toString()}`);
    state.explorerFacts = data.facts || [];
    renderFactsGrid(
      "explorer-grid",
      state.explorerFacts,
      "No verified facts matched your current search or filters. Try clearing a filter!"
    );
    updateExplorerCount(data.total || state.explorerFacts.length, "Matching Discoveries");
  } catch {
    renderFactsGrid("explorer-grid", [], "Could not retrieve facts. Showing offline message.");
  }
}

function updateExplorerCount(count, label) {
  const el = document.getElementById("explorer-results-meta");
  if (el) {
    el.textContent = `${count} ${label}`;
  }
}

function openModal(modalId) {
  const el = document.getElementById(modalId);
  if (!el) return;
  el.classList.add("is-open");
  el.setAttribute("aria-hidden", "false");
  document.body.style.overflow = "hidden";
}

function closeModal(modalId) {
  const el = document.getElementById(modalId);
  if (!el) return;
  el.classList.remove("is-open");
  el.setAttribute("aria-hidden", "true");
  if (!document.querySelector(".modal-backdrop.is-open")) {
    document.body.style.overflow = "";
  }
}

async function openFactDetail(slug, { pushUrl = true } = {}) {
  const bodyEl = document.getElementById("fact-detail-body");
  if (!bodyEl) return;
  bodyEl.innerHTML = `<div class="surprise-reveal"><div class="warp-ring"></div><p>Loading verified fact & citations...</p></div>`;
  openModal("fact-detail-modal");

  try {
    const data = await apiFetch(`/api/facts/${encodeURIComponent(slug)}/`);
    const fact = data.fact;
    state.currentModalFact = fact;
    renderFactDetailModalContent(fact, data.related_facts || []);
    if (pushUrl) {
      window.history.pushState({ factSlug: fact.slug }, "", `/fact/${fact.slug}/`);
    }
  } catch {
    bodyEl.innerHTML = `<div class="empty-state">Could not load this fact right now.</div>`;
  }
}

function renderFactDetailModalContent(fact, relatedFacts) {
  const bodyEl = document.getElementById("fact-detail-body");
  if (!bodyEl) return;

  const liked = state.likedIds.has(fact.id);
  const saved = state.bookmarkedIds.has(fact.id);

  bodyEl.innerHTML = `
    <div class="badge-row" style="padding-right:2.5rem;">
      <span class="badge badge-category">${escapeHtml(fact.category.name)}</span>
      <span class="badge ${certaintyBadgeClass(fact.certainty_level)}">${escapeHtml(fact.certainty_label)}</span>
      ${fact.is_live_fetched ? `<span class="badge badge-live">Live Synced</span>` : ""}
    </div>
    <h2 style="font-family:var(--font-display);font-size:1.65rem;line-height:1.2;margin:0 0 0.75rem;">
      ${escapeHtml(fact.headline)}
    </h2>
    <div class="detail-visual">${renderFactVisual(fact)}</div>
    <p style="font-size:1.08rem;font-weight:600;color:#ffffff;margin:0 0 0.75rem;">
      ${escapeHtml(fact.fact_text)}
    </p>
    <p style="color:var(--text-secondary);margin:0 0 1.15rem;">
      ${escapeHtml(fact.explanation)}
    </p>

    <div class="meta-grid">
      <div>
        <span class="meta-label">Primary Source</span>
        <a href="${escapeAttr(fact.source_url)}" target="_blank" rel="noopener noreferrer" style="color:var(--cyan);font-weight:600;">
          ${escapeHtml(fact.source_name)} ↗
        </a>
      </div>
      <div>
        <span class="meta-label">Last Verified</span>
        <span>${formatDate(fact.last_verified_at)}</span>
      </div>
      <div>
        <span class="meta-label">Engagement</span>
        <span>${fact.view_count} views · ${fact.like_count} likes</span>
      </div>
    </div>

    <div style="display:flex;flex-wrap:wrap;gap:0.6rem;margin:1rem 0 1.25rem;">
      <button class="btn-icon is-liked ${liked ? "is-active" : ""}" data-action="like" data-slug="${escapeAttr(fact.slug)}" type="button">
        ♥ <span>Like (${fact.like_count})</span>
      </button>
      <button class="btn-icon ${saved ? "is-active" : ""}" data-action="bookmark" data-slug="${escapeAttr(fact.slug)}" type="button">
        ★ <span>${saved ? "Bookmarked" : "Bookmark"}</span>
      </button>
      <button class="btn-icon" data-action="share" data-slug="${escapeAttr(fact.slug)}" type="button">
        ↗ Share Fact
      </button>
      <button class="btn-icon" data-action="filter-cat" data-cat="${escapeAttr(fact.category.slug)}" type="button">
        Explore ${escapeHtml(fact.category.name)}
      </button>
      <button class="btn-icon" data-action="flag" data-slug="${escapeAttr(fact.slug)}" type="button" style="margin-left:auto;">
        ⚑ Report / Verify
      </button>
    </div>

    ${
      relatedFacts.length
        ? `
      <div style="border-top:1px solid var(--border-subtle);padding-top:1rem;">
        <div class="section-eyebrow">Discover Related</div>
        <div class="related-grid">
          ${relatedFacts
            .map(
              (r) => `
            <button class="related-item" type="button" data-action="open" data-slug="${escapeAttr(r.slug)}">
              <div style="font-size:0.74rem;color:var(--cyan);margin-bottom:0.25rem;">${escapeHtml(r.category.name)}</div>
              <div style="font-weight:600;font-size:0.9rem;line-height:1.3;">${escapeHtml(r.headline)}</div>
            </button>
          `
            )
            .join("")}
        </div>
      </div>`
        : ""
    }
  `;
}

async function triggerSurpriseMe() {
  const bodyEl = document.getElementById("surprise-body");
  if (!bodyEl) return;
  openModal("surprise-modal");

  bodyEl.innerHTML = `
    <div class="surprise-reveal">
      <div class="warp-ring"></div>
      <div class="section-eyebrow">Scanning Obscure Archives</div>
      <h2 style="font-family:var(--font-display);margin:0.35rem 0;">Uncovering something extraordinary...</h2>
      <p style="color:var(--text-muted);margin:0;">Prioritizing lesser-known discoveries you haven't seen yet.</p>
    </div>
  `;

  try {
    const [data] = await Promise.all([
      apiFetch("/api/facts/surprise/", {
        method: "POST",
        body: JSON.stringify({
          client_id: state.clientId,
          exclude_ids: state.surpriseSeen,
          last_category: state.lastSurpriseCat,
        }),
      }),
      new Promise((resolve) => setTimeout(resolve, 480)),
    ]);

    const fact = data.fact;
    state.currentModalFact = fact;
    recordSurpriseSeen(fact);

    const liked = state.likedIds.has(fact.id);
    const saved = state.bookmarkedIds.has(fact.id);

    bodyEl.innerHTML = `
      <div class="badge-row" style="padding-right:2.5rem;">
        <span class="badge badge-live">Surprise Discovery #${state.surpriseSeen.length}</span>
        <span class="badge badge-category">${escapeHtml(fact.category.name)}</span>
        <span class="badge ${certaintyBadgeClass(fact.certainty_level)}">${escapeHtml(fact.certainty_label)}</span>
      </div>
      <h2 style="font-family:var(--font-display);font-size:1.7rem;line-height:1.2;margin:0 0 0.75rem;">
        ${escapeHtml(fact.headline)}
      </h2>
      <div class="detail-visual">${renderFactVisual(fact)}</div>
      <p style="font-size:1.1rem;font-weight:600;color:#ffffff;margin:0 0 0.75rem;">
        ${escapeHtml(fact.fact_text)}
      </p>
      <p style="color:var(--text-secondary);margin:0 0 1.2rem;">
        ${escapeHtml(fact.explanation)}
      </p>
      <div class="meta-grid">
        <div>
          <span class="meta-label">Verified Reference</span>
          <a href="${escapeAttr(fact.source_url)}" target="_blank" rel="noopener noreferrer" style="color:var(--cyan);font-weight:600;">
            ${escapeHtml(fact.source_name)} ↗
          </a>
        </div>
        <div>
          <span class="meta-label">Last Verified</span>
          <span>${formatDate(fact.last_verified_at)}</span>
        </div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:0.65rem;align-items:center;justify-content:space-between;margin-top:1.1rem;">
        <div style="display:flex;flex-wrap:wrap;gap:0.5rem;">
          <button class="btn-icon is-liked ${liked ? "is-active" : ""}" data-action="like" data-slug="${escapeAttr(fact.slug)}" type="button">
            ♥ <span>${fact.like_count}</span>
          </button>
          <button class="btn-icon ${saved ? "is-active" : ""}" data-action="bookmark" data-slug="${escapeAttr(fact.slug)}" type="button">
            ★ <span>${saved ? "Saved" : "Save"}</span>
          </button>
          <button class="btn-icon" data-action="share" data-slug="${escapeAttr(fact.slug)}" type="button">
            ↗ Share
          </button>
        </div>
        <button id="surprise-again-btn" class="btn btn-surprise" type="button">
          ✦ Surprise Me Again!
        </button>
      </div>
    `;

    document.getElementById("surprise-again-btn")?.addEventListener("click", triggerSurpriseMe);
  } catch {
    bodyEl.innerHTML = `<div class="empty-state">Unable to fetch a surprise fact right now. Please try again.</div>`;
  }
}

async function handleLike(slug) {
  try {
    const data = await apiFetch(`/api/facts/${encodeURIComponent(slug)}/like/`, {
      method: "POST",
      body: JSON.stringify({ client_id: state.clientId }),
    });
    if (data.liked) state.likedIds.add(data.fact_id);
    else state.likedIds.delete(data.fact_id);

    syncCountAcrossState(data.fact_id, "like_count", data.like_count);
    refreshVisibleViews();
    showToast(data.liked ? "Added to your liked discoveries." : "Like removed.");
  } catch {
    showToast("Could not update like right now.");
  }
}

async function handleBookmark(slug) {
  try {
    const data = await apiFetch(`/api/facts/${encodeURIComponent(slug)}/bookmark/`, {
      method: "POST",
      body: JSON.stringify({ client_id: state.clientId }),
    });
    if (data.bookmarked) state.bookmarkedIds.add(data.fact_id);
    else state.bookmarkedIds.delete(data.fact_id);

    syncCountAcrossState(data.fact_id, "bookmark_count", data.bookmark_count);
    refreshVisibleViews();
    if (state.currentTab === "saved") {
      loadExplorerFacts();
    }
    showToast(data.bookmarked ? "Fact saved to your Bookmark Collection." : "Removed from Bookmarks.");
  } catch {
    showToast("Could not update bookmark right now.");
  }
}

function syncCountAcrossState(factId, field, value) {
  const lists = [
    [state.featuredFact],
    [state.dailyFact],
    state.trendingFacts,
    state.recentFacts,
    state.explorerFacts,
    state.bookmarkedFacts,
    [state.currentModalFact],
  ];
  for (const list of lists) {
    for (const item of list) {
      if (item && item.id === factId) {
        item[field] = value;
      }
    }
  }
}

function refreshVisibleViews() {
  renderHeroFeatured(state.featuredFact);
  renderDailyDiscovery(state.dailyFact);
  if (state.currentTab === "trending") {
    renderFactsGrid("explorer-grid", state.trendingFacts, "No trending facts.");
  } else if (state.currentTab === "recent") {
    renderFactsGrid("explorer-grid", state.recentFacts, "No recent facts.");
  } else if (state.currentTab !== "saved") {
    renderFactsGrid("explorer-grid", state.explorerFacts, "No matching facts.");
  }
  if (document.getElementById("fact-detail-modal")?.classList.contains("is-open") && state.currentModalFact) {
    openFactDetail(state.currentModalFact.slug, { pushUrl: false });
  }
}

async function handleShare(slug) {
  try {
    const data = await apiFetch(`/api/facts/${encodeURIComponent(slug)}/share/`, {
      method: "POST",
      body: JSON.stringify({ client_id: state.clientId }),
    });
    const shareUrl = data.share_url || `${window.location.origin}/fact/${slug}/`;
    const shareTitle = data.headline || "FACTVERSE Discovery";

    if (navigator.share) {
      try {
        await navigator.share({ title: shareTitle, text: "Check out this verified discovery on FACTVERSE:", url: shareUrl });
        showToast("Shared successfully!");
        return;
      } catch {
        // Fall through to share preview modal
      }
    }

    const shareBox = document.getElementById("share-modal-body");
    if (shareBox) {
      const encodedUrl = encodeURIComponent(shareUrl);
      const encodedText = encodeURIComponent(`${shareTitle} — discovered on FACTVERSE`);
      shareBox.innerHTML = `
        <h3 style="font-family:var(--font-display);margin:0 0 0.5rem;">Share This Discovery</h3>
        <p style="color:var(--text-secondary);font-size:0.92rem;margin:0 0 1rem;">${escapeHtml(shareTitle)}</p>
        <div style="display:flex;gap:0.5rem;margin-bottom:1rem;">
          <input id="share-url-input" class="search-input" type="text" readonly value="${escapeAttr(shareUrl)}" />
          <button id="copy-share-url-btn" class="btn btn-primary btn-sm" type="button">Copy Link</button>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:0.5rem;">
          <a class="btn btn-ghost btn-sm" target="_blank" rel="noopener noreferrer" href="https://twitter.com/intent/tweet?text=${encodedText}&url=${encodedUrl}">Share on X</a>
          <a class="btn btn-ghost btn-sm" target="_blank" rel="noopener noreferrer" href="https://www.linkedin.com/sharing/share-offsite/?url=${encodedUrl}">LinkedIn</a>
          <a class="btn btn-ghost btn-sm" target="_blank" rel="noopener noreferrer" href="https://wa.me/?text=${encodedText}%20${encodedUrl}">WhatsApp</a>
        </div>
      `;
      openModal("share-modal");
      document.getElementById("copy-share-url-btn")?.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(shareUrl);
          showToast("Shareable link copied to clipboard!");
        } catch {
          document.getElementById("share-url-input")?.select();
          showToast("Select and copy the link above.");
        }
      });
    }
  } catch {
    showToast("Could not generate share link.");
  }
}

async function handleFlag(slug) {
  const reason = window.prompt("Why should an editor review this fact? (e.g., source link, wording, outdated study)");
  if (!reason || !reason.trim()) return;
  try {
    const res = await apiFetch(`/api/facts/${encodeURIComponent(slug)}/flag/`, {
      method: "POST",
      body: JSON.stringify({ reason: reason.trim() }),
    });
    showToast(res.message || "Fact flagged for editorial review.");
  } catch {
    showToast("Could not submit verification report.");
  }
}

async function handleRandomCategory() {
  try {
    const data = await apiFetch(`/api/categories/random/?exclude=${encodeURIComponent(state.filters.category)}`);
    if (!data.category) return;
    selectCategory(data.category.slug, { scrollToExplorer: true });
    showToast(`Random Category: ${data.category.name}`);
  } catch {
    showToast("Could not select a random category.");
  }
}

function selectCategory(slug, { scrollToExplorer = true } = {}) {
  state.filters.category = slug || "all";
  state.currentTab = "all";
  updateActiveTabButtons();
  renderCategories();
  loadExplorerFacts();
  if (scrollToExplorer) {
    document.getElementById("explorer-section")?.scrollIntoView({ behavior: "smooth" });
  }
}

function updateActiveTabButtons() {
  document.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.tab === state.currentTab);
  });
}

async function triggerManualRefresh() {
  const btn = document.getElementById("manual-refresh-btn");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Syncing...";
  }
  const dot = document.getElementById("sync-dot");
  if (dot) dot.classList.add("is-refreshing");

  try {
    const data = await apiFetch("/api/refresh/", { method: "POST", body: JSON.stringify({}) });
    renderRefreshTelemetry(data.refresh_status);
    await bootstrapApp({ skipRefresh: true });
    const added = data.refresh_status?.new_facts_added || 0;
    showToast(added > 0 ? `Synced! ${added} new verified fact(s) published.` : "Knowledge base is up to date.");
  } catch (err) {
    if (err.status === 429) {
      showToast(err.message);
    } else {
      showToast("External feed unavailable — displaying verified stored facts.");
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "↻ Refresh Feeds";
    }
  }
}

async function bootstrapApp({ skipRefresh = false } = {}) {
  try {
    const url = skipRefresh ? "/api/bootstrap/?skip_refresh=1" : "/api/bootstrap/";
    const data = await apiFetch(url);
    state.categories = data.categories || [];
    state.featuredFact = data.featured_fact;
    state.dailyFact = data.daily_discovery;
    state.trendingFacts = data.trending_facts || [];
    state.recentFacts = data.recent_facts || [];
    state.likedIds = new Set(data.liked_ids || []);
    state.bookmarkedIds = new Set(data.bookmarked_ids || []);

    renderRefreshTelemetry(data.refresh_status);
    renderHeroFeatured(state.featuredFact);
    renderDailyDiscovery(state.dailyFact);
    renderCategories();
    await loadExplorerFacts();

    // If background refresh just started on launch, check once after 2.5s to surface any fresh discoveries
    if (!skipRefresh && data.refresh_status?.is_refreshing) {
      setTimeout(() => bootstrapApp({ skipRefresh: true }), 2500);
    }
  } catch {
    showToast("Backend connection warning — retrying...");
  }
}

function wireEvents() {
  document.addEventListener("click", (event) => {
    const actionEl = event.target.closest("[data-action]");
    if (actionEl) {
      const action = actionEl.dataset.action;
      const slug = actionEl.dataset.slug;
      if (action === "like" && slug) {
        event.stopPropagation();
        handleLike(slug);
        return;
      }
      if (action === "bookmark" && slug) {
        event.stopPropagation();
        handleBookmark(slug);
        return;
      }
      if (action === "share" && slug) {
        event.stopPropagation();
        handleShare(slug);
        return;
      }
      if (action === "flag" && slug) {
        event.stopPropagation();
        handleFlag(slug);
        return;
      }
      if (action === "filter-cat") {
        event.stopPropagation();
        closeModal("fact-detail-modal");
        selectCategory(actionEl.dataset.cat);
        return;
      }
      if (action === "open" && slug) {
        openFactDetail(slug);
        return;
      }
    }

    const catCard = event.target.closest("[data-category-slug]");
    if (catCard) {
      selectCategory(catCard.dataset.categorySlug);
      return;
    }

    const tabBtn = event.target.closest("[data-tab]");
    if (tabBtn) {
      state.currentTab = tabBtn.dataset.tab;
      updateActiveTabButtons();
      loadExplorerFacts();
      return;
    }

    const closeBtn = event.target.closest("[data-close-modal]");
    if (closeBtn) {
      closeModal(closeBtn.dataset.closeModal);
      if (closeBtn.dataset.closeModal === "fact-detail-modal" && window.location.pathname.startsWith("/fact/")) {
        window.history.pushState({}, "", "/");
      }
      return;
    }

    if (event.target.classList.contains("modal-backdrop")) {
      closeModal(event.target.id);
      if (event.target.id === "fact-detail-modal" && window.location.pathname.startsWith("/fact/")) {
        window.history.pushState({}, "", "/");
      }
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      document.querySelectorAll(".modal-backdrop.is-open").forEach((m) => closeModal(m.id));
    }
  });

  document.querySelectorAll("[data-surprise-trigger]").forEach((btn) => {
    btn.addEventListener("click", triggerSurpriseMe);
  });

  document.getElementById("random-category-btn")?.addEventListener("click", handleRandomCategory);
  document.getElementById("manual-refresh-btn")?.addEventListener("click", triggerManualRefresh);

  document.getElementById("nav-saved-btn")?.addEventListener("click", () => {
    state.currentTab = "saved";
    updateActiveTabButtons();
    loadExplorerFacts();
    document.getElementById("explorer-section")?.scrollIntoView({ behavior: "smooth" });
  });

  document.getElementById("mobile-menu-btn")?.addEventListener("click", () => {
    document.getElementById("nav-links")?.classList.toggle("is-open");
  });

  let searchTimer = null;
  document.getElementById("search-input")?.addEventListener("input", (e) => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.filters.q = e.target.value.trim();
      loadExplorerFacts();
    }, 240);
  });

  document.getElementById("filter-category")?.addEventListener("change", (e) => {
    state.filters.category = e.target.value;
    renderCategories();
    loadExplorerFacts();
  });

  document.getElementById("filter-certainty")?.addEventListener("change", (e) => {
    state.filters.certainty = e.target.value;
    loadExplorerFacts();
  });

  document.getElementById("filter-sort")?.addEventListener("change", (e) => {
    state.filters.sort = e.target.value;
    loadExplorerFacts();
  });

  window.addEventListener("popstate", () => {
    const path = window.location.pathname;
    if (path.startsWith("/fact/")) {
      const slug = path.replace(/^\/fact\/|\/$/g, "");
      if (slug) openFactDetail(slug, { pushUrl: false });
    } else {
      closeModal("fact-detail-modal");
    }
  });
}

async function init() {
  state.clientId = getOrCreateClientId();
  loadSurpriseMemory();
  updateDailyStreak();
  initCosmicCanvas("cosmic-canvas");
  wireEvents();

  const bootEl = document.getElementById("factverse-boot-config");
  const initialCategory = bootEl?.dataset.initialCategory || "";
  const initialFact = bootEl?.dataset.initialFact || "";
  if (initialCategory) {
    state.filters.category = initialCategory;
  }

  await bootstrapApp();

  if (initialFact) {
    openFactDetail(initialFact, { pushUrl: false });
  } else if (initialCategory) {
    document.getElementById("explorer-section")?.scrollIntoView({ behavior: "smooth" });
  }
}

document.addEventListener("DOMContentLoaded", init);
