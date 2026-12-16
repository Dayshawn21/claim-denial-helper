"""Render fact sentences from stored values. The model never writes these."""

from __future__ import annotations

from typing import TypedDict

from backend.decision_context import case_fields, derived

NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
                "seventeen", "eighteen", "nineteen", "twenty")
_AMOUNT_FIELDS = {"remit.paid_amount"}
_PAIN_INPUTS = ("rec.pain.onset_date", "claim.date_of_service")


class Fact(TypedDict):
    ref: str
    text: str


def _money(v: float) -> str:
    return f"${v:,.2f}"


def _scalar(v) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    return str(v)


def _dict(v: dict) -> str:
    if {"scale", "score", "max"} <= set(v) and len(v) == 3:
        return f"{v['scale']} {v['score']} of {v['max']}"
    if {"scale", "score", "unit"} <= set(v) and len(v) == 3:
        return f"{v['scale']} {v['score']} {v['unit']}"
    if {"cpt", "units", "modifiers", "billed"} <= set(v):
        units = f"{v['units']} unit" + ("" if v["units"] == 1 else "s")
        mods = ", ".join(v["modifiers"])
        mod_part = f", modifier {mods}" if mods else ""
        return f"CPT {v['cpt']}, {units}{mod_part}, billed {_money(v['billed'])}"
    parts = []
    for k, item in v.items():
        text = (f"({_dict(item)})" if isinstance(item, dict) and item
                else render_value(item))
        parts.append(f"{k.replace('_', ' ')}: {text}")
    return ", ".join(parts)


EMPTY_VALUE = "none listed"


def is_empty_value(v) -> bool:
    """A documented value with nothing in it, such as a claim with no diagnosis codes."""
    return v == [] or v == {} or v == ""


def render_value(v) -> str:
    if is_empty_value(v):
        return EMPTY_VALUE
    if isinstance(v, dict):
        return _dict(v)
    if isinstance(v, list):
        return "; ".join(render_value(item) for item in v)
    return _scalar(v)


def duration_text(days: int) -> str:
    """`42 days, six weeks` when the days divide into whole weeks, else `78 days`."""
    if days < 0:
        raise ValueError(f"negative duration: {days} days")
    text = f"{days} day" + ("" if days == 1 else "s")
    if days and days % 7 == 0:
        weeks = days // 7
        word = NUMBER_WORDS[weeks] if weeks < len(NUMBER_WORDS) else str(weeks)
        text += f", {word} week" + ("" if weeks == 1 else "s")
    return text


def _source(f: dict) -> str:
    src = f.get("source")
    return f" ({src['document']}, {src['date']})" if src else ""


def _documented(f: dict) -> bool:
    return bool(f.get("documented")) and f.get("value") is not None


def _field_fact(field_id: str, f: dict) -> Fact:
    if not _documented(f):
        return Fact(ref=field_id, text=f"{f['label']}: not documented in the record.")
    v = f["value"]
    value = _money(v) if field_id in _AMOUNT_FIELDS else render_value(v)
    return Fact(ref=field_id, text=f"{f['label']}: {value}{_source(f)}.")


def _care_facts(f: dict, durations: list[dict]) -> list[Fact]:
    facts = []
    for i, (entry, d) in enumerate(zip(f["value"], durations)):
        days = d["duration_days"]
        dates = f"{entry.get('start_date')} to {entry.get('end_date')}"
        missing = " and ".join(k.replace("_", " ") for k in ("start_date", "end_date")
                               if not entry.get(k))
        if days is not None:
            span = f"{dates} ({duration_text(days)})"
        elif d.get("reversed"):
            span = f"{dates}, duration not computable, end date is before start date"
        else:
            span = f"duration not computable, {missing} not documented"
        text = (f"{f['label']}: {entry.get('modality')}, {span}; "
                f"outcome: {entry.get('outcome')}{_source(f)}.")
        facts.append(Fact(ref=f"rec.conservative_care[{i}]", text=text))
    return facts


def _pain_fact(fields: dict, pain: dict) -> Fact:
    dos = fields["claim.date_of_service"]
    dos_text = f" {dos['value']}" if _documented(dos) else ""
    head = f"Pain duration on the date of service{dos_text}"
    if pain.get("reversed"):
        onset_id, dos_id = pain["reversed"]
        return Fact(ref="derived.pain_duration_days",
                    text=(f"{head}: not computable, {fields[onset_id]['label']} "
                          f"{fields[onset_id]['value']} is after {fields[dos_id]['label']} "
                          f"{fields[dos_id]['value']}."))
    if pain.get("unreliable"):
        onset = fields["rec.pain.onset_date"]
        source = onset.get("source") or {}
        return Fact(ref="derived.pain_duration_days",
                    text=(f"{head}: not computable, {onset['label']} {onset['value']} comes "
                          f"from a {source.get('document')} dated {source.get('date')}, "
                          f"before that onset."))
    if pain["value"] is None:
        labels = " and ".join(fields[fid]["label"] for fid in pain["missing"])
        return Fact(ref="derived.pain_duration_days",
                    text=f"{head}: not computable, {labels} not documented.")
    onset = fields["rec.pain.onset_date"]["value"]
    return Fact(ref="derived.pain_duration_days",
                text=f"{head}: {duration_text(pain['value'])} (onset {onset}).")


def criterion_fact(criterion: dict) -> Fact:
    return Fact(ref=criterion["criterion_id"],
                text=(f"{criterion['document_id']} {criterion['section']} "
                      f"({criterion['criterion_id']}): {criterion['summary']}"))


def render_facts(case: dict, criterion: dict | None, field_ids: list[str]) -> list[Fact]:
    fields = case_fields(case)
    computed = derived(fields)
    facts = [criterion_fact(criterion)] if criterion else []
    for fid in field_ids:
        f = fields[fid]
        if fid == "rec.conservative_care" and _documented(f) and not is_empty_value(f["value"]):
            facts += _care_facts(f, computed["conservative_care_duration_days"]["value"])
        else:
            facts.append(_field_fact(fid, f))
    if any(fid in _PAIN_INPUTS for fid in field_ids):
        facts.append(_pain_fact(fields, computed["pain_duration_days"]))
    return facts
