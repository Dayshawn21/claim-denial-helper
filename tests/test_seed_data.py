"""Structural checks on the seed data. No model calls."""

import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "data"
ACTIONS = {"correct", "gather", "appeal"}
ID_KEYS = {"case_id", "claim_id", "title", "label", "split"}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


POLICY = load(DATA / "policy" / "L39240_R5_JF.json")
CODES = load(DATA / "codes" / "carc_rarc.json")
DEV = {p.stem: load(p) for p in sorted((DATA / "cases" / "dev").glob("*.json"))}
HELD = {p.stem: load(p) for p in sorted((DATA / "cases" / "heldout").glob("*.json"))}
ALL = {**DEV, **HELD}

CRITERIA = {c["criterion_id"] for c in POLICY["chunks"]}
CRITERIA |= {v["criterion_id"] for v in CODES["rarc"].values() if "criterion_id" in v}


def fields(case):
    return {**case["claim"], **case["remit"], **case["record"]}


def test_policy_chunks_carry_version_metadata():
    for c in POLICY["chunks"]:
        for key in ("contractor", "jurisdiction", "document_id", "version", "effective_date", "end_date", "text", "url"):
            assert key in c, (c["criterion_id"], key)
        date.fromisoformat(c["effective_date"])
    assert len(CRITERIA) == len(POLICY["chunks"]) + 1  # ids unique, plus MA130


def test_heldout_size_and_spread():
    assert 10 <= len(HELD) <= 15
    spread = Counter(c["label"]["expected_action"] for c in HELD.values())
    assert set(spread) == ACTIONS


@pytest.mark.parametrize("cid", sorted(ALL))
def test_case_is_well_formed(cid):
    case = ALL[cid]
    # The loader takes id and split from the contents, so they must match the file.
    folder = "dev" if cid in DEV else "heldout"
    assert case["case_id"] == cid, f"{cid}: case_id {case['case_id']!r} does not match file name"
    assert case["split"] == folder, f"{cid}: split {case['split']!r} but file is in {folder}/"
    assert case["synthetic"] is True
    assert case["patient"]["display_name"].startswith("Synthetic Patient")
    label = case["label"]
    assert label["expected_action"] in ACTIONS
    assert label["expected_criterion_id"] is None or label["expected_criterion_id"] in CRITERIA
    fs = fields(case)
    for fid in label["expected_field_ids"]:
        assert fid in fs, f"{cid}: labeled field {fid} not in case"
    for fid, fv in fs.items():
        assert fv["documented"] == (fv["value"] is not None), f"{cid}: {fid}"
    # Every case falls inside the stored LCD version.
    dos = date.fromisoformat(case["claim"]["claim.date_of_service"]["value"])
    lcd = next(c for c in POLICY["chunks"] if c["document_id"] == "L39240")
    assert dos >= date.fromisoformat(lcd["effective_date"])


def test_dev_pair_differs_in_exactly_one_fact():
    a, b = DEV["DEV-A"], DEV["DEV-B"]
    diffs = []
    for section in ("patient", "provider", "claim", "remit", "record", "payer_id", "synthetic"):
        if section in ("payer_id", "synthetic"):
            if a[section] != b[section]:
                diffs.append(section)
            continue
        keys = set(a[section]) | set(b[section])
        diffs += [f"{section}.{k}" for k in keys if a[section].get(k) != b[section].get(k)]
    assert set(a) - ID_KEYS == set(b) - ID_KEYS
    assert diffs == ["record.rec.conservative_care"]
    assert a["record"]["rec.conservative_care"]["documented"] is True
    assert b["record"]["rec.conservative_care"]["documented"] is False
    assert a["label"]["expected_action"] == "appeal"
    assert b["label"]["expected_action"] == "gather"


def test_unknown_code_trap_is_really_unknown():
    assert HELD["HO-09"]["remit"]["remit.carc"]["value"] not in CODES["carc"]
