"""Read-only HTTP API over the Postgres store. Every database endpoint is a GET.

The one POST, `/intake`, exists only when CDH_LOCAL_INTAKE=1: it runs a live decision
on a pasted synthetic case and saves it under var/intake/, never to the database.

Case responses never include the eval answer key (`label`). Error responses never
include the database URL or a driver message.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterator
from datetime import date, datetime, timezone
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend import db, intake
from backend.decision import MAX_PROSE_CHARS, decide_case
from backend.decision_context import (DATA, case_fields, load_codes, load_policy,
                                     policy_in_effect)
from backend.facts import is_empty_value, render_facts
from backend.env import PROJECT_ROOT, load_env
from backend.llm import call_model
from backend.responsibility import responsibility
from backend.review import (build_review, case_deadline, documentation_question,
                            find_criterion, recheck)

app = FastAPI(title="Claim Denial Helper API")

BIGINT_MAX = 2**63 - 1
RUN_SUMMARY_KEYS = ("id", "case_id", "ts", "decision_outcome", "action", "criterion_id",
                    "review_outcome", "response_model", "effort", "cost_usd")
RUN_DETAIL_KEYS = RUN_SUMMARY_KEYS + ("source_file", "prompt_sha256", "doc")
DECISION_KEYS = ("case_id", "outcome", "action", "criterion_id", "field_ids", "prose", "reason")
TEXT_DECISION_KEYS = ("action", "criterion_id", "prose")


class DatabaseUnavailable(Exception):
    """db.connect failed; its message is not passed on."""


def get_conn() -> Iterator[psycopg.Connection]:
    try:
        conn = db.connect()
    except RuntimeError:
        raise DatabaseUnavailable from None
    try:
        yield conn
    finally:
        conn.close()


@app.exception_handler(DatabaseUnavailable)
def _unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Database unavailable."})


@app.exception_handler(psycopg.Error)
def _database_error(request, exc):
    return JSONResponse(status_code=500, content={"detail": "Database error."})


def _public_case(doc: dict) -> dict:
    """The one place the answer key is removed. Field-level `label`s stay."""
    return {k: v for k, v in doc.items() if k != "label"}


def run_review(doc: dict, case: dict | None, policy: list[dict],
               codes: dict | None) -> tuple[dict | None, str | None]:
    """The review stored in a saved run, else one rebuilt by code from its decision.

    Runs saved before review existed have no `review`; the rebuild is a view and is
    never written back. A stored review's code-written parts (deadline, documentation
    question) are recomputed from the case. `policy` is the chunks in effect on the
    case's date of service: a cited policy criterion must be among them, so the facts,
    the prose check and the evidence all use the same applicable text. `codes` is the code
    table from the database, which `code_rule` also reads. Returns (None, None)
    when no review can be produced.
    """
    if isinstance(doc.get("review"), dict):
        return _current_code_text(doc["review"], case, policy, codes), "stored"
    if case is None or any(k not in doc for k in DECISION_KEYS):
        return None, None
    # A run file is imported as is, so its text fields can hold any JSON type.
    if any(not (doc[k] is None or isinstance(doc[k], str)) for k in TEXT_DECISION_KEYS):
        return None, None
    # F-39, F-40: the same trimmed prose and length cap as a fresh decision, so a
    # hand-made run file cannot make the prose check slow on every request.
    prose = doc["prose"].strip() if doc["prose"] is not None else None
    if prose is not None and len(prose) > MAX_PROSE_CHARS:
        return None, None
    decision = {k: doc[k] for k in DECISION_KEYS} | {"prose": prose, "call": doc.get("call")}
    try:
        return build_review(decision, case, policy=policy, codes=codes or {}), "rebuilt"
    except (KeyError, ValueError, TypeError):
        return None, None


def _current_code_text(review: dict, case: dict | None, policy: list[dict],
                       codes: dict | None) -> dict:
    """A stored review with its code-written parts recomputed from the case: the
    deadline, a documentation question with its prose check, and the facts for cited
    fields whose documented value is empty. None is written by the model, so a rule
    fixed since the run was saved shows on old runs too. Other facts, prose, outcome and
    status are returned as saved; nothing is written back. A part that cannot be
    recomputed, a question or fact whose check would fail, and the facts, question and
    check of a review whose saved check failed, or of a fact on a review that is not a
    draft, all stay as saved."""
    if case is None:
        return review
    out = dict(review)
    try:
        out["deadline"] = case_deadline(case)
    except (KeyError, ValueError, TypeError, AttributeError):
        pass
    # A review whose saved check failed (such as a rejected edit, status "blocked")
    # keeps its question and its failed check with the mismatches, as saved.
    saved_check = review.get("check")
    check_passed = isinstance(saved_check, dict) and saved_check.get("passed") is True
    if check_passed and review.get("status") == "draft":
        try:
            facts = _empty_value_facts(review, case)
            if facts is not None:
                criterion = find_criterion(review["criterion_id"], policy, codes or {})
                result = recheck({**out, "facts": facts, "question": out.get("question")},
                                 case, criterion)
                if result["passed"]:
                    out.update(facts=facts, check=result)
        except (KeyError, ValueError, TypeError, AttributeError):
            pass
    if (review.get("outcome") == "documentation_question" and check_passed
            and review.get("status") != "blocked"):
        try:
            criterion = find_criterion(review["criterion_id"], policy, codes or {})
            question = documentation_question(case, criterion, review["field_ids"],
                                              codes or {})
            result = recheck({**out, "question": question}, case, criterion)
        except (KeyError, ValueError, TypeError, AttributeError):
            return out
        if result["passed"]:
            out.update(question=question, check=result)
    return out


def _empty_value_facts(review: dict, case: dict) -> list | None:
    """The saved facts with each fact for a cited field whose documented value is empty
    rendered again ("none listed"); every other fact as saved. None when nothing changes.
    Only these are rendered again: a fact for a dict value would come back with the
    database's key order, not the saved one."""
    facts, cited = review.get("facts"), review.get("field_ids")
    if not isinstance(facts, list) or not isinstance(cited, list):
        return None
    fields = case_fields(case)
    out, changed = [], False
    for saved in facts:
        fact = saved
        ref = saved.get("ref") if isinstance(saved, dict) else None
        field = fields.get(ref) if isinstance(ref, str) and ref in cited else None
        if field and field.get("documented") and is_empty_value(field.get("value")):
            fact = next(f for f in render_facts(case, None, [ref]) if f["ref"] == ref)
            changed = changed or fact != saved
        out.append(fact)
    return out if changed else None


def _policy_for(conn, case: dict | None) -> list[dict]:
    """Policy chunks in effect on the case's documented date of service, else none."""
    field = ((case or {}).get("claim") or {}).get("claim.date_of_service") or {}
    if not field.get("documented") or not isinstance(field.get("value"), str):
        return []
    try:
        dos = date.fromisoformat(field["value"])
    except ValueError:
        return []
    return db.policy_in_effect(conn, dos)


def code_rule(criterion_id: str | None, codes: dict | None) -> dict | None:
    """The CARC/RARC entry a code-rule criterion id points at, else None."""
    if criterion_id is None or not codes:
        return None
    for kind in ("carc", "rarc"):
        for code, info in (codes.get(kind) or {}).items():
            if info.get("criterion_id") == criterion_id:
                return {"criterion_id": criterion_id, "code_type": kind.upper(), "code": code,
                        "paraphrase": info.get("paraphrase")}
    return None


def _run(row: dict, keys: tuple[str, ...]) -> dict:
    out = {k: row[k] for k in keys}
    out["ts"] = row["ts"].astimezone(timezone.utc).isoformat()
    out["cost_usd"] = float(row["cost_usd"]) if row["cost_usd"] is not None else None
    return out


@app.get("/cases")
def list_cases(split: Literal["dev", "heldout"] | None = None, conn=Depends(get_conn)):
    return [{"case_id": c["case_id"], "split": c["split"], "title": c.get("title")}
            for c in db.list_cases(conn, split)]


@app.get("/cases/{case_id}")
def get_case(case_id: str, conn=Depends(get_conn)):
    case = db.get_case(conn, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    payer_rule = db.get_payer_rule(conn, case["payer_id"])
    codes = db.get_code_table(conn)
    if payer_rule is None or codes is None:
        # A partly loaded database; same fixed message as any other database error.
        raise HTTPException(status_code=500, detail="Database error.")
    view = responsibility(case, payer_rule, codes)
    return {"case": _public_case(case), "responsibility": view}


@app.get("/policy")
def policy(date_of_service: date, conn=Depends(get_conn)):
    return db.policy_in_effect(conn, date_of_service)


@app.get("/runs")
def list_runs(case_id: str | None = None, conn=Depends(get_conn)):
    return [_run(r, RUN_SUMMARY_KEYS) for r in db.list_runs(conn, case_id)]


@app.get("/runs/{run_id}")
def get_run(run_id: int = Path(ge=1, le=BIGINT_MAX), conn=Depends(get_conn)):
    row = db.get_run(conn, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    out = _run(row, RUN_DETAIL_KEYS)
    case = db.get_case(conn, row["case_id"])
    codes = db.get_code_table(conn)
    out["review"], out["review_source"] = run_review(row["doc"], case, _policy_for(conn, case),
                                                     codes)
    out["code_rule"] = code_rule(row["criterion_id"], codes)
    return out


# ---- Local intake (CDH_LOCAL_INTAKE=1 only) ----

INTAKE_FLAG = "CDH_LOCAL_INTAKE"
INTAKE_EFFORT = "high"
INTAKE_RUN_KEYS = ("case_id", "outcome", "action", "criterion_id", "field_ids", "prose",
                   "reason", "review", "effort", "response_model", "cost_usd", "ts")
PAYER_PATH = DATA / "payer" / "original_medicare.json"
# Module attributes so tests can swap in a fake call and a temporary folder.
intake_call = call_model
intake_dir = intake.INTAKE_DIR
_log = logging.getLogger(__name__)


class IntakeRequest(BaseModel):
    case_json: str


def _intake_enabled() -> None:
    """Runs before the body is read, so a closed intake answers like an unknown route."""
    load_env()  # .env may set the flag, the key and the cap; shell variables win
    if os.environ.get(INTAKE_FLAG) != "1":
        raise HTTPException(status_code=404, detail="Not Found")


def _file_policy(case: dict) -> list[dict]:
    field = case["claim"]["claim.date_of_service"]
    if not field.get("documented"):
        return []
    return policy_in_effect(load_policy(), date.fromisoformat(field["value"]))


def _shown_path(path) -> str:
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


@app.post("/intake", dependencies=[Depends(_intake_enabled)])
def post_intake(body: IntakeRequest):
    try:
        case = intake.parse_case(body.case_json)
    except intake.IntakeError as e:
        return JSONResponse(status_code=422,
                            content={"detail": "Invalid case.", "errors": e.errors})
    try:
        now = datetime.now(timezone.utc)
        result = decide_case(case, effort=INTAKE_EFFORT, call=intake_call, now=now)
        policy, codes = _file_policy(case), load_codes()
        try:
            review = build_review(result, case, policy=policy, codes=codes)
        except intake.VALUE_ERRORS:
            review = None  # the paid decision is still saved and shown
        path = intake.save_intake_run(case, result, review, INTAKE_EFFORT, now, intake_dir)
        saved = json.loads(path.read_text(encoding="utf-8"))
        payer_rule = json.loads(PAYER_PATH.read_text(encoding="utf-8"))
        cited = result["criterion_id"]
        return {"run": {k: saved[k] for k in INTAKE_RUN_KEYS},
                "case": case,
                "responsibility": responsibility(case, payer_rule, codes),
                "criterion": next((c for c in policy if c["criterion_id"] == cited), None),
                "code_rule": code_rule(cited, codes),
                "saved": _shown_path(path)}
    except Exception:
        _log.exception("local intake failed")
        return JSONResponse(status_code=500, content={"detail": "Intake failed."})
