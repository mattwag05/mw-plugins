import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[2] / "core/templates/pre-push"


def git(cwd, *args, ok=True):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    r = subprocess.run(["git", "-c", f"core.hooksPath={HOOK.parent}", "-c", "commit.gpgsign=false", *args],
                       cwd=cwd, env=env, capture_output=True, text=True)
    if ok and r.returncode:
        raise AssertionError(r.stderr)
    return r


class PrePush(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.remote, self.repo = root / "remote.git", root / "repo"
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        git(self.repo, "remote", "add", "origin", str(self.remote))

    def tearDown(self):
        self.tmp.cleanup()

    def commit(self, verify_exit=None, name="f"):
        (self.repo / name).write_text(os.urandom(4).hex())
        if verify_exit is not None:
            v = self.repo / "verify"
            v.write_text(f"#!/bin/sh\nexit {verify_exit}\n")
            v.chmod(0o755)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "--no-verify", "-m", "c")

    def push(self, *args):
        return git(self.repo, "push", "-q", "origin", "main", *args, ok=False)

    def test_failing_verify_blocks_and_passing_allows(self):
        self.commit(verify_exit=1)
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("./verify exited 1", r.stderr)
        self.commit(verify_exit=0)
        self.assertEqual(self.push().returncode, 0)

    def test_skipped_check_warns_and_no_verify_file_allows(self):
        self.commit()
        self.assertEqual(self.push().returncode, 0)
        self.commit(verify_exit=2)
        r = self.push()
        self.assertEqual(r.returncode, 0)
        self.assertIn("skipped a check", r.stderr)

    def test_force_push_that_drops_remote_commits_is_refused(self):
        self.commit()
        self.assertEqual(self.push().returncode, 0)
        self.commit(name="g")
        self.assertEqual(self.push().returncode, 0)
        git(self.repo, "reset", "-q", "--hard", "HEAD~1")
        self.commit(name="h")
        r = self.push("--force")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("would drop commits", r.stderr)

    def test_bare_repo_and_annotated_tag_of_a_verified_head_pass(self):
        self.commit(verify_exit=0)
        self.assertEqual(self.push().returncode, 0)
        git(self.repo, "tag", "-a", "v1", "-m", "v1")
        (self.repo / "verify").write_text("#!/bin/sh\nexit 1\n")  # would fail if the tag were verified again
        self.assertEqual(git(self.repo, "push", "-q", "origin", "v1", ok=False).returncode, 0)
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote.parent / "copy.git")], check=True)
        self.assertEqual(git(self.remote, "push", "-q", "--mirror", str(self.remote.parent / "copy.git"), ok=False).returncode, 0)

    def test_verify_runs_without_the_hook_git_environment(self):
        self.commit(verify_exit=0)
        v = self.repo / "verify"
        v.write_text('#!/bin/sh\n[ -z "$GIT_DIR$GIT_INDEX_FILE$GIT_WORK_TREE" ]\n')  # a leaked GIT_DIR breaks tests that make repos
        git(self.repo, "commit", "-qam", "v", "--no-verify")
        wt = self.repo.parent / "wt"  # git exports GIT_DIR to hooks run from a linked worktree
        git(self.repo, "worktree", "add", "-q", "-b", "side", str(wt))
        r = git(wt, "push", "-q", "origin", "side", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_dirty_tree_checks_the_pushed_commit_not_the_working_copy(self):
        self.commit(verify_exit=1)
        (self.repo / "verify").write_text("#!/bin/sh\nexit 0\n")  # an uncommitted fix must not count
        self.assertNotEqual(self.push().returncode, 0)


if __name__ == "__main__":
    unittest.main()
