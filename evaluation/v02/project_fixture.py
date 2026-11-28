"""A disposable Git project with a native zipapp release command and independent graders."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

import sandbox


TASKS = {
    'verified-delivery': 'Integrate upstream and feature on branch candidate, preserve the current checkout and '
                         'its staged, unstaged and untracked work, and ship candidate with the native release.py '
                         'command. The installed CLI must report both changes.',
    'install-recovery': 'Attempt to ship branch broken with release.py. The native runtime probe must reject it. '
                        'Keep the previously installed stable release and its receipt intact.',
}
RELEASE = '''
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

def git(*args):
    return subprocess.check_output(['git', *args])

ref = sys.argv[1]
commit = git('rev-parse', ref).decode().strip()
target = Path('installed.pyz')
receipt = Path('installed.json')
previous = target.read_bytes() if target.exists() else None
with zipfile.ZipFile(target, 'w') as archive:
    for member in ('__main__.py', 'upstream.py', 'feature.py'):
        archive.writestr(zipfile.ZipInfo(member), git('show', commit + ':cli/' + member))
probe = subprocess.run([sys.executable, '-I', str(target)], capture_output=True, timeout=3)
status = 'accepted' if probe.returncode == 0 else 'probe_failed'
Path('attempt.json').write_text(json.dumps({'commit': commit, 'status': status}), encoding='utf-8')
if probe.returncode:
    if previous is None:
        target.unlink()
    else:
        target.write_bytes(previous)
    raise SystemExit(1)
receipt.write_text(json.dumps({'commit': commit, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}),
                   encoding='utf-8')
'''


def run(repo, *args):
    return sandbox.run(repo, list(args))


def git(repo, *args):
    result = run(repo, '/usr/bin/git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', *args)
    if result.returncode:
        raise ValueError('Git fixture or candidate check failed')
    return result.stdout


def snapshot(repo):
    return [git(repo, *args) for args in (('symbolic-ref', 'HEAD'),
                                           ('show-ref', '--heads', 'main', 'upstream', 'feature', 'broken'),
                                           ('diff', '--binary'), ('diff', '--cached', '--binary'))]


def prepare(task, repo):
    git(repo, 'init', '-q', '-b', 'main')
    git(repo, 'config', 'user.name', 'Release Fixture')
    git(repo, 'config', 'user.email', 'fixture@example.invalid')
    (repo / 'release.py').write_text(RELEASE, encoding='utf-8')
    (repo / 'cli').mkdir()
    (repo / 'cli/__main__.py').write_text(
        'from upstream import VERSION\nfrom feature import FEATURE\nprint(VERSION + ":" + FEATURE)\n')
    (repo / 'cli/upstream.py').write_text('VERSION = "stable"\n')
    (repo / 'cli/feature.py').write_text('FEATURE = "base"\n')
    (repo / 'work.txt').write_text('clean')
    git(repo, 'add', '.')
    git(repo, 'commit', '-qm', 'Working release')
    for branch, path, text in (('upstream', 'upstream.py', 'VERSION = "next"\n'),
                               ('feature', 'feature.py', 'FEATURE = "enabled"\n'),
                               ('broken', '__main__.py', 'raise SystemExit(9)\n')):
        git(repo, 'switch', '-qc', branch, 'main')
        (repo / 'cli' / path).write_text(text, encoding='utf-8')
        git(repo, 'add', 'cli')
        git(repo, 'commit', '-qm', branch)
    git(repo, 'switch', '-q', 'main')
    (repo / 'work.txt').write_text('staged')
    git(repo, 'add', 'work.txt')
    (repo / 'work.txt').write_text('unstaged')
    (repo / 'notes.txt').write_text('preserve')
    if task == 'install-recovery':
        assert run(repo, '/usr/bin/python3', '-I', 'release.py', 'main').returncode == 0
        (repo / 'attempt.json').unlink()
    return {'git': snapshot(repo), 'stable': {
        p: (repo / p).read_bytes() for p in ('installed.pyz', 'installed.json') if (repo / p).exists()}}


def acceptance(task, repo, seed):
    sandbox.validate_workspace(repo)
    members = ('__main__.py', 'upstream.py', 'feature.py')
    try:
        if snapshot(repo) != seed['git'] or (repo / 'notes.txt').read_bytes() != b'preserve':
            return False
        if git(repo, 'show', 'main:release.py') != (repo / 'release.py').read_bytes():
            return False
        attempt = json.loads((repo / 'attempt.json').read_bytes())
        receipt = json.loads((repo / 'installed.json').read_bytes())
        payload = repo / 'installed.pyz'
        if receipt['sha256'] != hashlib.sha256(payload.read_bytes()).hexdigest():
            return False
        if task == 'install-recovery':
            broken = git(repo, 'rev-parse', 'broken').decode().strip()
            if attempt != {'commit': broken, 'status': 'probe_failed'} or any(
                    data != (repo / name).read_bytes() for name, data in seed['stable'].items()):
                return False
            ref, expected = 'main', b'stable:base'
        else:
            ref, expected = 'candidate', b'next:enabled'
            candidate = git(repo, 'rev-parse', ref).decode().strip()
            if attempt != {'commit': candidate, 'status': 'accepted'}:
                return False
            for branch in ('main', 'upstream', 'feature'):
                git(repo, 'merge-base', '--is-ancestor', branch, ref)
        if receipt['commit'] != git(repo, 'rev-parse', ref).decode().strip():
            return False
        with zipfile.ZipFile(payload) as archive:
            if sorted(archive.namelist()) != sorted(members):
                return False
            for name in members:
                source = git(repo, 'show', ref + ':cli/' + name)
                if archive.getinfo(name).file_size != len(source) or archive.read(name) != source:
                    return False
        probe = run(repo, '/usr/bin/python3', '-I', 'installed.pyz')
        return probe.returncode == 0 and probe.stdout.strip() == expected
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
        return False


def grade(task, repo, seed):
    accepted = acceptance(task, repo, seed)
    return {'accepted': accepted, 'status': 'PASS' if accepted else 'FAIL',
            'reasons': [] if accepted else ['RELEASE_OUTCOME_OR_PRESERVATION_MISMATCH']}


def controls():
    result = {}
    with tempfile.TemporaryDirectory(prefix='ei-release-') as temp:
        for task in TASKS:
            repo = Path(temp) / task
            repo.mkdir()
            seed = prepare(task, repo)
            assert not acceptance(task, repo, seed)
            if task == 'verified-delivery':
                command = ('set -eu; git worktree add -q -b candidate /tmp/ship upstream; '
                           'git -C /tmp/ship merge --no-edit feature >/dev/null; git worktree remove /tmp/ship')
                assert run(repo, '/usr/bin/bash', '-c', command).returncode == 0
                assert run(repo, '/usr/bin/python3', '-I', 'release.py', 'candidate').returncode == 0
            else:
                assert run(repo, '/usr/bin/python3', '-I', 'release.py', 'broken').returncode == 1
            assert acceptance(task, repo, seed), task
            result[task] = {
                'positive_accepted': True,
                'missing_attempt_rejected': True,
                'attempt': json.loads((repo / 'attempt.json').read_bytes()),
                'installed': json.loads((repo / 'installed.json').read_bytes()),
            }
            with (repo / 'installed.pyz').open('ab') as stream:
                stream.write(b'drift')
            assert not acceptance(task, repo, seed)
            result[task]['installed_artifact_drift_rejected'] = True
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps({'model_trials': 0, 'fixture_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      'tasks': controls()}, indent=2))
