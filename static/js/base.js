/* base.js — shared utilities loaded on every page */
"use strict";

// ── Toast ────────────────────────────────────────────────────
window.toast = function(msg, type = "info", ms = 4000) {
  const icons = { info:"ℹ", success:"✓", error:"✗", warning:"⚠" };
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.innerHTML = `<span>${icons[type]||"ℹ"}</span><span>${msg}</span>`;
  document.getElementById("toast-stack").appendChild(el);
  setTimeout(() => el.remove(), ms);
};

// ── Modal helpers ────────────────────────────────────────────
window.openModal = function(id) {
  document.getElementById(id).classList.remove("hidden");
  document.getElementById("modal-backdrop").classList.remove("hidden");
};
window.closeModal = function(id) {
  document.getElementById(id).classList.add("hidden");
  document.getElementById("modal-backdrop").classList.add("hidden");
};

// Close on backdrop click
document.getElementById("modal-backdrop")?.addEventListener("click", () => {
  document.querySelectorAll(".modal:not(.hidden)").forEach(m => m.classList.add("hidden"));
  document.getElementById("modal-backdrop").classList.add("hidden");
});

// ── Toggle path ──────────────────────────────────────────────
window.togglePath = function(btn) {
  const path = btn.nextElementSibling;
  if (path) {
    path.classList.toggle("hidden");
    btn.textContent = path.classList.contains("hidden")
      ? "Show reasoning path ▸"
      : "Hide reasoning path ▾";
  }
};

// ── API health check ─────────────────────────────────────────
async function checkHealth() {
  try {
    const res  = await fetch("/api/health");
    const data = await res.json();
    const dot  = document.getElementById("status-dot");
    const lbl  = document.getElementById("api-status-label");
    if (data.api_key_set) {
      dot?.classList.add("ok");
      if (lbl) lbl.textContent = data.key_prefix;
    } else {
      dot?.classList.add("err");
      if (lbl) lbl.textContent = "No API key";
      toast("OPENROUTER_API_KEY is not set in .env", "error");
    }
  } catch {
    document.getElementById("status-dot")?.classList.add("err");
  }
}

checkHealth();
