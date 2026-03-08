/* agents.js — Agent team CRUD management */
"use strict";

const $ = id => document.getElementById(id);

// ── Colour swatch picker ──────────────────────────────────────
let selectedColor = "#00f5d4";
document.querySelectorAll(".swatch").forEach(sw => {
  sw.addEventListener("click", () => {
    document.querySelectorAll(".swatch").forEach(s => s.classList.remove("active"));
    sw.classList.add("active");
    selectedColor = sw.dataset.color;
    $("agent-color").value = selectedColor;
    $("agent-color-custom").value = selectedColor;
  });
});
$("agent-color-custom").addEventListener("input", e => {
  selectedColor = e.target.value;
  $("agent-color").value = selectedColor;
  document.querySelectorAll(".swatch").forEach(s => s.classList.remove("active"));
});

// ── Slider display values ─────────────────────────────────────
[["sub-candidates","pv-cand"],["sub-depth","pv-depth"],
 ["sub-beam","pv-beam"],["sub-nodes","pv-nodes"]].forEach(([sid, vid]) => {
  const sl = $(sid), vl = $(vid);
  if (sl && vl) sl.addEventListener("input", () => { vl.textContent = sl.value; });
});

// ── Create agent modal ────────────────────────────────────────
$("create-agent-btn").addEventListener("click", () => {
  $("agent-modal-id").value    = "";
  $("agent-modal-title").textContent = "New Team";
  $("agent-name").value        = "";
  $("agent-avatar").value      = "";
  $("agent-desc").value        = "";
  $("save-agent-btn").textContent = "Create Team";
  openModal("agent-modal");
});

window.editAgent = function(id) {
  fetch(`/api/agents`)
    .then(r => r.json())
    .then(data => {
      const agent = data.agents.find(a => a.id === id);
      if (!agent) return;
      $("agent-modal-id").value       = agent.id;
      $("agent-modal-title").textContent = "Edit Team";
      $("agent-name").value           = agent.name;
      $("agent-avatar").value         = agent.avatar;
      $("agent-desc").value           = agent.description;
      $("agent-role").value           = agent.role;
      $("agent-model").value          = agent.model;
      $("agent-strategy").value       = agent.strategy;
      selectedColor                   = agent.color;
      $("agent-color").value          = agent.color;
      $("agent-color-custom").value   = agent.color;
      $("save-agent-btn").textContent = "Save Changes";
      openModal("agent-modal");
    });
};

$("save-agent-btn").addEventListener("click", async () => {
  const agentId = $("agent-modal-id").value;
  const payload = {
    name:        $("agent-name").value.trim(),
    description: $("agent-desc").value.trim(),
    role:        $("agent-role").value,
    avatar:      $("agent-avatar").value.trim() || "🤖",
    model:       $("agent-model").value,
    strategy:    $("agent-strategy").value,
    color:       $("agent-color").value || "#00f5d4",
  };
  if (!payload.name) { toast("Team name is required", "warning"); return; }

  const method = agentId ? "PUT" : "POST";
  const url    = agentId ? `/api/agents/${agentId}` : "/api/agents";

  try {
    const res  = await fetch(url, {
      method, headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    toast(agentId ? "Team updated" : "Team created!", "success");
    closeModal("agent-modal");
    location.reload();
  } catch (err) {
    toast(err.message, "error");
  }
});

// ── Delete agent ──────────────────────────────────────────────
window.deleteAgent = async function(id, name) {
  if (!confirm(`Delete team "${name}" and all its sub-agents?`)) return;
  try {
    await fetch(`/api/agents/${id}`, { method: "DELETE" });
    toast(`Team "${name}" deleted`, "info");
    document.querySelector(`.agent-panel[data-id="${id}"]`)?.remove();
    if (!document.querySelector(".agent-panel")) location.reload();
  } catch { toast("Delete failed", "error"); }
};

// ── Add sub-agent modal ───────────────────────────────────────
window.openAddSubAgent = function(parentId) {
  $("sub-parent-id").value = parentId;
  $("sub-name").value      = "";
  $("sub-avatar").value    = "";
  $("sub-prompt").value    = "";
  openModal("sub-agent-modal");
};

$("save-sub-btn").addEventListener("click", async () => {
  const parentId = $("sub-parent-id").value;
  const payload  = {
    name:             $("sub-name").value.trim(),
    specialization:   $("sub-spec").value,
    avatar:           $("sub-avatar").value.trim() || "🔬",
    model:            $("sub-model").value,
    system_prompt:    $("sub-prompt").value.trim(),
    strategy:         $("sub-strategy").value,
    num_candidates:   parseInt($("sub-candidates").value),
    max_depth:        parseInt($("sub-depth").value),
    beam_width:       parseInt($("sub-beam").value),
    max_nodes:        parseInt($("sub-nodes").value),
  };
  if (!payload.name) { toast("Sub-agent name is required", "warning"); return; }
  try {
    const res  = await fetch(`/api/agents/${parentId}/sub`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    toast(`${payload.name} added!`, "success");
    closeModal("sub-agent-modal");
    location.reload();
  } catch (err) { toast(err.message, "error"); }
});

// ── Delete sub-agent ──────────────────────────────────────────
window.deleteSubAgent = async function(id, name) {
  if (!confirm(`Remove sub-agent "${name}"?`)) return;
  try {
    await fetch(`/api/sub-agents/${id}`, { method: "DELETE" });
    toast(`${name} removed`, "info");
    document.querySelector(`.sub-agent-card[data-id="${id}"]`)?.remove();
  } catch { toast("Delete failed", "error"); }
};
