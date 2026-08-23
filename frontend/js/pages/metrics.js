/* Metrics page: historical table + trend chart with device/range filters. */
"use strict";

(function () {
  let trendChart = null;

  window.addEventListener("DOMContentLoaded", async () => {
    const ready = await NM_LAYOUT.init({
      title: "Metrics Explorer",
      subtitle: "Historical system metrics",
    });
    if (!ready) return;
    renderShell();
    await loadDevices();
    await Promise.all([loadTable(), loadTrend()]);
    document.getElementById("refresh-btn").addEventListener("click", async () => {
      await Promise.all([loadTable(), loadTrend()]);
    });
    for (const id of ["device-select", "range-select"]) {
      document.getElementById(id).addEventListener("change", async () => {
        await Promise.all([loadTable(), loadTrend()]);
      });
    }
  });

  function renderShell() {
    document.getElementById("page-content").innerHTML = `
      <div class="toolbar">
        <select class="input" id="device-select"><option value="">All devices</option></select>
        <select class="input" id="range-select">
          <option value="15m">Last 15 Minutes</option>
          <option value="1h" selected>Last 1 Hour</option>
          <option value="6h">Last 6 Hours</option>
          <option value="24h">Last 24 Hours</option>
          <option value="7d">Last 7 Days</option>
        </select>
      </div>

      <div class="card">
        <div class="card-title">CPU Trend (%)</div>
        <div class="chart-box"><canvas id="chart-trend"></canvas></div>
      </div>

      <div class="card mt">
        <div class="card-title">Raw Metrics</div>
        <div id="metrics-table"><div class="skeleton" style="min-height:220px"></div></div>
        <div class="pagination" id="pager"></div>
      </div>`;
  }

  async function loadDevices() {
    const select = document.getElementById("device-select");
    try {
      const data = await API.get("/api/devices?page_size=100");
      data.items.forEach((d) => {
        const opt = document.createElement("option");
        opt.value = d.id;
        opt.textContent = d.name;
        select.appendChild(opt);
      });
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  function filters() {
    const params = new URLSearchParams({ range: document.getElementById("range-select").value });
    const deviceId = document.getElementById("device-select").value;
    if (deviceId) params.set("device_id", deviceId);
    return params;
  }

  async function loadTrend() {
    try {
      const charts = await API.get(`/api/metrics/charts?${filters()}`);
      NM_CHART_DEFAULTS();
      const ctx = document.getElementById("chart-trend");
      if (trendChart) trendChart.destroy();
      trendChart = new Chart(ctx, {
        type: "line",
        data: {
          labels: charts.labels,
          datasets: [nmLineDataset("CPU %", charts.cpu, NM_COLORS.blue)],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          scales: { x: { ticks: { maxTicksLimit: 12 }, grid: { display: false } },
                    y: { beginAtZero: true, max: 100 } },
        },
      });
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function loadTable(page = 1) {
    const el = document.getElementById("metrics-table");
    UI.loading(el, 200);
    try {
      const params = filters();
      params.set("page", String(page));
      params.set("page_size", "25");
      const data = await API.get(`/api/metrics?${params}`);
      renderTable(el, data);
      renderPager(document.getElementById("pager"), data, loadTable);
    } catch (err) {
      UI.errorState(el, err.message);
    }
  }

  function renderTable(el, data) {
    if (!data.items.length) {
      UI.empty(el, "No metrics recorded in this period yet.", "📈");
      return;
    }
    el.innerHTML =
      `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Time</th><th>Device</th><th>CPU %</th><th>Memory %</th><th>Disk %</th>
        <th>In</th><th>Out</th><th>Uptime</th></tr></thead><tbody>` +
      data.items
        .map(
          (m) => `
        <tr>
          <td class="small muted">${UI.fmtDateTime(m.timestamp)}</td>
          <td><b>${UI.escapeHtml(m.device ? m.device.name : "#" + m.device_id)}</b></td>
          <td class="num">${cellPct(m.cpu_usage)}</td>
          <td class="num">${cellPct(m.memory_usage)}</td>
          <td class="num">${cellPct(m.disk_usage)}</td>
          <td class="num">${UI.fmtBytes(m.network_download)}</td>
          <td class="num">${UI.fmtBytes(m.network_upload)}</td>
          <td class="small muted">${fmtUptime(m.uptime_seconds)}</td>
        </tr>`
        )
        .join("") +
      "</tbody></table></div>";
  }

  function cellPct(v) {
    if (v == null) return "—";
    const cls = v >= 90 ? "badge badge-critical" : v >= 75 ? "badge badge-warning" : "";
    return cls ? `<span class="${cls}">${Number(v).toFixed(1)}%</span>` : Number(v).toFixed(1);
  }

  function fmtUptime(seconds) {
    if (seconds == null) return "—";
    const d = Math.floor(seconds / 86400);
    const h = Math.floor((seconds % 86400) / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    return d > 0 ? `${d}d ${h}h` : h > 0 ? `${h}h ${m}m` : `${m}m`;
  }

  function renderPager(el, data, reload) {
    const pages = Math.max(1, Math.ceil(data.total / data.page_size));
    el.innerHTML =
      `<span>${data.total} record(s)</span>` +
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
