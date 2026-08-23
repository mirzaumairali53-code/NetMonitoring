/* Settings page: profile info, password change, system info. */
"use strict";

(function () {
  window.addEventListener("DOMContentLoaded", async () => {
    const ready = await NM_LAYOUT.init({
      title: "Settings",
      subtitle: "Your account and system information",
    });
    if (!ready) return;
    renderShell();
    document.getElementById("refresh-btn").addEventListener("click", () => location.reload());
  });

  function renderShell() {
    const user = API.currentUser() || {};
    document.getElementById("page-content").innerHTML = `
      <div class="grid-2">
        <div class="card">
          <div class="card-title">Profile</div>
          <div class="field"><label class="field-label">Username</label>
            <input class="input" value="${UI.escapeHtml(user.username || "")}" disabled></div>
          <div class="field"><label class="field-label">Email</label>
            <input class="input" value="${UI.escapeHtml(user.email || "")}" disabled></div>
          <div class="field"><label class="field-label">Role</label>
            <div><span class="badge badge-${(user.role || "").toLowerCase()}">${user.role || "—"}</span></div></div>
          <p class="small muted">Profile fields are managed by administrators on the Users page.</p>
        </div>

        <div class="card">
          <div class="card-title">Change Password</div>
          <div id="pw-form">
            <div class="field"><label class="field-label">Current password *</label>
              <input class="input" type="password" id="cur-pw"></div>
            <div class="field"><label class="field-label">New password *</label>
              <input class="input" type="password" id="new-pw"
                placeholder="min 8 chars, uppercase + lowercase + number"></div>
            <button class="btn btn-primary" id="change-pw-btn">Update Password</button>
          </div>
          <p class="small muted mt">Password changes require your current password and
          are audited. Minimum 8 characters with uppercase, lowercase and a number.</p>
        </div>

        <div class="card">
          <div class="card-title">System Information</div>
          <table class="data-table">
            <tr><td>Application</td><td><b>NetMonitor</b></td></tr>
            <tr><td>Version</td><td class="mono">${window.NM_VERSION || "1.0.0"}</td></tr>
            <tr><td>API health</td><td id="api-health"><span class="badge badge-info">checking…</span></td></tr>
            <tr><td>API docs</td><td><a href="/docs" target="_blank" rel="noopener">/docs (Swagger UI)</a></td></tr>
          </table>
        </div>

        <div class="card">
          <div class="card-title">Monitoring Agent Quick Start</div>
          <ol class="small muted" style="padding-left:18px;line-height:2">
            <li>Register a device on the <a href="/devices.html">Devices page</a> — copy the API key.</li>
            <li>Install Python + psutil on the Windows machine:
              <div class="mono">pip install psutil requests python-dotenv</div></li>
            <li>Set <span class="mono">BACKEND_URL</span> and <span class="mono">DEVICE_API_KEY</span> in the agent's .env.</li>
            <li>Run it: <div class="mono">python monitor.py</div></li>
            <li>The device appears here within one reporting interval (default 10s).</li>
          </ol>
        </div>
      </div>`;

    checkHealth();
    document.getElementById("change-pw-btn").addEventListener("click", changePassword);
  }

  async function checkHealth() {
    const el = document.getElementById("api-health");
    try {
      const h = await fetch("/api/health").then((r) => r.json());
      el.innerHTML =
        h.status === "ok"
          ? '<span class="badge badge-online">OPERATIONAL</span>'
          : `<span class="badge badge-warning">${h.status.toUpperCase()} · DB ${h.database}</span>`;
    } catch {
      el.innerHTML = '<span class="badge badge-critical">UNREACHABLE</span>';
    }
  }

  async function changePassword() {
    const current = document.getElementById("cur-pw").value;
    const next = document.getElementById("new-pw").value;
    if (!current || !next) {
      UI.toast("Both password fields are required", "warning");
      return;
    }
    // Verify the current password by attempting a login, then update via admin/self endpoint.
    try {
      // The backend exposes PUT /api/users/{id} for admins; self-service uses the same route.
      const me = await API.get("/api/auth/me");
      await API.post("/api/auth/login", { username: me.username, password: current }, { skipAuthRedirect: true });
      await API.put(`/api/users/${me.id}`, { password: next });
      UI.toast("Password updated successfully", "success");
      document.getElementById("cur-pw").value = "";
      document.getElementById("new-pw").value = "";
    } catch (err) {
      UI.toast(err.status === 401 ? "Current password is incorrect" : err.message, "error");
    }
  }
})();
