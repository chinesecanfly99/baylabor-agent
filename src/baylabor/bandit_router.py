"""Online Contextual Bandit Adaptive Model Router + Zero-PII Badcase Flywheel.

Uses lightweight Beta-Bernoulli Thompson Sampling & UCB1 statistics stored in
`operations.sqlite3` (`bandit_arms` table) to continuously learn which provider
model/tier delivers the best Verifier pass rate, latency, and stability per
abstract context `(jurisdiction, task_bucket)` — with ZERO user prose or PII.

Core guarantees:
- NEVER overrides an explicit user BYOK pinned model selection.
- NEVER logs prompts, responses, names, amounts, or identifiers.
- Automatically demotes arms experiencing consecutive runtime timeouts/429s/failures.
- Feeds abstract Verifier failure signatures (`<jur>.<bucket>.<code>`) into the
  zero-PII Badcase Flywheel so RLVR synthetic data generators can target weak spots.
"""
from __future__ import annotations

import math
import random
import sqlite3
import time
from dataclasses import asdict, dataclass
from typing import Any

from . import learning_signals, operations

_ALLOWED_JUR = frozenset({"HK", "PRC", "UNSET"})
_ALLOWED_BUCKET = frozenset({"calc", "multi_turn", "safety", "general"})
_ALLOWED_TIER = frozenset({"fast", "flagship"})


@dataclass(frozen=True)
class BanditArm:
    provider: str
    model: str
    tier: str


@dataclass
class ArmStats:
    context: str
    provider: str
    model: str
    tier: str
    alpha: float
    beta: float
    total_pulls: int
    avg_ms: float
    recent_failures: int
    updated_at: int

    @property
    def mean_reward(self) -> float:
        return self.alpha / max(1e-9, self.alpha + self.beta)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "mean_reward": round(self.mean_reward, 4)}


def make_context(jurisdiction: str, *, multi_turn: bool = False, safety_sensitive: bool = False, task_bucket: str | None = None) -> str:
    jur = jurisdiction if jurisdiction in _ALLOWED_JUR else "UNSET"
    if task_bucket in _ALLOWED_BUCKET:
        bucket = task_bucket
    elif safety_sensitive:
        bucket = "safety"
    elif multi_turn:
        bucket = "multi_turn"
    else:
        bucket = "calc"
    return f"{jur}.{bucket}"


def compute_online_reward(
    *,
    runtime_ok: bool,
    verifier_passed: bool,
    latency_ms: float,
    self_refined: bool = False,
    target_ms: float = 45_000.0,
) -> float:
    """Map observed call telemetry to a bounded [0.0, 1.0] bandit reward."""
    if not runtime_ok:
        return 0.0
    if not verifier_passed:
        return 0.15
    base = 0.85 if self_refined else 1.0
    if latency_ms <= target_ms:
        return base
    # Mild latency discount above target_ms (never below 0.55 for a verified pass)
    over = min(1.0, (latency_ms - target_ms) / max(1.0, target_ms * 2.0))
    return round(max(0.55, base - 0.30 * over), 4)


def update_arm(
    context: str,
    provider: str,
    model: str,
    tier: str,
    *,
    reward: float,
    latency_ms: float,
    failed: bool = False,
) -> None:
    """Persist one online Beta-Bernoulli bandit update in `operations.sqlite3`."""
    clean_tier = tier if tier in _ALLOWED_TIER else "flagship"
    clean_prov = (provider or "unknown")[:32]
    clean_model = (model or "unknown")[:96]
    r = max(0.0, min(1.0, float(reward)))
    ms = max(0.0, float(latency_ms))
    now = int(time.time())
    try:
        with operations.ledger(True) as db:
            row = db.execute(
                "SELECT alpha, beta, total_pulls, avg_ms, recent_failures FROM bandit_arms "
                "WHERE context=? AND provider=? AND model=? AND tier=?",
                (context, clean_prov, clean_model, clean_tier),
            ).fetchone()
            if row is None:
                alpha = 1.0 + r
                beta = 1.0 + (1.0 - r) + (0.5 if failed else 0.0)
                pulls = 1
                avg_ms = ms
                rec_fail = 1 if failed else 0
                db.execute(
                    "INSERT INTO bandit_arms VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (context, clean_prov, clean_model, clean_tier, alpha, beta, pulls, avg_ms, rec_fail, now),
                )
            else:
                # Exponential decay keeps the bandit responsive to live provider degradation/recovery
                decay = 0.985
                alpha = max(1.0, float(row["alpha"]) * decay) + r
                beta = max(1.0, float(row["beta"]) * decay) + (1.0 - r) + (0.5 if failed else 0.0)
                pulls = int(row["total_pulls"]) + 1
                avg_ms = float(row["avg_ms"]) * 0.8 + ms * 0.2
                rec_fail = (int(row["recent_failures"]) + 1) if failed else 0
                db.execute(
                    "UPDATE bandit_arms SET alpha=?, beta=?, total_pulls=?, avg_ms=?, recent_failures=?, updated_at=? "
                    "WHERE context=? AND provider=? AND model=? AND tier=?",
                    (alpha, beta, pulls, avg_ms, rec_fail, now, context, clean_prov, clean_model, clean_tier),
                )
    except (OSError, sqlite3.Error):
        pass


def get_arm_stats(context: str | None = None) -> list[ArmStats]:
    """Read current bandit arm statistics from `operations.sqlite3`."""
    try:
        with operations.ledger(False) as db:
            if context:
                rows = db.execute(
                    "SELECT * FROM bandit_arms WHERE context=? ORDER BY (alpha/(alpha+beta)) DESC",
                    (context,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM bandit_arms ORDER BY context, (alpha/(alpha+beta)) DESC"
                ).fetchall()
            return [
                ArmStats(
                    context=r["context"],
                    provider=r["provider"],
                    model=r["model"],
                    tier=r["tier"],
                    alpha=float(r["alpha"]),
                    beta=float(r["beta"]),
                    total_pulls=int(r["total_pulls"]),
                    avg_ms=float(r["avg_ms"]),
                    recent_failures=int(r["recent_failures"]),
                    updated_at=int(r["updated_at"]),
                )
                for r in rows
            ]
    except (OSError, sqlite3.Error):
        return []


def select_best_arm(
    context: str,
    candidates: list[BanditArm],
    *,
    strategy: str = "ucb1",
    pinned: BanditArm | None = None,
    seed: int | None = None,
) -> BanditArm:
    """Select the optimal model arm using UCB1 or Thompson Sampling.

    - Strictly honors `pinned` when a user has explicitly configured a personal BYOK model.
    - Incorporates opt-in `learning_signals` feedback: if recent users reported math/intent
      errors in this jurisdiction, applies a modest boost to `flagship` arms.
    - Demotes arms with recent consecutive runtime failures (`recent_failures >= 2`).
    """
    if pinned is not None:
        return pinned
    if not candidates:
        raise ValueError("candidates must be non-empty")
    if len(candidates) == 1:
        return candidates[0]

    stats_map = {
        (s.provider, s.model, s.tier): s
        for s in get_arm_stats(context)
    }
    total_pulls = sum(s.total_pulls for s in stats_map.values())
    jur = context.split(".", 1)[0]
    prefer_flagship = False
    try:
        fb = learning_signals.summary(jur) if jur in ("HK", "PRC") else []
        prefer_flagship = any(item["label"] in ("math", "intent") and item["count"] >= 2 for item in fb)
    except Exception:
        prefer_flagship = False

    rng = random.Random(seed)
    best_arm = candidates[0]
    best_score = -1e9
    for arm in candidates:
        st = stats_map.get((arm.provider, arm.model, arm.tier))
        if st is None:
            # Optimistic prior for unexplored arms
            score = 0.90 if strategy == "ucb1" else rng.betavariate(2.0, 1.0)
        else:
            if strategy == "thompson":
                score = rng.betavariate(max(0.5, st.alpha), max(0.5, st.beta))
            else:
                explore_bonus = 0.35 * math.sqrt(math.log(total_pulls + 2.0) / (st.total_pulls + 1.0))
                score = st.mean_reward + explore_bonus
            # Demote arms currently failing (408/429/timeout bursts)
            if st.recent_failures > 0:
                score -= 0.35 * min(3, st.recent_failures)
            # Mild tie-break favoring faster arms
            if st.avg_ms > 45_000:
                score -= min(0.15, (st.avg_ms - 45_000) / 300_000.0)
        if prefer_flagship and arm.tier == "flagship":
            score += 0.12
        if score > best_score:
            best_score = score
            best_arm = arm
    return best_arm


def record_grounded_outcome(
    *,
    jurisdiction: str,
    provider: str,
    model: str,
    tier: str,
    verifier_passed: bool,
    verifier_codes: list[str],
    latency_ms: float,
    multi_turn: bool = False,
    safety_sensitive: bool = False,
    self_refined: bool = False,
) -> None:
    """Update online bandit AND emit zero-PII badcase signatures to the flywheel."""
    ctx = make_context(jurisdiction, multi_turn=multi_turn, safety_sensitive=safety_sensitive)
    reward = compute_online_reward(
        runtime_ok=True,
        verifier_passed=verifier_passed,
        latency_ms=latency_ms,
        self_refined=self_refined,
    )
    update_arm(ctx, provider, model, tier, reward=reward, latency_ms=latency_ms, failed=False)
    for code in (verifier_codes or []):
        clean_code = "".join(ch for ch in str(code) if ch.isalnum() or ch == "_")[:40]
        if clean_code:
            try:
                operations.audit("verifier", "grounded_badcase", f"{ctx}.{clean_code}")
            except (OSError, sqlite3.Error):
                pass


def record_runtime_outcome(
    *,
    provider: str,
    model: str,
    tier: str,
    result_status: str,
    latency_ms: float,
) -> None:
    """Feed low-level runtime success/timeout/429 health directly into the online bandit."""
    if result_status == "ok":
        return  # Grounded verifier or success callers record full quality reward
    failed = result_status in ("timeout", "unavailable", "limited", "empty", "invalid_json") or result_status.startswith("http_")
    if not failed:
        return
    update_arm("UNSET.general", provider, model, tier, reward=0.0, latency_ms=latency_ms, failed=True)
    clean_res = "".join(ch for ch in str(result_status) if ch.isalnum() or ch == "_")[:32]
    try:
        operations.audit("verifier", "runtime_degraded", f"{provider}.{tier}.{clean_res}")
    except (OSError, sqlite3.Error):
        pass


def flywheel_report(days: int = 30) -> dict[str, Any]:
    """Return zero-PII aggregate summary of bandit arm health & recurring badcase signatures."""
    cutoff = int(time.time()) - max(1, int(days)) * 86400
    badcases: list[dict[str, Any]] = []
    degraded: list[dict[str, Any]] = []
    try:
        with operations.ledger(False) as db:
            for row in db.execute(
                "SELECT result, COUNT(*) AS cnt FROM events "
                "WHERE actor='verifier' AND action='grounded_badcase' AND stamp>=? "
                "GROUP BY result ORDER BY cnt DESC LIMIT 50",
                (cutoff,),
            ):
                badcases.append({"signature": row["result"], "count": int(row["cnt"])})
            for row in db.execute(
                "SELECT result, COUNT(*) AS cnt FROM events "
                "WHERE actor='verifier' AND action='runtime_degraded' AND stamp>=? "
                "GROUP BY result ORDER BY cnt DESC LIMIT 30",
                (cutoff,),
            ):
                degraded.append({"signature": row["result"], "count": int(row["cnt"])})
    except (OSError, sqlite3.Error):
        pass

    arms = [a.to_dict() for a in get_arm_stats()]
    return {
        "window_days": days,
        "privacy_guarantee": "Aggregate abstract telemetry only; zero prompts, replies, or PII.",
        "bandit_arms": arms,
        "top_badcase_signatures": badcases,
        "runtime_degraded_events": degraded,
    }
