"""Bounded memory, supplied by the active chat. No global history or provider credentials."""

from __future__ import annotations

from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Tool = Literal[
    "departure",
    "paycheck",
    "resume",
    "offers",
    "coach",
    "compare",
    "clauses",
    "extract",
    "calculate",
    "lookup",
    "draft",
    "brief",
    "rank",
    "ask",
    "finish",
]
Objective = Literal["review", "numbers", "message", "evidence", "meeting"]
Kind = Literal["auto", "sign", "departure", "paycheck", "resume", "offers", "coach"]
Topic = Literal[
    "auto",
    "bonus",
    "salary",
    "mobility",
    "overtime",
    "employer",
    "probation",
    "competition",
    "insurance",
    "training",
    "growth",
]


class Experience(BaseModel):
    """A skill record can affect preference between legal tools, never their permission."""

    model_config = ConfigDict(extra="forbid", strict=True)
    goal: Kind
    tool: Literal[Tool, "pay_pack"]
    outcome: Literal["useful", "empty", "failed"]
    focus: Topic = "auto"


class Memory(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    turns: int = Field(default=0, ge=0, le=10000)
    recent: list[Experience] = Field(default_factory=list, max_length=24)
    # Only supplied with cross-chat consent. Never mix experience into the evidence.
    skills: list[Experience] = Field(default_factory=list, max_length=32)

    def recall(self, goal, focus, choices):
        relevant = [
            r
            for r in self.skills + self.recent
            if r.goal == goal
            and r.tool in choices
            and r.focus in ("auto", focus)
            and r.tool not in ("ask", "finish")
        ]
        stats = Counter((r.tool, r.outcome) for r in relevant)
        return {
            tool: {k: stats[tool, k] for k in ("useful", "empty", "failed")}
            for tool in choices
            if any(r.tool == tool for r in relevant)
        }

    def record(self, goal, focus, events):
        for e in events:
            if e["by"] == "guard" or e["tool"] in ("ask", "finish", "planner"):
                continue
            outcome = (
                "failed"
                if e["status"] in ("failed", "retry")
                else "empty"
                if e["status"] in ("empty", "missing", "need_more", "need_region")
                else "useful"
            )
            self.recent.append(Experience(goal=goal, tool=e["tool"], outcome=outcome, focus=focus))
        self.turns = min(10000, self.turns + 1)
        self.recent = self.recent[-24:]
