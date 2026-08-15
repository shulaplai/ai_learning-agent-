#!/usr/bin/env python3
"""對 eval_cases.jsonl 逐條跑 agent，按 rubric 判斷通過率（需 DEEPSEEK_API_KEY）。

用法:
    python scripts/run_eval.py                  # 跑全部 15 條
    python scripts/run_eval.py --category review  # 只跑 review 類
    python scripts/run_eval.py --limit 5        # 只跑頭 5 條
    python scripts/run_eval.py --json           # 輸出 JSON 報告
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CASES = ROOT / "tests" / "eval_cases.jsonl"


def _simplify(text: str) -> str:
    try:
        from opencc import OpenCC

        return OpenCC("t2s").convert(text)
    except ImportError:
        return text


def load_cases() -> list[dict]:
    cases = []
    with CASES.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                cases.append(json.loads(line))
    return cases


def _rubric_hit(rubric: str, reply_s: str) -> bool:
    """rubric 支援同義詞組：「a|b|c」任何一個命中就算（每個選項都會轉簡體再匹配）。"""
    return any(_simplify(alt).lower() in reply_s for alt in rubric.split("|"))


def run_case(case: dict, verbose: bool = False) -> dict:
    from app.agent import run_agent

    # persist=False：eval 訊息唔好寫入對話歷史
    result = run_agent(case["input"], persist=False)
    reply = result["reply"]
    reply_s = _simplify(reply).lower()
    checks = []
    for rubric in case["rubrics"]:
        hit = _rubric_hit(rubric, reply_s)
        checks.append({"rubric": rubric, "hit": hit})
    passed = all(c["hit"] for c in checks) and result["error"] is None
    if verbose:
        print(f"\n[{'PASS' if passed else 'FAIL'}] {case['id']} — {case.get('note', '')}")
        print(f"  input: {case['input'][:80]}")
        if not passed:
            print(f"  miss: {[c['rubric'] for c in checks if not c['hit']]}")
            print(f"  reply: {reply[:180]}")
    return {"id": case["id"], "category": case["category"], "passed": passed,
            "checks": checks, "reply_len": len(reply), "error": result["error"]}


def main() -> int:
    ap = argparse.ArgumentParser(description="Agent eval 通過率")
    ap.add_argument("--category", choices=["teaching", "review"], default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--json", action="store_true", help="輸出 JSON")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    cases = load_cases()
    if args.category:
        cases = [c for c in cases if c["category"] == args.category]
    if args.limit:
        cases = cases[: args.limit]

    if not cases:
        print("冇 case 要跑")
        return 1

    print(f"開始跑 {len(cases)} 條 eval case（用真實 DeepSeek API，可能需時幾分鐘）…")
    results = []
    for i, case in enumerate(cases, 1):
        print(f"  [{i}/{len(cases)}] {case['id']} …")
        try:
            results.append(run_case(case, verbose=args.verbose))
        except Exception as exc:  # noqa: BLE001
            results.append({"id": case["id"], "category": case["category"],
                            "passed": False, "checks": [], "error": str(exc)})

    passed = sum(1 for r in results if r["passed"])
    rate = passed / len(results) * 100
    by_cat: dict[str, dict] = {}
    for r in results:
        c = by_cat.setdefault(r["category"], {"pass": 0, "total": 0})
        c["total"] += 1
        c["pass"] += 1 if r["passed"] else 0

    summary = {
        "total": len(results), "passed": passed, "rate": round(rate, 1),
        "by_category": {k: {"passed": v["pass"], "total": v["total"], "rate": round(v["pass"] / v["total"] * 100, 1)}
                        for k, v in by_cat.items()},
        "results": results,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print("\n========== EVAL 報告 ==========")
        print(f"通過率：{passed}/{len(results)} = {rate:.1f}%")
        for k, v in summary["by_category"].items():
            print(f"  {k}: {v['passed']}/{v['total']}（{v['rate']}%）")
        print("=================================")
    return 0 if passed == len(results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
