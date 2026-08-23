/* NetMonitor shared layout: sidebar, topbar, auth guard. */
"use strict";

(function () {
  const NAV_ITEMS = [
    { href: "/dashboard.html", icon: "📊", label: "Dashboard" },
    { href: "/devices.html", icon: "🖥️", label: "Devices", admin: false },
    { href: "/metrics.html", icon: "📈", label: "Metrics" },
    { href: "/alerts.html", icon: "🔔", label: "Alerts", badgeId: "nav-alert-badge" },
    { section: "Administration" },
    { href: "/users.html", icon: "👥", label: "Users", adminOnly: true },
    { href: "/audit.html", icon: "🛡️", label: "Audit Logs", adminOnly: true },
    { href: "/settings.html", icon: "⚙️", label: "Settings" },
  ];

  window.NM_LAYOUT = {
    /** Render the shell into #app-shell and enforce authentication.
     * opts.adminOnly redirects non-admins to the dashboard. */
    async init(opts = {}) {
      if (!API.token()) {
        window.location.href = "/index.html";
        return false;
      }

      let user = API.currentUser();
      // Validate the token against the backend (cheap, catches expiry).
      try {
        user = await API.get("/api/auth/me");
        localStorage.setItem("nm_user", JSON.stringify(user));
      } catch (err) {
        if (err.status === 401) return false; // redirect already handled
        console.warn("Auth check failed (server unreachable); using cached profile.");
      }

      if (opts.adminOnly && user.role !== "ADMIN") {
        UI.toast("Administrator privileges are required for that page.", "warning");
        setTimeout(() => (window.location.href = "/dashboard.html"), 900);
        return false;
      }

      this.render(user, opts.title || "", opts.subtitle || "");
      return true;
    },

    render(user, title, subtitle) {
      const path = window.location.pathname;
      const nav = NAV_ITEMS.map((item) => {
        if (item.section) return `<div class="nav-section">${item.section}</div>`;
        if (item.adminOnly && user.role !== "ADMIN") return "";
        const active = path === item.href ? "active" : "";
        return `
          <a class="nav-item ${active}" href="${item.href}">
            <span class="icon">${item.icon}</span>${item.label}
            ${item.badgeId ? `<span class="nav-badge hidden" id="${item.badgeId}">0</span>` : ""}
          </a>`;
      }).join("");

      const initials = (user.username || "?").slice(0, 2).toUpperCase();
      document.getElementById("app-shell").innerHTML = `
        <aside class="sidebar" id="sidebar">
          <div class="brand">
            <div class="brand-logo">N</div>
            <div class="brand-name">Net<span>Monitor</span></div>
          </div>
          <nav class="nav">
            <div class="nav-section">Monitoring</div>
            ${nav}
          </nav>
          <div class="sidebar-footer">v${window.NM_VERSION || "1.0.0"} · secure session</div>
        </aside>
        <div class="main-area">
          <header class="topbar">
            <button class="hamburger" id="hamburger">☰</button>
            <div>
              <div class="topbar-title">${UI.escapeHtml(title)}</div>
              <div class="topbar-subtitle">${UI.escapeHtml(subtitle)}</div>
            </div>
            <div class="topbar-spacer"></div>
            <button class="btn btn-icon hide-sm" id="refresh-btn" title="Refresh data">⟳</button>
            <a class="btn btn-icon hide-sm" href="/alerts.html" title="Active alerts" style="text-decoration:none">
              🔔<span class="nav-badge hidden" id="top-alert-badge" style="position:relative;top:-9px;left:-4px">0</span>
            </a>
            <div class="hide-sm" style="display:flex;align-items:center;gap:8px;padding-left:6px;border-left:1px solid var(--border)">
              <div class="brand-logo" style="width:30px;height:30px;font-size:13px;border-radius:8px">${initials}</div>
              <div>
                <div style="font-size:12.5px;font-weight:600">${UI.escapeHtml(user.username)}</div>
                <div class="small muted">${user.role}</div>
              </div>
            </div>
            <button class="btn btn-sm btn-danger" id="logout-btn">Logout</button>
          </header>
          <main class="content" id="page-content"></main>
        </div>`;

      document.getElementById("logout-btn").onclick = async () => {
        try {
          await API.post("/api/auth/logout", {});
        } catch {
          /* stateless logout - ignore server errors */
        }
        API.clearSession();
        window.location.href = "/index.html";
      };

      document.getElementById("hamburger").onclick = () =>
        document.getElementById("sidebar").classList.toggle("open");

      document.addEventListener("click", (e) => {
        const sidebar = document.getElementById("sidebar");
        if (
          sidebar &&
          sidebar.classList.contains("open") &&
          !sidebar.contains(e.target) &&
          e.target.id !== "hamburger"
        ) {
          sidebar.classList.remove("open");
        }
      });

      this.refreshAlertBadge();
      setInterval(() => this.refreshAlertBadge(), 30000);
    },

    async refreshAlertBadge() {
      try {
        const active = await API.get("/api/alerts/active");
        for (const id of ["nav-alert-badge", "top-alert-badge"]) {
          const el = document.getElementById(id);
          if (!el) continue;
          el.textContent = String(active.length);
          el.classList.toggle("hidden", active.length === 0);
        }
      } catch {
        /* badges refresh silently */
      }
    },
  };
})();
