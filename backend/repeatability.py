"""Do repeated decision runs of one dev case agree, and on the labeled answer?"""

from __future__ import annotations

from collections import Counter

RUNS_REQUIRED = 5


def decision_key(action: str | None, criterion_id: str | None) -> str:
    """The decision is the action plus the criterion it rests on; field ids do not gate."""
    return f"{action} / {criterion_id or 'none'}"


def summarize(case_id: str, runs: list[dict], label: dict,
              runs_required: int = RUNS_REQUIRED) -> dict:
    decided = [r for r in runs if r["outcome"] == "decided"]
    decisions = Counter(decision_key(r["action"], r["criterion_id"]) for r in decided)
    expected = decision_key(label["expected_action"], label["expected_criterion_id"])
    agreed = len(runs) == runs_required and len(decided) == len(runs) and len(decisions) == 1
    matches_label = agreed and next(iter(decisions)) == expected
    wanted = set(label["expected_field_ids"])
    calls = [r.get("call") or {} for r in runs]
    # A call the API answered but that has no price makes the cost total a subtotal.
    unpriced = sum(1 for c in calls if c.get("response_model") and c.get("cost_usd") is None)
    return {
        "case_id": case_id,
        "runs_required": runs_required,
        "runs": len(runs),
        "decided": len(decided),
        "decisions": dict(decisions),
        "agreed": agreed,
        "expected": expected,
        "matches_label": matches_label,
        "field_coverage": sum(wanted <= set(r["field_ids"]) for r in decided),
        "misses": [{"index": i, "reason": r["reason"]}
                   for i, r in enumerate(runs) if r["outcome"] != "decided"],
        "cost_usd": round(sum(c["cost_usd"] for c in calls if c.get("cost_usd") is not None), 6),
        "unpriced_calls": unpriced,
        "passed": agreed and matches_label,
    }
