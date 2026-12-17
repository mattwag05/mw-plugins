#!/usr/bin/env python3
"""Fail when live authored text points at files, skills, or retired names that do not exist."""
import argparse
import re
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    root = Path(ap.parse_args().root)
    core = root / "core"
    skills = root / "plugins/core/skills"
    files = [core / "AGENTS.md"] + sorted(core.glob("references/*.md")) + sorted(skills.glob("*/SKILL.md"))
    retired = []
    rf = root / "plugins/core/RETIRED"
    if rf.exists():
        retired = [l.strip() for l in rf.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith("#")]
    bad = []
    for f in files:
        if not f.exists():
            continue
        text = f.read_text(encoding="utf-8")
        rel = f.relative_to(root)
        for tok in re.findall(r"`([^`\s]+)`", text):
            if "<" in tok:  # placeholder in prose, not a path
                continue
            m = re.match(r"~/\.agents/skills/([^/]+)", tok)
            if m and not (skills / m.group(1)).is_dir():
                bad.append("%s: missing skill dir %s" % (rel, tok))
            m = re.match(r"(?:~/\.agents/core/|(?=references/))(.+)", tok)
            # A skill's own references/ dir is valid inside its SKILL.md.
            if m and not (core / m.group(1)).is_file() and not (f.name == "SKILL.md" and (f.parent / tok).is_file()):
                bad.append("%s: missing file %s" % (rel, tok))
            if f.name == "SKILL.md" and tok.startswith("scripts/") \
                    and not (f.parent / tok).exists() and not (root / tok).exists():
                bad.append("%s: missing script %s" % (rel, tok))
        for name in retired:
            if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(name), text):
                bad.append("%s: retired name %s" % (rel, name))
    print("\n".join(bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
