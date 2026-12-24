"""BayLabor RLVR (Reinforcement Learning with Verifiable Rewards) Infrastructure.

Zero-user-data-leakage multi-turn agentic RL stack for training specialized
PRC + HK neuro-symbolic labor-law models via Rejection-Sampling SFT and GRPO:

- `rewards`: 5-dimensional deterministic Verifiable Reward Oracle + anti-hacking guards
- `env`: Multi-turn tool-using sandbox (`BayLaborRLVREnv`) wired to real Decimal tools
- `data_factory`: Programmatic synthetic verifiable official-case generator (PRC + HK + S1–S5)
"""
from .data_factory import generate_dataset, generate_verifiable_cases
from .env import BayLaborRLVREnv, StepResult
from .rewards import RewardBreakdown, compute_consistency_reward, compute_verifiable_reward, trl_reward_func

__all__ = [
    "BayLaborRLVREnv",
    "RewardBreakdown",
    "StepResult",
    "compute_consistency_reward",
    "compute_verifiable_reward",
    "generate_dataset",
    "generate_verifiable_cases",
    "trl_reward_func",
]
