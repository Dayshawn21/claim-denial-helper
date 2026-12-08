"""Combine every recorded walkthrough into one page with a dropdown.

Usage:
    python .claude/skills/narrate/combine.py [--out var/walkthroughs/all.html]

Reads var/walkthroughs/manifest.json and the pages it lists, and writes one
self-contained page with one dropdown entry per feature walkthrough. Fixes are
folded into their feature's walkthrough; any older fix page still in the
manifest is listed under the feature whose covered files it shares most. Each
walkthrough runs unchanged in a frame, so its own progress, speed and voice
settings are kept. Writes nothing on any problem.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FOLDER = ROOT / "var" / "walkthroughs"
OVERVIEW = ROOT / "blueprint" / "context" / "project-overview.md"


def fail(msg: str) -> None:
    print(f"narrate: {msg}", file=sys.stderr)
    sys.exit(1)


def feature_names() -> dict[int, str]:
    text = OVERVIEW.read_text(encoding="utf-8") if OVERVIEW.exists() else ""
    return {int(n): name for n, name in re.findall(r"^(\d+)\. (?:\[x\] )?\*\*(.+?)\*\*", text, re.M)}


def groups(manifest: dict) -> list[tuple[int, str, list[str]]]:
    features = {int(m[1]): k for k in manifest if (m := re.fullmatch(r"feature-(\d+)", k))}
    if not features:
        fail("no feature walkthroughs in the manifest")
    members: dict[int, list[str]] = {n: [k] for n, k in features.items()}
    for k, w in manifest.items():
        if k in features.values():
            continue
        mine = set(w["covers"])
        best = max(features, key=lambda n: (len(mine & set(manifest[features[n]]["covers"])), n))
        members[best].append(k)
    names = feature_names()
    return [(n, names.get(n, ""), members[n]) for n in sorted(members)]


def build(out: Path) -> None:
    manifest_path = FOLDER / "manifest.json"
    if not manifest_path.exists():
        fail(f"no manifest at {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pages, options = {}, []
    for n, name, keys in groups(manifest):
        label = f"Feature {n}" + (f": {name}" if name else "")
        opts = []
        for k in keys:
            page = FOLDER / manifest[k]["page"]
            if not page.is_file():
                fail(f"page missing: {page}")
            pages[k] = page.read_text(encoding="utf-8")
            title = manifest[k]["title"]
            if not k.startswith("feature-"):
                text = f"Feature {n} · {title}"
            else:
                text = label if len(keys) == 1 else f"{label} (overview)"
            opts.append(f'<option value="{html.escape(k)}">{html.escape(text)}</option>')
        options.append("".join(opts) if len(keys) == 1 else
                       f'<optgroup label="{html.escape(label)}">{"".join(opts)}</optgroup>')
    data = json.dumps(pages).replace("</", "<\\/")
    first = groups(manifest)[0][2][0]
    page = (HERE / "combined.html").read_text(encoding="utf-8")
    page = (page.replace("/*OPTIONS*/", "".join(options))
                .replace("/*PAGES*/", data)
                .replace("__FIRST__", first)
                .replace("__COUNT__", str(len(pages))))
    out.write_text(page, encoding="utf-8")
    print(f"narrate: wrote {out} ({len(pages)} walkthroughs in {len(options)} feature groups)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(FOLDER / "all.html"))
    build(Path(ap.parse_args().out))


if __name__ == "__main__":
    main()
