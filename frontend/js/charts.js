/* Chart.js defaults tuned for the NetMonitor dark theme. */
"use strict";

window.NM_CHART_DEFAULTS = function () {
  if (typeof Chart === "undefined") return;
  Chart.defaults.color = "#8fa3c8";
  Chart.defaults.borderColor = "rgba(42, 61, 102, 0.55)";
  Chart.defaults.font.family =
    '"Segoe UI", system-ui, -apple-system, Roboto, sans-serif';
  Chart.defaults.font.size = 11;
  Chart.defaults.plugins.legend.labels.boxWidth = 10;
  Chart.defaults.plugins.legend.labels.usePointStyle = true;
};

const NM_COLORS = {
  blue: "#3b82f6",
  purple: "#a78bfa",
  green: "#22c55e",
  orange: "#f59e0b",
  red: "#ef4444",
};

function nmLineDataset(label, data, color) {
  return {
    label,
    data,
    borderColor: color,
    backgroundColor: color + "22",
    fill: true,
    tension: 0.35,
    pointRadius: 0,
    pointHoverRadius: 4,
    borderWidth: 2,
  };
}
