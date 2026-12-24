#!/usr/bin/env python3
"""Ready-to-run TRL GRPOTrainer script for BayLabor Verifiable Labor-Law RLVR.

Usage:
  1. Dry-run verification (CPU, no GPU/trl required):
     python tools/train_grpo_qwen.py --dataset path/to/grpo_prompts.jsonl --dry-run
  2. Full GPU GRPO training (requires `pip install trl peft transformers datasets accelerate`):
     python tools/train_grpo_qwen.py --model Qwen/Qwen3-8B --dataset path/to/grpo_prompts.jsonl --output-dir runs/baylabor-grpo-qwen3-8b
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from baylabor.offline_grounded import run_offline_grounded_consultation
from baylabor.rlvr.rewards import trl_reward_func
from baylabor.worker_schemas import WorkerConsultRequest


def _load_rows(path: Path, limit: int | None = None) -> list[dict]:
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return rows[:limit] if limit else rows


def run_dry_run(dataset_path: Path) -> int:
    rows = _load_rows(dataset_path, limit=8)
    completions = []
    metas = []
    for row in rows:
        case = row["case_meta"]
        # Only test single-turn items for direct GRPO reward smoke check
        did = f"grpo-dry-{case['id']}-123456"
        res = run_offline_grounded_consultation(
            WorkerConsultRequest(
                dossier_id=did,
                message=case["turns"][0],
                jurisdiction=case.get("jur", "PRC"),
                use_live_llm=False,
                save_to_archive=False,
            )
        )
        completions.append([{"role": "assistant", "content": (res or {}).get("assistant_reply", "")}])
        metas.append(case)
    rewards = trl_reward_func(completions, case_meta=metas)
    print(json.dumps({
        "dry_run": "ok",
        "checked_samples": len(rewards),
        "rewards": rewards,
        "mean_reward": round(sum(rewards) / max(1, len(rewards)), 4),
    }, ensure_ascii=False, indent=2))
    return 0


def run_grpo_train(args: argparse.Namespace) -> int:
    try:
        from datasets import Dataset
        from peft import LoraConfig
        from trl import GRPOConfig, GRPOTrainer
    except ImportError as exc:
        print(
            f"Missing GPU RL training dependency ({exc}). Install with:\n"
            "  pip install trl peft transformers datasets accelerate\n"
            "Or run `--dry-run` to validate the dataset and reward oracle on CPU.",
            file=sys.stderr,
        )
        return 2

    rows = _load_rows(Path(args.dataset))
    ds = Dataset.from_list(rows)
    peft_cfg = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_r * 2,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_dropout=0.05,
        task_type="CAUSAL_LM",
    )
    grpo_cfg = GRPOConfig(
        output_dir=args.output_dir,
        learning_rate=args.lr,
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        num_generations=args.group_size,
        max_prompt_length=2048,
        max_completion_length=2048,
        beta=0.04,
        logging_steps=5,
        save_steps=100,
        bf16=True,
    )
    trainer = GRPOTrainer(
        model=args.model,
        reward_funcs=[trl_reward_func],
        args=grpo_cfg,
        train_dataset=ds,
        peft_config=peft_cfg,
    )
    trainer.train()
    trainer.save_model(args.output_dir)
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="BayLabor GRPO RLVR Trainer")
    p.add_argument("--model", default="Qwen/Qwen3-8B")
    p.add_argument("--dataset", required=True)
    p.add_argument("--output-dir", default="runs/baylabor-grpo")
    p.add_argument("--lr", type=float, default=5e-6)
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--batch-size", type=int, default=2)
    p.add_argument("--grad-accum", type=int, default=8)
    p.add_argument("--group-size", type=int, default=8)
    p.add_argument("--lora-r", type=int, default=32)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    if args.dry_run:
        return run_dry_run(Path(args.dataset))
    return run_grpo_train(args)


if __name__ == "__main__":
    raise SystemExit(main())
