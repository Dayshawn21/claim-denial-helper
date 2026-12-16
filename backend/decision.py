"""The decision call: one dev case in, a validated structured decision out."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Callable, TypedDict

from backend.decision_context import build_context, load_case, load_codes, load_policy
from backend.llm import CallResult, call_model

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "decision.md"
ACTIONS = ("correct", "gather", "appeal")
NO_DRAFT = "No draft generated: "
APPEAL_NEEDS_CRITERION = "an appeal must cite a policy criterion"
APPEAL_ON_CODE_RULE = "an appeal cannot rest on a code rule"
APPEAL_WITHOUT_RIGHTS = "the remittance says the claim has no appeal rights ({codes})"
ONSET_UNRELIABLE = ("the pain onset date ({onset_date}) comes from a {source_document} dated "
                    "{source_date}, before that onset, so the decision must be gather citing "
                    "rec.pain.onset_date")
MAX_TOKENS = 16000
# The prompt asks for two to four sentences. Longer prose is refused before the prose
# check runs, whose duration pattern slows down on a long run of number words.
MAX_PROSE_CHARS = 1500
_KEYS = {"action", "criterion_id", "field_ids", "prose"}


class Decision(TypedDict):
    case_id: str
    outcome: str  # decided | no_decision
    action: str | None
    criterion_id: str | None
    field_ids: list[str] | None
    prose: str | None
    reason: str | None
    call: dict | None


def decision_schema(ctx: dict) -> dict:
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": list(ACTIONS)},
            "criterion_id": {"anyOf": [
                {"type": "string", "enum": ctx["allowed_criterion_ids"]}, {"type": "null"}]},
            "field_ids": {"type": "array",
                          "items": {"type": "string", "enum": ctx["allowed_field_ids"]}},
            "prose": {"type": "string"},
        },
        "required": sorted(_KEYS),
        "additionalProperties": False,
    }


def _no_decision(case_id: str, reason: str, call: dict | None) -> Decision:
    return Decision(case_id=case_id, outcome="no_decision", action=None, criterion_id=None,
                    field_ids=None, prose=None, reason=NO_DRAFT + reason, call=call)


def policy_gap(ctx: dict) -> str | None:
    if ctx["date_of_service"] is None:
        return "the date of service is not documented"
    if not ctx["has_lcd"]:
        return f"no stored policy version in effect on {ctx['date_of_service'].isoformat()}"
    return None


def appeal_problem(action: str, criterion_id: str | None,
                   no_appeal_codes: list[str] | tuple[str, ...] = ()) -> str | None:
    """An appeal must rest on a policy criterion, never on a remit code rule such as
    CODE.RARC.MA130, and is ruled out whatever it cites when the remittance carries
    a code that says the claim has no appeal rights."""
    if action != "appeal":
        return None
    if no_appeal_codes:
        return APPEAL_WITHOUT_RIGHTS.format(codes=", ".join(no_appeal_codes))
    if criterion_id is None:
        return APPEAL_NEEDS_CRITERION
    if criterion_id.startswith("CODE."):
        return APPEAL_ON_CODE_RULE
    return None


def onset_problem(action: str, field_ids: list[str], conflict: dict | None) -> str | None:
    """When code found the onset's source note dated before the onset it reports, the
    only valid decision is gather, citing the onset field. Code enforces this; the model
    only sees the conflict as an `unreliable` pain duration."""
    if conflict is None:
        return None
    if action == "gather" and conflict["field_id"] in field_ids:
        return None
    return ONSET_UNRELIABLE.format(**conflict)


def cited_fields_problem(field_ids) -> str | None:
    """A decision must cite record fields as a non-empty list. Checked on the model's
    output and again when a saved run is rebuilt, since run files are imported as is."""
    if not isinstance(field_ids, list) or not field_ids:
        return "no field ids were cited"
    return None


def parse_decision(text: str | None, ctx: dict) -> tuple[dict | None, str | None]:
    """Return (decision, None) or (None, what was invalid). Model output is untrusted."""
    try:
        data = json.loads(text or "")
    except json.JSONDecodeError:
        return None, "the model output was not valid JSON"
    if not isinstance(data, dict) or set(data) != _KEYS:
        return None, "the model output did not have the expected fields"
    if data["action"] not in ACTIONS:
        return None, f"unknown action {data['action']!r}"
    crit = data["criterion_id"]
    if crit is not None and crit not in ctx["allowed_criterion_ids"]:
        return None, f"unknown criterion id {crit!r}"
    problem = appeal_problem(data["action"], crit, ctx["no_appeal_codes"])
    if problem:
        return None, problem
    fids = data["field_ids"]
    problem = cited_fields_problem(fids)
    if problem:
        return None, problem
    unknown = [f for f in fids if f not in ctx["allowed_field_ids"]]
    if unknown:
        return None, f"unknown field ids {unknown}"
    problem = onset_problem(data["action"], fids, ctx.get("onset_conflict"))
    if problem:
        return None, problem
    if not isinstance(data["prose"], str) or not data["prose"].strip():
        return None, "the prose was empty"
    if len(data["prose"].strip()) > MAX_PROSE_CHARS:
        return None, f"the prose was longer than {MAX_PROSE_CHARS} characters"
    return data, None


def prompt_text(path: Path = PROMPT_PATH) -> str:
    """The system prompt as sent: text mode reads CRLF and LF checkouts alike."""
    return path.read_text(encoding="utf-8")


def prompt_sha256(path: Path = PROMPT_PATH) -> str:
    """Fingerprint of the prompt text sent, the same on every checkout. Saved runs,
    repeatability summaries and the held-out eval all record this one."""
    return hashlib.sha256(prompt_text(path).encode("utf-8")).hexdigest()


def decision_request(ctx: dict) -> dict:
    """The request the decision call sends; the held-out eval prices it before running."""
    return {"system": prompt_text(),
            "messages": [{"role": "user", "content": json.dumps(ctx["model_input"], indent=1)}],
            "max_tokens": MAX_TOKENS,
            "output_format": {"type": "json_schema", "schema": decision_schema(ctx)}}


def decide(case_id: str, *, effort: str = "high", call: Callable[..., CallResult] = call_model,
           now: datetime | None = None, split: str = "dev") -> Decision:
    return decide_case(load_case(case_id, split=split), effort=effort, call=call, now=now)


def decide_case(case: dict, *, effort: str = "high", call: Callable[..., CallResult] = call_model,
                now: datetime | None = None) -> Decision:
    """The decision on a case already loaded: a seeded case or a local intake case."""
    case_id = case["case_id"]
    ctx = build_context(case, load_policy(), load_codes())
    gap = policy_gap(ctx)
    if gap:
        return _no_decision(case_id, gap, None)
    result = call(**decision_request(ctx), effort=effort, now=now)
    if result.outcome != "completed":
        return _no_decision(case_id, f"{result.outcome}: {result.reason}", result.log_entry)
    data, problem = parse_decision(result.text, ctx)
    if problem:
        return _no_decision(case_id, problem, result.log_entry)
    return Decision(case_id=case_id, outcome="decided", action=data["action"],
                    criterion_id=data["criterion_id"], field_ids=list(data["field_ids"]),
                    prose=data["prose"].strip(), reason=None, call=result.log_entry)
