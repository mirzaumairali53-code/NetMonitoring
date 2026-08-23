/* Audit logs page (admin): filterable, paginated security trail. */
"use strict";

(function () {
  const ACTIONS = [
    "LOGIN_SUCCESS", "LOGIN_FAILED", "LOGOUT",
    "DEVICE_CREATED", "DEVICE_UPDATED", "DEVICE_DELETED",
    "DEVICE_ONLINE", "DEVICE_OFFLINE",
    "ALERT_CREATED", "ALERT_RESOLVED",
    "USER_CREATED", "USER_UPDATED", "USER_DELETED", "API_KEY_REGENERATED",
  ];

  window.addEventListener("DOMContentLoaded", async () => {
    const ready = await NM_LAYOUT.init({
      title: "Security Audit Trail",
      subtitle: "Every meaningful state change, recorded",
      adminOnly: true,
    });
    if (!ready) return;
    renderShell();
    await load();
    document.getElementById("refresh-btn").addEventListener("click", () => load());
  });

  function renderShell() {
    document.getElementById("page-content").innerHTML = `
      <div class="toolbar">
        <select class="input" id="action-filter">
          <option value="">All actions</option>
          ${ACTIONS.map((a) => `<option value="${a}">${a}</option>`).join("")}
        </select>
        <select class="input" id="period-filter">
          <option value="">Any time</option>
          <option value="1h">Last hour</option>
          <option value="24h">Last 24 hours</option>
          <option value="7d">Last 7 days</option>
        </select>
        <button class="btn btn-sm" id="apply-filters">Apply</button>
      </div>
      <div class="card">
        <div id="audit-table"><div class="skeleton" style="min-height:240px"></div></div>
        <div class="pagination" id="pager"></div>
      </div>`;
    document.getElementById("apply-filters").addEventListener("click", () => load(1));
    document.getElementById("action-filter").addEventListener("change", () => load(1));
    document.getElementById("period-filter").addEventListener("change", () => load(1));
  }

  function actionBadge(action) {
    if (action.startsWith("LOGIN")) return `<span class="badge badge-${action === "LOGIN_SUCCESS" ? "online" : "critical"}">${action}</span>`;
    if (action.startsWith("DEVICE_ON")) return '<span class="badge badge-online">DEVICE_ONLINE</span>';
    if (action.startsWith("DEVICE_OFF")) return '<span class="badge badge-critical">DEVICE_OFFLINE</span>';
    if (action.startsWith("ALERT_CREATED")) return '<span class="badge badge-active">ALERT_CREATED</span>';
    if (action.startsWith("ALERT_RESOLVED")) return '<span class="badge badge-resolved">ALERT_RESOLVED</span>';
    if (action.includes("DELETED") || action.includes("FAILED")) return `<span class="badge badge-warning">${action}</span>`;
    return `<span class="badge badge-info">${action}</span>`;
  }

  async function load(page = 1) {
    const el = document.getElementById("audit-table");
    UI.loading(el, 220);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "25" });
      const action = document.getElementById("action-filter").value;
      const period = document.getElementById("period-filter").value;
      if (action) params.set("action", action);
      if (period) {
        const seconds = { "1h": 3600, "24h": 86400, "7d": 604800 }[period];
        params.set("start", new Date(Date.now() - seconds * 1000).toISOString());
      }
      const data = await API.get(`/api/audit?${params}`);
      renderTable(el, data);
      renderPager(document.getElementById("pager"), data, load);
    } catch (err) {
      UI.errorState(el, err.message);
    }
  }

  function renderTable(el, data) {
    if (!data.items.length) {
      UI.empty(el, "No audit entries match the current filters.", "🛡️");
      return;
    }
    el.innerHTML =
      `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Timestamp</th><th>Action</th><th>User</th><th>Device</th>
        <th>Description</th><th>IP Address</th></tr></thead><tbody>` +
      data.items
        .map(
          (entry) => `
        <tr>
          <td class="small muted mono">${UI.fmtDateTime(entry.created_at)}</td>
          <td>${actionBadge(entry.action)}</td>
          <td>${entry.user ? "<b>" + UI.escapeHtml(entry.user.username) + "</b>" : '<span class="muted small">system</span>'}</td>
          <td>${entry.device ? UI.escapeHtml(entry.device.name) : "—"}</td>
          <td class="small" style="max-width:420px">${UI.escapeHtml(entry.description || "")}</td>
          <td class="small mono">${UI.escapeHtml(entry.ip_address || "—")}</td>
        </tr>`
        )
        .join("") +
      "</tbody></table></div>";
  }

  function renderPager(el, data, reload) {
    const pages = Math.max(1, Math.ceil(data.total / data.page_size));
    el.innerHTML =
      `<span>${data.total} entr(ies)</span>` +
      (pages > 1
        ? `<button class="btn btn-sm" ${data.page <= 1 ? "disabled" : ""} data-prev>&laquo;</button>
           <span>Page ${data.page} / ${pages}</span>
           <button class="btn btn-sm" ${data.page >= pages ? "disabled" : ""} data-next>&raquo;</button>`
        : "");
    const prev = el.querySelector("[data-prev]");
    const next = el.querySelector("[data-next]");
    if (prev) prev.onclick = () => reload(data.page - 1);
    if (next) next.onclick = () => reload(data.page + 1);
  }
})();
