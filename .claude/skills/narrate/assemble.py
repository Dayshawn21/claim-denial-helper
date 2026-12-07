"""Build a narrated walkthrough page from a scenes file, and check it.

Usage:
    python .claude/skills/narrate/assemble.py SCENES_JS --title "Feature 4" \
        --out var/walkthroughs/feature-04.html --covers backend/x.py tests/test_x.py ...
    python .claude/skills/narrate/assemble.py --check-stale

SCENES_JS holds one statement, `const S=[...];` (format in SKILL.md).
Checks with Node that every scene is well formed and the page script parses,
then writes OUT_HTML, saves the scenes beside it (feature-04.scenes.js) and
records in manifest.json which project files the page covers, with a SHA-256 of
each. Exits 1, writing nothing, on any problem.

--check-stale lists every recorded walkthrough whose covered files changed or
disappeared since it was built. It always exits 0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template.html"
ROOT = HERE.parents[2]
DEFAULT_DIR = ROOT / "var" / "walkthroughs"
MANIFEST = "manifest.json"

# Runs in Node against the scenes file. Prints a JSON list of problems.
VALIDATOR = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
const problems = [];
let S;
try { S = new Function(src + "\nreturn S;")(); }
catch (e) { console.log(JSON.stringify(["scenes do not run: " + e.message])); process.exit(0); }
if (!Array.isArray(S) || S.length < 3) problems.push("S must be an array with an intro, at least one piece and a wrap-up");
(S || []).forEach((s, i) => {
  const at = `scene ${i} (${s && s.t})`;
  if (!s || typeof s.t !== "string" || !s.t) problems.push(`${at}: missing title t`);
  if (!s || typeof s.v !== "string" || !s.v.trim()) problems.push(`${at}: missing visual v`);
  if (!s || !Array.isArray(s.n) || !s.n.length) { problems.push(`${at}: missing narration n`); return; }
  const keys = new Set([...(s.v || "").matchAll(/data-k="([^"]+)"/g)].map(m => m[1]));
  s.n.forEach((l, j) => {
    if (!Array.isArray(l) || typeof l[0] !== "string" || !l[0]) { problems.push(`${at} line ${j}: must be [text, cue, say?]`); return; }
    if (l[1] && !keys.has(l[1])) problems.push(`${at} line ${j}: cue "${l[1]}" has no data-k="${l[1]}" in the visual`);
    if (l[2] !== undefined && typeof l[2] !== "string") problems.push(`${at} line ${j}: say must be a string`);
  });
});
console.log(JSON.stringify(problems));
"""


def fail(msg: str) -> None:
    print(f"narrate: {msg}", file=sys.stderr)
    sys.exit(1)


def _sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def _covers(paths: list[str]) -> dict[str, str]:
    out = {}
    for p in paths:
        full = (ROOT / p) if not Path(p).is_absolute() else Path(p)
        if not full.is_file():
            fail(f"--covers file not found: {p}")
        out[_rel(full)] = _sha(full)
    return dict(sorted(out.items()))


def _load_manifest(folder: Path) -> dict:
    m = folder / MANIFEST
    return json.loads(m.read_text(encoding="utf-8")) if m.exists() else {}


def check_stale(folder: Path) -> None:
    manifest = _load_manifest(folder)
    if not manifest:
        print(f"narrate: no walkthroughs recorded in {folder / MANIFEST}")
        return
    stale = 0
    for name, w in sorted(manifest.items()):
        changed = [f for f, h in w["covers"].items() if _sha(ROOT / f) != h]
        if changed:
            stale += 1
            print(f"STALE {name} ({w['title']}): " + ", ".join(
                f + ("" if (ROOT / f).is_file() else " (deleted)") for f in changed))
    if not stale:
        print(f"narrate: all {len(manifest)} walkthroughs are current")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenes", nargs="?")
    ap.add_argument("--title", help='e.g. "Feature 4"')
    ap.add_argument("--out")
    ap.add_argument("--covers", nargs="+", default=[],
                    help="project files the walkthrough explains (code, tests, data)")
    ap.add_argument("--check-stale", action="store_true")
    args = ap.parse_args()

    if args.check_stale:
        check_stale(Path(args.out).parent if args.out else DEFAULT_DIR)
        return
    if not (args.scenes and args.title and args.out and args.covers):
        fail("building needs SCENES_JS, --title, --out and --covers")
    covers = _covers(args.covers)

    node = shutil.which("node")
    if not node:
        fail("Node is required to check the page; install it or put it on PATH.")

    scenes = Path(args.scenes).read_text(encoding="utf-8").strip()
    if not scenes.startswith("const S=["):
        fail("the scenes file must start with: const S=[")
    if "</script" in scenes.lower():
        fail("the scenes file must not contain </script>")

    with tempfile.TemporaryDirectory() as tmp:
        sc = Path(tmp) / "scenes.js"
        sc.write_text(scenes, encoding="utf-8")
        r = subprocess.run([node, "-e", VALIDATOR, str(sc)], capture_output=True, text=True, encoding="utf-8")
        try:
            problems = json.loads(r.stdout.strip() or '["validator produced no output: ' + r.stderr.strip().replace('"', "'") + '"]')
        except json.JSONDecodeError:
            problems = [f"validator output unreadable: {r.stdout!r} {r.stderr!r}"]
        if problems:
            fail("scene problems:\n  - " + "\n  - ".join(problems))

        key = re.sub(r"[^a-z0-9]+", "-", args.title.lower()).strip("-") or "walkthrough"
        page = (TEMPLATE.read_text(encoding="utf-8")
                .replace("__TITLE__", args.title)
                .replace("__KEY__", "narrate-" + key)
                .replace("/*SCENES*/", scenes))

        script = page.split("<script>")[-1].split("</script>")[0]
        js = Path(tmp) / "page.js"
        js.write_text(script, encoding="utf-8")
        r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            fail("page script does not parse:\n" + r.stderr)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    saved = out.with_name(out.stem + ".scenes.js")
    if Path(args.scenes).resolve() != saved.resolve():
        saved.write_text(scenes + "\n", encoding="utf-8")
    manifest = _load_manifest(out.parent)
    manifest[out.stem] = {"title": args.title, "page": out.name, "scenes": saved.name,
                          "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "covers": covers}
    (out.parent / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    n_lines = len(re.findall(r'^\s*\["', scenes, re.M))
    print(f"narrate: wrote {out} ({n_lines} narration lines, script parses, all cues found); "
          f"scenes saved to {saved.name}; {len(covers)} covered files recorded")


if __name__ == "__main__":
    main()
