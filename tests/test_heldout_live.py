"""The held-out eval, live. Skipped unless asked for; it runs once and costs money:
    .venv/Scripts/python -m pytest tests/test_heldout_live.py --run-heldout-eval -s
"""

from datetime import datetime, timezone

import pytest

from backend.env import load_env
from backend.heldout_eval import run_eval
from backend.llm import call_model


def test_heldout_eval(request):
    if not request.config.getoption("--run-heldout-eval"):
        pytest.skip("live held-out eval; pass --run-heldout-eval to run it (costs money)")
    load_env()
    out = run_eval(call=call_model, now_fn=lambda: datetime.now(timezone.utc))
    for path in out.get("run_paths", []):
        print(f"run: {path}")
    assert "refused" not in out, "\n".join(out.get("refused", []))
    assert "stopped" not in out, f"stopped partway: {out.get('stopped')}"
    print(f"Expected action chosen: {out['action_ok']} of {out['total']}")
    print(f"Expected evidence cited: {out['evidence_ok']} of {out['total']}")
    print(f"results: {out['results_path']}")
    assert out["results_path"].exists()
