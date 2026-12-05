"""Run DEV-A and DEV-B five times each and check that the decisions agree.

Costs real money: always 10 live calls (no shorter round). Run only with approval:
    .venv/Scripts/python scripts/repeat.py [--effort high]
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.decision import PROMPT_PATH, decide  # noqa: E402
from backend.decision_context import load_case  # noqa: E402
from backend.env import load_env  # noqa: E402
from backend.llm import EFFORTS, call_model  # noqa: E402
from backend.repeatability import RUNS_REQUIRED, summarize  # noqa: E402
from scripts.decide import RUNS_DIR, save_run  # noqa: E402

OUT_DIR = ROOT / "var" / "repeatability"
CASES = ("DEV-A", "DEV-B")
CAP_BLOCKED = "blocked_by_cap"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _write_summary(summary: dict, stem: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(summary, indent=2) + "\n"
    n = 1
    while True:
        path = out_dir / (f"{stem}.json" if n == 1 else f"{stem}-{n}.json")
        try:
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
            return path
        except FileExistsError:
            n += 1


def _show(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None, *, call: Callable = call_model,
         now_fn: Callable[[], datetime] = _utcnow, runs_dir: Path = RUNS_DIR,
         out_dir: Path = OUT_DIR) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--effort", default="high", choices=EFFORTS)
    args = parser.parse_args(argv)
    labels = {c: load_case(c)["label"] for c in CASES}
    load_env()
    started = now_fn()
    summaries, run_paths, blocked = [], [], False
    for case_id in CASES:
        runs = []
        for _ in range(RUNS_REQUIRED):
            now = now_fn()
            result = decide(case_id, effort=args.effort, call=call, now=now)
            run_paths.append(_show(save_run(result, args.effort, now, runs_dir=runs_dir)))
            runs.append(result)
            if (result["call"] or {}).get("outcome") == CAP_BLOCKED:
                blocked = True
                break
        summaries.append(summarize(case_id, runs, labels[case_id]))
        if blocked:
            break

    passed = not blocked and len(summaries) == len(CASES) and all(
        s["passed"] for s in summaries)
    summary = {"ts": started.isoformat(), "effort": args.effort,
               "prompt_sha256": hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest(),
               "runs_per_case": RUNS_REQUIRED, "cases": summaries, "run_paths": run_paths,
               "passed": passed}
    stem = f"{'_'.join(CASES)}-{started.strftime('%Y%m%dT%H%M%SZ')}"
    path = _write_summary(summary, stem, out_dir)

    for s in summaries:
        cost = f"cost_usd={s['cost_usd']}"
        if s["unpriced_calls"]:
            cost = f"cost_usd subtotal={s['cost_usd']} ({s['unpriced_calls']} unpriced)"
        counts = ", ".join(f"{k} x{v}" for k, v in s["decisions"].items()) or "no decisions"
        print(f"{s['case_id']}: {counts} | {s['decided']}/{s['runs_required']} decided | "
              f"agreed={s['agreed']} matches_label={s['matches_label']} "
              f"field_coverage={s['field_coverage']} {cost} | "
              f"{'PASS' if s['passed'] else 'FAIL'}")
        for m in s["misses"]:
            print(f"  miss run {m['index']}: {m['reason']}")
    if blocked:
        print("stopped: the daily spend cap blocked a call; no further calls were made")
    for p in run_paths:
        print(f"  run: {p}")
    print(f"summary: {_show(path)}")
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
