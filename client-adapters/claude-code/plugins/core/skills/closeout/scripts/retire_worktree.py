#!/usr/bin/env python3
"""Retire one agent-owned linked worktree after checking its published tip."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def run(argv, cwd=None):
    env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0', 'GIT_TERMINAL_PROMPT': '0'}
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                 'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_NAMESPACE'):
        env.pop(name, None)
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=45,
                          env=env)


def git(repo, *args):
    result = run(['git', *args], cwd=repo)
    require(result.returncode == 0, f'git {args[0]} failed ({result.returncode})')
    return result.stdout


def worktrees(repo):
    data = git(repo, 'worktree', 'list', '--porcelain', '-z')
    return [record.split('\0') for record in data.split('\0\0') if record]


def published(repo, remote, ref, published_ref, head, expected_default):
    require(remote in git(repo, 'remote').splitlines(), 'select the configured canonical remote')
    listing = git(repo, 'ls-remote', '--symref', '--', remote, 'HEAD', published_ref)
    advertised = dict(reversed(line.split('\t', 1)) for line in listing.splitlines())
    # ls-remote prints the symref and its resolved HEAD using the same label.
    default = next((line[5:].split('\t', 1)[0] for line in listing.splitlines()
                    if line.startswith('ref: ') and line.endswith('\tHEAD')), '')
    require(default == f'refs/heads/{expected_default}' and ref != default,
            'canonical default branch is unknown or is the cleanup target')
    published_tip = advertised.get(published_ref)
    default_tip = advertised.get('HEAD', '')
    on_default = bool(re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', default_tip)) and run(
        ['git', 'merge-base', '--is-ancestor', head, default_tip], cwd=repo).returncode == 0
    require(published_tip == head or on_default, 'exact local tip is not recoverable on the canonical remote')


def ignored_paths(path):
    tracked = git(path, 'ls-files', '-v', '-z')
    require(not any(entry[0] == 'S' or entry[0].islower() for entry in tracked.split('\0') if entry),
            'index flags can hide unpublished tracked changes')
    raw = git(path, 'status', '--porcelain=v1', '-z', '--untracked-files=all',
              '--ignore-submodules=none', '--ignored=matching')
    entries = [entry for entry in raw.split('\0') if entry]
    require(all(entry.startswith('!! ') for entry in entries), 'worktree has changes or unpublished files')
    return {entry[3:].rstrip('/') for entry in entries}


DOCKER_LSOF_MOUNT_WARNING = re.compile(
    r"lsof: WARNING: can't stat\(\) (?:overlay file system "
    r"(/var/lib/docker/rootfs/overlayfs/[a-f0-9]{64})|nsfs file system "
    r"(/run/docker/netns/(?:[a-f0-9]{12}|default)))"
)


def only_unrelated_docker_warnings(stderr, target):
    lines = stderr.splitlines()
    if len(lines) % 2:
        return False
    for warning, continuation in zip(lines[::2], lines[1::2]):
        match = DOCKER_LSOF_MOUNT_WARNING.fullmatch(warning)
        if not match or continuation != '      Output information may be incomplete.':
            return False
        mount = Path(match.group(1) or match.group(2))
        if target == mount or mount in target.parents or target in mount.parents:
            return False
    return True


def check_idle(path):
    result = run(['lsof', '-nP', '+D', str(path)])
    require(not result.stdout, 'worktree has open files or is in use')
    require(result.returncode in (0, 1) and only_unrelated_docker_warnings(result.stderr, path),
            'could not verify worktree activity with lsof')


def check_artifacts(target, approved):
    require(ignored_paths(target) == approved, 'ignored paths differ from explicitly verified task artifacts')
    for artifact in approved:
        relative = Path(artifact)
        source = target / relative
        require(not relative.is_absolute() and '..' not in relative.parts and relative.parts,
                'artifact must be a relative path inside the worktree')
        require(source.resolve() == source and (source.is_file() or source.is_dir()),
                f'artifact is shared, a symlink, or missing: {artifact}')


def check_tip(path, ref, head):
    require(git(path, 'symbolic-ref', 'HEAD').strip() == ref and
            git(path, 'rev-parse', 'HEAD').strip() == head, 'worktree branch or exact tip changed')


def delete_branch(staged, ref, head, unique_id):
    branch = ref[len('refs/heads/'):]
    check_tip(staged, ref, head)
    git(staged, 'update-ref', '--no-deref', 'HEAD', head, head)
    # Make git branch -d test against detached, verified HEAD, not a cached upstream.
    config = f'branch.{branch}.remote={unique_id}'
    upstream = run(['git', '-c', config, 'rev-parse', '--verify', f'{branch}@{{upstream}}'], cwd=staged)
    require(upstream.returncode != 0, 'could not isolate branch deletion from tracking refs')
    result = run(['git', '-c', config, 'branch', '-d', '--', branch], cwd=staged)
    require(result.returncode == 0, 'Git preserved the branch because it changed or is checked out elsewhere')


def relocate(repo, target, quarantine, artifacts, ref, head):
    quarantine.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(quarantine.stat().st_dev == target.stat().st_dev, 'use same-filesystem local quarantine')
    bundle = Path(tempfile.mkdtemp(prefix='retired-', dir=quarantine))
    staged = bundle / 'checkout'
    moved = []
    try:
        # Stage the checkout in a private location before touching its contents.
        git(repo, 'worktree', 'move', '--', str(target), str(staged))
        check_tip(staged, ref, head)
        check_idle(staged)
        check_artifacts(staged, artifacts)
        for artifact in sorted(artifacts):
            source = staged / artifact
            destination = bundle / 'artifacts' / artifact
            destination.parent.mkdir(parents=True, exist_ok=True)
            source.rename(destination)
            moved.append((source, destination))
        require(not ignored_paths(staged), 'worktree gained ignored paths during cleanup')
        delete_branch(staged, ref, head, bundle.name)
        git(repo, 'worktree', 'remove', '--', str(staged))
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        if staged.exists() and not os.path.lexists(target):
            try:
                for source, destination in reversed(moved):
                    require(not os.path.lexists(source), f'concurrent file arrived at {source}')
                    destination.rename(source)
                records = worktrees(repo)
                # After a refused native delete, reattach only if no other checkout claimed the branch.
                current = run(['git', 'rev-parse', '--verify', ref], cwd=staged)
                if current.stdout.strip() == head and not any(f'branch {ref}' in item for item in records):
                    git(staged, 'symbolic-ref', 'HEAD', ref)
                git(repo, 'worktree', 'move', '--', str(staged), str(target))
            except (RuntimeError, OSError, subprocess.TimeoutExpired):
                raise RuntimeError(f'{error}; recover checkout and artifacts at {bundle}') from error
        raise RuntimeError(f'{error}; recovery directory: {bundle}') from error
    if artifacts:
        print(f'Artifacts preserved at {bundle / "artifacts"}')
    else:
        bundle.rmdir()


def retire(args):
    repo, target, quarantine = (Path(value).resolve() for value in (args.repo, args.worktree, args.quarantine))
    ref = f'refs/heads/{args.branch}'
    published_ref = f'refs/heads/{args.published_branch or args.branch}'
    git(repo, 'check-ref-format', ref)
    git(repo, 'check-ref-format', published_ref)
    require(re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', args.head), 'exact full commit ID required')
    records = worktrees(repo)
    paths = [Path(record[0][len('worktree '):]).resolve() for record in records]
    target_record = next((record for path, record in zip(paths[1:], records[1:]) if path == target), None)
    local = run(['git', 'show-ref', '--verify', '--quiet', ref], cwd=repo)
    if not os.path.lexists(args.worktree) and not target_record and local.returncode == 1:
        print('Local branch and worktree already retired')
        return
    require(Path(os.path.abspath(args.worktree)) == target and target_record,
            'target must be the registered linked worktree')
    require(repo != target and target not in repo.parents, 'run from a checkout outside the target worktree')
    require(not any(line.startswith('locked') or line.startswith('prunable') for line in target_record),
            'target worktree is locked or prunable')
    require(f'branch {ref}' in target_record and f'HEAD {args.head}' in target_record,
            'worktree branch or exact tip changed')
    require(not any(path == quarantine or path in quarantine.parents for path in paths),
            'quarantine must be outside all repository checkouts')
    published(repo, args.remote, ref, published_ref, args.head, args.default_branch)
    artifacts = set(args.artifact)
    check_artifacts(target, artifacts)
    check_idle(target)
    relocate(repo, target, quarantine, artifacts, ref, args.head)
    print(f'Retired local worktree {target} and branch {args.branch} at {args.head}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, help='repository checkout outside the target')
    parser.add_argument('--worktree', required=True, help='idle agent-owned linked checkout')
    parser.add_argument('--branch', required=True)
    parser.add_argument('--head', required=True, help='exact commit from the verified push or green PR')
    parser.add_argument('--remote', required=True, help='configured canonical remote name')
    parser.add_argument('--published-branch', help='canonical publication branch if different from the local name')
    parser.add_argument('--default-branch', required=True, help='canonical default branch from project bindings')
    parser.add_argument('--artifact', action='append', default=[], help='verified task-owned ignored path, repeatable')
    parser.add_argument('--quarantine', required=True, help='same-filesystem private local directory outside all worktrees')
    args = parser.parse_args()
    try:
        retire(args)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        print(f'Cleanup deferred: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
