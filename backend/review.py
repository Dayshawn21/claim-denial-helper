"""Turn a decision into a reviewable draft, and re-check edits at approval and export."""

from __future__ import annotations

from datetime import date
from typing import TypedDict

from backend.deadline import redetermination_deadline
from backend.decision import (APPEAL_WITHOUT_RIGHTS, NO_DRAFT, Decision, appeal_problem,
                              cited_fields_problem, onset_problem)
from backend.decision_context import (case_fields, load_codes, load_policy, no_appeal_codes,
                                      onset_source_conflict)
from backend.facts import Fact, render_facts
from backend.prose_check import CheckResult, allowed_values, check

OUTCOME_BY_ACTION = {"appeal": "appeal_draft", "gather": "documentation_question",
                     "correct": "correction_note"}


class Review(TypedDict):
    case_id: str
    action: str | None
    criterion_id: str | None
    field_ids: list[str]
    status: str  # draft | approved | blocked | no_draft
    outcome: str  # appeal_draft | documentation_question | correction_note | blocked | no_draft
    facts: list[Fact]
    prose: str | None
    question: str | None
    check: CheckResult | None
    deadline: dict
    reason: str | None


class ExportResult(TypedDict, total=False):
    status: str  # exported | blocked | refused
    text: str
    check: CheckResult
    reason: str


def find_criterion(criterion_id: str | None, policy: list[dict] | None = None,
                   codes: dict | None = None) -> dict | None:
    """A policy chunk, or a code rule from the code table shaped like one.

    `policy` limits the search to the chunks given, such as those in effect on the
    date of service, and `codes` is the code table to read; by default the seed
    files are used.
    """
    if criterion_id is None:
        return None
    for chunk in load_policy() if policy is None else policy:
        if chunk["criterion_id"] == criterion_id:
            return chunk
    for kind in ("carc", "rarc"):
        for code, info in ((codes if codes is not None else load_codes()).get(kind) or {}).items():
            if info.get("criterion_id") == criterion_id:
                return {"criterion_id": criterion_id, "document_id": kind.upper(),
                        "version": "", "section": code, "summary": info["paraphrase"],
                        "text": info["paraphrase"]}
    raise ValueError(f"unknown criterion id {criterion_id!r}")


def _documented_date(fields: dict, field_id: str) -> date | None:
    f = fields.get(field_id) or {}
    return date.fromisoformat(f["value"]) if f.get("documented") and f.get("value") else None


def case_deadline(case: dict) -> dict:
    """The redetermination deadline, or {"no_appeal": codes} when the remittance lists a
    code that says the claim has no appeal rights: there is then no deadline to meet."""
    fields = case_fields(case)
    blocking = no_appeal_codes(fields)
    if blocking:
        return {"no_appeal": blocking}
    return redetermination_deadline(_documented_date(fields, "remit.notice_date"),
                                    _documented_date(fields, "remit.documented_receipt_date"))


def _labels(fields: dict, field_ids: list[str]) -> str:
    return ", ".join(fields[fid]["label"] for fid in field_ids)


def _unknown_codes(fields: dict, field_id: str, table: dict) -> list[str]:
    value = fields[field_id].get("value")
    listed = value if isinstance(value, list) else [value]
    return [c for c in listed if isinstance(c, str) and c not in table]


def documentation_question(case: dict, criterion: dict | None, field_ids: list[str],
                           codes: dict) -> str:
    """The question a `gather` review asks, written by code from labels, cited codes and
    the criterion only. It asks for the cited fields that are missing. When every cited
    field is documented it never asks for them again: a cited remit code that is not in
    `codes` is to be confirmed with the contractor, and other fields already on file
    are named as such."""
    fields = case_fields(case)
    target = f" for {criterion['criterion_id']}: {criterion['summary']}" if criterion else ""
    missing = [fid for fid in field_ids
               if not fields[fid].get("documented") or fields[fid].get("value") is None]
    if missing:
        return f"Please provide documentation of {_labels(fields, missing)}{target}"
    sentences, on_file, unknown_total = [], [], 0
    for fid in field_ids:
        table = codes.get({"remit.carc": "carc", "remit.rarc": "rarc"}.get(fid, ""))
        unknown = _unknown_codes(fields, fid, table) if table is not None else []
        if not unknown:
            on_file.append(fid)
            continue
        unknown_total += len(unknown)
        verb = "is" if len(unknown) == 1 else "are"
        sentences.append(f"{fields[fid]['label']} {', '.join(unknown)} {verb} not in the "
                         "code table.")
    if sentences:
        meaning = "it means" if unknown_total == 1 else "they mean"
        sentences.append(f"Please confirm with the Medicare contractor what {meaning} "
                         "before deciding to appeal or correct.")
    if on_file:
        sentences.append(f"Already on file: {_labels(fields, on_file)}.")
        if criterion:
            sentences.append(f"Please provide any additional documentation{target}")
        elif not unknown_total:
            sentences.append("Please clarify what is still needed before deciding to appeal "
                             "or correct.")
    return " ".join(sentences)


def _texts(review: Review) -> dict[str, str]:
    texts = {f"fact[{i}]": f["text"] for i, f in enumerate(review["facts"])}
    texts["prose"] = review["prose"] or ""
    if review["question"]:
        texts["question"] = review["question"]
    return texts


def recheck(review: Review, case: dict, criterion: dict | None) -> CheckResult:
    allowed = allowed_values(case, criterion, review["field_ids"])
    return check(_texts(review), allowed)


def _field_list(field_ids) -> list:
    """A saved run's field ids can hold any JSON type; the review keeps only a list."""
    return field_ids if isinstance(field_ids, list) else []


def build_review(decision: Decision, case: dict, *, policy: list[dict] | None = None,
                 codes: dict | None = None) -> Review:
    review = Review(case_id=decision["case_id"], action=decision["action"],
                    criterion_id=decision["criterion_id"],
                    field_ids=_field_list(decision["field_ids"]),
                    status="no_draft", outcome="no_draft", facts=[], prose=decision["prose"],
                    question=None, check=None, deadline=case_deadline(case),
                    reason=decision["reason"])
    if decision["outcome"] != "decided":
        return review
    problem = (appeal_problem(decision["action"], decision["criterion_id"],
                              no_appeal_codes(case_fields(case)))
               or cited_fields_problem(decision["field_ids"])
               or onset_problem(decision["action"], decision["field_ids"] or [],
                                onset_source_conflict(case_fields(case))))
    if problem:
        review.update(status="blocked", outcome="blocked", reason=NO_DRAFT + problem)
        return review
    criterion = find_criterion(decision["criterion_id"], policy, codes)
    review["facts"] = render_facts(case, criterion, review["field_ids"])
    if decision["action"] == "gather":
        review["question"] = documentation_question(
            case, criterion, review["field_ids"], codes if codes is not None else load_codes())
    review["check"] = recheck(review, case, criterion)
    if review["check"]["passed"]:
        review.update(status="draft", outcome=OUTCOME_BY_ACTION[decision["action"]])
    else:
        review.update(status="blocked", outcome="blocked",
                      reason="The prose contains values that are not among the cited facts.")
    return review


def approve(review: Review, case: dict, *, facts: list[str], prose: str) -> Review:
    """Re-check edited text. A failed check leaves the reviewed text untouched."""
    # Outcome, not status: a draft whose edits were blocked can be fixed and approved again.
    if review["outcome"] in ("no_draft", "blocked"):
        raise ValueError(f"cannot approve a review with outcome {review['outcome']!r}")
    refs = [f["ref"] for f in review["facts"]]
    edited_facts = [Fact(ref=refs[i] if i < len(refs) else "added", text=text)
                    for i, text in enumerate(facts)]
    edited = Review(**{**review, "facts": edited_facts, "prose": prose})
    result = recheck(edited, case, find_criterion(edited["criterion_id"]))
    if not result["passed"]:
        return Review(**{**review, "status": "blocked", "check": result,
                         "reason": "The edits contain values that are not among the cited facts."})
    return Review(**{**edited, "status": "approved", "check": result})


def _deadline_line(deadline: dict) -> str:
    if "deadline" in deadline:
        # A fresh review holds a date; a saved one holds the ISO string it was written as.
        d = deadline["deadline"]
        d = date.fromisoformat(d) if isinstance(d, str) else d
        return f"Redetermination deadline: {d.isoformat()}"
    if "no_appeal" in deadline:
        return ("Redetermination deadline: none, "
                + APPEAL_WITHOUT_RIGHTS.format(codes=", ".join(deadline["no_appeal"])))
    if "reversed" in deadline:
        return ("Redetermination deadline: not computable, "
                "documented receipt date is before the notice date")
    return "Redetermination deadline: not computable, missing " + ", ".join(deadline["missing"])


def export(review: Review, case: dict) -> ExportResult:
    if review["status"] != "approved":
        return ExportResult(status="refused", reason="Only an approved review can be exported.")
    result = recheck(review, case, find_criterion(review["criterion_id"]))
    if not result["passed"]:
        return ExportResult(status="blocked", check=result)
    lines = [f"Recommended action: {review['action']}", ""]
    lines += [f["text"] for f in review["facts"]]
    lines += ["", review["prose"] or ""]
    if review["question"]:
        lines += ["", review["question"]]
    # A review saved before the no-appeal rule can still hold a computed date; the case
    # decides, so an export never offers a deadline the remittance rules out.
    current = case_deadline(case)
    lines += ["", _deadline_line(current if "no_appeal" in current else review["deadline"])]
    return ExportResult(status="exported", text="\n".join(lines))
