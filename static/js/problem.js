/* problem.js — SSE stream + live problem detail UI */
"use strict";

const $ = id => document.getElementById(id);

// PROBLEM_ID and PROBLEM_STATUS injected by the template

// ── Stream feed helpers ──────────────────────────────────────
function appendStream(type, text, score = null) {
  const feed = $("stream-feed");
  const ph   = feed.querySelector(".stream-placeholder");
  if (ph) ph.remove();

  const item = document.createElement("div");
  item.className = `stream-event ev-${type}`;

  const tag  = document.createElement("span");
  tag.className   = "stream-tag";
  tag.textContent = type.replace(/_/g, " ");

  const txt = document.createElement("span");
  txt.className   = "stream-text";
  txt.textContent = text;

  item.appendChild(tag);

  if (score !== null) {
    const sc = document.createElement("span");
    sc.className   = "stream-score";
    sc.textContent = ` [${Number(score).toFixed(3)}]`;
    txt.appendChild(sc);
  }

  item.appendChild(txt);
  feed.appendChild(item);
  feed.scrollTop = feed.scrollHeight;
}

function addRunCard(ev) {
  const list  = $("runs-list");
  const empty = list.querySelector(".empty-runs");
  if (empty) empty.remove();

  // Check if already exists
  if (list.querySelector(`[data-sub-id="${ev.agent_id}"]`)) return;

  const card = document.createElement("div");
  card.className = "run-card run-running";
  card.dataset.subId = ev.agent_id;
  card.innerHTML = `
    <div class="run-card-header">
      <span class="run-avatar">⏳</span>
      <div class="run-info">
        <div class="run-name">${ev.agent}</div>
        <div class="run-subtask">${(ev.subtask||"").slice(0,70)}…</div>
      </div>
      <span class="run-score" id="rs-${ev.agent_id}">—</span>
    </div>
    <div class="run-conclusion" id="rc-${ev.agent_id}">Reasoning…</div>
  `;
  list.appendChild(card);
}

function finaliseRunCard(ev) {
  const card = document.querySelector(`[data-sub-id="${ev.agent_id}"]`);
  if (!card) return;
  card.className = "run-card run-done";
  const scoreEl = card.querySelector(`#rs-${ev.agent_id}`);
  const concEl  = card.querySelector(`#rc-${ev.agent_id}`);
  if (scoreEl) scoreEl.textContent = Number(ev.final_score).toFixed(3);
  if (concEl)  concEl.textContent = (ev.conclusion || "").slice(0, 180);
}

function showSolution(ev) {
  const card = $("solution-card");
  card.classList.remove("hidden");

  const sumEl  = $("solution-summary");
  const conEl  = $("solution-content");
  const metaEl = $("solution-meta");
  const confEl = $("solution-confidence");

  if (sumEl)  sumEl.textContent  = ev.summary || "";
  if (conEl)  conEl.textContent  = ev.content || "";
  if (confEl) confEl.textContent = `Confidence ${Math.round(ev.confidence * 100)}%`;
  if (metaEl) metaEl.innerHTML =
    `<span>${ev.total_api_calls} API calls</span><span>Just now</span>`;

  card.scrollIntoView({ behavior: "smooth", block: "start" });
}

function setStatus(status) {
  const el = $("page-status");
  if (!el) return;
  el.className = `problem-status status-${status}`;
  el.textContent = status;
}

// ── Run team button ──────────────────────────────────────────
const runBtn = $("run-btn");
if (runBtn) {
  runBtn.addEventListener("click", startStream);
}

// Auto-start if status is "running" (e.g. page refresh during run)
if (PROBLEM_STATUS === "running") {
  startStream();
}

function startStream() {
  if (runBtn) { runBtn.disabled = true; runBtn.textContent = "Running…"; }

  const streamCard = $("stream-card");
  const spinner    = $("stream-spinner");
  if (streamCard) streamCard.style.display = "";
  if (spinner)    spinner.classList.remove("hidden");

  setStatus("running");

  const feedEl = $("stream-feed");
  if (feedEl) feedEl.innerHTML = "";

  fetch(`/api/problems/${PROBLEM_ID}/stream`)
    .then(res => {
      if (!res.ok || !res.body) {
        toast("Server error", "error");
        return;
      }
      const reader = res.body.getReader();
      const dec    = new TextDecoder();
      let   buf    = "";

      function pump() {
        reader.read().then(({ done, value }) => {
          if (done) {
            if (spinner) spinner.classList.add("hidden");
            return;
          }
          buf += dec.decode(value, { stream: true });
          const lines = buf.split("\n");
          buf = lines.pop();
          lines.forEach(line => {
            if (line.startsWith("data: ")) {
              try { handleEvent(JSON.parse(line.slice(6))); }
              catch { /* skip malformed */ }
            }
          });
          pump();
        }).catch(() => {
          if (spinner) spinner.classList.add("hidden");
          toast("Stream disconnected", "warning");
        });
      }
      pump();
    })
    .catch(err => toast(`Network error: ${err.message}`, "error"));
}

// ── Event dispatcher ─────────────────────────────────────────
function handleEvent(ev) {
  switch (ev.type) {

    case "orchestrator_start":
      appendStream("start",
        `Team of ${ev.team?.length || "?"} agents starting · ${ev.strategy?.toUpperCase()}`);
      break;

    case "task_assigned":
      appendStream("task_assigned",
        `${ev.avatar || ""} ${ev.agent} assigned: ${(ev.subtask||"").slice(0,80)}`);
      addRunCard({ agent_id: 0, agent: ev.agent, subtask: ev.subtask });
      break;

    case "sub_start":
      appendStream("sub_start", `${ev.agent} starting ToT on: ${(ev.subtask||"").slice(0,60)}`);
      break;

    case "sub_thought":
      appendStream("sub_thought",
        `${ev.agent} · d${ev.depth}: ${(ev.thought||"").slice(0,80)}`,
        ev.score);
      break;

    case "sub_pruned":
      appendStream("sub_pruned",
        `${ev.agent} pruned: ${(ev.thought||"").slice(0,60)}`, ev.score);
      break;

    case "sub_solution":
      appendStream("sub_solution",
        `✦ ${ev.agent} found solution: ${(ev.thought||"").slice(0,80)}`, ev.score);
      toast(`${ev.agent} found a solution!`, "success");
      break;

    case "sub_done":
      appendStream("sub_done",
        `${ev.agent} complete · score ${ev.final_score?.toFixed(3)}`);
      break;

    case "run_saved":
      finaliseRunCard(ev);
      break;

    case "synthesising":
      appendStream("synthesising", ev.message || "Synthesising all findings…");
      break;

    case "final_answer":
      showSolution(ev);
      appendStream("final_answer", "Final answer ready ✦");
      break;

    case "orchestrator_done":
      setStatus("solved");
      if (runBtn) { runBtn.disabled = false; runBtn.textContent = "▶ Re-Run"; }
      if ($("stream-spinner")) $("stream-spinner").classList.add("hidden");
      toast("Problem solved!", "success");
      break;

    case "cached_solution":
      showSolution(ev);
      appendStream("final_answer", "Showing cached solution ✦");
      break;

    case "error":
      appendStream("error", ev.message || "Unknown error");
      toast(`Error: ${ev.message}`, "error");
      setStatus("failed");
      if (runBtn) { runBtn.disabled = false; runBtn.textContent = "▶ Retry"; }
      if ($("stream-spinner")) $("stream-spinner").classList.add("hidden");
      break;
  }
}
