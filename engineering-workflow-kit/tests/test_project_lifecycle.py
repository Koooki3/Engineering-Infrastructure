import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / 'engineering-workflow/scripts/lifecycle.py'

ADAPTER = """import hashlib, json, os, subprocess, sys
from pathlib import Path
op, root = sys.argv[1], Path(sys.argv[2])
installed = root / 'installed.json'
if op == 'build':
    if (root / 'fail-build').exists():
        sys.exit(2)
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    Path('artifact.json').write_text(json.dumps({'sha': head, 'instance': 'fixture-cli'}))
elif op == 'test':
    assert not (root / 'fail-test').exists()
    assert json.loads(Path('artifact.json').read_text())['instance'] == 'fixture-cli'
elif op == 'install':
    artifact = Path(os.environ['EWK_DEPLOY_ARTIFACT'])
    installed.write_bytes(artifact.read_bytes())
    if (root / 'consume-rollback-artifact').exists():
        (root / 'consume-rollback-artifact').unlink()
        artifact.write_bytes(b'changed after install')
    if (root / 'fail-install-once').exists():
        (root / 'fail-install-once').unlink()
        sys.exit(3)
elif op == 'stop':
    installed.unlink(missing_ok=True)
elif op == 'probe':
    if installed.exists():
        output = json.loads(installed.read_bytes())
        output.update(active=True, healthy=True, sha256=hashlib.sha256(installed.read_bytes()).hexdigest())
        print(json.dumps(output))
    else:
        print(json.dumps({'active': False}))
"""


class ProjectLifecycle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / 'source'
        self.repo.mkdir()
        self.git('init', '-b', 'main')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'user.name', 'Lifecycle Fixture')
        self.write('.gitignore', 'artifact.json\n')
        self.write('base', 'starting content\n')
        self.base = self.add('base')
        self.state = self.repo / '.git/ewk-lifecycle'

    def git(self, *args, cwd=None):
        out = subprocess.run(['git', '-C', str(cwd or self.repo), *args], capture_output=True,
                             check=True, timeout=40)
        return out.stdout.decode().strip()

    def cli(self, *args, blocked=False, repo=None):
        out = subprocess.run([sys.executable, '-B', str(CLI), '--repo', str(repo or self.repo), *args],
                             capture_output=True, timeout=100)
        if blocked:
            self.assertEqual(out.returncode, 1, out.stderr.decode())
            return out.stderr.decode()
        self.assertEqual(out.returncode, 0, out.stderr.decode())
        return json.loads(out.stdout)

    def write(self, name, body):
        (self.repo / name).write_text(body, encoding='utf-8')

    def add(self, message):
        self.git('add', '.')
        self.git('commit', '-m', message)
        return self.git('rev-parse', 'HEAD')

    def branch(self, name, base, path, body):
        self.git('switch', '-c', name, base)
        self.write(path, body)
        tip = self.add(name)
        self.git('switch', 'main')
        return tip

    def prepare(self, name, *args, base='refs/heads/main'):
        return self.cli('integrate', name, '--path', str(self.root / name), '--owner', 'fixture',
                        '--base', base, *args)

    def setup_contract(self):
        self.state.mkdir(parents=True, exist_ok=True)
        script = self.root / 'adapter.py'
        script.write_text(ADAPTER, encoding='utf-8')
        stages = {op: [sys.executable, str(script), op, str(self.root)]
                  for op in ('build', 'test', 'install', 'probe', 'stop')}
        (self.state / 'contract.json').write_text(json.dumps({'schema': 1, 'artifact': 'artifact.json', **stages}),
                                                encoding='utf-8')

    def test_fork_fetch_status_cache_and_failure_preserve_refs(self):
        self.assertEqual(self.cli('inspect')['remotes'], {})
        upstream = self.root / 'upstream'
        self.git('clone', str(self.repo), str(upstream))
        self.git('config', 'user.email', 'fixture@example.invalid', cwd=upstream)
        self.git('config', 'user.name', 'Upstream Fixture', cwd=upstream)
        (upstream / 'new').write_text('upstream')
        self.git('add', 'new', cwd=upstream)
        self.git('commit', '-m', 'change upstream', cwd=upstream)
        self.git('remote', 'add', 'upstream', str(upstream))
        self.assertFalse(self.cli('fetch', 'upstream')['cached'])
        self.git('branch', '--set-upstream-to', 'upstream/main')
        self.assertEqual(self.cli('inspect')['ahead_behind'], [0, 1])
        self.assertTrue(self.cli('fetch', 'upstream')['cached'])
        self.assertEqual(self.cli('compare', 'refs/heads/main', 'refs/remotes/upstream/main')['ahead_behind'], [0, 1])
        self.git('switch', '-c', 'sync-view', self.base)
        advanced = self.cli('fast-forward', '--expected', self.base, '--target', 'refs/remotes/upstream/main')
        self.assertNotEqual(advanced['head'], self.base)
        self.git('switch', 'main')
        self.write('local', 'downstream')
        local = self.add('diverge')
        self.assertEqual(self.cli('inspect')['ahead_behind'], [1, 1])
        self.cli('fast-forward', '--expected', local, '--target', 'refs/remotes/upstream/main', blocked=True)
        self.git('remote', 'set-url', 'upstream', str(self.root / 'missing'))
        self.cli('fetch', 'upstream', blocked=True)
        self.cli('fetch', 'upstream', '--max-age', '0', blocked=True)
        self.assertEqual(self.git('rev-parse', 'HEAD'), local)
        self.assertEqual(self.cli('inspect')['ahead_behind'], [1, 1])

    def test_equivalence_dependency_exclusion_and_dirty_source_protection(self):
        first = self.branch('feature', self.base, 'feature', 'feature content\n')
        second = self.branch('dependent', first, 'dependent', 'depends on feature\n')
        self.branch('experiment', self.base, 'experimental', 'not ready\n')
        self.write('feature', 'feature content\n')
        self.add('equivalent upstream feature')
        self.write('uncommitted', 'preserve this\n')
        before = self.git('status', '--porcelain')
        task = self.prepare('candidate', '--include', 'refs/heads/feature', self.base,
                            '--include', 'refs/heads/dependent', first,
                            '--exclude', 'refs/heads/experiment', 'unvalidated')
        self.assertEqual(task['skipped'], [first])
        self.assertEqual([row['source_sha'] for row in task['applied']], [second])
        self.assertTrue((self.root / 'candidate/dependent').is_file())
        self.assertFalse((self.root / 'candidate/experimental').exists())
        self.assertEqual(self.git('status', '--porcelain'), before)
        self.assertEqual(self.git('rev-parse', 'dependent'), second)

    def test_conflict_never_mutates_primary_and_is_blocked(self):
        other = self.branch('feature', self.base, 'base', 'feature\n')
        self.write('base', 'upstream\n')
        before = self.add('different upstream')
        self.cli('integrate', 'conflict', '--path', str(self.root / 'conflict'), '--owner', 'fixture',
                 '--base', 'refs/heads/main', '--include', other, self.base, blocked=True)
        self.assertEqual(self.git('rev-parse', 'HEAD'), before)
        task = json.loads((self.state / 'tasks/conflict.json').read_bytes())
        self.assertEqual(task['phase'], 'BLOCKED')
        self.cli('cleanup', 'conflict', '--released', '--apply', blocked=True)

    def test_runtime_binding_gates_and_recovery(self):
        self.setup_contract()
        first = self.prepare('first')
        good = self.cli('deploy', 'first')
        self.assertEqual(good['observed']['sha'], first['candidate_sha'])
        self.assertEqual(good['sha256'], hashlib.sha256((self.root / 'installed.json').read_bytes()).hexdigest())
        self.assertEqual(self.cli('deploy', 'first')['sha256'], good['sha256'])
        self.assertEqual(self.cli('runtime')['freshness'], 'CURRENT')
        self.write('next', 'next version')
        self.add('next')
        self.assertEqual(self.cli('runtime')['freshness'], 'STALE_INPUTS')
        self.prepare('bad-build')
        (self.root / 'fail-build').touch()
        self.cli('deploy', 'bad-build', blocked=True)
        (self.root / 'fail-build').unlink()
        self.prepare('bad-test')
        (self.root / 'fail-test').touch()
        self.cli('deploy', 'bad-test', blocked=True)
        (self.root / 'fail-test').unlink()
        self.prepare('bad-install')
        (self.root / 'fail-install-once').touch()
        self.cli('deploy', 'bad-install', blocked=True)
        self.assertFalse((self.state / 'pending.json').exists())
        self.assertEqual(self.cli('runtime')['sha'], good['sha'])
        self.prepare('second')
        new = self.cli('deploy', 'second')
        self.assertNotEqual(new['sha'], good['sha'])
        self.assertIn('Integration input moved', self.cli('deploy', 'first', blocked=True))
        self.assertEqual(self.cli('rollback')['sha'], good['sha'])
        (self.root / 'installed.json').write_text('{}')
        self.cli('runtime', blocked=True)

    def interrupt_lifecycle(self, point, *argv):
        script = """import os, runpy, sys
from pathlib import Path
cli, repo, point, *argv = sys.argv[1:]
sys.path.insert(0, str(Path(cli).parent))
entry = runpy.run_path(cli)['main']
namespace = entry.__globals__
git, save = namespace['git'], namespace['save']
def interrupted_git(cwd, *args, **kwargs):
    if point == 'before-remove' and args[:2] == ('worktree', 'remove'):
        os._exit(71)
    return git(cwd, *args, **kwargs)
def interrupted_save(path, data):
    if point == 'after-remove' and data.get('phase') == 'ARCHIVED':
        os._exit(71)
    save(path, data)
    if (point == 'stable' and path.name == 'stable.json') or (point == 'version' and path.parent.name == 'versions'):
        os._exit(71)
namespace.update(git=interrupted_git, save=interrupted_save)
sys.exit(entry(['--repo', repo, *argv]))
"""
        result = subprocess.run([sys.executable, '-I', '-B', '-c', script, str(CLI), str(self.repo), point, *argv],
                                capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 71, result.stdout + result.stderr)

    def test_recover_distinguishes_staged_version_from_published_runtime(self):
        self.setup_contract()
        self.prepare('first')
        old = self.cli('deploy', 'first')
        self.write('next', 'next version')
        next_sha = self.add('next version')
        self.prepare('staged')
        self.interrupt_lifecycle('version', 'deploy', 'staged')
        self.assertEqual(self.cli('recover')['sha'], old['sha'])
        self.prepare('published')
        self.interrupt_lifecycle('stable', 'deploy', 'published')
        guard = self.root / 'fail-install-once'
        guard.touch()
        self.assertEqual(self.cli('recover')['sha'], next_sha)
        self.assertTrue(guard.exists())
        self.assertEqual(self.cli('runtime')['sha'], next_sha)
        self.assertFalse((self.state / 'pending.json').exists())
        guard.unlink()
        self.write('third', 'third version')
        self.add('third version')
        for drift in ('runtime', 'archive'):
            with self.subTest(drift=drift):
                self.prepare(drift)
                self.interrupt_lifecycle('stable', 'deploy', drift)
                if drift == 'runtime':
                    (self.root / 'installed.json').write_text('{}', encoding='utf-8')
                else:
                    published = json.loads((self.state / 'stable.json').read_bytes())
                    (self.state / 'versions' / (published['record_id'] + '.json')).unlink()
                self.assertEqual(self.cli('recover')['sha'], next_sha)
                self.assertEqual(self.cli('runtime')['sha'], next_sha)

    def test_recover_finishes_published_rollback_without_reinstalling(self):
        self.setup_contract()
        self.prepare('first')
        old = self.cli('deploy', 'first')
        self.write('next', 'next version')
        self.add('next version')
        self.prepare('second')
        self.cli('deploy', 'second')
        self.interrupt_lifecycle('stable', 'rollback')
        guard = self.root / 'fail-install-once'
        guard.touch()
        self.assertEqual(self.cli('recover')['sha'], old['sha'])
        self.assertTrue(guard.exists())
        self.assertEqual(self.cli('runtime')['sha'], old['sha'])
        self.assertFalse((self.state / 'pending.json').exists())

    def test_rollback_checks_recovery_artifact_after_install(self):
        self.setup_contract()
        self.prepare('first')
        old = self.cli('deploy', 'first')
        artifact = Path(old['artifact'])
        retained = artifact.read_bytes()
        self.write('next', 'next version')
        self.add('next version')
        self.prepare('second')
        latest = self.cli('deploy', 'second')
        (self.root / 'consume-rollback-artifact').touch()
        self.assertIn('Verified recovery artifact drift', self.cli('rollback', blocked=True))
        self.assertTrue((self.state / 'pending.json').exists())
        self.assertEqual(json.loads((self.state / 'stable.json').read_bytes())['sha'], latest['sha'])
        artifact.write_bytes(retained)
        self.assertEqual(self.cli('recover')['sha'], old['sha'])
        self.assertFalse((self.state / 'pending.json').exists())

    def test_same_commit_reconciles_pins_and_revalidates_changed_adapter(self):
        self.setup_contract()
        self.prepare('original')
        first = self.cli('deploy', 'original')
        self.git('branch', 'alternate', self.base)
        self.prepare('renamed-input', base='refs/heads/alternate')
        self.assertEqual(self.cli('deploy', 'renamed-input')['pins'], {'refs/heads/alternate': self.base})
        with (self.root / 'adapter.py').open('a') as script:
            script.write('\n# reviewed adapter revision\n')
        self.prepare('changed-input', base='refs/heads/alternate')
        (self.root / 'fail-test').touch()
        self.cli('deploy', 'changed-input', blocked=True)
        self.assertEqual(json.loads((self.state / 'stable.json').read_bytes())['sha256'], first['sha256'])
        (self.root / 'fail-test').unlink()
        self.prepare('retry-input', base='refs/heads/alternate')
        refreshed = self.cli('deploy', 'retry-input')
        self.assertEqual(first['sha256'], refreshed['sha256'])
        self.assertNotEqual(first['build_inputs'], refreshed['build_inputs'])
        self.assertNotEqual(refreshed['previous']['record_id'], refreshed['record_id'])

    def test_runtime_distinguishes_external_input_drift_after_archive(self):
        self.setup_contract()
        dependency = self.root / 'toolchain.lock'
        dependency.write_text('initial', encoding='utf-8')
        contract_path = self.state / 'contract.json'
        contract = json.loads(contract_path.read_bytes())
        contract['verification_files'] = [str(dependency)]
        contract_path.write_text(json.dumps(contract), encoding='utf-8')
        self.prepare('release')
        release = self.cli('deploy', 'release')
        (self.root / 'release/artifact.json').unlink()
        self.cli('cleanup', 'release', '--released', '--apply')
        self.assertEqual(self.cli('runtime')['freshness'], 'CURRENT')
        dependency.write_text('changed', encoding='utf-8')
        actual = self.cli('runtime')
        self.assertTrue(actual['healthy'])
        self.assertEqual(actual['sha256'], release['sha256'])
        self.assertEqual(actual['freshness'], 'STALE_BUILD_INPUTS')
        self.assertEqual(actual['git_freshness'], 'CURRENT')
        self.assertEqual(actual['build_freshness'], 'STALE')
        self.cli('gate', '--runtime', blocked=True)
        self.write('later', 'moving Git input')
        self.add('advance Git while build is stale')
        both = self.cli('runtime')
        self.assertEqual((both['git_freshness'], both['build_freshness']), ('STALE_INPUTS', 'STALE'))

    def test_runtime_reports_unverified_for_unavailable_checkout_inputs(self):
        self.setup_contract()
        dependency = self.root / 'worktree-neighbor.lock'
        dependency.write_text('site input', encoding='utf-8')
        path = self.state / 'contract.json'
        contract = json.loads(path.read_bytes())
        contract['verification_files'] = ['../worktree-neighbor.lock']
        path.write_text(json.dumps(contract), encoding='utf-8')
        self.prepare('site')
        self.cli('deploy', 'site')
        self.assertEqual(self.cli('runtime')['build_freshness'], 'CURRENT')
        (self.root / 'site/artifact.json').unlink()
        self.cli('cleanup', 'site', '--released', '--apply')
        self.assertEqual(self.cli('runtime')['freshness'], 'UNVERIFIED_BUILD_INPUTS')
        self.cli('gate', '--runtime', blocked=True)

    def test_git_mutations_preserve_project_hooks(self):
        self.git('switch', '-c', 'target')
        self.write('next', 'advance')
        target = self.add('advance')
        self.git('switch', 'main')
        hooks = self.repo / '.git/hooks'
        hook = hooks / 'reference-transaction'
        hook.write_bytes(b'#!/bin/sh\nif [ "$1" = prepared ]; then exit 1; fi\n')
        hook.chmod(0o755)
        self.cli('fast-forward', '--expected', self.base, '--target', target, blocked=True)
        self.assertEqual(self.git('rev-parse', 'HEAD'), self.base)

    def test_contract_preview_and_delivery_gate(self):
        self.assertEqual(self.cli('gate')['status'], 'NOT_APPLICABLE')
        self.write('pyproject.toml', '# tracked build entry')
        base = self.add('native tool metadata')
        self.prepare('reviewed')
        self.setup_contract()
        proposed = self.root / 'proposal.json'
        (self.state / 'contract.json').replace(proposed)
        contract = json.loads(proposed.read_bytes())
        contract['verification_files'] = ['pyproject.toml']
        proposed.write_text(json.dumps(contract), encoding='utf-8')
        self.assertIn('pyproject.toml', self.cli('contract')['tracked_entrypoints'])
        args = ('contract', '--task', 'reviewed', '--from-json', str(proposed))
        self.assertEqual(self.cli(*args)['status'], 'PREVIEW')
        self.assertFalse((self.state / 'contract.json').exists())
        self.assertEqual(self.cli(*args, '--apply')['status'], 'CONFIGURED')
        self.cli('gate', '--task', 'reviewed', '--runtime', blocked=True)
        self.cli('deploy', 'reviewed')
        self.assertEqual(self.cli('gate', '--base', base, '--task', 'reviewed', '--runtime')['status'], 'PASS')
        self.cli('gate', '--task', 'reviewed', '--close', blocked=True)
        (self.root / 'reviewed/artifact.json').unlink()
        self.cli('cleanup', 'reviewed', '--released', '--apply')
        self.assertEqual(self.cli('gate', '--task', 'reviewed', '--close')['checks']['worktree'], 'PASS')

    def test_released_owned_cleanup_archives_and_leaves_stash(self):
        self.prepare('clean')
        tree = self.root / 'clean'
        unrelated = self.root / 'unmanaged'
        self.git('worktree', 'add', '--detach', str(unrelated), self.base)
        marker = unrelated / 'user.txt'
        marker.write_bytes(b'unrelated work in progress')
        self.write('scratch', 'stash stays')
        self.git('stash', 'push', '--include-untracked')
        self.cli('cleanup', 'clean', '--apply', blocked=True)
        (tree / 'user.txt').touch()
        self.cli('cleanup', 'clean', '--released', '--apply', blocked=True)
        (tree / 'user.txt').unlink()
        (tree / 'artifact.json').touch()
        self.cli('cleanup', 'clean', '--released', '--apply', blocked=True)
        (tree / 'artifact.json').unlink()
        self.assertFalse(self.cli('cleanup', 'clean', '--released')['applied'])
        result = self.cli('cleanup', 'clean', '--released', '--apply')
        self.assertFalse(tree.exists())
        self.assertEqual(self.git('rev-parse', result['archive']), self.base)
        self.assertEqual(self.cli('inspect')['stash_count'], 1)
        self.assertEqual(marker.read_bytes(), b'unrelated work in progress')
        self.assertFalse(self.cli('cleanup', 'clean', '--released', '--apply')['applied'])

    def test_cleanup_recovers_interruption_after_remove(self):
        self.prepare('interrupted')
        tree = self.root / 'interrupted'
        record = self.state / 'tasks/interrupted.json'
        self.interrupt_lifecycle('after-remove', 'cleanup', 'interrupted', '--released', '--apply')
        self.assertFalse(tree.exists())
        archive = 'refs/ewk/archive/interrupted'
        self.assertEqual(self.git('rev-parse', archive), self.base)
        self.assertEqual(json.loads(record.read_bytes())['phase'], 'ARCHIVING')
        self.cli('gate', '--task', 'interrupted', '--close', blocked=True)
        self.assertFalse(self.cli('cleanup', 'interrupted', '--released')['applied'])
        tree.mkdir()
        marker = tree / 'unrelated.txt'
        marker.write_bytes(b'new work in the old location')
        self.cli('cleanup', 'interrupted', '--released', '--apply', blocked=True)
        self.assertEqual(marker.read_bytes(), b'new work in the old location')
        marker.unlink()
        tree.rmdir()
        self.git('worktree', 'add', '--detach', str(tree), self.base)
        self.cli('cleanup', 'interrupted', '--released', '--apply', blocked=True)
        self.assertTrue(tree.is_dir())
        self.git('worktree', 'remove', '--', str(tree))
        self.git('update-ref', '-d', archive, self.base)
        self.cli('cleanup', 'interrupted', '--released', '--apply', blocked=True)
        self.git('update-ref', archive, self.base)
        self.assertTrue(self.cli('cleanup', 'interrupted', '--released', '--apply')['applied'])
        self.assertEqual(self.cli('gate', '--task', 'interrupted', '--close')['status'], 'PASS')
        self.git('update-ref', '-d', archive, self.base)
        self.cli('gate', '--task', 'interrupted', '--close', blocked=True)
        missing = '1' * len(self.base)
        loose_ref = self.repo / '.git' / archive
        loose_ref.parent.mkdir(parents=True, exist_ok=True)
        loose_ref.write_text(missing + '\n', encoding='ascii')
        task = json.loads(record.read_bytes())
        record.write_text(json.dumps({**task, 'candidate_sha': missing}), encoding='utf-8')
        self.cli('gate', '--task', 'interrupted', '--close', blocked=True)

    def test_cleanup_rechecks_existing_tree_on_resumed_remove(self):
        self.prepare('interrupted')
        tree = self.root / 'interrupted'
        self.interrupt_lifecycle('before-remove', 'cleanup', 'interrupted', '--released', '--apply')
        marker = tree / 'user.txt'
        marker.write_bytes(b'new content after release')
        self.cli('cleanup', 'interrupted', '--released', '--apply', blocked=True)
        self.assertEqual(marker.read_bytes(), b'new content after release')
        marker.unlink()
        self.assertTrue(self.cli('cleanup', 'interrupted', '--released', '--apply')['applied'])
        self.assertFalse(tree.exists())

    def test_cleanup_refuses_replacement_before_removal_starts(self):
        self.prepare('registered')
        tree = self.root / 'registered'
        self.git('worktree', 'remove', '--', str(tree))
        self.git('worktree', 'add', '--detach', str(tree), self.base)
        self.cli('cleanup', 'registered', '--released', '--apply', blocked=True)
        self.assertTrue(tree.is_dir())
        self.assertEqual(self.git('rev-parse', 'HEAD', cwd=tree), self.base)

    @unittest.skipIf(sys.platform == 'win32', 'literal trailing space in a POSIX directory')
    def test_cleanup_keeps_trailing_space_in_git_worktree_path(self):
        tree = self.root / 'candidate '
        self.cli('integrate', 'space', '--path', str(tree), '--owner', 'fixture', '--base', 'refs/heads/main')
        result = self.cli('cleanup', 'space', '--released')
        self.assertEqual(result['worktree'], str(tree))
        self.assertTrue(tree.is_dir())
        self.assertTrue(self.cli('cleanup', 'space', '--released', '--apply')['applied'])
        self.assertFalse(tree.exists())

    def test_checkpoint_and_knowledge_stay_local(self):
        source = self.root / 'context.json'
        data = {key: 'required fact' for key in ('owner','goal','constraints','acceptance','decisions','evidence','next')}
        source.write_text(json.dumps(data))
        self.cli('checkpoint', 'task', '--from-json', str(source))
        self.assertFalse(self.cli('checkpoint', 'task')['head_drift'])
        self.write('changed', 'new commit')
        self.add('new commit')
        self.assertTrue(self.cli('checkpoint', 'task')['head_drift'])
        data = {key: 'observed fact' for key in ('observation','evidence','root_cause','invariant','mechanism','verification')}
        source.write_text(json.dumps(data))
        self.assertEqual(self.cli('knowledge', 'lesson', '--from-json', str(source))['status'], 'PROPOSED')
        self.cli('knowledge', 'duplicate', '--from-json', str(source), blocked=True)
        evidence = self.root / 'checks.json'
        evidence.write_text('{"records":[]}')
        self.cli('knowledge', 'lesson', '--evidence', str(evidence), '--require', ',', blocked=True)
        self.assertEqual(self.cli('knowledge', 'lesson')['status'], 'PROPOSED')
        self.cli('promotion-plan', 'lesson', '--summary', 'Check the named evidence.', blocked=True)
        artifact = self.root / 'artifact.bin'
        artifact.write_bytes(b'verified')
        subprocess.run([sys.executable, '-B', str(CLI.with_name('ewk.py')), 'run', '--evidence', str(evidence),
                        '--id', 'verified', '--input', str(artifact), '--',
                        sys.executable, '-c', 'print("green")'],
                       check=True, capture_output=True, cwd=self.repo, timeout=30)
        self.cli('knowledge', 'lesson', '--evidence', str(evidence),
                 '--require', 'missing', '--require', 'verified', blocked=True)
        self.assertEqual(self.cli('knowledge', 'lesson', '--evidence', str(evidence),
                                  '--require', 'verified')['status'], 'VERIFIED')
        proposal = self.cli('promotion-plan', 'lesson', '--summary', 'Verify inputs before reuse.')
        self.assertEqual(proposal['status'], 'REVIEW_REQUIRED')
        self.assertNotIn('evidence', proposal)
        self.assertEqual(self.cli('gate', '--lesson', 'lesson')['checks']['lesson'], 'PASS')
        artifact.write_bytes(b'drifted')
        stale = subprocess.run([sys.executable, '-B', str(CLI), '--repo', str(self.repo),
                                'gate', '--lesson', 'lesson'], capture_output=True, timeout=100)
        self.assertEqual(stale.returncode, 1, stale.stderr)
        self.assertEqual(json.loads(stale.stdout)['checks']['lesson'], 'PENDING')
        self.cli('promotion-plan', 'lesson', '--summary', 'Verify inputs before reuse.', blocked=True)
        artifact.write_bytes(b'verified')
        self.assertEqual(self.cli('gate', '--lesson', 'lesson')['checks']['lesson'], 'PASS')
        evidence.write_bytes(evidence.read_bytes() + b'\n')
        self.cli('gate', '--lesson', 'lesson', blocked=True)
        self.assertEqual(self.cli('knowledge', 'lesson', '--archive')['status'], 'ARCHIVED')
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_nested_linked_worktree_uses_common_checkpoint_state(self):
        self.repo.joinpath('nested').mkdir()
        self.write('nested/tracked', 'fixture\n')
        base = self.add('nested input')
        linked = self.root / 'linked worktree'
        self.git('worktree', 'add', '--detach', str(linked), base)
        source = self.root / 'checkpoint.json'
        fields = ('owner', 'goal', 'constraints', 'acceptance', 'decisions', 'evidence', 'next')
        source.write_text(json.dumps(dict.fromkeys(fields, 'required fact')), encoding='utf-8')
        self.cli('checkpoint', 'linked', '--from-json', str(source), repo=linked / 'nested')
        self.assertTrue((self.state / 'checkpoints/linked.json').exists())
        root_scan = self.cli('inspect', '--event', 'resume', repo=linked)
        self.assertEqual(self.cli('inspect', '--event', 'resume', repo=linked / 'nested'), root_scan)
        self.assertEqual(root_scan['head'], base)
        self.assertIsNone(root_scan['branch'])
        self.assertIn('linked', root_scan['checkpoints'])

    def test_inspect_counts_records_not_paths_and_disambiguates_branch(self):
        self.git('mv', 'base', 'renamed')
        self.assertEqual(self.cli('inspect')['dirty_entries'], 1)
        self.git('tag', 'main')
        self.assertEqual(self.cli('inspect')['branch'], 'main')
        self.git('switch', '--detach', self.base)
        self.assertIsNone(self.cli('inspect')['branch'])
        empty = self.root / 'empty'
        self.git('init', '-b', 'new', str(empty))
        snapshot = self.cli('inspect', repo=empty)
        self.assertEqual((snapshot['head'], snapshot['branch']), (None, 'new'))

    def test_inspect_tracks_equal_diverged_and_missing_upstream(self):
        self.git('remote', 'add', 'origin', str(self.repo))
        tracking = 'refs/remotes/origin/main'
        self.git('update-ref', tracking, self.base)
        self.git('branch', '--set-upstream-to=origin/main', 'main')
        equal = self.cli('inspect')
        self.assertEqual((equal['tracking'], equal['ahead_behind'], equal['merge_base']),
                         (tracking, [0, 0], self.base))
        downstream = self.branch('side', self.base, 'downstream', 'upstream-only change\n')
        self.write('local', 'local-only change\n')
        self.add('local')
        self.git('update-ref', tracking, downstream)
        diverged = self.cli('inspect')
        self.assertEqual((diverged['ahead_behind'], diverged['merge_base']), ([1, 1], self.base))
        self.git('update-ref', '-d', tracking)
        missing = self.cli('inspect')
        self.assertEqual((missing['tracking'], missing['ahead_behind'], missing['merge_base']), (None, None, None))

    def test_integrate_rejects_missing_registered_worktree_before_recording_task(self):
        linked = self.root / 'linked'
        moved = self.root / 'moved'
        self.git('worktree', 'add', '--detach', str(linked), self.base)
        linked.rename(moved)
        before = self.git('worktree', 'list', '--porcelain')
        snapshot = self.cli('inspect', '--event', 'start')
        self.assertEqual([entry['worktree'] for entry in snapshot['worktrees'] if 'prunable' in entry],
                         [linked.as_posix()])
        self.cli('integrate', 'collision', '--path', str(linked), '--owner', 'fixture',
                 '--base', 'refs/heads/main', blocked=True)
        self.assertFalse((self.state / 'tasks/collision.json').exists())
        self.assertEqual(self.git('worktree', 'list', '--porcelain'), before)
        self.assertTrue(moved.is_dir())
        moved.rename(linked)
