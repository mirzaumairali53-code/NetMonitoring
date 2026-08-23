/* Alerts page: active/resolved tabs, resolve action, pagination. */
"use strict";

(function () {
  let isAdmin = false;
  let statusFilter = "ACTIVE";

  window.addEventListener("DOMContentLoaded", async () => {
    const ready = await NM_LAYOUT.init({
      title: "Alert Management",
      subtitle: "Detected anomalies and their lifecycle",
    });
    if (!ready) return;
    isAdmin = (API.currentUser() || {}).role === "ADMIN";
    renderShell();
    await load();
    document.getElementById("refresh-btn").addEventListener("click", load);
  });

  function renderShell() {
    document.getElementById("page-content").innerHTML = `
      <div class="toolbar">
        <div style="display:flex;gap:6px" id="tabs">
          <button class="btn btn-sm btn-primary" data-tab="ACTIVE">Active</button>
          <button class="btn btn-sm" data-tab="RESOLVED">Resolved</button>
          <button class="btn btn-sm" data-tab="ALL">All</button>
        </div>
      </div>
      <div class="card">
        <div id="alerts-table"><div class="skeleton" style="min-height:220px"></div></div>
        <div class="pagination" id="pager"></div>
      </div>`;

    document.getElementById("tabs").addEventListener("click", async (e) => {
      const tab = e.target.closest("[data-tab]");
      if (!tab) return;
      statusFilter = tab.dataset.tab;
      document.querySelectorAll("#tabs .btn").forEach((b) => b.classList.remove("btn-primary"));
      tab.classList.add("btn-primary");
      await load();
    });
  }

  async function load(page = 1) {
    const el = document.getElementById("alerts-table");
    UI.loading(el, 200);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "20" });
      if (statusFilter !== "ALL") params.set("status", statusFilter);
      const data = await API.get(`/api/alerts?${params}`);
      render(el, data);
      renderPager(document.getElementById("pager"), data, load);
    } catch (err) {
      UI.errorState(el, err.message);
    }
  }

  function severityBadge(sev) {
    return sev === "CRITICAL"
      ? '<span class="badge badge-critical">CRITICAL</span>'
      : '<span class="badge badge-warning">WARNING</span>';
  }

  function typeIcon(type) {
    return { HIGH_CPU: "🔥", HIGH_MEMORY: "🧠", LOW_DISK: "💾", DEVICE_OFFLINE: "📴" }[type] || "🔔";
  }

  function render(el, data) {
    if (!data.items.length) {
      const msg =
        statusFilter === "ACTIVE"
          ? "No active alerts — all systems nominal."
          : "No alerts in this view.";
      UI.empty(el, msg, "✅");
      return;
    }
    el.innerHTML =
      `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Type</th><th>Device</th><th>Severity</th><th>Message</th>
        <th>Status</th><th>Created</th>${isAdmin ? "<th></th>" : ""}</tr></thead><tbody>` +
      data.items
        .map(
          (a) => `
        <tr>
          <td><b>${typeIcon(a.alert_type)} ${a.alert_type}</b></td>
          <td>${UI.escapeHtml(a.device ? a.device.name : "#" + a.device_id)}</td>
          <td>${severityBadge(a.severity)}</td>
          <td class="small muted" style="max-width:340px">${UI.escapeHtml(a.message)}</td>
          <td>${
            a.status === "ACTIVE"
              ? '<span class="badge badge-active">ACTIVE</span>'
              : '<span class="badge badge-resolved">RESOLVED</span>'
          }</td>
          <td class="small muted">${UI.timeAgo(a.created_at)}${
            a.resolved_at ? `<div class="small muted">resolved ${UI.timeAgo(a.resolved_at)}</div>` : ""
          }</td>
          ${
            isAdmin && a.status === "ACTIVE"
              ? `<td><button class="btn btn-sm" data-resolve="${a.id}">Resolve</button></td>`
              : "<td></td>"
          }
        </tr>`
        )
        .join("") +
      "</tbody></table></div>";

    el.querySelectorAll("[data-resolve]").forEach((b) =>
      b.addEventListener("click", () => resolve(b.dataset.resolve))
    );
  }

  async function resolve(alertId) {
    const ok = await UI.confirm({
      title: "Resolve alert",
      message: "Manually mark this alert as resolved? The audit trail will record this action.",
      danger: false,
    });
    if (!ok) return;
    try {
      await API.put(`/api/alerts/${alertId}/resolve`, {});
      UI.toast("Alert resolved", "success");
      NM_LAYOUT.refreshAlertBadge();
      load();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  function renderPager(el, data, reload) {
    const pages = Math.max(1, Math.ceil(data.total / data.page_size));
    el.innerHTML =
      `<span>${data.total} alert(s)</span>` +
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
