"""Postgres storage for seed data and saved runs. Plain SQL over psycopg 3.

Functions take an open connection. The connection URL is a secret and never
appears in output or errors.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from backend.decision_context import CODES_PATH, DATA, POLICY_PATH
from backend.env import load_env

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
PAYER_DIR = DATA / "payer"
CASE_DIRS = (DATA / "cases" / "dev", DATA / "cases" / "heldout")
CODE_TABLE_NAME = "carc_rarc"
RUN_REQUIRED_KEYS = ("case_id", "ts", "outcome", "effort", "prompt_sha256")


def connect(url: str | None = None) -> psycopg.Connection:
    """Open a connection to `url`, or to DATABASE_URL from the env or .env."""
    if url is None:
        load_env()
        url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Add it to .env (see .env.example).")
    try:
        # Autocommit: each `with conn.transaction()` block commits on its own.
        return psycopg.connect(url, row_factory=dict_row, autocommit=True)
    except psycopg.OperationalError:
        # The driver's message can echo the host or user; keep it out of output.
        raise RuntimeError("Could not connect to the database in DATABASE_URL.") from None
    except psycopg.Error:
        # A URL libpq cannot parse raises ProgrammingError quoting part of it.
        raise RuntimeError("DATABASE_URL is not a valid connection string.") from None


def apply_schema(conn: psycopg.Connection) -> None:
    with conn.transaction():
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_seed(conn: psycopg.Connection, data_dir: Path = DATA) -> dict[str, int]:
    """Upsert every seed file in one transaction. Returns per-table row counts."""
    policy_path = data_dir / POLICY_PATH.relative_to(DATA)
    codes_path = data_dir / CODES_PATH.relative_to(DATA)
    case_dirs = [data_dir / d.relative_to(DATA) for d in CASE_DIRS]
    payer_dir = data_dir / PAYER_DIR.relative_to(DATA)
    with conn.transaction():
        for case_dir in case_dirs:
            for path in sorted(case_dir.glob("*.json")):
                case = _read(path)
                conn.execute(
                    "INSERT INTO cases (case_id, split, payer_id, doc) VALUES (%s, %s, %s, %s)"
                    " ON CONFLICT (case_id) DO UPDATE SET split = EXCLUDED.split,"
                    " payer_id = EXCLUDED.payer_id, doc = EXCLUDED.doc",
                    (case["case_id"], case["split"], case["payer_id"], Jsonb(case)))
        for chunk in _read(policy_path)["chunks"]:
            upsert_policy_chunk(conn, chunk)
        for path in sorted(payer_dir.glob("*.json")):
            rule = _read(path)
            conn.execute(
                "INSERT INTO payer_rules (payer_id, doc) VALUES (%s, %s)"
                " ON CONFLICT (payer_id) DO UPDATE SET doc = EXCLUDED.doc",
                (rule["payer_id"], Jsonb(rule)))
        conn.execute(
            "INSERT INTO code_tables (name, doc) VALUES (%s, %s)"
            " ON CONFLICT (name) DO UPDATE SET doc = EXCLUDED.doc",
            (CODE_TABLE_NAME, Jsonb(_read(codes_path))))
    return table_counts(conn)


def upsert_policy_chunk(conn: psycopg.Connection, chunk: dict) -> None:
    conn.execute(
        "INSERT INTO policy_chunks (criterion_id, effective_date, document_id, end_date, doc)"
        " VALUES (%s, %s, %s, %s, %s)"
        " ON CONFLICT (criterion_id, effective_date) DO UPDATE SET"
        " document_id = EXCLUDED.document_id, end_date = EXCLUDED.end_date, doc = EXCLUDED.doc",
        (chunk["criterion_id"], date.fromisoformat(chunk["effective_date"]),
         chunk["document_id"],
         date.fromisoformat(chunk["end_date"]) if chunk["end_date"] else None,
         Jsonb(chunk)))


def table_counts(conn: psycopg.Connection) -> dict[str, int]:
    tables = ("cases", "policy_chunks", "payer_rules", "code_tables", "saved_runs")
    return {t: conn.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] for t in tables}


def get_case(conn: psycopg.Connection, case_id: str) -> dict | None:
    row = conn.execute("SELECT doc FROM cases WHERE case_id = %s", (case_id,)).fetchone()
    return row["doc"] if row else None


def list_cases(conn: psycopg.Connection, split: str | None = None) -> list[dict]:
    rows = conn.execute(
        "SELECT doc FROM cases WHERE %(split)s::text IS NULL OR split = %(split)s"
        " ORDER BY case_id", {"split": split}).fetchall()
    return [r["doc"] for r in rows]


def get_payer_rule(conn: psycopg.Connection, payer_id: str) -> dict | None:
    row = conn.execute("SELECT doc FROM payer_rules WHERE payer_id = %s", (payer_id,)).fetchone()
    return row["doc"] if row else None


def get_code_table(conn: psycopg.Connection, name: str = CODE_TABLE_NAME) -> dict | None:
    row = conn.execute("SELECT doc FROM code_tables WHERE name = %s", (name,)).fetchone()
    return row["doc"] if row else None


def policy_in_effect(conn: psycopg.Connection, dos: date) -> list[dict]:
    """Chunks whose inclusive [effective_date, end_date] range covers the date of service."""
    rows = conn.execute(
        "SELECT doc FROM policy_chunks"
        " WHERE effective_date <= %(dos)s AND (end_date IS NULL OR %(dos)s <= end_date)"
        " ORDER BY criterion_id", {"dos": dos}).fetchall()
    return [r["doc"] for r in rows]


def import_runs(conn: psycopg.Connection, runs_dir: Path) -> dict:
    """Insert saved runs not already stored. Accepts runs with and without `review`.

    Returns {"inserted": n, "skipped": [(file name, reason), ...]}.
    """
    inserted, skipped = 0, []
    for path in sorted(Path(runs_dir).glob("*.json")):
        try:
            run = _read(path)
        except (json.JSONDecodeError, UnicodeDecodeError):
            skipped.append((path.name, "not valid JSON"))
            continue
        if not isinstance(run, dict):
            skipped.append((path.name, "not a JSON object"))
            continue
        missing = [k for k in RUN_REQUIRED_KEYS if run.get(k) is None]
        if missing:
            skipped.append((path.name, "missing " + ", ".join(missing)))
            continue
        review = run.get("review")
        try:
            with conn.transaction():
                cur = conn.execute(
                    "INSERT INTO saved_runs (source_file, case_id, ts, decision_outcome, action,"
                    " criterion_id, review_outcome, response_model, effort, cost_usd,"
                    " prompt_sha256, doc)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                    " ON CONFLICT (source_file) DO NOTHING",
                    (path.name, run["case_id"], run["ts"], run["outcome"], run.get("action"),
                     run.get("criterion_id"),
                     review.get("outcome") if isinstance(review, dict) else None,
                     run.get("response_model"), run["effort"], run.get("cost_usd"),
                     run["prompt_sha256"], Jsonb(run)))
        except (psycopg.DataError, psycopg.errors.DatatypeMismatch):
            # A value in the wrong format, or of the wrong JSON type (a number for ts).
            skipped.append((path.name, "a value has the wrong type or format"))
            continue
        except psycopg.ProgrammingError as e:
            # No SQLSTATE: psycopg could not send a value (an object for effort).
            # With one (a missing table, say), it is not about this file: raise.
            if e.sqlstate is not None:
                raise
            skipped.append((path.name, "a value has the wrong type or format"))
            continue
        inserted += cur.rowcount
    return {"inserted": inserted, "skipped": skipped}


# The list leaves out `doc` (prose and call metadata); one run's detail includes it.
_RUN_LIST_COLUMNS = ("id, source_file, case_id, ts, decision_outcome, action, criterion_id,"
                     " review_outcome, response_model, effort, cost_usd, prompt_sha256")
_RUN_COLUMNS = _RUN_LIST_COLUMNS + ", doc"


def list_runs(conn: psycopg.Connection, case_id: str | None = None) -> list[dict]:
    return conn.execute(
        f"SELECT {_RUN_LIST_COLUMNS} FROM saved_runs"
        " WHERE %(case_id)s::text IS NULL OR case_id = %(case_id)s"
        " ORDER BY ts DESC, id DESC", {"case_id": case_id}).fetchall()


def get_run(conn: psycopg.Connection, run_id: int) -> dict | None:
    return conn.execute(
        f"SELECT {_RUN_COLUMNS} FROM saved_runs WHERE id = %s", (run_id,)).fetchone()
