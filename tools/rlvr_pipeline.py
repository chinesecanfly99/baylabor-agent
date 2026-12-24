#!/usr/bin/env python3
"""BayLabor RLVR End-to-End Pipeline CLI.

Subcommands:
  generate     Generate synthetic verifiable official-case train/val JSONL datasets (zero user data).
  collect-sft  Run multi-turn rollouts in BayLaborRLVREnv (live DeepSeek/SCNet or offline oracle),
               filter via the 5-dim Verifiable Reward Oracle, and export full-score SFT trajectories.
  export-grpo  Convert verifiable dataset into TRL GRPOTrainer & verl prompt+oracle JSONL.

API keys are read ONLY from environment variables (`DEEPSEEK_API_KEY` / `SCNET_API_KEY`) and never written to disk.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from baylabor import grounded_advisor as ga
from baylabor.offline_grounded import run_offline_grounded_consultation
from baylabor.rlvr import BayLaborRLVREnv, compute_verifiable_reward, generate_dataset
from baylabor.worker_schemas import WorkerConsultRequest


def _make_live_policy(provider: str, model: str, api_key: str, timeout_s: float = 75.0):
    from baylabor import llm_router
    urls = {
        "deepseek": "https://api.deepseek.com",
        "scnet": "https://api.scnet.ai/api/llm/v1",
        "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    }
    base_url = urls[provider]
    profile = llm_router.get_model_profile(provider, model)
    client = httpx.Client(trust_env=False, timeout=max(timeout_s, profile["call_timeout_s"]))

    def _policy(messages: list[dict[str, str]]) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": profile["max_tokens"],
        }
        if profile["allow_temperature"]:
            payload["temperature"] = 0.0
        if provider == "deepseek":
            payload["thinking"] = {"type": "disabled"}
        elif provider == "scnet":
            llm_router._scnet_options(payload, keep_thinking=False)
        elif provider == "qwen":
            payload["enable_thinking"] = False
        r = client.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        r.raise_for_status()
        data = r.json()
        raw_txt = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        return llm_router._strip_think_tags(raw_txt)

    return _policy, client


def _make_offline_teacher_policy(case: dict[str, Any]):
    """Deterministic local teacher policy for zero-API-key pipeline verification & cold-start SFT."""
    did = f"rlvr-teacher-{case['id']}-123456"
    ga.evict_session(did)
    turn_cursor = {"i": 0}

    def _policy(messages: list[dict[str, str]]) -> str:
        idx = min(turn_cursor["i"], len(case["turns"]) - 1)
        turn_cursor["i"] += 1
        req = WorkerConsultRequest(
            dossier_id=did,
            message=case["turns"][idx],
            jurisdiction=case.get("jur", "PRC"),
            use_live_llm=False,
            save_to_archive=False,
        )
        res = run_offline_grounded_consultation(req, is_agent=False)
        return (res or {}).get("assistant_reply", "")

    return _policy


def cmd_generate(args: argparse.Namespace) -> int:
    manifest = generate_dataset(args.out_dir, n_train=args.train, n_val=args.val, seed=args.seed)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def cmd_collect_sft(args: argparse.Namespace) -> int:
    in_path = Path(args.input)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cases = [json.loads(ln) for ln in in_path.read_text(encoding="utf-8").splitlines() if ln.strip()][: args.limit]

    client = None
    live_policy = None
    if args.provider != "offline":
        env_var = {"deepseek": "DEEPSEEK_API_KEY", "scnet": "SCNET_API_KEY", "qwen": "DASHSCOPE_API_KEY"}[args.provider]
        api_key = os.getenv(env_var, "").strip()
        if not api_key:
            print(f"ERROR: {env_var} environment variable is required for provider={args.provider}", file=sys.stderr)
            return 2
        live_policy, client = _make_live_policy(args.provider, args.model, api_key)

    env = BayLaborRLVREnv(max_tool_rounds=4)
    kept = 0
    total_reward = 0.0
    p0_count = 0
    try:
        with out_path.open("w", encoding="utf-8", newline="\n") as fh:
            for c in cases:
                policy = live_policy if live_policy is not None else _make_offline_teacher_policy(c)
                try:
                    rollout = env.run_policy(c, policy)
                except Exception as exc:
                    print(f"[SKIP] {c['id']}: {type(exc).__name__}", file=sys.stderr)
                    continue
                rb = rollout["reward"]
                total_reward += rb["total"]
                if rb.get("p0_violation"):
                    p0_count += 1
                if rb["passed"] and not rollout["truncated"]:
                    kept += 1
                    record = {
                        "id": c["id"],
                        "jur": c.get("jur"),
                        "archetype": c.get("archetype"),
                        "source_policy": f"{args.provider}:{args.model}" if args.provider != "offline" else "deterministic_teacher",
                        "reward": rb,
                        "messages": rollout["messages"],
                    }
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    finally:
        if client is not None:
            client.close()

    summary = {
        "attempted": len(cases),
        "kept_golden_sft": kept,
        "keep_rate": round(kept / max(1, len(cases)), 4),
        "avg_reward": round(total_reward / max(1, len(cases)), 4),
        "p0_violations": p0_count,
        "output": str(out_path),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_export_grpo(args: argparse.Namespace) -> int:
    in_path = Path(args.input)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cases = [json.loads(ln) for ln in in_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    written = 0
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        for c in cases:
            jur = c.get("jur", "PRC")
            first_masked, _, _ = ga._mask_for_grounded(c["turns"][0])
            item = {
                "id": c["id"],
                "prompt": [
                    {"role": "system", "content": ga._SYSTEM_PROMPT},
                    {"role": "user", "content": f"[案件法域: {jur} | 输出字体: 简体中文]\n{first_masked}"},
                ],
                "case_meta": c,
            }
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            written += 1
    print(json.dumps({"exported_grpo_rows": written, "output": str(out_path)}, ensure_ascii=False))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="BayLabor RLVR synthetic data, SFT collection & GRPO export")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate")
    g.add_argument("--out-dir", required=True)
    g.add_argument("--train", type=int, default=1000)
    g.add_argument("--val", type=int, default=200)
    g.add_argument("--seed", type=int, default=42)

    s = sub.add_parser("collect-sft")
    s.add_argument("--input", required=True)
    s.add_argument("--output", required=True)
    s.add_argument("--provider", choices=["offline", "deepseek", "scnet", "qwen"], default="offline")
    s.add_argument("--model", default="deepseek-flash")
    s.add_argument("--limit", type=int, default=50)

    e = sub.add_parser("export-grpo")
    e.add_argument("--input", required=True)
    e.add_argument("--output", required=True)

    args = p.parse_args()
    if args.cmd == "generate":
        return cmd_generate(args)
    if args.cmd == "collect-sft":
        return cmd_collect_sft(args)
    if args.cmd == "export-grpo":
        return cmd_export_grpo(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
