"""Run held-out cases several times each and show whether each case's decisions agree.

Costs real money: one live model call per run (about $0.04 each at effort high).
From the repo root:

    .venv/Scripts/python scripts/repeat_heldout.py HO-03
    .venv/Scripts/python scripts/repeat_heldout.py HO-03 HO-14 --runs 3

Reads ANTHROPIC_API_KEY and CDH_DAILY_SPEND_CAP_USD from .env like the other scripts.
Every run is saved to var/repeat-heldout/ so you can read the model's reasoning
afterwards. Not var/runs/: scripts/load_db.py imports that folder into the database.
"""

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.decision import decide  # noqa: E402
from backend.decision_context import load_case  # noqa: E402
from backend.env import load_env  # noqa: E402
from backend.llm import EFFORTS, call_model  # noqa: E402
from backend.repeatability import summarize  # noqa: E402
from scripts.decide import save_run  # noqa: E402

SPLIT = "heldout"
RUNS_DIR = ROOT / "var" / "repeat-heldout"


def _show(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def run_case(case_id, label, n_runs, effort, call, runs_dir=RUNS_DIR) -> bool:
    """Run one case n_runs times and print each decision and the summary.
    Returns False when the spend cap blocked a call."""
    runs, blocked = [], False
    for i in range(n_runs):
        now = datetime.now(timezone.utc)
        result = decide(case_id, effort=effort, call=call, now=now, split=SPLIT)
        path = save_run(result, effort, now, runs_dir=runs_dir, split=SPLIT)
        runs.append(result)
        got = (f"{result['action']} / {result['criterion_id']}"
               if result["outcome"] == "decided" else f"no decision ({result['reason']})")
        cited = ", ".join(result.get("field_ids") or []) or "-"
        print(f"run {i + 1}: {got} | cited: {cited}")
        print(f"        saved: {_show(path)}")
        if (result["call"] or {}).get("outcome") == "blocked_by_cap":
            blocked = True
            break

    s = summarize(case_id, runs, label, runs_required=n_runs)
    print(f"answer key: {s['expected']} | must cite: {', '.join(label['expected_field_ids'])}")
    for decision, count in s["decisions"].items():
        print(f"  {decision}: {count} of {len(runs)}")
    print(f"all runs agree: {s['agreed']} | match the key: {s['matches_label']} | "
          f"cited every expected field: {s['field_coverage']} of {s['decided']}")
    print(f"cost: ${s['cost_usd']}")
    return not blocked


def main(argv=None, *, call=call_model, runs_dir=RUNS_DIR) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("case_ids", nargs="+", help="held-out case ids, like HO-03 HO-14")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--effort", default="high", choices=EFFORTS)
    args = parser.parse_args(argv)

    labels = {c: load_case(c, split=SPLIT)["label"] for c in args.case_ids}
    load_env()
    for case_id in args.case_ids:
        print(f"== {case_id}")
        if not run_case(case_id, labels[case_id], args.runs, args.effort, call, runs_dir):
            print("stopped: the daily spend cap blocked a call")
            return 1
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
