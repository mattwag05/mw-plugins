#!/usr/bin/env python3
"""Install core skills from a pinned commit and link them into every agent runtime.

  sync_skills.py [--ref REF] [--apply]    plan (default) or apply an install
  sync_skills.py check [--ref REF]        drift check: exit 0 clean, 1 drift

Canonical install: <home>/.agents/skills/<name> (Codex and Pi read this layout).
Runtime links, for each runtime directory that exists on this host: <home>/.claude/skills, <home>/.pi/agent/skills.
Hermes manages its own skills (<home>/.hermes/skills, <home>/.hermes/profiles/<p>/skills, except "default"):
a core skill is copied in once as a writable directory (an old core symlink becomes that copy). After that the
sync never touches it, and neither retire, --replace-conflicts nor check looks at Hermes skill dirs.
With --blocks, the agent-core block goes into ~/AGENTS.md, Pi and Codex AGENTS.md, and the end of
each Hermes profile's existing SOUL.md. ~/.claude/CLAUDE.md gets a pointer block that imports ~/AGENTS.md.
Content comes from `git archive <ref>`, so uncommitted edits are never installed.
Installed skills are read-only, folders included, so an agent cannot edit the shared copy by
accident; edit the source here and sync. --apply unlocks what it replaces.
Anything replaced is moved to <home>/backups/<timestamp>-core-skill-sync/. A directory
holding nested skills (a category), or a non-Hermes runtime that already has a skill with the same
name, is never touched: it is reported as a conflict (two same-named skills hide each other).
A category with no skill of its own gets the core link inside it. With --replace-conflicts, a
same-named skill elsewhere in a non-Hermes runtime is backed up and removed (its siblings stay) and the core skill linked.
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = "plugins/core/skills"
MANIFEST = ".core-sync.json"
EXCLUDE = {"evals", "__pycache__", ".DS_Store"}
retired = set()  # filled by export_ref from plugins/core/RETIRED at the ref


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


def export_ref(ref, dest):
    """Extract plugins/core/skills at ref into dest; return (commit, {name: path})."""
    commit = git("rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()
    try:
        data = git("archive", commit, SRC)
    except subprocess.CalledProcessError:
        sys.exit(f"error: {ref} ({commit[:10]}) has no {SRC}; pick a ref that contains the core skills")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        tar.extractall(dest, filter="data") if sys.version_info >= (3, 12) else tar.extractall(dest)
    root = Path(dest) / SRC
    skills = {p.name: p for p in sorted(root.iterdir()) if (p / "SKILL.md").is_file()}
    try:
        text = git("show", f"{commit}:plugins/core/RETIRED").decode()
    except subprocess.CalledProcessError:
        text = ""
    retired.clear()
    retired.update(l.strip() for l in text.splitlines() if l.strip() and not l.startswith("#"))
    for p in skills.values():
        for junk in [q for q in p.rglob("*") if q.name in EXCLUDE]:
            if not junk.exists():
                continue  # already removed with an excluded parent
            shutil.rmtree(junk) if junk.is_dir() else junk.unlink()
    return commit, skills


def tree_hash(path):
    h = hashlib.sha256()
    for f in sorted(p for p in Path(path).rglob("*") if p.is_file()):
        h.update(str(f.relative_to(path)).encode() + b"\0" + str(os.access(f, os.X_OK)).encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def runtime_dirs(home):
    """Non-Hermes runtimes, kept in sync by symlink. A runtime is present if its parent exists."""
    return [d for d in (home / ".claude/skills", home / ".pi/agent/skills") if d.parent.is_dir()]


def hermes_dirs(home):
    """Hermes skill dirs: seeded once, then owned by Hermes."""
    dirs = [home / ".hermes/skills"]
    profiles = home / ".hermes/profiles"
    if profiles.is_dir():
        dirs += [p / "skills" for p in sorted(profiles.iterdir()) if p.is_dir() and p.name != "default"]
    return [d for d in dirs if d.parent.is_dir()]


def link_path(rdir, name):
    """Where the core link for name lives: a category dir with no skill of its own holds it inside."""
    top = rdir / name
    return top / name if top.is_dir() and not top.is_symlink() and not (top / "SKILL.md").exists() else top


def plan(home, skills, keep_retired=False, replace_conflicts=False):
    canon = home / ".agents/skills"
    actions = []
    for name, src in skills.items():
        dest = canon / name
        if dest.is_symlink() or not dest.exists():
            actions.append(("install", name, src, dest))
        elif not is_single_skill(dest):
            actions.append(("conflict", name, src, dest))
        elif tree_hash(dest) != tree_hash(src):
            actions.append(("update", name, src, dest))
    for rdir in ([] if keep_retired else [canon] + runtime_dirs(home)):
        for name in sorted(retired - set(skills)):
            old = rdir / name
            if old.is_symlink() or (old.exists() and is_single_skill(old)):
                actions.append(("retire", name, None, old))
            elif link_path(rdir, name) != old and link_path(rdir, name).is_symlink():
                actions.append(("retire", name, None, link_path(rdir, name)))
            elif old.exists():
                actions.append(("conflict", name, None, old))
    for rdir in runtime_dirs(home):
        taken = names_in(rdir)
        for name in skills:
            top, target = rdir / name, canon / name
            freed = False  # the skill at a category root is being displaced, so the category takes the link inside
            if replace_conflicts:
                # Matt, 2026-11-15: core replaces a same-named Hermes skill; siblings in its category stay.
                for d in taken.get(name, ()):
                    if d == top and is_single_skill(d):
                        continue  # replace-dir below handles it
                    actions.append(("displace", name, None, d if is_single_skill(d) else d / "SKILL.md"))
                    freed = freed or d == top
                taken[name] = [d for d in taken.get(name, ()) if d == top and is_single_skill(d)]
            link = top / name if freed else link_path(rdir, name)
            ours = link.is_symlink() and Path(os.readlink(link)) == target
            if any(d != link for d in taken.get(name, ())):
                # Another skill here already uses this name; two same-named skills hide each other in Hermes.
                actions.append(("unlink" if ours else "conflict", name, target, link))
                continue
            if ours:
                continue
            if link.is_symlink():
                kind = "relink"
            elif not link.exists():
                kind = "link"
            elif is_single_skill(link):
                kind = "replace-dir"
            else:
                kind = "conflict"  # a category or composite skill (for example Hermes research/): never replace
            actions.append((kind, name, target, link))
    seeded = set(read_manifest(canon).get("seeded", []))
    for rdir in hermes_dirs(home):
        taken = names_in(rdir)
        for name, src in skills.items():
            link = link_path(rdir, name)
            if link.is_symlink() and Path(os.readlink(link)) == canon / name:
                # An earlier sync's link; with a same-named skill elsewhere, a copy would hide it.
                actions.append(("unlink" if taken.get(name) else "seed", name, src, link))
            elif not link.is_symlink() and not link.exists() and not taken.get(name) and str(link) not in seeded:
                actions.append(("seed", name, src, link))  # written once: a copy Hermes later deletes stays deleted
        for name in sorted(retired - set(skills)):
            link = link_path(rdir, name)
            if link.is_symlink() and Path(os.readlink(link)) == canon / name:
                actions.append(("unlink", name, None, link))  # our link to a retired skill would dangle
    return actions


def read_manifest(canon):
    try:
        return json.loads((canon / MANIFEST).read_text())
    except (OSError, ValueError):
        return {}


def names_in(rdir):
    """{frontmatter name: [dirs]} for real skills under rdir, not following symlinks (core links are symlinks)."""
    names = {}
    if not rdir.is_dir():
        return names
    for root, dirs, files in os.walk(rdir):
        if "SKILL.md" not in files or Path(root) == rdir:
            continue
        with open(Path(root) / "SKILL.md", errors="ignore") as f:
            head = f.read(2000)
        for line in head.splitlines()[1:]:
            if line.strip() == "---":
                break
            if line.startswith("name:"):
                names.setdefault(line.split(":", 1)[1].strip().strip("\"'"), []).append(Path(root))
    return names


def is_single_skill(path):
    """A plain skill dir: SKILL.md at the top and no nested skills that replacing it would hide."""
    if not (path / "SKILL.md").is_file():
        return False
    return not any(p.name in ("SKILL.md", "DESCRIPTION.md") and p.parent != path for p in path.rglob("*"))


def set_writable(skill, on):
    """Folders too: a tool that writes a temp file and renames it over the target ignores the file's own mode."""
    for p in [skill, *skill.rglob("*")]:
        if not p.is_symlink():
            mode = p.stat().st_mode
            p.chmod(mode | 0o200 if on else mode & ~0o222)


def new_backup_dir(home, label):
    """A backup dir no earlier run used: two applies in one second must not merge (and overwrite) backups."""
    base = home / "backups" / f"{time.strftime('%Y%m%d-%H%M%S')}-{label}"
    path, n = base, 1
    while path.exists():
        n += 1
        path = base.with_name(f"{base.name}-{n}")
    return path


def apply(home, commit, ref, skills, actions, keep_retired=False):
    backup = new_backup_dir(home, "core-skill-sync")
    def stash(path):
        if path.is_symlink() or path.exists():
            rel = path.relative_to(home)
            (backup / rel).parent.mkdir(parents=True, exist_ok=True)
            if path.is_dir() and not path.is_symlink():
                set_writable(path, True)  # a read-only folder cannot be moved, and backups stay editable
            os.rename(path, backup / rel)
    for kind, name, src, dest in actions:
        if kind == "conflict":
            continue
        if kind == "unlink":
            dest.unlink()  # our own symlink; nothing to back up
            continue
        if kind in ("retire", "displace"):
            stash(dest)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if kind == "seed":
            if dest.is_symlink():
                dest.unlink()  # our own symlink; nothing to back up
            shutil.copytree(src, dest, symlinks=False)
            set_writable(dest, True)  # the export keeps the repo's modes; Hermes must be able to edit its copy
            continue
        stash(dest)
        if kind in ("install", "update"):
            shutil.copytree(src, dest, symlinks=False)
        else:
            os.symlink(src, dest)
    canon = home / ".agents/skills"
    for name in skills:
        if (canon / name).is_dir() and is_single_skill(canon / name):  # not a conflict that was kept as-is
            set_writable(canon / name, False)
    manifest = {
        "ref": ref, "commit": commit, "synced_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "skills": {n: tree_hash(canon / n) for n in skills},
        "links": [str(link_path(d, n)) for d in runtime_dirs(home) for n in skills
                  if link_path(d, n).is_symlink() and Path(os.readlink(link_path(d, n))) == canon / n],
        "conflicts": [str(dest) for kind, _, _, dest in actions if kind in ("conflict", "unlink")],
        "retired": [] if keep_retired else sorted(retired),
        "seeded": sorted(set(read_manifest(canon).get("seeded", [])) | {str(d) for k, _, _, d in actions if k == "seed"}),
    }
    (canon / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return backup if backup.exists() else None


def check(home, ref):
    canon = home / ".agents/skills"
    try:
        manifest = json.loads((canon / MANIFEST).read_text())
    except (OSError, ValueError):
        print(f"DRIFT no manifest at {canon / MANIFEST}: core skills were never synced here")
        return 1
    problems = []
    for name, want in manifest["skills"].items():
        dest = canon / name
        if not dest.is_dir() or dest.is_symlink():
            problems.append(f"{name}: missing from {canon}")
        elif tree_hash(dest) != want:
            problems.append(f"{name}: edited since sync (installed files differ from the manifest)")
    for link in manifest["links"]:
        link = Path(link)
        if not (link.is_symlink() and Path(os.readlink(link)) == canon / link.name):
            problems.append(f"{link}: not a link to {canon / link.name}")
    with tempfile.TemporaryDirectory() as tmp:
        commit, skills = export_ref(ref, tmp)
        stale = sorted(n for n, p in skills.items() if manifest["skills"].get(n) != tree_hash(p))
    for rdir in [canon] + runtime_dirs(home):
        for name in manifest.get("retired", []):
            old = rdir / name
            if (old.is_symlink() or old.exists()) and str(old) not in manifest.get("conflicts", []):
                problems.append(f"{old}: retired skill is back; rerun sync --apply")
    for c in manifest.get("conflicts", []):
        print(f"NOTE {c}: an existing skill with this name or a category is kept; core skill not linked there")
    if stale:
        problems.append(f"behind {ref} ({commit[:10]}): {', '.join(stale)} differ; run sync --ref {ref} --apply")
    problems += check_blocks(home, ref)
    for p in problems:
        print(f"DRIFT {p}")
    if not problems:
        print(f"OK {len(manifest['skills'])} core skills match {manifest['commit'][:10]} and {ref}; links intact")
    return 1 if problems else 0


# --- instruction blocks ------------------------------------------------------------------
BLOCK_START = "<!-- agent-core:start (managed by mw-plugins scripts/sync_skills.py; edit the source, not this block) -->"
BLOCK_END = "<!-- agent-core:end -->"
LEGACY = [("<!-- homelab-policy-20260910:start -->", "<!-- homelab-policy-20260910:end -->"),
          ("<!-- agentic-workflow-20260913:start -->", "<!-- agentic-workflow-20260913:end -->")]
BLOCKS_MANIFEST = ".core-blocks.json"
# AGENTS.md is the source; CLAUDE.md only imports it (Matt, 2026-12-17).
POINTER_BLOCK = f"{BLOCK_START}\n\n@~/AGENTS.md\n\n{BLOCK_END}\n"
# Hermes owns its seeded skill copies, so its block must not send it to the read-only shared ones.
SKILL_PATH = "read the one matching `~/.agents/skills/<name>/SKILL.md`"
HERMES_SKILL_PATH = "load the one matching skill from your own skills"


def instruction_files(home):
    files = [f for f in (home / "AGENTS.md", home / ".claude/CLAUDE.md", home / ".pi/agent/AGENTS.md", home / ".codex/AGENTS.md")
             if f.parent.is_dir()]
    # Hermes always loads only SOUL.md from a profile home (AGENTS.md is cwd project context). Never create a
    # SOUL.md: Hermes reseeds a missing one with its stock persona.
    profiles = home / ".hermes/profiles"
    souls = [home / ".hermes/SOUL.md"] + ([p / "SOUL.md" for p in sorted(profiles.iterdir())
                                         if p.is_dir() and p.name != "default"] if profiles.is_dir() else [])
    return files + [f for f in souls if f.is_file()]


def export_core(commit, dest):
    with tarfile.open(fileobj=io.BytesIO(git("archive", commit, "core")), mode="r:") as tar:
        tar.extractall(dest, filter="data") if sys.version_info >= (3, 12) else tar.extractall(dest)
    return Path(dest) / "core"


def render_block(core_dir, overlay):
    body = (core_dir / "AGENTS.md").read_text().strip()
    body = body.replace("`references/", "`~/.agents/core/references/")
    parts = [BLOCK_START, body] + ([overlay.strip()] if overlay.strip() else []) + [BLOCK_END]
    return "\n\n".join(parts) + "\n"


def cut(text, start, end):
    """Remove the first start...end marker block (with its trailing blank lines); return (text, found)."""
    i = text.find(start)
    j = text.find(end, i) if i >= 0 else -1
    if i < 0 or j < 0:
        return text, False
    j += len(end)
    while text[j:j + 1] == "\n":
        j += 1
    return text[:i] + text[j:], True


def splice(text, block, at_end=False):
    for start, end in LEGACY:
        text, _ = cut(text, start, end)
    start = BLOCK_START.split(" (")[0]
    i = text.find(start)
    j = text.find(BLOCK_END, i) if i >= 0 else -1
    if i >= 0 and j >= 0:
        after = text[j + len(BLOCK_END):].lstrip("\n")
        return text[:i] + block + ("\n" + after if after else "")
    if at_end:
        return text.rstrip("\n") + "\n\n" + block
    if text.startswith("# "):
        head, _, rest = text.partition("\n")
        return head + "\n\n" + block + ("\n" + rest.lstrip("\n") if rest.strip() else "")
    return block + ("\n" + text if text.strip() else "")


def block_text(text):
    i = text.find(BLOCK_START.split(" (")[0])
    j = text.find(BLOCK_END, i) if i >= 0 else -1
    return text[i:j + len(BLOCK_END)] + "\n" if i >= 0 and j >= 0 else None


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def variant_for(home, f, core_only):
    """'pointer' for CLAUDE.md, 'hermes-core' for a Hermes profile in --core-only (no host overlay), 'hermes-full' for other SOUL.md files, else 'full'."""
    if f == home / ".claude/CLAUDE.md":
        return "pointer"
    if f.name != "SOUL.md":
        return "full"
    name = "default" if f.parent == home / ".hermes" else f.parent.name  # ~/.hermes is the default profile
    return "hermes-core" if name in core_only else "hermes-full"


def plan_blocks(home, blocks, core_only):
    out = []
    for f in instruction_files(home):
        old = f.read_text() if f.exists() else ""
        new = splice(old, blocks[variant_for(home, f, core_only)], at_end=f.name == "SOUL.md")
        if new != old:
            out.append((f, old, new))
    return out


def apply_blocks(home, commit, core_dir, blocks, core_only, overlay_path, changes):
    backup = new_backup_dir(home, "core-blocks")
    dest = home / ".agents/core"
    if dest.exists():
        (backup / ".agents").mkdir(parents=True, exist_ok=True)
        os.rename(dest, backup / ".agents/core")
    shutil.copytree(core_dir, dest)
    for f, old, new in changes:
        if f.exists():
            (backup / f.relative_to(home)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, backup / f.relative_to(home))
        tmp = f.with_name(f.name + ".core-tmp")
        tmp.write_text(new)
        os.replace(tmp, f)
    manifest = {"commit": commit, "overlay": str(overlay_path) if overlay_path else None,
                "blocks": {v: sha(b) for v, b in blocks.items()},
                "files": {str(f): variant_for(home, f, core_only) for f in instruction_files(home)}}
    (dest / BLOCKS_MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return backup if backup.exists() else None


def check_blocks(home, ref):
    try:
        manifest = json.loads((home / ".agents/core" / BLOCKS_MANIFEST).read_text())
    except (OSError, ValueError):
        return []  # blocks were never installed on this host
    problems = []
    for f, variant in manifest["files"].items():
        f = Path(f)
        got = block_text(f.read_text()) if f.exists() else None
        if got is None:
            problems.append(f"{f}: agent-core block missing")
        elif sha(got) != manifest["blocks"][variant]:
            problems.append(f"{f}: agent-core block edited since sync")
    overlay = Path(manifest["overlay"]).read_text() if manifest.get("overlay") else ""
    with tempfile.TemporaryDirectory() as tmp:
        commit = git("rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()
        core_dir = export_core(commit, tmp)
        if sha(render_block(core_dir, overlay)) != manifest["blocks"]["full"] or \
                sha(render_block(core_dir, "")) != manifest["blocks"]["core"]:
            problems.append(f"agent-core block is behind {ref} or the overlay changed; rerun sync --blocks --apply")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", nargs="?", choices=["sync", "check"], default="sync")
    # main, not HEAD: a feature-branch checkout must not install or report drift against unmerged work.
    ap.add_argument("--ref", default="main", help="git ref to install from (default main; recorded as a commit)")
    ap.add_argument("--apply", action="store_true", help="make the changes (default: print the plan only)")
    ap.add_argument("--blocks", action="store_true", help="also write the agent-core block into each runtime's instruction file")
    ap.add_argument("--overlay", type=Path, help="host overlay appended inside the block (private, per host)")
    ap.add_argument("--core-only", default="", help="comma-separated Hermes profiles (\"default\" is ~/.hermes) that get the core block without the overlay")
    ap.add_argument("--keep-retired", action="store_true",
                    help="leave retired skill names in place (a host whose tooling still pins them)")
    ap.add_argument("--replace-conflicts", action="store_true",
                    help="back up and remove a same-named skill elsewhere in a non-Hermes runtime (siblings stay), then link the core skill")
    ap.add_argument("--home", type=Path, default=Path.home(), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    home = args.home.resolve()
    if args.command == "check":
        return check(home, args.ref)
    with tempfile.TemporaryDirectory() as tmp:
        commit, skills = export_ref(args.ref, tmp)
        actions = plan(home, skills, args.keep_retired, args.replace_conflicts)
        changes = sum(a[0] != "conflict" for a in actions)
        print(f"core skills at {args.ref} = {commit[:10]}: {len(skills)} skills, {changes} changes, "
              f"{len(actions) - changes} conflicts kept as-is")
        for kind, name, src, dest in actions:
            print(f"  {kind:<11} {dest}" + (f" -> {src}" if kind not in ("install", "update", "retire", "displace", "seed") else "")
              + (" (backed up, then removed)" if kind == "displace" else ""))
        if args.blocks:
            core_dir = export_core(commit, tmp)
            overlay = args.overlay.read_text() if args.overlay else ""
            blocks = {"full": render_block(core_dir, overlay), "core": render_block(core_dir, ""),
                      "pointer": POINTER_BLOCK}
            blocks.update({"hermes-" + v: blocks[v].replace(SKILL_PATH, HERMES_SKILL_PATH) for v in ("full", "core")})
            core_only = {p.strip() for p in args.core_only.split(",") if p.strip()}
            bchanges = plan_blocks(home, blocks, core_only)
            print(f"agent-core block ({len(blocks['full'].split())} words; core-only {len(blocks['core'].split())}): "
                  f"{len(bchanges)} instruction files change")
            for f, old, _ in bchanges:
                print(f"  {'block' if old else 'create':<11} {f}")
        backup = apply(home, commit, args.ref, skills, actions, args.keep_retired) if args.apply else None
        if args.apply and args.blocks:
            bb = apply_blocks(home, commit, core_dir, blocks, core_only,
                              args.overlay.resolve() if args.overlay else None, bchanges)
            print(f"blocks applied; backups in {bb}" if bb else "blocks applied")
        if args.apply:
            print(f"applied; backups in {backup}" if backup else "applied; nothing replaced")
        if not args.apply:
            print("dry run; rerun with --apply to make these changes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
