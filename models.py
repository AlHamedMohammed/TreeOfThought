"""
models.py — SQLAlchemy database models for the AI Team platform.

Schema overview:
  MainAgent  — a named AI coordinator with a specialisation role
  SubAgent   — a specialist worker attached to a MainAgent
  Problem    — a user-submitted task assigned to a MainAgent
  AgentRun   — one sub-agent's execution record inside a problem solve
  Message    — individual thought/event record inside an AgentRun
  Solution   — the final synthesised answer for a Problem
"""

from __future__ import annotations

from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ─────────────────────────────────────────────────────────────────────────────
# MainAgent
# ─────────────────────────────────────────────────────────────────────────────

class MainAgent(db.Model):
    """
    A top-level AI coordinator agent.

    The main agent receives a user problem, decomposes it into sub-tasks,
    delegates each task to a sub-agent, and synthesises the final answer.
    """

    __tablename__ = "main_agents"

    id          = db.Column(db.Integer, primary_key=True)
    name        = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, default="")
    role        = db.Column(db.String(120), default="General Assistant")
    avatar      = db.Column(db.String(4), default="🤖")   # emoji avatar
    model       = db.Column(db.String(100), default="openai/gpt-4o-mini")
    strategy    = db.Column(db.String(20),  default="beam")
    color       = db.Column(db.String(20),  default="#00f5d4")  # accent hex
    created_at  = db.Column(db.DateTime, default=_now)
    updated_at  = db.Column(db.DateTime, default=_now, onupdate=_now)

    # Relationships
    sub_agents  = db.relationship(
        "SubAgent", back_populates="main_agent",
        cascade="all, delete-orphan", lazy="select"
    )
    problems    = db.relationship(
        "Problem",  back_populates="main_agent",
        cascade="all, delete-orphan", lazy="select"
    )

    def to_dict(self) -> dict:
        return {
            "id":          self.id,
            "name":        self.name,
            "description": self.description,
            "role":        self.role,
            "avatar":      self.avatar,
            "model":       self.model,
            "strategy":    self.strategy,
            "color":       self.color,
            "created_at":  self.created_at.isoformat(),
            "sub_agents":  [s.to_dict() for s in self.sub_agents],
            "problem_count": len(self.problems),
        }

    def __repr__(self) -> str:
        return f"<MainAgent {self.id} '{self.name}'>"


# ─────────────────────────────────────────────────────────────────────────────
# SubAgent
# ─────────────────────────────────────────────────────────────────────────────

class SubAgent(db.Model):
    """
    A specialist worker agent belonging to a MainAgent.

    Each sub-agent is configured with:
      - A specialisation (e.g. "Data Analyst", "Risk Assessor")
      - Its own LLM model choice
      - Its own ToT search configuration
      - A system prompt that defines its persona/focus
    """

    __tablename__ = "sub_agents"

    id               = db.Column(db.Integer, primary_key=True)
    main_agent_id    = db.Column(db.Integer, db.ForeignKey("main_agents.id"), nullable=False)
    name             = db.Column(db.String(120), nullable=False)
    specialization   = db.Column(db.String(200), default="General")
    avatar           = db.Column(db.String(4),   default="🔬")
    model            = db.Column(db.String(100),  default="openai/gpt-4o-mini")
    system_prompt    = db.Column(db.Text, default="")
    strategy         = db.Column(db.String(20),   default="beam")
    num_candidates   = db.Column(db.Integer,      default=3)
    max_depth        = db.Column(db.Integer,       default=3)
    beam_width       = db.Column(db.Integer,       default=2)
    solution_threshold = db.Column(db.Float,       default=0.80)
    pruning_threshold  = db.Column(db.Float,       default=0.25)
    max_nodes          = db.Column(db.Integer,     default=25)
    created_at         = db.Column(db.DateTime,    default=_now)

    # Relationships
    main_agent = db.relationship("MainAgent", back_populates="sub_agents")
    runs       = db.relationship(
        "AgentRun", back_populates="sub_agent",
        cascade="all, delete-orphan", lazy="select"
    )

    def to_dict(self) -> dict:
        return {
            "id":                 self.id,
            "main_agent_id":      self.main_agent_id,
            "name":               self.name,
            "specialization":     self.specialization,
            "avatar":             self.avatar,
            "model":              self.model,
            "system_prompt":      self.system_prompt,
            "strategy":           self.strategy,
            "num_candidates":     self.num_candidates,
            "max_depth":          self.max_depth,
            "beam_width":         self.beam_width,
            "solution_threshold": self.solution_threshold,
            "pruning_threshold":  self.pruning_threshold,
            "max_nodes":          self.max_nodes,
        }

    def __repr__(self) -> str:
        return f"<SubAgent {self.id} '{self.name}' → MainAgent {self.main_agent_id}>"


# ─────────────────────────────────────────────────────────────────────────────
# Problem
# ─────────────────────────────────────────────────────────────────────────────

class Problem(db.Model):
    """
    A user-submitted problem assigned to a MainAgent for solving.

    Status lifecycle:  pending → running → solved | failed
    """

    __tablename__ = "problems"

    id            = db.Column(db.Integer, primary_key=True)
    main_agent_id = db.Column(db.Integer, db.ForeignKey("main_agents.id"), nullable=False)
    title         = db.Column(db.String(200), nullable=False)
    description   = db.Column(db.Text,        nullable=False)
    status        = db.Column(db.String(20),   default="pending")
    created_at    = db.Column(db.DateTime,     default=_now)
    solved_at     = db.Column(db.DateTime,     nullable=True)

    # Relationships
    main_agent = db.relationship("MainAgent", back_populates="problems")
    runs       = db.relationship(
        "AgentRun", back_populates="problem",
        cascade="all, delete-orphan", lazy="select"
    )
    solution   = db.relationship(
        "Solution", back_populates="problem",
        uselist=False, cascade="all, delete-orphan"
    )

    def to_dict(self, include_runs: bool = False) -> dict:
        data = {
            "id":            self.id,
            "main_agent_id": self.main_agent_id,
            "title":         self.title,
            "description":   self.description,
            "status":        self.status,
            "created_at":    self.created_at.isoformat(),
            "solved_at":     self.solved_at.isoformat() if self.solved_at else None,
            "solution":      self.solution.to_dict() if self.solution else None,
            "agent_name":    self.main_agent.name if self.main_agent else None,
            "agent_avatar":  self.main_agent.avatar if self.main_agent else None,
            "agent_color":   self.main_agent.color if self.main_agent else None,
        }
        if include_runs:
            data["runs"] = [r.to_dict() for r in self.runs]
        return data

    def __repr__(self) -> str:
        return f"<Problem {self.id} '{self.title[:40]}'>"


# ─────────────────────────────────────────────────────────────────────────────
# AgentRun
# ─────────────────────────────────────────────────────────────────────────────

class AgentRun(db.Model):
    """
    One sub-agent's execution record for a specific Problem.

    Each AgentRun captures:
      - Which sub-agent was activated
      - What sub-task was assigned to it
      - The ToT reasoning path it produced
      - Its final score and conclusion
    """

    __tablename__ = "agent_runs"

    id           = db.Column(db.Integer, primary_key=True)
    problem_id   = db.Column(db.Integer, db.ForeignKey("problems.id"), nullable=False)
    sub_agent_id = db.Column(db.Integer, db.ForeignKey("sub_agents.id"), nullable=False)
    subtask      = db.Column(db.Text,    default="")   # the specific question given to this sub-agent
    status       = db.Column(db.String(20), default="pending")   # pending | running | done | failed
    reasoning_path = db.Column(db.JSON,  default=list)
    final_score    = db.Column(db.Float, default=0.0)
    conclusion     = db.Column(db.Text,  default="")
    nodes_explored = db.Column(db.Integer, default=0)
    api_calls      = db.Column(db.Integer, default=0)
    started_at     = db.Column(db.DateTime, nullable=True)
    finished_at    = db.Column(db.DateTime, nullable=True)

    # Relationships
    problem   = db.relationship("Problem",  back_populates="runs")
    sub_agent = db.relationship("SubAgent", back_populates="runs")

    def to_dict(self) -> dict:
        return {
            "id":             self.id,
            "problem_id":     self.problem_id,
            "sub_agent_id":   self.sub_agent_id,
            "sub_agent_name": self.sub_agent.name if self.sub_agent else None,
            "sub_agent_avatar": self.sub_agent.avatar if self.sub_agent else None,
            "subtask":        self.subtask,
            "status":         self.status,
            "reasoning_path": self.reasoning_path or [],
            "final_score":    self.final_score,
            "conclusion":     self.conclusion,
            "nodes_explored": self.nodes_explored,
            "api_calls":      self.api_calls,
            "started_at":     self.started_at.isoformat() if self.started_at else None,
            "finished_at":    self.finished_at.isoformat() if self.finished_at else None,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Solution
# ─────────────────────────────────────────────────────────────────────────────

class Solution(db.Model):
    """
    The final synthesised answer produced by the MainAgent after all sub-agents finish.
    """

    __tablename__ = "solutions"

    id           = db.Column(db.Integer, primary_key=True)
    problem_id   = db.Column(db.Integer, db.ForeignKey("problems.id"), nullable=False, unique=True)
    content      = db.Column(db.Text,    nullable=False)
    summary      = db.Column(db.Text,    default="")
    confidence   = db.Column(db.Float,   default=0.0)
    total_api_calls = db.Column(db.Integer, default=0)
    created_at   = db.Column(db.DateTime, default=_now)

    # Relationship
    problem = db.relationship("Problem", back_populates="solution")

    def to_dict(self) -> dict:
        return {
            "id":              self.id,
            "problem_id":      self.problem_id,
            "content":         self.content,
            "summary":         self.summary,
            "confidence":      self.confidence,
            "total_api_calls": self.total_api_calls,
            "created_at":      self.created_at.isoformat(),
        }
