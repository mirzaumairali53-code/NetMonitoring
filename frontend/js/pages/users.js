/* Users page (admin): CRUD + device assignment. */
"use strict";

(function () {
  let users = [];

  window.addEventListener("DOMContentLoaded", async () => {
    const ready = await NM_LAYOUT.init({
      title: "User Management",
      subtitle: "Administrators and monitoring users",
      adminOnly: true,
    });
    if (!ready) return;
    renderShell();
    await load();
    document.getElementById("refresh-btn").addEventListener("click", load);
    document.getElementById("add-user-btn").addEventListener("click", openCreateModal);
  });

  function renderShell() {
    document.getElementById("page-content").innerHTML = `
      <div class="toolbar">
        <button class="btn btn-primary" id="add-user-btn">+ Create User</button>
      </div>
      <div class="card">
        <div id="users-table"><div class="skeleton" style="min-height:220px"></div></div>
        <div class="pagination" id="pager"></div>
      </div>`;
  }

  async function load(page = 1) {
    const el = document.getElementById("users-table");
    UI.loading(el, 200);
    try {
      const data = await API.get(`/api/users?page=${page}&page_size=20`);
      users = data.items;
      renderTable(el, data.items);
      renderPager(document.getElementById("pager"), data, load);
    } catch (err) {
      UI.errorState(el, err.message);
    }
  }

  function renderTable(el, items) {
    if (!items.length) {
      UI.empty(el, "No users found.", "👥");
      return;
    }
    el.innerHTML =
      `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>User</th><th>Email</th><th>Role</th><th>Devices</th>
        <th>Status</th><th>Created</th><th style="width:150px">Actions</th></tr></thead><tbody>` +
      items
        .map(
          (u) => `
        <tr style="${u.is_active ? "" : "opacity:.55"}">
          <td><b>${UI.escapeHtml(u.username)}</b></td>
          <td class="small muted">${UI.escapeHtml(u.email)}</td>
          <td><span class="badge badge-${u.role.toLowerCase()}">${u.role}</span></td>
          <td class="small muted">${u.devices.length ? u.devices.map((d) => UI.escapeHtml(d.name)).join(", ") : "all / none"}</td>
          <td>${
            u.is_active
              ? '<span class="badge badge-online">ACTIVE</span>'
              : '<span class="badge badge-offline">DISABLED</span>'
          }</td>
          <td class="small muted">${UI.fmtDateTime(u.created_at)}</td>
          <td>
            <button class="btn btn-sm" data-edit="${u.id}">Edit</button>
            ${
              u.is_active
                ? `<button class="btn btn-sm btn-danger" data-del="${u.id}">Disable</button>`
                : ""
            }
          </td>
        </tr>`
        )
        .join("") +
      "</tbody></table></div>";

    el.querySelectorAll("[data-edit]").forEach((b) =>
      b.addEventListener("click", () => openEditModal(users.find((u) => u.id == b.dataset.edit)))
    );
    el.querySelectorAll("[data-del]").forEach((b) =>
      b.addEventListener("click", () => removeUser(users.find((u) => u.id == b.dataset.del)))
    );
  }

  function renderPager(el, data, reload) {
    const pages = Math.max(1, Math.ceil(data.total / data.page_size));
    el.innerHTML =
      `<span>${data.total} user(s)</span>` +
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

  async function deviceOptionsHtml(selectedIds = []) {
    try {
      const data = await API.get("/api/devices?page_size=100&include_inactive=false");
      return data.items
        .map(
          (d) =>
            `<option value="${d.id}" ${selectedIds.includes(d.id) ? "selected" : ""}>${UI.escapeHtml(d.name)} (${d.hostname})</option>`
        )
        .join("");
    } catch {
      return "";
    }
  }

  async function openCreateModal() {
    const overlay = modal(`
      <div class="field"><label class="field-label">Username *</label>
        <input class="input" id="f-username" placeholder="letters, digits, . _ -"></div>
      <div class="field"><label class="field-label">Email *</label>
        <input class="input" id="f-email" type="email" placeholder="user@company.com"></div>
      <div class="field"><label class="field-label">Password *</label>
        <input class="input" id="f-password" type="password"
          placeholder="min 8 chars, uppercase + lowercase + number"></div>
      <div class="field"><label class="field-label">Role</label>
        <select class="input" id="f-role">
          <option value="USER">USER — view assigned devices only</option>
          <option value="ADMIN">ADMIN — full management access</option>
        </select></div>
      <div class="field"><label class="field-label">Assigned devices</label>
        <select class="input" id="f-devices" multiple size="5" style="height:auto">${await deviceOptionsHtml()}</select>
        <span class="small muted">Hold Ctrl/Cmd to select multiple. USER accounts only see these devices.</span></div>
    `, "Create User");

    overlay.querySelector("[data-ok]").onclick = async () => {
      const payload = {
        username: overlay.querySelector("#f-username").value.trim(),
        email: overlay.querySelector("#f-email").value.trim(),
        password: overlay.querySelector("#f-password").value,
        role: overlay.querySelector("#f-role").value,
      };
      const deviceIds = [...overlay.querySelector("#f-devices").selectedOptions].map((o) => Number(o.value));
      try {
        const created = await API.post("/api/users", payload);
        if (deviceIds.length) {
          await API.put(`/api/users/${created.id}`, { device_ids: deviceIds });
        }
        UI.toast(`User "${created.username}" created`, "success");
        overlay.remove();
        load();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    };
  }

  async function openEditModal(user) {
    const options = await deviceOptionsHtml(user.devices.map((d) => d.id));
    const overlay = modal(`
      <div class="field"><label class="field-label">Username</label>
        <input class="input" id="f-username" value="${UI.escapeHtml(user.username)}"></div>
      <div class="field"><label class="field-label">Email</label>
        <input class="input" id="f-email" type="email" value="${UI.escapeHtml(user.email)}"></div>
      <div class="field"><label class="field-label">New password</label>
        <input class="input" id="f-password" type="password" placeholder="(leave blank to keep current)"></div>
      <div class="field"><label class="field-label">Role</label>
        <select class="input" id="f-role">
          <option value="USER" ${user.role === "USER" ? "selected" : ""}>USER</option>
          <option value="ADMIN" ${user.role === "ADMIN" ? "selected" : ""}>ADMIN</option>
        </select></div>
      <div class="field"><label class="field-label">Active</label>
        <select class="input" id="f-active">
          <option value="true" ${user.is_active ? "selected" : ""}>Yes</option>
          <option value="false" ${!user.is_active ? "selected" : ""}>No</option>
        </select></div>
      <div class="field"><label class="field-label">Assigned devices</label>
        <select class="input" id="f-devices" multiple size="5" style="height:auto">${options}</select></div>
    `, `Edit User — ${UI.escapeHtml(user.username)}`);

    overlay.querySelector("[data-ok]").onclick = async () => {
      const password = overlay.querySelector("#f-password").value;
      const payload = {
        username: overlay.querySelector("#f-username").value.trim(),
        email: overlay.querySelector("#f-email").value.trim(),
        role: overlay.querySelector("#f-role").value,
        is_active: overlay.querySelector("#f-active").value === "true",
        device_ids: [...overlay.querySelector("#f-devices").selectedOptions].map((o) => Number(o.value)),
      };
      if (password) payload.password = password;
      try {
        await API.put(`/api/users/${user.id}`, payload);
        UI.toast("User updated", "success");
        overlay.remove();
        load();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    };
  }

  async function removeUser(user) {
    const ok = await UI.confirm({
      title: "Disable user",
      message: `Disable "${user.username}"? They will no longer be able to sign in.`,
    });
    if (!ok) return;
    try {
      await API.del(`/api/users/${user.id}`);
      UI.toast(`"${user.username}" disabled`, "success");
      load();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  function modal(bodyHtml, title = "Create User") {
    const overlay = document.createElement("div");
    overlay.className = "modal-overlay open";
    overlay.innerHTML = `
      <div class="modal modal-lg">
        <div class="modal-header">
          <div class="modal-title">${title}</div>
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
