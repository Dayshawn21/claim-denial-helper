"""One short live call through call_model, to prove the call log captures a real response.

Costs real money (a few cents at most). Run only with explicit approval:
    CDH_DAILY_SPEND_CAP_USD=5 .venv/Scripts/python scripts/smoke_call.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.env import load_env  # noqa: E402
from backend.llm import call_model  # noqa: E402


def main() -> int:
    load_env()
    result = call_model(
        system="Reply with one short sentence.",
        messages=[{"role": "user", "content": "Say that the smoke test reached the model."}],
        effort="low",
        max_tokens=1024,
    )
    print(f"outcome: {result.outcome}")
    print(f"text: {result.text}")
    print(f"reason: {result.reason}")
    print(json.dumps(result.log_entry, indent=2))
    return 0 if result.outcome == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
