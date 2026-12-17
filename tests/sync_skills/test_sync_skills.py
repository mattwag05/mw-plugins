import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import sync_skills  # noqa: E402


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = sync_skills.main(list(argv))
    return code, out.getvalue()


def edit(path, text):
    """Overwrite an installed file the way a determined user would: unlock it first."""
    path.chmod(0o644)
    path.write_text(text)


def snapshot(root):
    return sorted((str(p.relative_to(root)), p.is_symlink()) for p in Path(root).rglob("*"))


def tree_files(root):
    return sorted((str(p.relative_to(root)), p.read_bytes()) for p in Path(root).rglob("*") if p.is_file())


class SyncSkillsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        h = self.home = Path(self.tmp.name).resolve()
        for d in (".claude/skills", ".pi/agent/skills", ".hermes/skills", ".hermes/profiles/default",
                  ".hermes/profiles/theo/skills/tdd", ".agents/skills/tdd"):
            (h / d).mkdir(parents=True)
        (h / ".agents/skills/tdd/SKILL.md").write_text("old pocock tdd\n")
        (h / ".hermes/profiles/theo/skills/tdd/SKILL.md").write_text("theo copy\n")
        self.args = ("--home", str(h))

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_changes_nothing(self):
        before = snapshot(self.home)
        code, out = run(*self.args)
        self.assertEqual(code, 0)
        self.assertIn("dry run", out)
        self.assertEqual(snapshot(self.home), before)

    def test_apply_installs_links_backs_up_and_is_idempotent(self):
        code, out = run(*self.args, "--apply")
        self.assertEqual(code, 0, out)
        canon = self.home / ".agents/skills"
        self.assertNotEqual((canon / "tdd/SKILL.md").read_text(), "old pocock tdd\n")
        self.assertFalse((canon / "debug/evals").exists(), "evals must not be installed")
        for rdir in (".claude/skills", ".pi/agent/skills"):
            link = self.home / rdir / "review"
            self.assertTrue(link.is_symlink() and Path(os.readlink(link)) == canon / "review", rdir)
        for rdir in (".hermes/skills", ".hermes/profiles/theo/skills"):
            self.assertTrue((self.home / rdir / "review/SKILL.md").is_file(), rdir)
        self.assertFalse((self.home / ".hermes/profiles/default/skills").exists())
        backups = list((self.home / "backups").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / ".agents/skills/tdd/SKILL.md").read_text(), "old pocock tdd\n")
        self.assertEqual((self.home / ".hermes/profiles/theo/skills/tdd/SKILL.md").read_text(), "theo copy\n")
        code, out = run(*self.args)
        self.assertIn(" 0 changes", out)
        code, out = run("check", *self.args)
        self.assertEqual(code, 0)
        self.assertIn(" and main;", out)  # default ref is main, not the checked-out branch

    def test_category_dir_is_never_replaced(self):
        cat = self.home / ".hermes/skills/research"
        (cat / "grounded-citations").mkdir(parents=True)
        (cat / "SKILL.md").write_text("category skill\n")
        (cat / "grounded-citations/SKILL.md").write_text("nested\n")
        code, out = run(*self.args, "--apply")
        self.assertEqual(code, 0, out)
        self.assertFalse(cat.is_symlink())
        self.assertEqual((cat / "grounded-citations/SKILL.md").read_text(), "nested\n")
        self.assertTrue((self.home / ".pi/agent/skills/research").is_symlink())
        code, out = run("check", *self.args)
        self.assertEqual(code, 0, out)
        self.assertIn(" 0 changes", run(*self.args)[1])

    def test_same_name_elsewhere_is_a_conflict_and_our_link_is_removed(self):
        theo = self.home / ".hermes/profiles/theo/skills"
        (theo / "software-development/plan").mkdir(parents=True)
        (theo / "software-development/plan/SKILL.md").write_text("---\nname: plan\ndescription: x\n---\n")
        (theo / "plan").symlink_to(self.home / ".agents/skills/plan")  # left by an earlier sync
        code, out = run(*self.args, "--apply")
        self.assertEqual(code, 0, out)
        self.assertFalse((theo / "plan").is_symlink(), "our same-named link must be removed")
        self.assertFalse((theo / "tdd").is_symlink(), "Hermes owns a plain copy at the link path")
        self.assertEqual((theo / "tdd/SKILL.md").read_text(), "theo copy\n")
        self.assertTrue((self.home / ".pi/agent/skills/plan").is_symlink())
        self.assertEqual(run("check", *self.args)[0], 0)
        self.assertIn(" 0 changes", run(*self.args)[1])

    def _talia_and_iris(self):
        h = self.home
        talia = h / ".hermes/skills/research"  # SKILL.md at a category root, plus siblings
        (talia / "llm-wiki").mkdir(parents=True)
        (talia / "references").mkdir()
        (talia / "SKILL.md").write_text("---\nname: research\n---\nhermes research\n")
        (talia / "llm-wiki/SKILL.md").write_text("---\nname: llm-wiki\n---\n")
        (talia / "DESCRIPTION.md").write_text("cat\n")
        iris = h / ".hermes/profiles/iris/skills/research"  # category with no skill of its own
        (iris / "arxiv").mkdir(parents=True)
        (iris / "DESCRIPTION.md").write_text("cat\n")
        (iris / "arxiv/SKILL.md").write_text("---\nname: arxiv\n---\n")
        theo = h / ".hermes/profiles/theo/skills/software-development/plan"
        theo.mkdir(parents=True)
        (theo / "SKILL.md").write_text("---\nname: plan\n---\ntheo plan\n")
        return talia, iris, theo

    def test_category_without_own_skill_gets_the_link_inside(self):
        _, iris, _ = self._talia_and_iris()
        code, out = run(*self.args, "--apply")
        self.assertEqual(code, 0, out)
        link = iris / "research"
        self.assertTrue((link / "SKILL.md").is_file() and not link.is_symlink())
        self.assertTrue((iris / "arxiv/SKILL.md").is_file())
        self.assertIn(" 0 changes", run(*self.args)[1])
        code, out = run("check", *self.args)
        self.assertEqual(code, 0, out)
        self.assertIn("OK", out)

    def test_same_name_skill_is_untouched_without_the_flag(self):
        talia, _, theo = self._talia_and_iris()
        before = snapshot(self.home / ".hermes")
        run(*self.args, "--apply")
        self.assertIn("hermes research", (talia / "SKILL.md").read_text())
        self.assertTrue((theo / "SKILL.md").is_file())
        self.assertFalse((self.home / ".hermes/profiles/theo/skills/plan").exists())

    def test_replace_conflicts_never_touches_hermes_but_still_displaces_elsewhere(self):
        talia, _, theo = self._talia_and_iris()
        claude = self.home / ".claude/skills/software-development/plan"
        claude.mkdir(parents=True)
        (claude / "SKILL.md").write_text("---\nname: plan\n---\nclaude plan\n")
        kept = {d: tree_files(d) for d in (talia, theo)}
        code, out = run(*self.args, "--replace-conflicts", "--apply")
        self.assertEqual(code, 0, out)
        self.assertEqual({d: tree_files(d) for d in kept}, kept, "Hermes skills stay byte-identical")
        self.assertFalse([l for l in out.splitlines() if "displace" in l and ".hermes" in l], out)
        for p, text in ((talia / "SKILL.md", "hermes research"), (theo / "SKILL.md", "theo plan")):
            self.assertIn(text, p.read_text())
        self.assertFalse(claude.exists(), "non-Hermes runtimes still displace")
        self.assertTrue((self.home / ".claude/skills/plan").is_symlink())
        self.assertEqual(run("check", *self.args)[0], 0)
        self.assertIn(" 0 changes", run(*self.args, "--replace-conflicts")[1])

    def test_retired_names_are_moved_out_and_stay_out(self):
        h = self.home
        (h / ".agents/skills/triage").mkdir()
        (h / ".agents/skills/triage/SKILL.md").write_text("old triage\n")
        (h / ".pi/agent/skills/triage").symlink_to(h / ".agents/skills/triage")
        (h / ".hermes/profiles/theo/skills/triage").mkdir()
        (h / ".hermes/profiles/theo/skills/triage/SKILL.md").write_text("theo triage\n")  # Hermes owns it
        code, out = run(*self.args, "--apply")
        self.assertEqual(code, 0, out)
        for p in (".agents/skills/triage", ".pi/agent/skills/triage"):
            self.assertFalse((h / p).exists() or (h / p).is_symlink(), p)
        self.assertEqual((h / ".hermes/profiles/theo/skills/triage/SKILL.md").read_text(), "theo triage\n")
        self.assertEqual(run("check", *self.args)[0], 0)
        (h / ".pi/agent/skills/triage").mkdir()
        (h / ".pi/agent/skills/triage/SKILL.md").write_text("back again\n")
        code, out = run("check", *self.args)
        self.assertEqual(code, 1)
        self.assertIn("retired skill is back", out)

    def test_blocks_splice_preserve_text_and_detect_edits(self):
        h = self.home
        claude = h / ".claude/CLAUDE.md"
        claude.write_text("# Global\n\n<!-- homelab-policy-20260910:start -->\nold policy\n"
                          "<!-- homelab-policy-20260910:end -->\n\n## Mine\nkeep me\n")
        soul = h / ".hermes/profiles/theo/SOUL.md"
        soul.write_text("I am Theo.\n")
        overlay = h / "overlay.md"
        overlay.write_text("## Host\nhost rule\n")
        args = (*self.args, "--blocks", "--overlay", str(overlay))
        talia = h / ".hermes/SOUL.md"
        talia.write_text("I am Talia.\n")
        code, out = run(*args, "--apply")
        self.assertEqual(code, 0, out)
        text = claude.read_text()
        self.assertTrue(text.startswith("# Global\n\n<!-- agent-core:start"))
        self.assertNotIn("old policy", text)
        self.assertIn("\n@~/AGENTS.md\n", text)
        self.assertNotIn("host rule", text)
        root = (h / "AGENTS.md").read_text()
        self.assertIn("host rule", root)
        self.assertIn("~/.agents/core/references/beads.md", root)
        self.assertTrue(text.rstrip().endswith("## Mine\nkeep me"))
        self.assertTrue((h / ".agents/core/references/beads.md").is_file())
        theo = soul
        self.assertTrue(theo.read_text().startswith("I am Theo.\n\n<!-- agent-core:start"))
        self.assertFalse((h / ".hermes/profiles/sage/SOUL.md").exists())
        self.assertFalse((h / ".hermes/profiles/theo/AGENTS.md").exists())
        self.assertIn("host rule", talia.read_text())
        run(*args, "--core-only", "theo,default", "--apply")
        self.assertNotIn("host rule", talia.read_text(), "default names ~/.hermes")
        run(*args, "--core-only", "theo", "--apply")
        self.assertNotIn("host rule", theo.read_text())
        self.assertIn("host rule", (h / "AGENTS.md").read_text())
        self.assertEqual(run("check", *self.args)[0], 0)
        args = (*args, "--core-only", "theo")
        self.assertIn("0 instruction files change", run(*args)[1])
        self.assertEqual(run("check", *self.args)[0], 0)
        claude.write_text(claude.read_text() + "\nmore of mine\n")  # outside the block: fine
        self.assertEqual(run("check", *self.args)[0], 0)
        root = h / "AGENTS.md"
        root.write_text(root.read_text().replace("host rule", "host rule, edited"))
        code, out = run("check", *self.args)
        self.assertEqual(code, 1)
        self.assertIn("block edited since sync", out)
        claude.write_text(claude.read_text().replace("@~/AGENTS.md", "@~/OTHER.md"))  # pointer is checked too
        self.assertIn(f"{claude}: agent-core block edited", run("check", *self.args)[1])
        overlay.write_text("## Host\nnew rule\n")
        run(*args, "--apply")
        self.assertIn("new rule", root.read_text())
        self.assertIn("@~/AGENTS.md", claude.read_text())
        self.assertIn("more of mine", claude.read_text())

    def test_two_applies_in_the_same_second_do_not_collide(self):
        from unittest import mock
        (self.home / ".hermes/profiles/theo/SOUL.md").write_text("I am Theo.\n")
        args = (*self.args, "--blocks")
        with mock.patch.object(sync_skills.time, "strftime", return_value="20990101-000000"):
            self.assertEqual(run(*args, "--apply")[0], 0)
            (self.home / ".hermes/profiles/theo/SOUL.md").write_text("I am Theo, edited.\n")
            edit(self.home / ".agents/skills/review/SKILL.md", "edited\n")
            self.assertEqual(run(*args, "--apply")[0], 0)
        souls = sorted(p.read_text() for p in (self.home / "backups").rglob("SOUL.md"))
        self.assertIn("I am Theo.\n", souls, "the first backup of SOUL.md must survive the second apply")
        self.assertTrue(any("edited" in t for t in souls))

    def test_keep_retired_leaves_pinned_skills_alone(self):
        (self.home / ".agents/skills/triage").mkdir()
        (self.home / ".agents/skills/triage/SKILL.md").write_text("pinned triage\n")
        code, out = run(*self.args, "--keep-retired", "--apply")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.home / ".agents/skills/triage/SKILL.md").read_text(), "pinned triage\n")
        self.assertEqual(run("check", *self.args)[0], 0)

    def test_installed_skills_are_read_only_and_sync_can_still_replace_them(self):
        run(*self.args, "--apply")
        canon = self.home / ".agents/skills"
        via_link = self.home / ".claude/skills/closeout"
        with self.assertRaises(PermissionError):
            (via_link / "SKILL.md").write_text("agent edit\n")
        with self.assertRaises(PermissionError):  # Hermes writes a temp file beside the target, then renames it
            (via_link / "references/.tmp_x").write_text("agent edit\n")
        (canon / "my-own-skill").mkdir()  # the parent stays writable for skills that are not ours

        # An install from before this change is writable and unchanged: the next apply locks it.
        for p in (canon / "closeout", canon / "closeout/SKILL.md"):
            p.chmod(p.stat().st_mode | 0o200)
        self.assertIn(" 0 changes", run(*self.args, "--apply")[1])
        self.assertFalse((canon / "closeout").stat().st_mode & 0o222)

        edit(canon / "closeout/SKILL.md", "edited\n")
        self.assertEqual(run(*self.args, "--apply")[0], 0)
        self.assertEqual(run("check", *self.args)[0], 0)
        backup = next((self.home / "backups").rglob("closeout/SKILL.md"))
        self.assertEqual(backup.read_text(), "edited\n")
        self.assertTrue(backup.parent.stat().st_mode & 0o200, "a backup must stay easy to edit and delete")

    def test_seed_writes_a_writable_real_copy_into_an_empty_hermes_dir(self):
        run(*self.args, "--apply")
        canon = self.home / ".agents/skills"
        seeded = self.home / ".hermes/skills/closeout"
        self.assertTrue(seeded.is_dir() and not seeded.is_symlink())
        self.assertEqual(tree_files(seeded), tree_files(canon / "closeout"))
        self.assertTrue(all(p.stat().st_mode & 0o200 for p in [seeded, *seeded.rglob("*")]), "files and folders writable")
        (seeded / "SKILL.md").write_text("hermes edit\n")
        (seeded / "references/.tmp_x").write_text("temp beside target\n")
        self.assertTrue((self.home / ".claude/skills/closeout").is_symlink(), "non-Hermes runtimes stay symlinked")

    def test_an_own_symlink_in_hermes_becomes_a_writable_copy(self):
        canon = self.home / ".agents/skills"
        run(*self.args, "--apply")
        link = self.home / ".hermes/skills/review"
        shutil.rmtree(link)
        link.symlink_to(canon / "review")  # what earlier syncs left behind
        code, out = run(*self.args, "--apply")
        self.assertEqual(code, 0, out)
        self.assertTrue(link.is_dir() and not link.is_symlink())
        self.assertTrue((link / "SKILL.md").stat().st_mode & 0o200)
        self.assertTrue((canon / "review/SKILL.md").stat().st_mode & 0o200 == 0, "canonical copy stays read-only")

    def test_edited_or_deleted_seed_is_not_drift_and_resync_plans_nothing_for_hermes(self):
        run(*self.args, "--apply")
        seeded = self.home / ".hermes/skills/review/SKILL.md"
        seeded.write_text("hermes upgraded this\n")
        shutil.rmtree(self.home / ".hermes/profiles/theo/skills/plan")
        for out in (run("check", *self.args)[1], run(*self.args, "--replace-conflicts")[1]):
            self.assertNotIn(".hermes/skills/review", out)
        self.assertEqual(run("check", *self.args)[0], 0)
        self.assertEqual(seeded.read_text(), "hermes upgraded this\n")
        run(*self.args, "--apply")
        self.assertFalse((self.home / ".hermes/profiles/theo/skills/plan").exists(), "a copy Hermes deleted is not written again")
        code, out = run(*self.args)
        self.assertEqual([l for l in out.splitlines() if "/.hermes/" in l], [], out)

    def test_hermes_block_swap_still_matches_the_core_text(self):
        core = (Path(__file__).resolve().parents[2] / "core/AGENTS.md").read_text()
        self.assertIn(sync_skills.SKILL_PATH, core, "reword SKILL_PATH with the core, or Hermes is sent to the shared copies")

    def test_check_detects_edits_and_broken_links(self):
        self.assertEqual(run("check", *self.args)[0], 1)  # never synced
        run(*self.args, "--apply")
        skill = self.home / ".agents/skills/review/SKILL.md"
        edit(skill, skill.read_text() + "local edit\n")
        code, out = run("check", *self.args)
        self.assertEqual(code, 1)
        self.assertIn("review: edited since sync", out)
        run(*self.args, "--apply")
        (self.home / ".pi/agent/skills/plan").unlink()
        code, out = run("check", *self.args)
        self.assertEqual(code, 1)
        self.assertIn(".pi/agent/skills/plan: not a link", out)


if __name__ == "__main__":
    unittest.main()
