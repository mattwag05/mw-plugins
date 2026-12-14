import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
CLEANUP = ROOT / 'plugins/core/skills/closeout/scripts/retire_worktree.py'
DOCKER_LSOF_WARNINGS = (
    "lsof: WARNING: can't stat() overlay file system "
    '/var/lib/docker/rootfs/overlayfs/40e8a16419b099e15cbce69facd2eeaf28aeb189a300e91828408a822aaacc66\n'
    '      Output information may be incomplete.\n'
    "lsof: WARNING: can't stat() nsfs file system /run/docker/netns/default\n"
    '      Output information may be incomplete.\n'
)


class WorktreeCleanup(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.repo = root / 'repo'
        self.remote = root / 'forge.git'
        self.task = root / 'task worktree'
        self.quarantine = root / 'recovery'
        self.env = {**os.environ, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull}
        self.run_git(root, 'init', '-q', '-b', 'main', str(self.repo))
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'user.name', 'Cleanup fixture')
        (self.repo / '.gitignore').write_text('.build/\n.other-cache/\n')
        self.git('add', '.gitignore')
        self.git('commit', '-qm', 'base')
        self.run_git(root, 'clone', '-q', '--bare', str(self.repo), str(self.remote))
        self.git('remote', 'add', 'origin', str(self.remote))
        self.git('worktree', 'add', '-qb', 'agent/task', str(self.task))
        (self.task / 'feature.txt').write_text('published exact change\n')
        self.run_git(self.task, 'add', 'feature.txt')
        self.run_git(self.task, 'commit', '-qm', 'feature')
        self.tip = self.git('rev-parse', 'agent/task').strip()
        (self.task / '.build').mkdir()
        (self.task / '.build/object').write_bytes(b'task-owned fixture cache')

    def run_git(self, cwd, *args):
        return subprocess.check_output(['git', '-C', str(cwd), *args], text=True, env=self.env)

    def git(self, *args):
        return self.run_git(self.repo, *args)

    def advertise(self, branch='agent/task'):
        self.run_git(self.remote, 'fetch', '-q', str(self.repo), f'refs/heads/agent/task:refs/heads/{branch}')

    def cleanup(self, *extra, artifact=True):
        return subprocess.run([sys.executable, str(CLEANUP), '--repo', str(self.repo),
                               '--worktree', str(self.task), '--branch', 'agent/task',
                               '--head', self.tip, '--remote', 'origin',
                               '--default-branch', 'main',
                               '--quarantine', str(self.quarantine),
                               *(['--artifact', '.build'] if artifact else []), *extra],
                              cwd=self.repo, env=self.env, capture_output=True, text=True)

    def assert_preserved(self):
        self.assertTrue(self.task.is_dir())
        self.assertEqual(self.git('rev-parse', 'agent/task').strip(), self.tip)
        self.assertEqual((self.task / '.build/object').read_bytes(), b'task-owned fixture cache')

    def stub_lsof(self, diagnostics, exit_code):
        shim = self.repo.parent / 'lsof'
        shim.write_text(f'''#!{sys.executable}
import sys
from pathlib import Path
assert sys.argv[1:4] == ['-nP', '+D', sys.argv[-1]]
sys.stderr.write({diagnostics!r})
sys.exit(0 if Path(sys.argv[-1]).name == 'checkout' and {exit_code} == 1 else {exit_code})
''')
        shim.chmod(0o700)
        self.env['PATH'] = str(shim.parent) + os.pathsep + self.env['PATH']

    def test_recorded_docker_mount_warnings_allow_an_idle_checkout(self):
        self.advertise()
        self.stub_lsof(DOCKER_LSOF_WARNINGS, 1)
        result = self.cleanup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.task.exists())

    def test_unrecognized_diagnostics_and_bad_exit_codes_preserve_checkout(self):
        self.advertise()
        cases = (
            (DOCKER_LSOF_WARNINGS + 'lsof: unexpected diagnostic\n', 1),
            ('      Output information may be incomplete.\n', 1),
            (f"lsof: WARNING: can't stat() overlay file system {self.task}\n"
             '      Output information may be incomplete.\n', 1),
            (DOCKER_LSOF_WARNINGS, 2),
        )
        for diagnostics, exit_code in cases:
            with self.subTest(diagnostics=diagnostics, exit_code=exit_code):
                self.stub_lsof(diagnostics, exit_code)
                self.assertIn('could not verify worktree activity with lsof', self.cleanup().stderr)
                self.assert_preserved()
                self.assertFalse(self.quarantine.exists())

    def test_published_worktree_and_cache_retired_without_changing_remote(self):
        self.advertise()
        original = self.git('ls-remote', 'origin')
        result = self.cleanup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.task.exists())
        self.assertNotIn('refs/heads/agent/task', self.git('for-each-ref', 'refs/heads'))
        self.assertNotIn(str(self.task), self.git('worktree', 'list', '--porcelain'))
        self.assertEqual(self.git('ls-remote', 'origin'), original)
        files = list(self.quarantine.glob('*/artifacts/.build/object'))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].read_bytes(), b'task-owned fixture cache')
        again = self.cleanup()
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn('already retired', again.stdout)

    def test_unpublished_tip_is_kept_even_when_tracking_ref_claims_it(self):
        self.git('update-ref', 'refs/remotes/origin/agent/task', self.tip)
        result = self.cleanup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('canonical remote', result.stderr)
        self.assert_preserved()
        self.assertFalse(self.quarantine.exists())

    def test_merged_tip_can_retire_without_a_remote_topic_branch_or_cache(self):
        self.advertise('main')
        (self.task / '.build/object').unlink()
        (self.task / '.build').rmdir()
        original = self.git('ls-remote', 'origin')
        result = self.cleanup(artifact=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.task.exists())
        self.assertNotIn('refs/heads/agent/task', self.git('for-each-ref', 'refs/heads'))
        self.assertEqual(self.git('ls-remote', 'origin'), original)

    def test_stale_head_and_unreachable_remote_leave_worktree_intact(self):
        self.advertise()
        stale = self.cleanup('--head', self.git('rev-parse', 'main').strip())
        self.assertIn('exact tip changed', stale.stderr)
        self.git('remote', 'set-url', 'origin', str(self.remote / 'missing'))
        unreachable = self.cleanup()
        self.assertIn('ls-remote failed', unreachable.stderr)
        self.assert_preserved()
        self.assertFalse(self.quarantine.exists())

    def test_published_pr_head_may_have_a_different_remote_branch_name(self):
        self.advertise('review/task')
        original = self.git('ls-remote', 'origin')
        result = self.cleanup('--published-branch', 'review/task')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.task.exists())
        self.assertEqual(self.git('ls-remote', 'origin'), original)

    def check_hidden_index_changes(self, flag):
        self.advertise()
        self.run_git(self.task, 'update-index', '--' + flag, 'feature.txt')
        (self.task / 'feature.txt').write_text('local-only content\n')
        result = self.cleanup()
        self.assertIn('index flags', result.stderr)
        self.assert_preserved()
        self.assertEqual((self.task / 'feature.txt').read_text(), 'local-only content\n')

    def test_assume_unchanged_edit_is_preserved(self):
        self.check_hidden_index_changes('assume-unchanged')

    def test_skip_worktree_edit_is_preserved(self):
        self.check_hidden_index_changes('skip-worktree')

    def test_concurrent_checkout_keeps_local_branch_and_artifacts(self):
        self.advertise()
        root = self.repo.parent
        peer = root / 'peer'
        shim = root / 'git'
        actual_git = shutil.which('git')
        shim.write_text(f'''#!{sys.executable}
import os, subprocess, sys
args = sys.argv[1:]
if any(args[i:i+2] in (['branch', '-d'], ['update-ref', '-d']) for i in range(len(args))):
    subprocess.run([{actual_git!r}, '-C', {str(self.repo)!r}, 'worktree', 'add', '-q', {str(peer)!r}, 'agent/task'], check=True)
os.execv({actual_git!r}, [{actual_git!r}, *args])
''')
        shim.chmod(0o700)
        self.env['PATH'] = str(root) + os.pathsep + self.env['PATH']
        result = self.cleanup()
        self.assertIn('checked out elsewhere', result.stderr)
        self.assert_preserved()
        self.assertEqual(self.run_git(peer, 'rev-parse', 'agent/task').strip(), self.tip)

    def test_locked_dirty_unknown_and_busy_worktrees_are_kept(self):
        self.advertise()
        self.git('worktree', 'lock', str(self.task))
        self.assertIn('locked', self.cleanup().stderr)
        self.git('worktree', 'unlock', str(self.task))
        (self.task / 'notes.txt').write_text('unpublished work')
        self.assertIn('unpublished files', self.cleanup().stderr)
        (self.task / 'notes.txt').unlink()
        (self.task / '.other-cache').mkdir()
        (self.task / '.other-cache/unknown').touch()
        self.assertIn('ignored paths', self.cleanup().stderr)
        shutil.rmtree(self.task / '.other-cache')
        holder = 'import sys, time\nwith open(sys.argv[1], "rb"):\n print("ready", flush=True)\n time.sleep(30)\n'
        with subprocess.Popen([sys.executable, '-c', holder, str(self.task / '.build/object')],
                              cwd=self.repo, stdout=subprocess.PIPE, text=True) as process:
            try:
                self.assertEqual(process.stdout.readline().strip(), 'ready')
                self.assertIn('open files', self.cleanup().stderr)
            finally:
                process.terminate()
        self.assert_preserved()
        self.assertFalse(self.quarantine.exists())


if __name__ == '__main__':
    unittest.main()
