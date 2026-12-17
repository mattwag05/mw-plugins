import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def run(script, root, *extra):
    return subprocess.run([sys.executable, str(SCRIPTS / script), "--root", str(root), *extra],
                          capture_output=True, text=True)


def fixture(tmp, skill_body="Plain body.\n", retired=""):
    root = Path(tmp)
    (root / "core/references").mkdir(parents=True)
    (root / "core/references/a.md").write_text("ref\n")
    (root / "core/AGENTS.md").write_text("Read `references/a.md` and `~/.agents/core/references/a.md`.\n")
    sk = root / "plugins/core/skills/tdd"
    sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text('---\nname: tdd\ndescription: "short"\n---\n' + skill_body)
    (root / "plugins/core/RETIRED").write_text("# c\n" + retired)
    return root, sk


class Budget(unittest.TestCase):
    def test_over_cap_warns_and_exits_zero(self):
        with tempfile.TemporaryDirectory() as t:
            root, _ = fixture(t, "x" * 4001)
            r = run("check_budget.py", root)
            self.assertEqual(r.returncode, 0)
            self.assertIn("WARN plugins/core/skills/tdd/SKILL.md: 4001 chars, cap 4000", r.stdout)
            self.assertIn("check_budget: 1 over cap", r.stdout)

    def test_under_cap_is_quiet(self):
        with tempfile.TemporaryDirectory() as t:
            root, _ = fixture(t)
            r = run("check_budget.py", root)
            self.assertEqual(r.returncode, 0)
            self.assertNotIn("WARN", r.stdout)

    def test_overlay_cap(self):
        with tempfile.TemporaryDirectory() as t:
            root, _ = fixture(t)
            o = Path(t) / "overlay.md"
            o.write_text("x" * 1801)
            self.assertIn("WARN", run("check_budget.py", root, "--overlay", str(o)).stdout)


class Refs(unittest.TestCase):
    def test_clean(self):
        with tempfile.TemporaryDirectory() as t:
            root, _ = fixture(t, "See `~/.agents/skills/tdd/SKILL.md`.\n")
            self.assertEqual(run("check_refs.py", root).returncode, 0)

    def test_missing_reference_path(self):
        with tempfile.TemporaryDirectory() as t:
            root, _ = fixture(t, "See `references/nope.md`.\n")
            (root / "core/AGENTS.md").write_text("ok\n")
            r = run("check_refs.py", root)
            self.assertEqual(r.returncode, 1)
            self.assertIn("references/nope.md", r.stdout)

    def test_missing_skill_dir(self):
        with tempfile.TemporaryDirectory() as t:
            root, _ = fixture(t, "See `~/.agents/skills/ghost/SKILL.md`.\n")
            r = run("check_refs.py", root)
            self.assertEqual(r.returncode, 1)
            self.assertIn("ghost", r.stdout)

    def test_missing_script(self):
        with tempfile.TemporaryDirectory() as t:
            root, _ = fixture(t, "Run `scripts/gone.py`.\n")
            self.assertEqual(run("check_refs.py", root).returncode, 1)

    def test_retired_name(self):
        with tempfile.TemporaryDirectory() as t:
            root, _ = fixture(t, "Use triage here.\n", retired="triage\n")
            r = run("check_refs.py", root)
            self.assertEqual(r.returncode, 1)
            self.assertIn("retired name triage", r.stdout)


if __name__ == "__main__":
    unittest.main()
