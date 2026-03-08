/* dashboard.js — Problem submission + feed management */
"use strict";

const $ = id => document.getElementById(id);

// ── Submit card toggle ───────────────────────────────────────
$("new-problem-btn").addEventListener("click", () => {
  $("submit-card").classList.remove("hidden");
  $("new-problem-btn").classList.add("hidden");
  $("prob-desc").focus();
});
$("cancel-submit").addEventListener("click", closeSubmit);
$("close-submit").addEventListener("click",  closeSubmit);
function closeSubmit() {
  $("submit-card").classList.add("hidden");
  $("new-problem-btn").classList.remove("hidden");
}

// ── Agent selector ───────────────────────────────────────────
let selectedAgentId = null;
document.querySelectorAll(".agent-select-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".agent-select-btn").forEach(b => b.classList.remove("selected"));
    btn.classList.add("selected");
    selectedAgentId = parseInt(btn.dataset.id);
  });
});
// Pre-select first
const firstAgentBtn = document.querySelector(".agent-select-btn");
if (firstAgentBtn) selectedAgentId = parseInt(firstAgentBtn.dataset.id);

// ── Submit problem ───────────────────────────────────────────
$("submit-problem-btn").addEventListener("click", async () => {
  const desc  = $("prob-desc").value.trim();
  const title = $("prob-title").value.trim();
  if (!desc) { toast("Please enter a problem description", "warning"); return; }
  if (!selectedAgentId) { toast("Please select a team", "warning"); return; }

  const btn = $("submit-problem-btn");
  btn.disabled = true; btn.textContent = "Submitting…";

  try {
    const res  = await fetch("/api/problems", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ description: desc, title, main_agent_id: selectedAgentId }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Submit failed");
    toast("Problem submitted!", "success");
    // Redirect to the problem detail page
    window.location.href = `/problems/${data.problem.id}`;
  } catch (err) {
    toast(err.message, "error");
    btn.disabled = false; btn.textContent = "Submit to Team";
  }
});

// ── Filter tabs ──────────────────────────────────────────────
document.querySelectorAll(".filter-tab").forEach(tab => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".filter-tab").forEach(t => t.classList.remove("active"));
    tab.classList.add("active");
    const filter = tab.dataset.filter;
    document.querySelectorAll(".problem-card").forEach(card => {
      const show = filter === "all" || card.dataset.status === filter;
      card.style.display = show ? "" : "none";
    });
  });
});

// ── Problem card click → detail ──────────────────────────────
document.querySelectorAll(".problem-card").forEach(card => {
  card.addEventListener("click", e => {
    if (e.target.closest(".btn")) return;
    window.location.href = `/problems/${card.dataset.id}`;
  });
});
