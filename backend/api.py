"""Read-only HTTP API over the Postgres store. Every endpoint is a GET.

Case responses never include the eval answer key (`label`). Error responses never
include the database URL or a driver message.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timezone
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Path
from fastapi.responses import JSONResponse

from backend import db
from backend.responsibility import responsibility

app = FastAPI(title="Claim Denial Helper API")

BIGINT_MAX = 2**63 - 1
RUN_SUMMARY_KEYS = ("id", "case_id", "ts", "decision_outcome", "action", "criterion_id",
                    "review_outcome", "response_model", "effort", "cost_usd")
RUN_DETAIL_KEYS = RUN_SUMMARY_KEYS + ("source_file", "prompt_sha256", "doc")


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
    return _run(row, RUN_DETAIL_KEYS)
