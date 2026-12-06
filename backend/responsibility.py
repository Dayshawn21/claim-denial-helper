"""Responsibility as reported on the remittance, computed from the CARC group code.

This displays what the remittance says. It is not a ruling on whether the patient
can be billed, and it never guesses a party when the code is missing or unknown.
"""

from __future__ import annotations

FIELD_ID = "remit.group_code"


def responsibility(case: dict, payer_rule: dict, codes: dict) -> dict:
    field = case.get("remit", {}).get(FIELD_ID) or {}
    code = field.get("value") if field.get("documented") else None
    view = {
        "display_label": payer_rule["responsibility_display_label"],
        "note": payer_rule["responsibility_note"],
        "source_field_id": FIELD_ID,
        "group_code": code,
        "group_label": None,
        "responsibility": None,
        "missing": None,
    }
    if code is None:
        view["missing"] = f"{FIELD_ID} is not documented"
        return view
    entry = codes["group_codes"].get(code) if isinstance(code, str) else None
    if entry is None:
        view["missing"] = f"group code {code} is not in the code table"
        return view
    view["group_label"] = entry["label"]
    view["responsibility"] = entry["responsibility"]
    return view
