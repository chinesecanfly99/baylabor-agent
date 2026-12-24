"""Multi-Turn Agentic RLVR Sandbox Environment (BayLaborRLVREnv).

Executes real deterministic BayLabor tools (`calculator`, `hk_calc`, `prc_calc`,
`search_materials`, `make_table`) and `EphemeralPrivacyVault` inside a pure
local episode loop compatible with Rejection-Sampling SFT, TRL GRPO, and verl.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .. import grounded_advisor as ga
from .rewards import RewardBreakdown, compute_verifiable_reward


@dataclass
class StepResult:
    observation: str
    reward: float
    terminated: bool
    truncated: bool
    info: dict[str, Any] = field(default_factory=dict)


class BayLaborRLVREnv:
    """Stateful multi-turn RL sandbox for one PRC/HK labor-law consultation case."""

    def __init__(self, *, max_tool_rounds: int = 4) -> None:
        self.max_tool_rounds = max_tool_rounds
        self.case: dict[str, Any] = {}
        self.messages: list[dict[str, str]] = []
        self.material_lines: list[str] = []
        self.sensitive_raws: list[str] = []
        self.tool_calls: list[dict[str, Any]] = []
        self.turn_idx: int = 0
        self.round_idx: int = 0
        self.t0: float = 0.0
        self.done: bool = False

    def reset(self, case: dict[str, Any]) -> list[dict[str, str]]:
        """Start a fresh episode on `case`, masking sensitive PII before observation."""
        self.case = dict(case)
        self.tool_calls = []
        self.material_lines = []
        self.sensitive_raws = []
        self.turn_idx = 0
        self.round_idx = 0
        self.t0 = time.perf_counter()
        self.done = False

        jur = str(case.get("jur") or "PRC")
        first_turn = (case.get("turns") or [""])[0]
        masked_first, _, sens = ga._mask_for_grounded(first_turn)
        self.sensitive_raws.extend(sens)
        self._index_lines(masked_first)

        header = f"[案件法域: {jur} | 输出字体: 简体中文（严格与用户一致）]"
        from ..symbolic_precompute import build_symbolic_anchors
        pre = build_symbolic_anchors(masked_first, jurisdiction=jur)
        user_body = f"{header}\n{masked_first}" + (f"\n\n{pre['summary_block']}" if pre["summary_block"] else "")
        self.messages = [
            {"role": "system", "content": ga._SYSTEM_PROMPT},
            {"role": "user", "content": user_body},
        ]
        return list(self.messages)

    def _index_lines(self, text: str) -> None:
        for ln in (text or "").splitlines():
            s = ln.strip()
            if s:
                self.material_lines.append(s)

    def step(self, assistant_text: str) -> StepResult:
        """Advance one assistant generation step (tool call OR final turn reply)."""
        if self.done:
            raise RuntimeError("Episode already terminated; call reset(case) first.")

        content = (assistant_text or "").strip()
        turns = self.case.get("turns") or [""]
        calls = ga._extract_tool_calls(content) if self.round_idx < self.max_tool_rounds else []

        if calls:
            self.round_idx += 1
            blocks: list[str] = []
            for call in calls[:6]:
                tname = str(call.get("tool"))
                out = ga._run_tool(call, self.material_lines)
                self.tool_calls.append({"tool": tname, "args": call.get("args"), "ok": not out.startswith("error:")})
                blocks.append(f"【工具结果 ({tname})】\n{out}")
            obs = (
                "\n\n".join(blocks)
                + "\n\n请结合以上精确计算/检索结果继续；若信息已足够，请直接输出最终完整中文答复（含结论、计算式、Markdown 表格、材料编号与行号及法条）。"
            )
            self.messages.append({"role": "assistant", "content": content})
            self.messages.append({"role": "user", "content": obs})
            return StepResult(
                observation=obs,
                reward=0.0,
                terminated=False,
                truncated=False,
                info={"event": "tool_executed", "tools": [c.get("tool") for c in calls[:6]]},
            )

        # Final answer for current user turn
        cur_user_raw = turns[self.turn_idx]
        scrubbed = ga._normalize_grounded_output(content, cur_user_raw)
        scrubbed = ga._scrub_output_pii(scrubbed, self.sensitive_raws, user_msg=cur_user_raw)
        self.messages.append({"role": "assistant", "content": scrubbed})

        # Multi-turn case: feed next user turn (e.g. "更正：...") if remaining
        if self.turn_idx + 1 < len(turns):
            self.turn_idx += 1
            self.round_idx = 0
            nxt_raw = turns[self.turn_idx]
            masked_nxt, _, sens = ga._mask_for_grounded(nxt_raw)
            self.sensitive_raws.extend(sens)
            self._index_lines(masked_nxt)
            self.messages.append({"role": "user", "content": masked_nxt})
            return StepResult(
                observation=masked_nxt,
                reward=0.0,
                terminated=False,
                truncated=False,
                info={"event": "next_user_turn", "turn_idx": self.turn_idx},
            )

        # Episode complete -> compute verifiable reward!
        self.done = True
        latency_s = time.perf_counter() - self.t0
        rb: RewardBreakdown = compute_verifiable_reward(
            self.case,
            scrubbed,
            tool_calls=self.tool_calls,
            latency_s=latency_s,
        )
        return StepResult(
            observation="",
            reward=rb.total,
            terminated=True,
            truncated=False,
            info={
                "event": "episode_complete",
                "reward_breakdown": rb.to_dict(),
                "tool_calls_count": len(self.tool_calls),
                "latency_s": round(latency_s, 3),
                "final_reply": scrubbed,
            },
        )

    def run_policy(
        self,
        case: dict[str, Any],
        policy_fn: Callable[[list[dict[str, str]]], str],
        *,
        max_steps: int = 12,
    ) -> dict[str, Any]:
        """Run a complete multi-turn rollout with `policy_fn(messages) -> assistant_text`."""
        self.reset(case)
        last_step: StepResult | None = None
        for _ in range(max_steps):
            action = policy_fn(list(self.messages))
            last_step = self.step(action)
            if last_step.terminated or last_step.truncated:
                break
        if last_step is None or not last_step.terminated:
            rb = RewardBreakdown(0.0, 0.0, 0.0, 0.0, 0.0, -1.0, False, False, ["max_steps_truncated"])
            return {
                "case_id": case.get("id"),
                "messages": list(self.messages),
                "tool_calls": list(self.tool_calls),
                "reward": rb.to_dict(),
                "truncated": True,
            }
        return {
            "case_id": case.get("id"),
            "messages": list(self.messages),
            "tool_calls": list(self.tool_calls),
            "reward": last_step.info["reward_breakdown"],
            "truncated": False,
        }
