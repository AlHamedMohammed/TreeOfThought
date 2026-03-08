"""
core/tot_agent.py — Tree of Thoughts agent with specialisation support.
"""

from __future__ import annotations

import os
import re
import time
import uuid
import logging
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Generator

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

logger = logging.getLogger("tot_agent")

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

AVAILABLE_MODELS: list[dict[str, str]] = [
    {"id": "openai/gpt-4o-mini",                  "name": "GPT-4o Mini",         "badge": "Fast · Cheap"},
    {"id": "openai/gpt-4o",                       "name": "GPT-4o",              "badge": "Best OpenAI"},
    {"id": "anthropic/claude-3.5-sonnet",         "name": "Claude 3.5 Sonnet",   "badge": "Best Reasoning"},
    {"id": "anthropic/claude-3-haiku",            "name": "Claude 3 Haiku",      "badge": "Ultra Fast"},
    {"id": "google/gemini-flash-1.5",             "name": "Gemini Flash 1.5",    "badge": "Google · Fast"},
    {"id": "meta-llama/llama-3.1-70b-instruct",  "name": "LLaMA 3.1 70B",       "badge": "Open Source"},
    {"id": "mistralai/mixtral-8x7b-instruct",     "name": "Mixtral 8×7B",        "badge": "MoE · Balanced"},
]

AGENT_ROLES = [
    "General Assistant", "Research Analyst", "Strategic Advisor",
    "Data Scientist", "Risk Assessor", "Creative Director",
    "Technical Architect", "Legal Advisor", "Financial Analyst",
    "Product Manager", "Customer Success", "Marketing Strategist",
]

SUB_AGENT_SPECIALIZATIONS = [
    "Problem Decomposition", "Data Analysis", "Risk Assessment",
    "Solution Generation", "Fact Checking", "Critical Review",
    "Synthesis & Summary", "Implementation Planning", "Cost Analysis",
    "Stakeholder Analysis", "Technical Feasibility", "Creative Ideation",
]


class SearchStrategy(str, Enum):
    BFS  = "bfs"
    DFS  = "dfs"
    BEAM = "beam"


# ─────────────────────────────────────────────────────────────────────────────
# ThoughtNode
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ThoughtNode:
    id:          str
    thought:     str
    state:       str
    depth:       int
    score:       float                 = 0.0
    parent_id:   str | None           = None
    parent:      ThoughtNode | None   = field(default=None, repr=False)
    children:    list[ThoughtNode]    = field(default_factory=list, repr=False)
    is_solution: bool                 = False
    status:      str                  = "pending"
    metadata:    dict[str, Any]       = field(default_factory=dict, repr=False)

    def get_path(self) -> list[str]:
        path: list[str] = []
        node: ThoughtNode | None = self
        while node is not None:
            path.append(node.thought)
            node = node.parent
        return list(reversed(path))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id":          self.id,
            "thought":     self.thought,
            "depth":       self.depth,
            "score":       round(self.score, 4),
            "parent_id":   self.parent_id,
            "is_solution": self.is_solution,
            "status":      self.status,
            "children":    [c.to_dict() for c in self.children],
        }


# ─────────────────────────────────────────────────────────────────────────────
# Prompt templates (specialisation-aware)
# ─────────────────────────────────────────────────────────────────────────────

_GENERATION_TMPL = """\
You are {agent_persona} — an expert AI specialist.

SPECIALIZATION: {specialization}
SYSTEM CONTEXT: {system_prompt}

ORIGINAL PROBLEM:
{problem}

SUBTASK ASSIGNED TO YOU:
{subtask}

REASONING SO FAR:
{path}

Generate exactly {n} distinct candidate next-reasoning-steps.
Each step must:
- Advance reasoning toward solving the SUBTASK
- Reflect your specialization perspective
- Be a genuinely different approach from the others
- Be 2-4 sentences

OUTPUT FORMAT (no preamble):
1. [first candidate]
2. [second candidate]
...
{n}. [nth candidate]
"""

_EVALUATION_TMPL = """\
You are {agent_persona} evaluating a reasoning step.

SPECIALIZATION: {specialization}
SUBTASK: {subtask}
PATH: {path}
CANDIDATE: {thought}

Score 0.0–1.0 reflecting how well this advances the subtask solution from your specialist perspective.
Respond with ONLY a decimal: e.g. 0.75
"""

_SOLUTION_TMPL = """\
Has this reasoning chain FULLY solved the subtask?

SUBTASK: {subtask}
REASONING CHAIN:
{path}
FINAL THOUGHT: {thought}

Respond: YES or NO
"""


def _make_llm(api_key: str, model: str, temperature: float) -> ChatOpenAI:
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        api_key=api_key,  # type: ignore[arg-type]
        base_url=OPENROUTER_BASE_URL,
        default_headers={
            "HTTP-Referer": "https://tot-team.app",
            "X-Title":      "TreeOfThoughts-Team",
        },
    )


# ─────────────────────────────────────────────────────────────────────────────
# SubAgentRunner
# ─────────────────────────────────────────────────────────────────────────────

class SubAgentRunner:
    """
    Runs Tree of Thoughts search for a single sub-agent on a specific subtask.

    Unlike the standalone TreeOfThoughtsAgent, this runner is awareness of:
      - The sub-agent's persona and specialisation
      - Its custom system prompt
      - The original problem context
      - The specific subtask it has been assigned

    These are injected into every prompt, giving each sub-agent a distinct
    reasoning style appropriate to its role.
    """

    def __init__(
        self,
        api_key:             str,
        agent_name:          str,
        specialization:      str,
        model:               str   = "openai/gpt-4o-mini",
        system_prompt:       str   = "",
        strategy:            SearchStrategy = SearchStrategy.BEAM,
        num_candidates:      int   = 3,
        max_depth:           int   = 3,
        beam_width:          int   = 2,
        solution_threshold:  float = 0.80,
        pruning_threshold:   float = 0.25,
        max_nodes:           int   = 25,
    ) -> None:
        self.agent_name      = agent_name
        self.specialization  = specialization
        self.system_prompt   = system_prompt or f"You are a specialist in {specialization}."
        self.strategy        = strategy
        self.num_candidates  = num_candidates
        self.max_depth       = max_depth
        self.beam_width      = beam_width
        self.solution_threshold = solution_threshold
        self.pruning_threshold  = pruning_threshold
        self.max_nodes          = max_nodes

        self.nodes_explored = 0
        self.api_calls      = 0

        llm_gen  = _make_llm(api_key, model, 0.8)
        llm_eval = _make_llm(api_key, model, 0.1)

        self.gen_chain = (
            ChatPromptTemplate.from_template(_GENERATION_TMPL) | llm_gen  | StrOutputParser()
        )
        self.eval_chain = (
            ChatPromptTemplate.from_template(_EVALUATION_TMPL) | llm_eval | StrOutputParser()
        )
        self.ver_chain  = (
            ChatPromptTemplate.from_template(_SOLUTION_TMPL)   | llm_eval | StrOutputParser()
        )

    def _base_vars(self) -> dict[str, str]:
        return {
            "agent_persona":  self.agent_name,
            "specialization": self.specialization,
            "system_prompt":  self.system_prompt,
        }

    def _path_str(self, node: ThoughtNode) -> str:
        path = node.get_path()
        return "\n".join(f"Step {i+1}: {t}" for i, t in enumerate(path)) or "No prior steps."

    def generate_thoughts(self, problem: str, subtask: str, parent: ThoughtNode) -> list[str]:
        try:
            raw = self.gen_chain.invoke({
                **self._base_vars(),
                "problem": problem,
                "subtask": subtask,
                "path":    self._path_str(parent),
                "n":       self.num_candidates,
            })
            self.api_calls += 1
        except Exception as exc:
            logger.error("[%s] generate_thoughts failed: %s", self.agent_name, exc)
            return []

        thoughts: list[str] = []
        for line in raw.strip().splitlines():
            m = re.match(r"^\s*\d+\.\s+(.+)", line.strip())
            if m and (t := m.group(1).strip()):
                thoughts.append(t)
        if not thoughts:
            thoughts = [l.strip() for l in raw.splitlines() if l.strip()]
        return thoughts[: self.num_candidates]

    def evaluate_thought(self, subtask: str, parent: ThoughtNode, thought: str) -> float:
        try:
            raw = self.eval_chain.invoke({
                **self._base_vars(),
                "subtask": subtask,
                "path":    self._path_str(parent),
                "thought": thought,
            })
            self.api_calls += 1
        except Exception:
            return 0.5
        numbers = re.findall(r"\b\d+(?:\.\d+)?\b", raw)
        if numbers:
            try:
                v = float(numbers[0])
                return max(0.0, min(1.0, v / 100.0 if v > 1.0 else v))
            except ValueError:
                pass
        return 0.5

    def check_solution(self, subtask: str, node: ThoughtNode) -> bool:
        if node.score < self.solution_threshold:
            return False
        try:
            ans = self.ver_chain.invoke({
                **self._base_vars(),
                "subtask": subtask,
                "path":    self._path_str(node),
                "thought": node.thought,
            })
            self.api_calls += 1
            return ans.strip().upper().startswith("YES")
        except Exception:
            return False

    def run_stream(
        self,
        problem: str,
        subtask: str,
    ) -> Generator[dict[str, Any], None, None]:
        """
        Run ToT search on the given subtask and yield SSE-style event dicts.
        Returns the best reasoning path and conclusion at the end.
        """
        self.nodes_explored = 0
        self.api_calls      = 0

        root = ThoughtNode(
            id="root",
            thought=subtask,
            state=subtask,
            depth=0,
            score=0.5,
            status="root",
        )

        yield {"type": "sub_start", "agent": self.agent_name, "subtask": subtask}

        solution_node: ThoughtNode | None = None

        try:
            if self.strategy == SearchStrategy.BFS:
                gen = self._bfs(problem, subtask, root)
            elif self.strategy == SearchStrategy.DFS:
                gen = self._dfs(problem, subtask, root)
            else:
                gen = self._beam(problem, subtask, root)

            for event in gen:
                yield event
                if event.get("type") == "sub_solution":
                    solution_node = event.get("_node")
                    break

        except Exception as exc:
            yield {"type": "sub_error", "agent": self.agent_name, "message": str(exc)}
            return

        if solution_node is None:
            solution_node = self._best_leaf(root)

        path = solution_node.get_path() if solution_node else [subtask]
        score = solution_node.score if solution_node else 0.0
        conclusion = path[-1] if path else ""

        yield {
            "type":           "sub_done",
            "agent":          self.agent_name,
            "path":           path,
            "conclusion":     conclusion,
            "final_score":    round(score, 4),
            "nodes_explored": self.nodes_explored,
            "api_calls":      self.api_calls,
        }

    # ── Internal expansion ──────────────────────────────────────────────

    def _expand(
        self, problem: str, subtask: str, parent: ThoughtNode
    ) -> Generator[dict[str, Any], None, None]:
        if parent.depth >= self.max_depth:
            return
        thoughts = self.generate_thoughts(problem, subtask, parent)
        for thought in thoughts:
            nid   = str(uuid.uuid4())[:8]
            child = ThoughtNode(
                id=nid, thought=thought, state=thought,
                depth=parent.depth + 1, score=0.0,
                parent=parent, parent_id=parent.id, status="pending",
            )
            score = self.evaluate_thought(subtask, parent, thought)
            child.score = score
            if score < self.pruning_threshold:
                child.status = "pruned"
                yield {"type": "sub_pruned", "agent": self.agent_name,
                       "thought": thought[:80], "score": score}
                continue
            child.status = "evaluated"
            parent.children.append(child)
            self.nodes_explored += 1
            if score >= self.solution_threshold:
                is_sol = self.check_solution(subtask, child)
                if is_sol:
                    child.is_solution = True
                    child.status = "solution"
                    yield {"type": "sub_solution", "agent": self.agent_name,
                           "thought": thought[:100], "score": score, "_node": child}
                    return
            yield {"type": "sub_thought", "agent": self.agent_name,
                   "thought": thought[:100], "score": score, "depth": child.depth}
            if self.nodes_explored >= self.max_nodes:
                return

    def _bfs(self, problem, subtask, root):
        q: deque[ThoughtNode] = deque([root])
        while q and self.nodes_explored < self.max_nodes:
            node = q.popleft()
            for ev in self._expand(problem, subtask, node):
                yield ev
                if ev.get("type") == "sub_solution":
                    return
            for c in sorted(node.children, key=lambda n: n.score, reverse=True):
                q.append(c)

    def _dfs(self, problem, subtask, root):
        stack = [root]
        while stack and self.nodes_explored < self.max_nodes:
            node = stack.pop()
            for ev in self._expand(problem, subtask, node):
                yield ev
                if ev.get("type") == "sub_solution":
                    return
            for c in reversed(sorted(node.children, key=lambda n: n.score, reverse=True)):
                stack.append(c)

    def _beam(self, problem, subtask, root):
        beam = [root]
        for _ in range(self.max_depth):
            if self.nodes_explored >= self.max_nodes:
                break
            children: list[ThoughtNode] = []
            for node in beam:
                for ev in self._expand(problem, subtask, node):
                    yield ev
                    if ev.get("type") == "sub_solution":
                        return
                children.extend(node.children)
            if not children:
                break
            children.sort(key=lambda n: n.score, reverse=True)
            beam = children[: self.beam_width]

    def _best_leaf(self, root: ThoughtNode) -> ThoughtNode | None:
        best: ThoughtNode | None = None
        stack = [root]
        while stack:
            n = stack.pop()
            if not n.children:
                if best is None or n.score > best.score:
                    best = n
            else:
                stack.extend(n.children)
        return best
