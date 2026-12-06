import copy
import json

import pytest

from backend.decision_context import DATA
from backend.responsibility import responsibility

PAYER = json.loads((DATA / "payer" / "original_medicare.json").read_text(encoding="utf-8"))
CODES = json.loads((DATA / "codes" / "carc_rarc.json").read_text(encoding="utf-8"))
DEV_A = json.loads((DATA / "cases" / "dev" / "DEV-A.json").read_text(encoding="utf-8"))


def with_group_code(value, documented=True):
    case = copy.deepcopy(DEV_A)
    case["remit"]["remit.group_code"] = {"label": "Group code", "documented": documented,
                                         "value": value}
    return case


@pytest.mark.parametrize("code, label, party", [
    ("CO", "Contractual Obligation", "Provider (per remittance)"),
    ("PR", "Patient Responsibility", "Patient (per remittance)"),
    ("OA", "Other Adjustment", "Neither party assigned (per remittance)"),
    ("PI", "Payer Initiated Reduction", "Provider (per remittance)"),
])
def test_known_group_codes(code, label, party):
    view = responsibility(with_group_code(code), PAYER, CODES)
    assert view == {
        "display_label": "Responsibility reported on the remittance",
        "note": PAYER["responsibility_note"],
        "source_field_id": "remit.group_code",
        "group_code": code,
        "group_label": label,
        "responsibility": party,
        "missing": None,
    }


@pytest.mark.parametrize("case", [
    with_group_code(None, documented=False),
    with_group_code("CO", documented=False),
    with_group_code(None),
])
def test_undocumented_group_code_names_no_party(case):
    view = responsibility(case, PAYER, CODES)
    assert view["group_code"] is None
    assert view["group_label"] is None and view["responsibility"] is None
    assert view["missing"] == "remit.group_code is not documented"
    assert view["display_label"] == "Responsibility reported on the remittance"


def test_missing_field_is_undocumented():
    case = copy.deepcopy(DEV_A)
    del case["remit"]["remit.group_code"]
    assert responsibility(case, PAYER, CODES)["missing"] == "remit.group_code is not documented"


@pytest.mark.parametrize("code", ["XX", ["CO"]])
def test_unknown_group_code_names_no_party(code):
    view = responsibility(with_group_code(code), PAYER, CODES)
    assert view["group_code"] == code
    assert view["group_label"] is None and view["responsibility"] is None
    assert view["missing"] == f"group code {code} is not in the code table"
