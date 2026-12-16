"""Build what the decision model sees: case fields, policy in effect, remit codes,
and durations computed by code. The model never does date math."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from backend.env import PROJECT_ROOT

DATA = PROJECT_ROOT / "data"
CASE_DIRS = {"dev": DATA / "cases" / "dev", "heldout": DATA / "cases" / "heldout"}
POLICY_PATH = DATA / "policy" / "L39240_R5_JF.json"
CODES_PATH = DATA / "codes" / "carc_rarc.json"
_CASE_ID = re.compile(r"[A-Za-z0-9-]+")
_SECTIONS = ("claim", "remit", "record")


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_case(case_id: str, *, split: str = "dev") -> dict:
    """Load a case from one split. Only the held-out eval asks for "heldout"."""
    if split not in CASE_DIRS:
        raise ValueError(f"unknown split {split!r}")
    path = CASE_DIRS[split] / f"{case_id}.json"
    if not _CASE_ID.fullmatch(case_id) or not path.exists():
        raise ValueError(f"{case_id!r} is not a {split} case; only data/cases/{split}/ "
                         "can be run.")
    case = _read(path)
    if case.get("case_id") != case_id:
        # Windows matches file names case-insensitively; require the exact id.
        raise ValueError(f"{case_id!r} is not a {split} case id; ids are case-sensitive.")
    if case.get("split") != split:
        raise ValueError(f"{case_id!r} is not in the {split} split.")
    return case


def load_policy() -> list[dict]:
    return _read(POLICY_PATH)["chunks"]


def load_codes() -> dict:
    return _read(CODES_PATH)


def case_fields(case: dict) -> dict[str, dict]:
    return {fid: f for section in _SECTIONS for fid, f in case[section].items()}


def _documented_date(fields: dict, field_id: str) -> date | None:
    f = fields.get(field_id)
    if not f or not f.get("documented") or not f.get("value"):
        return None
    return date.fromisoformat(f["value"])


def policy_in_effect(chunks: list[dict], date_of_service: date) -> list[dict]:
    def active(c: dict) -> bool:
        start = date.fromisoformat(c["effective_date"])
        end = date.fromisoformat(c["end_date"]) if c["end_date"] else None
        return start <= date_of_service and (end is None or date_of_service <= end)
    return [c for c in chunks if active(c)]


def onset_source_conflict(fields: dict) -> dict | None:
    """The pain onset date when its source note is dated before that onset: a note cannot
    record pain that had not started yet, so the onset is unreliable. A note dated on or
    after the onset is normal. None when there is no conflict or nothing to compare."""
    onset = _documented_date(fields, "rec.pain.onset_date")
    source = (fields.get("rec.pain.onset_date") or {}).get("source") or {}
    if not onset or not source.get("date"):
        return None
    noted = date.fromisoformat(source["date"])
    if noted >= onset:
        return None
    return {"field_id": "rec.pain.onset_date", "onset_date": onset.isoformat(),
            "source_document": source.get("document"), "source_date": noted.isoformat()}


def derived(fields: dict) -> dict:
    """Durations in whole days (end minus start), or null with the missing field ids,
    or null with `reversed` (start id, end id) when the end comes before the start, or
    null with `unreliable` (the onset id) when the onset's source note predates it."""
    dos = _documented_date(fields, "claim.date_of_service")
    onset = _documented_date(fields, "rec.pain.onset_date")
    if onset_source_conflict(fields):
        pain = {"value": None, "unreliable": ["rec.pain.onset_date"]}
    elif dos and onset and dos < onset:
        pain = {"value": None, "reversed": ["rec.pain.onset_date", "claim.date_of_service"]}
    elif dos and onset:
        pain = {"value": (dos - onset).days,
                "computed_from": ["rec.pain.onset_date", "claim.date_of_service"]}
    else:
        missing = [fid for fid, d in (("rec.pain.onset_date", onset),
                                      ("claim.date_of_service", dos)) if d is None]
        pain = {"value": None, "missing": missing}
    return {"pain_duration_days": pain,
            "conservative_care_duration_days": _care_durations(fields)}


def _care_durations(fields: dict) -> dict:
    care = fields.get("rec.conservative_care")
    if not care or not care.get("documented") or not care.get("value"):
        return {"value": None, "missing": ["rec.conservative_care"]}
    entries = []
    for e in care["value"]:
        missing = [k for k in ("start_date", "end_date") if not e.get(k)]
        if missing:
            entries.append({"modality": e.get("modality"), "duration_days": None, "missing": missing})
            continue
        days = (date.fromisoformat(e["end_date"]) - date.fromisoformat(e["start_date"])).days
        if days < 0:
            entries.append({"modality": e.get("modality"), "duration_days": None,
                            "reversed": ["start_date", "end_date"]})
            continue
        entries.append({"modality": e.get("modality"), "duration_days": days})
    return {"value": entries, "computed_from": ["rec.conservative_care"]}


def icd10_coverage(fields: dict, policy: list[dict]) -> dict:
    """Whether each diagnosis code on the claim is on a covered list in the policy in
    effect. Code does the lookup; the model is never asked to scan the list."""
    claim_codes = fields.get("claim.icd10")
    lists = [c for c in policy if c.get("covered_icd10")]
    missing = []
    if not claim_codes or not claim_codes.get("documented") or not claim_codes.get("value"):
        missing.append("claim.icd10")
    if not lists:
        missing.append("policy.covered_icd10")
    if missing:
        return {"value": None, "missing": missing}
    covered = {code.strip().upper() for c in lists for code in c["covered_icd10"]}
    return {"value": [{"code": code, "covered": code.strip().upper() in covered}
                      for code in claim_codes["value"]],
            "computed_from": ["claim.icd10", *(c["criterion_id"] for c in lists)]}


# RARCs that say the claim has no appeal rights: it must be corrected and resubmitted.
NO_APPEAL_RARCS = ("MA130",)


def no_appeal_codes(fields: dict) -> list[str]:
    """The listed RARCs that rule out an appeal. Read whatever `documented` says, so
    a listed code always counts."""
    listed = (fields.get("remit.rarc") or {}).get("value") or []
    return [c for c in listed if c in NO_APPEAL_RARCS]


def remit_codes(fields: dict, codes: dict) -> list[dict]:
    out = []
    group = fields.get("remit.group_code", {}).get("value")
    if group:
        info = codes["group_codes"].get(group)
        out.append({"field_id": "remit.group_code", "code": group,
                    "meaning": info["label"] if info else "not in code table"})
    carc = fields.get("remit.carc", {}).get("value")
    if carc:
        out.append(_code_entry("remit.carc", carc, codes["carc"]))
    for rarc in fields.get("remit.rarc", {}).get("value") or []:
        out.append(_code_entry("remit.rarc", rarc, codes["rarc"]))
    return out


def _code_entry(field_id: str, code: str, table: dict) -> dict:
    info = table.get(code)
    entry = {"field_id": field_id, "code": code,
             "meaning": info["paraphrase"] if info else "not in code table"}
    if info and info.get("criterion_id"):
        entry["criterion_id"] = info["criterion_id"]
    return entry


def _policy_view(c: dict) -> dict:
    return {k: c[k] for k in ("criterion_id", "source_type", "document_id", "version",
                              "section", "text")}


def build_context(case: dict, chunks: list[dict], codes: dict) -> dict:
    fields = case_fields(case)
    dos = _documented_date(fields, "claim.date_of_service")
    policy = policy_in_effect(chunks, dos) if dos else []
    codes_view = remit_codes(fields, codes)
    model_input = {
        "case_id": case["case_id"],
        "fields": [{"field_id": fid, **f} for fid, f in fields.items()],
        "remit_codes": codes_view,
        "derived_by_code": {**derived(fields), "icd10_coverage": icd10_coverage(fields, policy)},
        "policy_in_effect": [_policy_view(c) for c in policy],
    }
    allowed_criteria = [c["criterion_id"] for c in policy]
    allowed_criteria += [e["criterion_id"] for e in codes_view if "criterion_id" in e]
    return {"model_input": model_input, "date_of_service": dos,
            "has_lcd": any(c["source_type"] == "LCD" for c in policy),
            "allowed_criterion_ids": allowed_criteria, "allowed_field_ids": list(fields),
            "no_appeal_codes": no_appeal_codes(fields),
            "onset_conflict": onset_source_conflict(fields)}
