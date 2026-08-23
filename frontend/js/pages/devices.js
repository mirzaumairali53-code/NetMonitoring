/* Devices page: list, register, edit, deactivate, rotate API key. */
"use strict";

(function () {
  let isAdmin = false;
  let devices = [];

  window.addEventListener("DOMContentLoaded", async () => {
    const ready = await NM_LAYOUT.init({
      title: "Device Management",
      subtitle: "Register and monitor your infrastructure",
    });
    if (!ready) return;
    isAdmin = (API.currentUser() || {}).role === "ADMIN";
    renderShell();
    await load();
    document.getElementById("refresh-btn").addEventListener("click", load);
    const addBtn = document.getElementById("add-device-btn");
    if (addBtn) addBtn.addEventListener("click", openCreateModal);
  });

  function renderShell() {
    document.getElementById("page-content").innerHTML = `
      <div class="toolbar">
        <select class="input" id="status-filter">
          <option value="">All statuses</option>
          <option value="ONLINE">Online</option>
          <option value="OFFLINE">Offline</option>
        </select>
        ${isAdmin ? '<button class="btn btn-primary" id="add-device-btn">+ Register Device</button>' : ""}
      </div>
      <div class="card">
        <div id="devices-table"><div class="skeleton" style="min-height:200px"></div></div>
        <div class="pagination" id="pager"></div>
      </div>`;
    document.getElementById("status-filter").addEventListener("change", load);
  }

  async function load(page = 1) {
    const el = document.getElementById("devices-table");
    UI.loading(el, 180);
    try {
      const status = document.getElementById("status-filter").value;
      const qs = new URLSearchParams({ page: String(page), page_size: "20" });
      if (status) qs.set("status", status);
      const pageData = await API.get(`/api/devices?${qs}`);
      devices = pageData.items;
      renderTable(el, devices);
      renderPager(document.getElementById("pager"), pageData, load);
    } catch (err) {
      UI.errorState(el, err.message);
    }
  }

  function renderTable(el, items) {
    if (!items.length) {
      UI.empty(el, isAdmin
        ? "No devices yet. Register your first device to start monitoring."
        : "No devices are assigned to your account.", "🖥️");
      return;
    }
    el.innerHTML =
      `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Device</th><th>IP Address</th><th>OS</th><th>Status</th>
        <th>Last Seen</th>${isAdmin ? "<th style='width:220px'>Actions</th>" : ""}</tr></thead><tbody>` +
      items
        .map(
          (d) => `
        <tr>
          <td><b>${UI.escapeHtml(d.name)}</b><div class="small muted mono">${UI.escapeHtml(d.hostname)}</div></td>
          <td class="mono">${UI.escapeHtml(d.ip_address || "—")}</td>
          <td class="small muted">${UI.escapeHtml(d.operating_system || "—")}</td>
          <td><span class="dot dot-${d.status.toLowerCase()}"></span>
              <span class="badge badge-${d.status.toLowerCase()}">${d.status}</span></td>
          <td class="small muted">${UI.timeAgo(d.last_seen)}</td>
          ${isAdmin ? `
          <td>
            <button class="btn btn-sm" data-edit="${d.id}">Edit</button>
            <button class="btn btn-sm" data-key="${d.id}" title="Rotate API key">🔑</button>
            <button class="btn btn-sm btn-danger" data-del="${d.id}">Delete</button>
          </td>` : ""}
        </tr>`
        )
        .join("") +
      "</tbody></table></div>";

    if (isAdmin) {
      el.querySelectorAll("[data-edit]").forEach((b) =>
        b.addEventListener("click", () => openEditModal(devices.find((d) => d.id == b.dataset.edit)))
      );
      el.querySelectorAll("[data-key]").forEach((b) =>
        b.addEventListener("click", () => rotateKey(devices.find((d) => d.id == b.dataset.key)))
      );
      el.querySelectorAll("[data-del]").forEach((b) =>
        b.addEventListener("click", () => removeDevice(devices.find((d) => d.id == b.dataset.del)))
      );
    }
  }

  function renderPager(el, pageData, reload) {
    const pages = Math.max(1, Math.ceil(pageData.total / pageData.page_size));
    el.innerHTML =
      `<span>${pageData.total} device(s)</span>` +
      (pages > 1
        ? `<button class="btn btn-sm" ${pageData.page <= 1 ? "disabled" : ""} data-prev>&laquo;</button>
           <span>Page ${pageData.page} / ${pages}</span>
           <button class="btn btn-sm" ${pageData.page >= pages ? "disabled" : ""} data-next>&raquo;</button>`
        : "");
    const prev = el.querySelector("[data-prev]");
    const next = el.querySelector("[data-next]");
    if (prev) prev.onclick = () => reload(pageData.page - 1);
    if (next) next.onclick = () => reload(pageData.page + 1);
  }

  /* ---------------------------------------------------- create */
  function openCreateModal() {
    const overlay = modal(`
      <div class="field"><label class="field-label">Name *</label>
        <input class="input" id="f-name" placeholder="e.g. File Server" maxlength="120"></div>
      <div class="field"><label class="field-label">Hostname *</label>
        <input class="input" id="f-hostname" placeholder="e.g. FS01.corp.local" maxlength="255"></div>
      <div class="field"><label class="field-label">IP Address</label>
        <input class="input" id="f-ip" placeholder="e.g. 192.168.1.10"></div>
      <div class="field"><label class="field-label">Operating System</label>
        <input class="input" id="f-os" placeholder="e.g. Windows Server 2022"></div>
    `);

    overlay.querySelector("[data-ok]").onclick = async () => {
      const payload = {
        name: overlay.querySelector("#f-name").value.trim(),
        hostname: overlay.querySelector("#f-hostname").value.trim(),
        ip_address: overlay.querySelector("#f-ip").value.trim(),
        operating_system: overlay.querySelector("#f-os").value.trim(),
      };
      try {
        const created = await API.post("/api/devices", payload);
        overlay.remove();
        showKeyOnce(created.api_key, created.name);
        load();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    };
  }

  /* ------------------------------------------------------ edit */
  function openEditModal(device) {
    const overlay = modal(`
      <div class="field"><label class="field-label">Name</label>
        <input class="input" id="f-name" value="${UI.escapeHtml(device.name)}"></div>
      <div class="field"><label class="field-label">Hostname</label>
        <input class="input" id="f-hostname" value="${UI.escapeHtml(device.hostname)}"></div>
      <div class="field"><label class="field-label">IP Address</label>
        <input class="input" id="f-ip" value="${UI.escapeHtml(device.ip_address || "")}"></div>
      <div class="field"><label class="field-label">Operating System</label>
        <input class="input" id="f-os" value="${UI.escapeHtml(device.operating_system || "")}"></div>
      <div class="field"><label class="field-label">Status override</label>
        <select class="input" id="f-status">
          <option value="" selected>keep current</option>
          <option value="ONLINE">ONLINE</option>
          <option value="OFFLINE">OFFLINE</option>
        </select></div>
    `, "Edit Device");

    overlay.querySelector("[data-ok]").onclick = async () => {
      const ip = overlay.querySelector("#f-ip").value.trim();
      const statusSel = overlay.querySelector("#f-status").value;
      const payload = {
        name: overlay.querySelector("#f-name").value.trim(),
        hostname: overlay.querySelector("#f-hostname").value.trim(),
        ip_address: ip,
        operating_system: overlay.querySelector("#f-os").value.trim(),
      };
      if (statusSel) payload.status = statusSel;
      try {
        await API.put(`/api/devices/${device.id}`, payload);
        UI.toast("Device updated", "success");
        overlay.remove();
        load();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    };
  }

  /* ----------------------------------------------- key rotation */
  async function rotateKey(device) {
    const ok = await UI.confirm({
      title: "Rotate API key",
      message: `Generate a new API key for "${device.name}"? The old key stops working immediately.`,
      danger: false,
    });
    if (!ok) return;
    try {
      const result = await API.post(`/api/devices/${device.id}/rotate-key`, {});
      showKeyOnce(result.api_key, device.name);
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  function showKeyOnce(key, name) {
    const overlay = modal(`
      <p class="muted small" style="margin-bottom:10px">
        This is the only time the API key for <b>${UI.escapeHtml(name)}</b> is shown.
        Configure it in the agent's <span class="mono">DEVICE_API_KEY</span> setting now.</p>
      <div class="api-key-reveal" id="key-value">${UI.escapeHtml(key)}</div>
      <button class="btn btn-sm mt" id="copy-key">Copy to clipboard</button>
    `, "API Key Created");

    overlay.querySelector("[data-ok]").textContent = "Done";
    overlay.querySelector("#copy-key").onclick = async () => {
      try {
        await navigator.clipboard.writeText(key);
        UI.toast("Key copied", "success");
      } catch {
        UI.toast("Copy failed - select the key manually", "warning");
      }
    };
    overlay.querySelector(".modal-close").style.display = "none";
    overlay.querySelector("[data-cancel]").remove();
  }

  /* ----------------------------------------------------- delete */
  async function removeDevice(device) {
    const ok = await UI.confirm({
      title: "Deactivate device",
      message: `Deactivate "${device.name}"? Its agent will lose access immediately; metric history is preserved.`,
    });
    if (!ok) return;
    try {
      await API.del(`/api/devices/${device.id}`);
      UI.toast(`"${device.name}" deactivated`, "success");
      load();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  /* reusable modal scaffold */
  function modal(bodyHtml, title = "Register Device") {
    const overlay = document.createElement("div");
    overlay.className = "modal-overlay open";
    overlay.innerHTML = `
      <div class="modal">
        <div class="modal-header">
          <div class="modal-title">${UI.escapeHtml(title)}</div>
          <button class="modal-close">&times;</button>
        </div>
        <div class="modal-body">${bodyHtml}</div>
        <div class="modal-footer">
          <button class="btn" data-cancel>Cancel</button>
          <button class="btn btn-primary" data-ok>Save</button>
        </div>
      </div>`;
    overlay.querySelector(".modal-close").onclick = () => overlay.remove();
    overlay.querySelector("[data-cancel]").onclick = () => overlay.remove();
    document.body.appendChild(overlay);
    return overlay;
  }
})();
