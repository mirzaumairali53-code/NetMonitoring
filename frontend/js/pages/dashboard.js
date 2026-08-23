/* Dashboard page: summary cards, charts, recent alerts, device status,
   latest metrics — all fed by /api/dashboard/summary. */
"use strict";

(function () {
  let charts = { cpu: null, memory: null, network: null, diskChart: null };
  let currentRange = "1h";
  let refreshTimer = null;

  window.addEventListener("DOMContentLoaded", async () => {
    const ready = await NM_LAYOUT.init({
      title: "Monitoring Dashboard",
      subtitle: "Real-time infrastructure overview",
    });
    if (!ready) return;
    renderShell();
    await load();
    refreshTimer = setInterval(load, 30000); // auto-refresh every 30s
    document.getElementById("refresh-btn").addEventListener("click", load);
  });

  function renderShell() {
    document.getElementById("page-content").innerHTML = `
      <div class="toolbar">
        <label class="field-label" style="margin:0">Time range</label>
        <select class="input" id="range-select">
          <option value="15m">Last 15 Minutes</option>
          <option value="1h" selected>Last 1 Hour</option>
          <option value="6h">Last 6 Hours</option>
          <option value="24h">Last 24 Hours</option>
          <option value="7d">Last 7 Days</option>
        </select>
        <span class="small muted" id="generated-at"></span>
      </div>

      <div class="stat-grid" id="stat-cards">
        <div class="skeleton" style="min-height:76px"></div>
      </div>

      <div class="grid-2 mb20">
        <div class="card">
          <div class="card-title">CPU Usage %</div>
          <div class="chart-box"><canvas id="chart-cpu"></canvas></div>
        </div>
        <div class="card">
          <div class="card-title">Memory Usage %</div>
          <div class="chart-box"><canvas id="chart-memory"></canvas></div>
        </div>
        <div class="card">
          <div class="card-title">Network Traffic (bytes/sec)</div>
          <div class="chart-box"><canvas id="chart-network"></canvas></div>
        </div>
        <div class="card">
          <div class="card-title">Disk Usage by Device</div>
          <div id="disk-panel"><div class="skeleton" style="min-height:180px"></div></div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title">Recent Alerts</div>
          <div id="recent-alerts"><div class="skeleton" style="min-height:140px"></div></div>
        </div>
        <div class="card">
          <div class="card-title">Device Status</div>
          <div id="device-status"><div class="skeleton" style="min-height:140px"></div></div>
        </div>
      </div>

      <div class="card mt">
        <div class="card-title">Latest Metrics</div>
        <div id="latest-metrics"><div class="skeleton" style="min-height:120px"></div></div>
      </div>
    `;

    document.getElementById("range-select").addEventListener("change", (e) => {
      currentRange = e.target.value;
      load();
    });
  }

  async function load() {
    try {
      const summary = await API.get(`/api/dashboard/summary?range=${currentRange}`);
      renderStats(summary);
      renderCharts(summary.charts);
      renderDiskPanel(summary.devices);
      renderRecentAlerts(summary.recent_alerts);
      renderDeviceStatus(summary.devices);
      renderLatestMetrics(summary);
      document.getElementById("generated-at").textContent =
        `updated ${new Date(summary.generated_at + "Z").toLocaleTimeString()}`;
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  function renderStats(s) {
    document.getElementById("stat-cards").innerHTML = `
      ${statCard("blue", "🖥️", s.total_devices, "Total Devices")}
      ${statCard("green", "🟢", s.online_devices, "Online Devices")}
      ${statCard("orange", "🔔", s.active_alerts, `Active Alerts${s.critical_alerts ? ` · ${s.critical_alerts} critical` : ""}`)}
      ${statCard("purple", "📦", formatNumber(s.metrics_in_range), `Metrics (${s.range_label})`)}
    `;
  }

  function statCard(color, icon, value, label) {
    return `
      <div class="stat-card">
        <div class="stat-icon ${color}">${icon}</div>
        <div><div class="stat-value">${value}</div>
        <div class="stat-label">${UI.escapeHtml(label)}</div></div>
      </div>`;
  }

  function formatNumber(n) {
    return n >= 1e6 ? (n / 1e6).toFixed(1) + "M"
         : n >= 1e3 ? (n / 1e3).toFixed(1) + "k"
         : String(n);
  }

  function baseOpts(suffix) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { display: true, position: "top", align: "end" } },
      scales: {
        x: { ticks: { maxTicksLimit: 10 }, grid: { display: false } },
        y: { beginAtZero: true, ticks: { callback: (v) => v + suffix }, max: suffix === "%" ? 100 : undefined },
      },
    };
  }

  function renderCharts(ch) {
    NM_CHART_DEFAULTS();
    for (const key of Object.keys(charts)) {
      if (charts[key]) charts[key].destroy();
    }

    const cpuCtx = document.getElementById("chart-cpu");
    charts.cpu = new Chart(cpuCtx, {
      type: "line",
      data: { labels: ch.labels, datasets: [nmLineDataset("CPU %", ch.cpu, NM_COLORS.blue)] },
      options: baseOpts("%"),
    });

    const memCtx = document.getElementById("chart-memory");
    charts.memory = new Chart(memCtx, {
      type: "line",
      data: { labels: ch.labels, datasets: [nmLineDataset("Memory %", ch.memory, NM_COLORS.purple)] },
      options: baseOpts("%"),
    });

    const netCtx = document.getElementById("chart-network");
    charts.network = new Chart(netCtx, {
      type: "line",
      data: {
        labels: ch.labels,
        datasets: [
          nmLineDataset("Upload", ch.upload, NM_COLORS.green),
          nmLineDataset("Download", ch.download, NM_COLORS.orange),
        ],
      },
      options: baseOpts(""),
    });
  }

  function renderDiskPanel(devices) {
    const el = document.getElementById("disk-panel");
    if (!devices.length) {
      UI.empty(el, "No devices registered yet.", "🖥️");
      return;
    }
    el.innerHTML = devices
      .map((d) => {
        const pctVal = d.disk_usage == null ? null : Number(d.disk_usage);
        const cls = pctVal >= 90 ? "progress-crit" : pctVal >= 75 ? "progress-warn" : "progress-ok";
        return `
          <div style="margin-bottom:13px">
            <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:5px">
              <span>${UI.escapeHtml(d.name)}</span>
              <span class="mono muted">${UI.pct(pctVal)}</span>
            </div>
            <div class="progress ${cls}"><div style="width:${pctVal || 0}%"></div></div>
          </div>`;
      })
      .join("");
  }

  function severityBadge(sev) {
    return sev === "CRITICAL"
      ? '<span class="badge badge-critical">CRITICAL</span>'
      : '<span class="badge badge-warning">WARNING</span>';
  }

  function renderRecentAlerts(alerts) {
    const el = document.getElementById("recent-alerts");
    if (!alerts.length) {
      UI.empty(el, "No active alerts. Everything looks healthy.", "✅");
      return;
    }
    el.innerHTML = alerts
      .map(
        (a) => `
        <div class="alert-row">
          <div style="flex:1;min-width:0">
            <div style="font-size:12.5px;margin-bottom:3px">${severityBadge(a.severity)}
              <b>${a.alert_type}</b> · ${UI.escapeHtml(a.device ? a.device.name : "#" + a.device_id)}</div>
            <div class="small muted" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${UI.escapeHtml(a.message)}</div>
          </div>
          <div class="small muted" style="white-space:nowrap">${UI.timeAgo(a.created_at)}</div>
        </div>`
      )
      .join("");
  }

  function renderDeviceStatus(devices) {
    const el = document.getElementById("device-status");
    if (!devices.length) {
      UI.empty(el, "No devices registered yet.", "🖥️");
      return;
    }
    el.innerHTML =
      `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Device</th><th>Status</th><th>Last Seen</th><th>CPU</th></tr></thead>
        <tbody>` +
      devices
        .map(
          (d) => `
        <tr>
          <td><b>${UI.escapeHtml(d.name)}</b><div class="small muted mono">${UI.escapeHtml(d.hostname)}</div></td>
          <td><span class="dot dot-${d.status.toLowerCase()}"></span>
              <span class="badge badge-${d.status.toLowerCase()}">${d.status}</span></td>
          <td class="small muted">${UI.timeAgo(d.last_seen)}</td>
          <td class="num">${UI.pct(d.cpu_usage)}</td>
        </tr>`
        )
        .join("") +
      "</tbody></table></div>";
  }

  function renderLatestMetrics(summary) {
    const el = document.getElementById("latest-metrics");
    const rows = summary.devices;
    if (!rows.length || rows.every((r) => r.cpu_usage == null)) {
      UI.empty(el, "Waiting for the first metric reports from agents…", "⏳");
      return;
    }
    // Pull exact latest values from /api/metrics/latest for network columns.
    API.get("/api/metrics/latest")
      .then((metrics) => {
        el.innerHTML =
          `<div class="table-wrap"><table class="data-table">
            <thead><tr><th>Device</th><th>CPU %</th><th>Memory %</th><th>Disk %</th>
              <th>Network In</th><th>Network Out</th><th>Last Updated</th></tr></thead>
            <tbody>` +
          metrics
            .map(
              (m) => `
            <tr>
              <td><b>${UI.escapeHtml(m.device ? m.device.name : "#" + m.device_id)}</b></td>
              <td class="num">${UI.pct(m.cpu_usage)}</td>
              <td class="num">${UI.pct(m.memory_usage)}</td>
              <td class="num">${UI.pct(m.disk_usage)}</td>
              <td class="num">${UI.fmtBytes(m.network_download)}</td>
              <td class="num">${UI.fmtBytes(m.network_upload)}</td>
              <td class="small muted">${UI.timeAgo(m.timestamp)}</td>
            </tr>`
            )
            .join("") +
          "</tbody></table></div>";
      })
      .catch(() => UI.errorState(el, "Could not load latest metrics"));
  }
})();
