"""Export the cases, saved runs and policy the replay shows to frontend/data/replay.json.

Reads the database in DATABASE_URL through the API's own endpoints, so the file
holds exactly what the API would answer. Writes nothing to the database and makes
no model calls. Rerun after loading new runs; an unchanged database gives an
unchanged file.
    .venv/Scripts/python scripts/export_replay.py
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend import api, db  # noqa: E402

OUT = ROOT / "frontend" / "data" / "replay.json"
FORMAT = 1


class ExportError(Exception):
    pass


def _get(client: TestClient, path: str, params: dict | None = None):
    r = client.get(path, params=params)
    if r.status_code != 200:
        raise ExportError(f"{path} answered {r.status_code}")
    return r.json()


def collect(client: TestClient) -> dict:
    cases = _get(client, "/cases")
    case = {c["case_id"]: _get(client, f"/cases/{c['case_id']}") for c in cases}
    runs = _get(client, "/runs")
    run = {str(r["id"]): _get(client, f"/runs/{r['id']}") for r in runs}
    dates = set()
    for body in case.values():
        dos = body["case"].get("claim", {}).get("claim.date_of_service") or {}
        if dos.get("documented") and isinstance(dos.get("value"), str) and dos["value"]:
            dates.add(dos["value"])
    policy = {d: _get(client, "/policy", {"date_of_service": d}) for d in sorted(dates)}
    return {"format": FORMAT, "cases": cases, "case": case, "runs": runs, "run": run,
            "policy": policy}


def write(data: dict, out: Path) -> None:
    """Replace `out` only once the whole file is written."""
    out.parent.mkdir(parents=True, exist_ok=True)
    # A temp name of its own, so two exports at once never share a half-written file.
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=out.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(data, sort_keys=True, indent=1, ensure_ascii=False) + "\n")
        os.replace(tmp, out)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None, url: str | None = None, out: Path = OUT) -> int:
    if argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        with db.connect(url) as conn:
            # One read-only snapshot: a load running meanwhile can't leave the file
            # with a run listed in `runs` but missing from `run`.
            conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            conn.read_only = True

            def one_conn():
                yield conn
            api.app.dependency_overrides[api.get_conn] = one_conn
            try:
                with conn.transaction():
                    data = collect(TestClient(api.app))
            finally:
                api.app.dependency_overrides.pop(api.get_conn, None)
    except (RuntimeError, ExportError) as e:
        print(f"Export failed: {e}", file=sys.stderr)
        return 1
    except psycopg.Error as e:
        # Report the error class only; driver messages can include connection details.
        print(f"Export failed: database error ({type(e).__name__}).", file=sys.stderr)
        return 1
    write(data, out)
    print(f"Wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}: "
          f"{len(data['cases'])} cases, {len(data['runs'])} runs, "
          f"{len(data['policy'])} policy dates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
