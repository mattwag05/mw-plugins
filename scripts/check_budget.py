#!/usr/bin/env python3
"""Warn when core prose outgrows its character caps. Always exits 0: owner chose warn, not block."""
import argparse
import re
from pathlib import Path


def split(text):
    m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    return (m.group(1), text[m.end():]) if m else ("", text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--overlay")
    a = ap.parse_args()
    root = Path(a.root)
    over = 0

    def check(label, n, cap):
        nonlocal over
        if n > cap:
            over += 1
            print("WARN %s: %d chars, cap %d" % (label, n, cap))

    agents = root / "core/AGENTS.md"
    if agents.exists():
        check("core/AGENTS.md", len(agents.read_text(encoding="utf-8")), 3600)
    for p in sorted(root.glob("plugins/core/skills/*/SKILL.md")):
        fm, body = split(p.read_text(encoding="utf-8"))
        rel = str(p.relative_to(root))
        check(rel, len(body), 4000)
        m = re.search(r"^description:\s*(.*)$", fm, re.M)
        if m:
            check(rel + " description", len(m.group(1).strip().strip("\"'")), 300)
    if a.overlay:
        check(a.overlay, len(Path(a.overlay).read_text(encoding="utf-8")), 1800)
    print("check_budget: %d over cap" % over)


if __name__ == "__main__":
    main()
