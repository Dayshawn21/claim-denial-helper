"""The README's pitch and results, and the résumé bullet, stay tied to their sources.

The pitch comes from KICKOFF.md word for word. The results table, the counts, the
misses and the numbers in the résumé bullet (docs/resume-bullet.md) come from the one committed held-out
report, eval/heldout-results.md. Nothing here hard-codes a count.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8").replace("\r\n", "\n")


@pytest.fixture(scope="module")
def readme() -> str:
    return _read("README.md")


@pytest.fixture(scope="module")
def report() -> str:
    return _read("eval/heldout-results.md")


@pytest.fixture(scope="module")
def kickoff() -> str:
    return _read("KICKOFF.md")


def _sections(text: str) -> list[tuple[str, str]]:
    """Each `## ` heading with the body up to the next `## ` heading."""
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    return [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2)]


def _section(text: str, title: str) -> str:
    for heading, body in _sections(text):
        if heading == title:
            return body
    pytest.fail(f"README has no '## {title}' section")


def _counts(report: str) -> tuple[str, str]:
    action = re.search(r"^- Expected action chosen: (\d+ of \d+)$", report, re.M)
    evidence = re.search(r"^- Expected evidence cited: (\d+ of \d+)$", report, re.M)
    assert action and evidence, "report counts not found"
    return action.group(1), evidence.group(1)


def test_pitch_is_word_for_word(readme, kickoff):
    pitch = re.search(r'^## Pitch.*\n"(.+)"$', kickoff, re.M).group(1)
    after_title = readme.split("# Claim Denial Helper\n", 1)[1].lstrip("\n")
    first_paragraph = after_title.split("\n\n", 1)[0].strip()
    assert first_paragraph == pitch


def test_results_is_the_first_section(readme):
    assert _sections(readme)[0][0] == "Results"


def test_results_copy_the_report(readme, report):
    results = _section(readme, "Results")
    rows = [line for line in report.splitlines() if line.startswith("|")]
    assert len(rows) >= 3
    for line in rows:
        assert line in results.splitlines(), f"table row missing: {line}"
    action, evidence = _counts(report)
    assert f"- Expected action chosen: {action}" in results
    assert f"- Expected evidence cited: {evidence}" in results


def test_every_miss_is_listed(readme, report):
    misses = report.split("## Misses", 1)[1]
    lines = [line for line in misses.splitlines() if line.startswith("- HO-")]
    assert lines
    readme_lines = readme.splitlines()
    for line in lines:
        assert line in readme_lines, f"miss missing: {line}"


def test_resume_bullet_has_the_real_numbers(kickoff, report):
    template = re.search(r'^## Résumé bullet.*\n"(.+)"$', kickoff, re.M).group(1)
    action, evidence = _counts(report)
    filled = template.replace("[X of Y]", action).replace("[Z of Y]", evidence)
    assert "[" not in filled
    body = _section(_read("docs/resume-bullet.md"), "Résumé bullet")
    assert filled in body
    assert "[" not in body


def test_no_stale_status(readme):
    assert "early build" not in readme
    assert "not run yet" not in readme


def test_walkthrough_embeds_the_video(readme):
    body = _section(readme, "Walkthrough")
    assert re.search(r"^https://github\.com/user-attachments/\S+$", body, re.M)
