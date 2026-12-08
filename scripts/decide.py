"""Run the decision call on one dev case, print it, and save the run to var/runs/.

Costs real money when the daily cap allows a live call. Run only with approval:
    .venv/Scripts/python scripts/decide.py DEV-A [--effort high]
"""

import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.decision import PROMPT_PATH, decide  # noqa: E402
from backend.decision_context import load_case  # noqa: E402
from backend.env import load_env  # noqa: E402
from backend.llm import EFFORTS  # noqa: E402
from backend.review import build_review  # noqa: E402

RUNS_DIR = ROOT / "var" / "runs"


def save_run(result: dict, effort: str, now: datetime, runs_dir: Path = RUNS_DIR,
             split: str = "dev") -> Path:
    call = result["call"] or {}
    run = {**result,
           "review": build_review(result, load_case(result["case_id"], split=split)),
           "prompt_sha256": hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest(),
           "effort": effort, "response_model": call.get("response_model"),
           "cost_usd": call.get("cost_usd"), "ts": now.isoformat()}
    runs_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(run, indent=2, default=date.isoformat) + "\n"
    stem = f"{result['case_id']}-{now.strftime('%Y%m%dT%H%M%SZ')}"
    n = 1
    while True:
        path = runs_dir / (f"{stem}.json" if n == 1 else f"{stem}-{n}.json")
        try:
            # "x" never replaces a saved run; same-second runs get -2, -3, ...
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
            return path
        except FileExistsError:
            n += 1


def print_review(review: dict) -> None:
    print(f"review: {review['outcome']}")
    for fact in review["facts"]:
        print(f"  fact: {fact['text']}")
    if review["question"]:
        print(f"  question: {review['question']}")
    for m in (review["check"] or {}).get("mismatches", []):
        print(f"  mismatch in {m['where']} ({m['kind']}): {m['text']}")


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
    print_review(json.loads(path.read_text(encoding="utf-8"))["review"])
    print(f"cost_usd: {(result['call'] or {}).get('cost_usd')}")
    print(f"saved: {path.relative_to(ROOT)}")
    return 0 if result["outcome"] == "decided" else 1


if __name__ == "__main__":
    raise SystemExit(main())
