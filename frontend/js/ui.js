/* NetMonitor UI helpers: toasts, confirm dialogs, formatters, states. */
"use strict";

const UI = (() => {
  /* ---------------- toasts ---------------- */
  function toastRoot() {
    let root = document.getElementById("toast-root");
    if (!root) {
      root = document.createElement("div");
      root.id = "toast-root";
      document.body.appendChild(root);
    }
    return root;
  }

  function toast(message, type = "info", title = null, timeout = 4200) {
    const el = document.createElement("div");
    el.className = `toast toast-${type}`;
    const heading =
      title || { success: "Success", error: "Error", warning: "Warning", info: "Info" }[type];
    el.innerHTML = `<div class="toast-title"></div><div class="toast-msg"></div>`;
    el.querySelector(".toast-title").textContent = heading;
    el.querySelector(".toast-msg").textContent = message;
    toastRoot().appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity .3s";
      setTimeout(() => el.remove(), 320);
    }, timeout);
  }

  /* ---------------- confirmation modal ---------------- */
  function confirm({ title = "Are you sure?", message = "", danger = true }) {
    return new Promise((resolve) => {
      const overlay = document.createElement("div");
      overlay.className = "modal-overlay open";
      overlay.innerHTML = `
        <div class="modal" style="max-width:400px">
          <div class="modal-header"><div class="modal-title"></div></div>
          <div class="modal-body"><p class="muted" data-msg></p></div>
          <div class="modal-footer">
            <button class="btn" data-cancel>Cancel</button>
            <button class="btn ${danger ? "btn-danger" : "btn-primary"}" data-ok>Confirm</button>
          </div>
        </div>`;
      overlay.querySelector(".modal-title").textContent = title;
      overlay.querySelector("[data-msg]").textContent = message;
      const done = (answer) => {
        overlay.remove();
        resolve(answer);
      };
      overlay.querySelector("[data-cancel]").onclick = () => done(false);
      overlay.querySelector("[data-ok]").onclick = () => done(true);
      overlay.addEventListener("click", (e) => e.target === overlay && done(false));
      document.body.appendChild(overlay);
      overlay.querySelector("[data-ok]").focus();
    });
  }

  function prompt(title, fields) {
    /** fields: [{name,label,type,value,options}] -> object or null */
    return new Promise((resolve) => {
      const overlay = document.createElement("div");
      overlay.className = "modal-overlay open";
      const inputsHtml = fields
        .map((f) => {
          const id = `pf_${f.name}`;
          if (f.type === "select") {
            return `<div class="field"><label class="field-label" for="${id}">${f.label}</label>
              <select class="input" id="${id}" data-name="${f.name}">
                ${(f.options || [])
                  .map((o) => `<option value="${o}" ${o === f.value ? "selected" : ""}>${o}</option>`)
                  .join("")}
              </select></div>`;
          }
          return `<div class="field"><label class="field-label" for="${id}">${f.label}</label>
            <input class="input" id="${id}" type="${f.type || "text"}" data-name="${f.name}"
              value="${f.value != null ? escapeAttr(String(f.value)) : ""}"></div>`;
        })
        .join("");
      overlay.innerHTML = `
        <div class="modal">
          <div class="modal-header">
            <div class="modal-title"></div>
            <button class="modal-close">&times;</button>
          </div>
          <div class="modal-body">${inputsHtml}</div>
          <div class="modal-footer">
            <button class="btn" data-cancel>Cancel</button>
            <button class="btn btn-primary" data-ok>Save</button>
          </div>
        </div>`;
      overlay.querySelector(".modal-title").textContent = title;
      const close = (result) => {
        overlay.remove();
        resolve(result);
      };
      overlay.querySelector(".modal-close").onclick = () => close(null);
      overlay.querySelector("[data-cancel]").onclick = () => close(null);
      overlay.querySelector("[data-ok]").onclick = () => {
        const out = {};
        overlay.querySelectorAll("[data-name]").forEach((el) => {
          out[el.dataset.name] = el.type === "number" ? Number(el.value) : el.value;
        });
        close(out);
      };
      document.body.appendChild(overlay);
      const first = overlay.querySelector("input, select");
      if (first) first.focus();
    });
  }

  function escapeAttr(s) {
    return s.replace(/"/g, "&quot;").replace(/</g, "&lt;");
  }

  /* ---------------- content states ---------------- */
  function loading(el, height = 120) {
    el.innerHTML = `<div class="skeleton" style="min-height:${height}px"></div>`;
  }

  function empty(el, message, icon = "📭") {
    el.innerHTML = `<div class="state-block"><div class="big">${icon}</div>${escapeHtml(message)}</div>`;
  }

  function errorState(el, message) {
    el.innerHTML = `<div class="state-block"><div class="big">⚠️</div>
      <div>${escapeHtml(message)}</div>
      <button class="btn btn-sm mt" onclick="location.reload()">Retry</button></div>`;
  }

  function escapeHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  /* ---------------- formatting ---------------- */
  function timeAgo(iso) {
    if (!iso) return "never";
    const seconds = Math.floor((Date.now() - new Date(iso + "Z").getTime()) / 1000);
    if (seconds < 5) return "just now";
    if (seconds < 60) return `${seconds}s ago`;
    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) return `${minutes}m ago`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours}h ago`;
    return `${Math.floor(hours / 24)}d ago`;
  }

  function fmtDateTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso + (iso.endsWith("Z") ? "" : "Z"));
    if (isNaN(d)) return iso;
    return d.toLocaleString(undefined, {
      month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
    });
  }

  function fmtBytes(perSecond) {
    if (perSecond == null) return "—";
    const units = ["B/s", "KB/s", "MB/s", "GB/s"];
    let v = perSecond;
    let i = 0;
    while (v >= 1024 && i < units.length - 1) {
      v /= 1024;
      i++;
    }
    return `${v.toFixed(v >= 100 ? 0 : 1)} ${units[i]}`;
  }

  function pct(value) {
    return value == null ? "—" : `${Number(value).toFixed(1)}%`;
  }

  return {
    toast,
    confirm,
    prompt,
    loading,
    empty,
    errorState,
    escapeHtml,
    timeAgo,
    fmtDateTime,
    fmtBytes,
    pct,
  };
})();
