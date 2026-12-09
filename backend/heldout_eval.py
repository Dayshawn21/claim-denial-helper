"""The held-out eval: run the decision call once on each held-out case, score it
against the case's label, and write the markdown results table."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Callable

from backend import call_log
from backend.decision import MAX_TOKENS, PROMPT_PATH, decide, decision_request, policy_gap
from backend.decision_context import CASE_DIRS, build_context, load_case, load_codes, load_policy
from backend.env import PROJECT_ROOT
from backend.llm import MODEL, _request_bytes
from backend.pricing import max_call_cost
from backend.repeatability import decision_key
from scripts.decide import RUNS_DIR, save_run

# The 13 labeled held-out cases committed with Feature 1; the eval is scored out of all 13.
HELDOUT_IDS = tuple(f"HO-{n:02d}" for n in range(1, 14))
EFFORT = "high"
RESULTS_PATH = PROJECT_ROOT / "eval" / "heldout-results.md"
# Created before the first request, so a restart or a second launch cannot call again.
MARKER_PATH = PROJECT_ROOT / "var" / "heldout-eval.started"
REPEAT_DIR = PROJECT_ROOT / "var" / "repeatability"
CAP_BLOCKED = "blocked_by_cap"


def score(run: dict, label: dict) -> dict:
    """Action and evidence are scored apart. Evidence is the expected criterion (null
    included) plus every expected field among those cited; extra fields are allowed."""
    decided = run["outcome"] == "decided"
    cited = set(run["field_ids"] or []) if decided else set()
    return {
        "action_ok": decided and run["action"] == label["expected_action"],
        "evidence_ok": decided and run["criterion_id"] == label["expected_criterion_id"]
        and set(label["expected_field_ids"]) <= cited,
    }


def _one_line(text: str) -> str:
    return " ".join(str(text).split())


def miss_line(case_id: str, run: dict, label: dict) -> str:
    expected = decision_key(label["expected_action"], label["expected_criterion_id"])
    marks = score(run, label)
    missed = [k for k, ok in (("action", marks["action_ok"]), ("evidence", marks["evidence_ok"]))
              if not ok]
    if run["outcome"] != "decided":
        parts = [f"expected {expected}, got no decision ({_one_line(run['reason'])})"]
    else:
        parts = [f"expected {expected}, got {decision_key(run['action'], run['criterion_id'])}"]
        absent = [f for f in label["expected_field_ids"] if f not in run["field_ids"]]
        if absent:
            parts.append("did not cite " + ", ".join(absent))
    return (f"{case_id} (missed {' and '.join(missed)}): " + "; ".join(parts)
            + f". Label note: {_one_line(label['note'])}")


def _cell(value) -> str:
    text = "-" if value is None else _one_line(value)
    return text.replace("|", "\\|")


def _yes(ok: bool) -> str:
    return "yes" if ok else "no"


def render_markdown(results: list[dict], meta: dict) -> str:
    """`results` holds {case_id, run, label} per case, in order."""
    total = len(results)
    scored = [(r, score(r["run"], r["label"])) for r in results]
    lines = [
        "# Held-out eval results", "",
        f"Run once on {meta['date']} (UTC) over {total} held-out cases. "
        f"Model: {meta['models']}. Effort: {meta['effort']}. "
        f"Decision prompt sha256: `{meta['prompt_sha256']}`. Cost: ${meta['cost_usd']:.4f}"
        + (f" plus {meta['unpriced']} unpriced call(s)" if meta["unpriced"] else "") + ".", "",
        "| Case | Expected action | Chosen action | Action | Expected criterion "
        "| Cited criterion | Evidence |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r, marks in scored:
        run, label = r["run"], r["label"]
        decided = run["outcome"] == "decided"
        lines.append("| " + " | ".join([
            _cell(r["case_id"]), _cell(label["expected_action"]),
            _cell(run["action"] if decided else "no decision"), _yes(marks["action_ok"]),
            _cell(label["expected_criterion_id"]),
            _cell(run["criterion_id"] if decided else "no decision"),
            _yes(marks["evidence_ok"])]) + " |")
    misses = [miss_line(r["case_id"], r["run"], r["label"]) for r, marks in scored
              if not (marks["action_ok"] and marks["evidence_ok"])]
    lines += ["",
              f"- Expected action chosen: {sum(m['action_ok'] for _, m in scored)} of {total}",
              f"- Expected evidence cited: {sum(m['evidence_ok'] for _, m in scored)} of {total}",
              "", "## Misses", ""]
    lines += [f"- {m}" for m in misses] or ["None."]
    return "\n".join(lines) + "\n"


def prompt_sha256() -> str:
    return hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest()


def _repeatability_passed(repeat_dir: Path, sha: str) -> bool:
    for path in sorted(repeat_dir.glob("*.json")):
        try:
            s = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (isinstance(s, dict) and s.get("passed") is True
                and s.get("prompt_sha256") == sha and s.get("effort") == EFFORT):
            return True
    return False


def case_set_problem(case_dir: Path = CASE_DIRS["heldout"]) -> str | None:
    found = {p.stem for p in case_dir.glob("HO-*.json")}
    missing = sorted(set(HELDOUT_IDS) - found)
    unexpected = sorted(found - set(HELDOUT_IDS))
    if not missing and not unexpected:
        return None
    named = []
    if missing:
        named.append(f"missing {', '.join(missing)}")
    if unexpected:
        named.append(f"unexpected {', '.join(unexpected)}")
    return (f"The held-out cases must be exactly {HELDOUT_IDS[0]} to {HELDOUT_IDS[-1]}: "
            + "; ".join(named) + ".")


def worst_case_bytes(case_ids=HELDOUT_IDS) -> list[int]:
    """Request bytes of each case that would make a call (a policy gap makes none)."""
    out, policy, codes = [], load_policy(), load_codes()
    for case_id in case_ids:
        ctx = build_context(load_case(case_id, split="heldout"), policy, codes)
        if policy_gap(ctx) is None:
            req = decision_request(ctx)
            out.append(_request_bytes(req["system"], req["messages"], req["output_format"]))
    return out


def _cap_problem(now: datetime, log_path: Path | None) -> str | None:
    sizes = worst_case_bytes()
    # Price is linear in bytes and tokens, so one check over the totals is the sum
    # of the per-call worst cases llm.py reserves.
    reason = call_log.check_cap(now, MODEL, MAX_TOKENS * len(sizes), log_path,
                                input_bytes=sum(sizes))
    if reason is None:
        return None
    worst = max_call_cost(MODEL, sum(sizes), MAX_TOKENS * len(sizes)) or 0.0
    try:
        need = math.ceil((call_log.spent_today(now, log_path) + worst) * 100) / 100
        hint = f" A run that cannot be cut short needs a cap of at least ${need:.2f} today."
    except call_log.UnreadableLog:
        hint = ""
    return (f"The {len(sizes)} held-out calls together could cost up to ${worst:.4f}: "
            f"{reason}{hint}")


def preflight(*, now: datetime, runs_dir: Path = RUNS_DIR, results_path: Path = RESULTS_PATH,
              repeat_dir: Path = REPEAT_DIR, log_path: Path | None = None,
              marker_path: Path = MARKER_PATH,
              case_dir: Path = CASE_DIRS["heldout"]) -> list[str]:
    """Reasons the eval may not start. Checked before any model call."""
    problems = []
    if marker_path.exists():
        problems.append(f"{marker_path.name} shows the held-out eval already started; it runs "
                        "once. What to do with a partial run is the user's decision.")
    if results_path.exists():
        problems.append(f"{results_path.name} already exists; the held-out eval runs once.")
    saved = sorted(p.name for p in runs_dir.glob("HO-*.json"))
    if saved:
        problems.append(f"Saved held-out runs already exist ({', '.join(saved)}); "
                        "the held-out eval runs once.")
    if not _repeatability_passed(repeat_dir, prompt_sha256()):
        problems.append("No passed repeatability check matches the current decision prompt "
                        f"and effort {EFFORT}; run scripts/repeat.py first.")
    cases = case_set_problem(case_dir)
    if cases:
        return problems + [cases]
    cap = _cap_problem(now, log_path)
    if cap:
        problems.append(cap)
    return problems


def claim_start(marker_path: Path, started: datetime) -> bool:
    """Atomically mark the eval as started; False when another start got there first."""
    marker_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with marker_path.open("x", encoding="utf-8") as f:
            f.write(started.isoformat() + "\n")
    except FileExistsError:
        return False
    return True


def _meta(runs: list[dict], started: datetime) -> dict:
    calls = [r["call"] or {} for r in runs]
    models = sorted({c["response_model"] for c in calls if c.get("response_model")})
    return {"date": started.date().isoformat(), "models": ", ".join(models) or "none answered",
            "effort": EFFORT, "prompt_sha256": prompt_sha256(),
            "cost_usd": sum(c["cost_usd"] for c in calls if c.get("cost_usd") is not None),
            "unpriced": sum(1 for c in calls
                            if c.get("response_model") and c.get("cost_usd") is None)}


def run_eval(*, call: Callable, now_fn: Callable[[], datetime], runs_dir: Path = RUNS_DIR,
             results_path: Path = RESULTS_PATH, repeat_dir: Path = REPEAT_DIR,
             log_path: Path | None = None, marker_path: Path = MARKER_PATH,
             case_dir: Path = CASE_DIRS["heldout"]) -> dict:
    started = now_fn()
    problems = preflight(now=started, runs_dir=runs_dir, results_path=results_path,
                         repeat_dir=repeat_dir, log_path=log_path, marker_path=marker_path,
                         case_dir=case_dir)
    if problems:
        return {"refused": problems}
    if not claim_start(marker_path, started):
        return {"refused": [f"{marker_path.name} was created by another start; the held-out "
                            "eval runs once."]}
    # Every call checks and records spend in the log preflight priced the run against.
    call = partial(call, log_path=log_path)
    results, run_paths = [], []
    for case_id in HELDOUT_IDS:
        now = now_fn()
        run = decide(case_id, effort=EFFORT, call=call, now=now, split="heldout")
        run_paths.append(save_run(run, EFFORT, now, runs_dir=runs_dir, split="heldout"))
        if (run["call"] or {}).get("outcome") == CAP_BLOCKED:
            return {"stopped": run["reason"], "run_paths": run_paths}
        results.append({"case_id": case_id, "run": run,
                        "label": load_case(case_id, split="heldout")["label"]})
    text = render_markdown(results, _meta([r["run"] for r in results], started))
    results_path.parent.mkdir(parents=True, exist_ok=True)
    with results_path.open("x", encoding="utf-8") as f:
        f.write(text)
    marks = [score(r["run"], r["label"]) for r in results]
    return {"results_path": results_path, "run_paths": run_paths, "total": len(results),
            "action_ok": sum(m["action_ok"] for m in marks),
            "evidence_ok": sum(m["evidence_ok"] for m in marks)}
