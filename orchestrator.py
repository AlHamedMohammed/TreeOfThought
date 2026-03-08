"""
core/orchestrator.py — Main Agent Team Orchestrator.

Flow:
  1. MainAgent receives a Problem
  2. Decomposer LLM breaks the problem into N subtasks (one per sub-agent)
  3. Each SubAgentRunner runs ToT on its subtask (streaming events)
  4. Synthesiser LLM combines all sub-agent conclusions into a final answer
  5. Solution is saved to the database
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Generator

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from core.tot_agent import SubAgentRunner, SearchStrategy, OPENROUTER_BASE_URL

logger = logging.getLogger("orchestrator")

# ─────────────────────────────────────────────────────────────────────────────
# Prompt templates
# ─────────────────────────────────────────────────────────────────────────────

_DECOMPOSE_TMPL = """\
You are {main_agent_name}, a {main_agent_role} AI coordinator.

Your team of specialist sub-agents:
{sub_agents_list}

USER PROBLEM:
{problem}

TASK:
Decompose this problem into exactly {n_agents} specific subtasks — one per sub-agent.
Each subtask must:
- Match the sub-agent's specialization
- Be a self-contained, answerable question
- Collectively cover the full problem

OUTPUT FORMAT (JSON array, no markdown, no explanation):
[
  {{"agent_id": <int>, "subtask": "<specific question for this agent>"}},
  ...
]
"""

_SYNTHESISE_TMPL = """\
You are {main_agent_name}, a {main_agent_role} AI coordinator.

ORIGINAL PROBLEM:
{problem}

YOUR TEAM'S FINDINGS:
{findings}

TASK:
Synthesise all findings into a single, comprehensive, actionable answer.
Structure your response clearly:
1. Direct Answer (2-3 sentences)
2. Key Supporting Points (from each specialist)
3. Recommended Action / Conclusion

Be specific, not vague. Reference the specialist findings.
"""

_SUMMARY_TMPL = """\
Summarise the following answer in one sentence (max 25 words):

{content}
"""


# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator
# ─────────────────────────────────────────────────────────────────────────────

class TeamOrchestrator:
    """
    Coordinates a MainAgent and its SubAgents to solve a Problem.

    Responsibilities:
      1. Decompose the problem into per-agent subtasks
      2. Stream each sub-agent's ToT execution
      3. Synthesise findings into a final answer
      4. Persist AgentRun records and Solution to the database

    The orchestrator streams SSE-style event dicts for real-time UI updates.
    """

    def __init__(
        self,
        main_agent_name: str,
        main_agent_role: str,
        main_model:      str,
        sub_agent_configs: list[dict[str, Any]],   # from SubAgent.to_dict()
    ) -> None:
        load_dotenv()
        self.api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not self.api_key:
            raise EnvironmentError("OPENROUTER_API_KEY not set.")

        self.main_agent_name = main_agent_name
        self.main_agent_role = main_agent_role
        self.sub_agent_configs = sub_agent_configs

        def _llm(temp: float) -> ChatOpenAI:
            return ChatOpenAI(
                model=main_model,
                temperature=temp,
                api_key=self.api_key,  # type: ignore[arg-type]
                base_url=OPENROUTER_BASE_URL,
                default_headers={
                    "HTTP-Referer": "https://tot-team.app",
                    "X-Title":      "TreeOfThoughts-Orchestrator",
                },
            )

        self.decomposer  = ChatPromptTemplate.from_template(_DECOMPOSE_TMPL)  | _llm(0.3) | StrOutputParser()
        self.synthesiser = ChatPromptTemplate.from_template(_SYNTHESISE_TMPL) | _llm(0.4) | StrOutputParser()
        self.summariser  = ChatPromptTemplate.from_template(_SUMMARY_TMPL)    | _llm(0.1) | StrOutputParser()

    # ─────────────────────────────────────────────────────────────────────
    # Main stream entry point
    # ─────────────────────────────────────────────────────────────────────

    def solve_stream(
        self, problem_id: int, problem_text: str
    ) -> Generator[dict[str, Any], None, None]:
        """
        Full orchestration pipeline yielding SSE events.

        Event types emitted:
          orchestrator_start   — pipeline beginning
          task_assigned        — subtask given to a sub-agent
          sub_start            — sub-agent begins its ToT search
          sub_thought          — new thought evaluated by sub-agent
          sub_pruned           — thought pruned
          sub_solution         — sub-agent found a solution node
          sub_done             — sub-agent completed; includes conclusion
          run_saved            — AgentRun persisted to DB
          synthesising         — main agent is synthesising findings
          final_answer         — complete solution ready
          orchestrator_done    — everything complete
          error                — exception details
        """
        yield {
            "type":       "orchestrator_start",
            "problem_id": problem_id,
            "problem":    problem_text[:120],
            "team":       [s["name"] for s in self.sub_agent_configs],
        }

        # ── Step 1: Decompose ────────────────────────────────────────────
        try:
            subtasks = self._decompose(problem_text)
        except Exception as exc:
            yield {"type": "error", "message": f"Decomposition failed: {exc}"}
            return

        # Map subtask by agent_id
        subtask_map: dict[int, str] = {s["agent_id"]: s["subtask"] for s in subtasks}

        for cfg in self.sub_agent_configs:
            assigned = subtask_map.get(cfg["id"], problem_text)
            yield {"type": "task_assigned", "agent": cfg["name"],
                   "avatar": cfg["avatar"], "subtask": assigned}

        # ── Step 2: Run each sub-agent ───────────────────────────────────
        agent_results: list[dict[str, Any]] = []   # {agent, subtask, path, conclusion, score, ...}

        for cfg in self.sub_agent_configs:
            subtask = subtask_map.get(cfg["id"], problem_text)

            runner = SubAgentRunner(
                api_key            = self.api_key,
                agent_name         = cfg["name"],
                specialization     = cfg["specialization"],
                model              = cfg["model"],
                system_prompt      = cfg.get("system_prompt", ""),
                strategy           = SearchStrategy(cfg.get("strategy", "beam")),
                num_candidates     = cfg.get("num_candidates", 3),
                max_depth          = cfg.get("max_depth", 3),
                beam_width         = cfg.get("beam_width", 2),
                solution_threshold = cfg.get("solution_threshold", 0.80),
                pruning_threshold  = cfg.get("pruning_threshold", 0.25),
                max_nodes          = cfg.get("max_nodes", 25),
            )

            run_result: dict[str, Any] = {}

            for event in runner.run_stream(problem_text, subtask):
                # Relay all sub-agent events to the client
                clean = {k: v for k, v in event.items() if not k.startswith("_")}
                yield clean
                if event["type"] == "sub_done":
                    run_result = {
                        "agent_id":       cfg["id"],
                        "agent_name":     cfg["name"],
                        "avatar":         cfg["avatar"],
                        "subtask":        subtask,
                        "path":           event.get("path", []),
                        "conclusion":     event.get("conclusion", ""),
                        "final_score":    event.get("final_score", 0.0),
                        "nodes_explored": event.get("nodes_explored", 0),
                        "api_calls":      event.get("api_calls", 0),
                    }

            if run_result:
                agent_results.append(run_result)
                yield {
                    "type":        "run_saved",
                    "agent":       cfg["name"],
                    "agent_id":    cfg["id"],
                    "subtask":     subtask,
                    "conclusion":  run_result["conclusion"][:150],
                    "final_score": run_result["final_score"],
                }

        if not agent_results:
            yield {"type": "error", "message": "No sub-agent produced results."}
            return

        # ── Step 3: Synthesise ────────────────────────────────────────────
        yield {"type": "synthesising", "message": "Main agent synthesising findings…"}

        try:
            final_content, summary, confidence = self._synthesise(
                problem_text, agent_results
            )
        except Exception as exc:
            yield {"type": "error", "message": f"Synthesis failed: {exc}"}
            return

        total_api_calls = sum(r["api_calls"] for r in agent_results)

        yield {
            "type":            "final_answer",
            "content":         final_content,
            "summary":         summary,
            "confidence":      round(confidence, 3),
            "total_api_calls": total_api_calls,
            "agent_results":   [
                {"agent": r["agent_name"], "avatar": r["avatar"],
                 "conclusion": r["conclusion"][:200], "score": r["final_score"]}
                for r in agent_results
            ],
        }

        yield {
            "type":            "orchestrator_done",
            "problem_id":      problem_id,
            "total_api_calls": total_api_calls,
            "agents_ran":      len(agent_results),
        }

    # ─────────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────────

    def _decompose(self, problem: str) -> list[dict[str, Any]]:
        """Ask the main agent to split the problem into per-sub-agent subtasks."""
        sub_list = "\n".join(
            f"  - Agent ID {s['id']}: {s['name']} (specialization: {s['specialization']})"
            for s in self.sub_agent_configs
        )
        raw = self.decomposer.invoke({
            "main_agent_name": self.main_agent_name,
            "main_agent_role": self.main_agent_role,
            "sub_agents_list": sub_list,
            "problem":         problem,
            "n_agents":        len(self.sub_agent_configs),
        })

        # Strip markdown code fences if present
        raw = raw.strip()
        if raw.startswith("```"):
            raw = "\n".join(raw.splitlines()[1:])
        if raw.endswith("```"):
            raw = "\n".join(raw.splitlines()[:-1])

        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass

        # Fallback: assign same problem to all agents
        return [{"agent_id": s["id"], "subtask": problem} for s in self.sub_agent_configs]

    def _synthesise(
        self, problem: str, results: list[dict[str, Any]]
    ) -> tuple[str, str, float]:
        """Synthesise sub-agent findings into final answer + summary + confidence."""
        findings = "\n\n".join(
            f"[{r['agent_name']} — {r['subtask'][:60]}]\n{r['conclusion']}"
            for r in results
        )
        content = self.synthesiser.invoke({
            "main_agent_name": self.main_agent_name,
            "main_agent_role": self.main_agent_role,
            "problem":         problem,
            "findings":        findings,
        })
        summary = self.summariser.invoke({"content": content})
        confidence = sum(r["final_score"] for r in results) / max(len(results), 1)
        return content.strip(), summary.strip(), confidence
