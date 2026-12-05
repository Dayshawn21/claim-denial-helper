"""Load the seed data and saved runs into the Postgres database in DATABASE_URL.

Writes to that database; makes no model calls. Safe to run again: seed rows are
upserted and runs already stored are left alone.
    .venv/Scripts/python scripts/load_db.py [--runs-dir PATH]
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import psycopg  # noqa: E402

from backend import db  # noqa: E402

RUNS_DIR = ROOT / "var" / "runs"


def main(argv: list[str] | None = None, url: str | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs-dir", type=Path,
                        help="folder of saved run JSON files (default: var/runs)")
    args = parser.parse_args(argv)
    # A folder given by hand must exist, so a typo is not mistaken for "nothing new".
    # The default may be missing: a checkout with no saved runs yet.
    if args.runs_dir is not None and not args.runs_dir.is_dir():
        print(f"Load failed: runs folder not found: {args.runs_dir}", file=sys.stderr)
        return 1
    runs_dir = args.runs_dir or RUNS_DIR
    try:
        with db.connect(url) as conn:
            db.apply_schema(conn)
            db.load_seed(conn)
            runs = db.import_runs(conn, runs_dir)
            counts = db.table_counts(conn)
    except RuntimeError as e:
        print(f"Load failed: {e}", file=sys.stderr)
        return 1
    except psycopg.Error as e:
        # Report the error class only; driver messages can include connection details.
        print(f"Load failed: database error ({type(e).__name__}).", file=sys.stderr)
        return 1
    for table, n in counts.items():
        print(f"{table}: {n}")
    print(f"runs imported this time: {runs['inserted']}")
    for name, reason in runs["skipped"]:
        print(f"skipped {name}: {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
