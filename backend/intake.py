"""Local free-text intake: a pasted case JSON, checked by code, decided once, saved
under var/intake/. Never written to the database, so the replay export never sees it.

Only reachable when CDH_LOCAL_INTAKE=1 (see backend/api.py and app/intake/).
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

from backend.decision import prompt_sha256
from backend.decision_context import CASE_DIRS, build_context, load_codes, load_policy
from backend.env import PROJECT_ROOT
from backend.review import case_deadline

INTAKE_DIR = PROJECT_ROOT / "var" / "intake"
MAX_CASE_CHARS = 200_000
_CASE_ID = re.compile(r"[A-Za-z0-9-]{1,40}")
_SECTIONS = ("claim", "remit", "record")
_FIELD_KEYS = {"label", "documented", "value", "source"}
# Field values the code reads (dates, lists) can still have the wrong shape after the
# structural checks; these are the errors such a value raises in build_context.
VALUE_ERRORS = (ValueError, TypeError, KeyError, AttributeError)


class IntakeError(Exception):
    def __init__(self, errors: list[dict]):
        super().__init__(f"{len(errors)} problem(s) in the pasted case")
        self.errors = errors


def _err(path: str, message: str) -> dict:
    return {"path": path, "message": message}


def _seeded_cases() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for split, folder in CASE_DIRS.items():
        out[split] = [json.loads(p.read_text(encoding="utf-8"))
                      for p in sorted(folder.glob("*.json"))]
    return out


def _field_errors(section: str, fields) -> list[dict]:
    if not isinstance(fields, dict):
        return [_err(section, "must be an object of field id -> field")]
    errors = []
    for fid, f in fields.items():
        path = f"{section}.{fid}" if fid else f"{section}.<empty>"
        if not fid:
            errors.append(_err(path, "field id must not be empty"))
            continue
        if not isinstance(f, dict):
            errors.append(_err(path, "must be an object with label, documented and value"))
            continue
        extra = sorted(set(f) - _FIELD_KEYS)
        if extra:
            errors.append(_err(path, f"unknown keys: {', '.join(extra)}"))
        if not isinstance(f.get("label"), str):
            errors.append(_err(f"{path}.label", "must be a string"))
        if not isinstance(f.get("documented"), bool):
            errors.append(_err(f"{path}.documented", "must be true or false"))
        if "value" not in f:
            errors.append(_err(f"{path}.value", "is required (use null when not documented)"))
        src = f.get("source")
        if src is not None:
            if not isinstance(src, dict) or set(src) - {"document", "date"} or any(
                    not isinstance(v, str) for v in src.values()):
                errors.append(_err(f"{path}.source",
                                   "must be null or an object with string document and date"))
    return errors


def _dos_errors(claim: dict) -> list[dict]:
    f = claim.get("claim.date_of_service")
    if not isinstance(f, dict):
        return [_err("claim.claim.date_of_service", "is required")]
    if f.get("documented") is True:
        try:
            date.fromisoformat(f.get("value"))
        except (TypeError, ValueError):
            return [_err("claim.claim.date_of_service.value", "must be a date like 2026-09-01")]
    return []


def _seeded_refusals(case: dict) -> list[dict]:
    seeded = _seeded_cases()
    cid = case["case_id"]
    if any(c.get("case_id", "").lower() == cid.lower() for cs in seeded.values() for c in cs):
        return [_err("case_id", f"Case id {cid} is a seeded case; pick another id.")]
    content = {s: case[s] for s in _SECTIONS}
    if any({s: c.get(s) for s in _SECTIONS} == content for c in seeded["heldout"]):
        return [_err("case", "This is a held-out eval case; held-out cases are never re-run.")]
    return []


def parse_case(text: str) -> dict:
    """The pasted case, checked, with split "local" and no answer key; else IntakeError."""
    if len(text) > MAX_CASE_CHARS:
        raise IntakeError([_err("case", f"is longer than {MAX_CASE_CHARS:,} characters")])
    try:
        case = json.loads(text)
    except ValueError as e:
        raise IntakeError([_err("case", f"is not valid JSON (line {getattr(e, 'lineno', '?')})")])
    except RecursionError:
        # F-54: deeply nested text exhausts the parser's recursion limit.
        raise IntakeError([_err("case", "is nested too deeply to read")]) from None
    if not isinstance(case, dict):
        raise IntakeError([_err("case", "must be a JSON object")])
    errors = []
    cid = case.get("case_id")
    if not isinstance(cid, str) or not _CASE_ID.fullmatch(cid):
        errors.append(_err("case_id", "must be 1-40 letters, digits or hyphens"))
    if case.get("synthetic") is not True:
        errors.append(_err("synthetic", "must be true; paste synthetic data only"))
    if case.get("payer_id") != "original_medicare":
        errors.append(_err("payer_id", 'must be "original_medicare"'))
    for section in _SECTIONS:
        errors += _field_errors(section, case.get(section))
    if isinstance(case.get("claim"), dict):
        errors += _dos_errors(case["claim"])
    if errors:
        raise IntakeError(errors)
    errors = _seeded_refusals(case)
    if errors:
        raise IntakeError(errors)
    case = {k: v for k, v in case.items() if k != "label"} | {"split": "local"}
    try:
        # Read every value the decision context and deadline read, before any paid call.
        build_context(case, load_policy(), load_codes())
        case_deadline(case)
    except VALUE_ERRORS:
        raise IntakeError([_err("case", "a field value has the wrong type or format "
                                        "(for example a date that is not YYYY-MM-DD)")]) from None
    return case


def save_intake_run(case: dict, result: dict, review: dict | None, effort: str,
                    now: datetime, out_dir: Path | None = None) -> Path:
    """Write one new run file under var/intake/; an existing file is never replaced."""
    out_dir = out_dir or INTAKE_DIR
    call = result.get("call") or {}
    run = {**result, "review": review, "prompt_sha256": prompt_sha256(), "effort": effort,
           "response_model": call.get("response_model"), "cost_usd": call.get("cost_usd"),
           "ts": now.isoformat(), "source": "local_intake", "case": case}
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(run, indent=2, default=date.isoformat, ensure_ascii=False) + "\n"
    stem = f"{case['case_id']}-{now.strftime('%Y%m%dT%H%M%SZ')}"
    n = 1
    while True:
        path = out_dir / (f"{stem}.json" if n == 1 else f"{stem}-{n}.json")
        try:
            with path.open("x", encoding="utf-8", newline="\n") as f:
                f.write(text)
            return path
        except FileExistsError:
            n += 1
