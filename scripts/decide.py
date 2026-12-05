"""Run the decision call on one dev case, print it, and save the run to var/runs/.

Costs real money when the daily cap allows a live call. Run only with approval:
    .venv/Scripts/python scripts/decide.py DEV-A [--effort high]
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.decision import PROMPT_PATH, decide  # noqa: E402
from backend.env import load_env  # noqa: E402
from backend.llm import EFFORTS  # noqa: E402

RUNS_DIR = ROOT / "var" / "runs"


def save_run(result: dict, effort: str, now: datetime) -> Path:
    call = result["call"] or {}
    run = {**result,
           "prompt_sha256": hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest(),
           "effort": effort, "response_model": call.get("response_model"),
           "cost_usd": call.get("cost_usd"), "ts": now.isoformat()}
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = RUNS_DIR / f"{result['case_id']}-{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("case_id")
    parser.add_argument("--effort", default="high", choices=EFFORTS)
    args = parser.parse_args()
    load_env()
    now = datetime.now(timezone.utc)
    try:
        result = decide(args.case_id, effort=args.effort, now=now)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    path = save_run(result, args.effort, now)
    for key in ("outcome", "action", "criterion_id", "field_ids", "prose", "reason"):
        print(f"{key}: {result[key]}")
    print(f"cost_usd: {(result['call'] or {}).get('cost_usd')}")
    print(f"saved: {path.relative_to(ROOT)}")
    return 0 if result["outcome"] == "decided" else 1


if __name__ == "__main__":
    raise SystemExit(main())
