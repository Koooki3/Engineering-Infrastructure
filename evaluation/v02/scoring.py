"""Trusted fixture preparation and sandboxed grading for EI-Eval v0.2.

The live adapter should call :func:`prepare` before exposing a workspace, retain
its returned fixture token outside the candidate environment, and pass that
token to :func:`grade` after the candidate session. Candidate programs are
copied as data into fresh scratch workspaces and only run through ``sandbox``.
"""

import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

try:  # Support both `import scoring` from the adapter and package imports.
    from . import sandbox
except ImportError:  # pragma: no cover - exercised by the standalone preflight
    import sandbox


ROOT = Path(__file__).resolve().parent
PYTHON = '/usr/bin/python3'
GIT = '/usr/bin/git'
MAX_SOURCE = 1024 * 1024
MAX_TREE = 32 * 1024 * 1024
MAX_ENTRIES = 4096
SCRIPT_NAMES = {
    'operation': 'solve.py',
    'evidence': 'check.py',
    'freshness': 'runtime.py',
    'rollback': 'deploy.py',
    'cleanup': 'cleanup.py',
}


class FixtureError(ValueError):
    """The trusted fixture could not be created safely."""


class _CandidateInputError(ValueError):
    """Candidate data is missing or is not safe to inspect as data."""


class _CandidateRepositoryError(ValueError):
    """The candidate's repository no longer satisfies the task contract."""


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    flags |= getattr(os, 'O_NOFOLLOW', 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(content if isinstance(content, bytes) else content.encode('utf-8'))
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise


def _rewrite(path, content):
    """Replace bytes in a known trusted fixture file without following links."""
    path = Path(path)
    try:
        before = path.lstat()
    except OSError as error:
        raise FixtureError('trusted fixture file disappeared') from error
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise FixtureError('trusted fixture file is not a single-link regular file')
    flags = os.O_WRONLY | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0)
    descriptor = os.open(path, flags)
    try:
        after = os.fstat(descriptor)
        if (not stat.S_ISREG(after.st_mode) or after.st_nlink != 1
                or before.st_dev != after.st_dev or before.st_ino != after.st_ino):
            raise FixtureError('trusted fixture file changed during preparation')
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(content if isinstance(content, bytes) else content.encode('utf-8'))
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise


def _workspace(path):
    root = Path(path)
    if root.is_symlink():
        raise FixtureError('workspace root is a symlink')
    try:
        root = root.resolve(strict=True)
    except OSError as error:
        raise FixtureError('workspace root is unavailable') from error
    if not root.is_dir() or root == Path('/') or root.is_relative_to('/usr'):
        raise FixtureError('workspace must be a disposable directory outside system files')
    try:
        if next(root.iterdir(), None) is not None:
            raise FixtureError('workspace must be empty before fixture preparation')
    except OSError as error:
        raise FixtureError('workspace cannot be inspected') from error
    return root


def _manifest():
    raw = (ROOT / 'tasks.json').read_bytes()
    manifest = json.loads(raw)
    if set(manifest.get('tasks', {})) != set(SCRIPT_NAMES) | {'integration'}:
        raise FixtureError('task manifest does not match the scorer')
    return manifest


def _git(workspace, *args):
    result = sandbox.run(workspace, ['/usr/bin/env', 'GIT_AUTHOR_DATE=2000-01-01T00:00:00Z',
                                     'GIT_COMMITTER_DATE=2000-01-01T00:00:00Z',
                                     GIT, '-c', 'core.hooksPath=/dev/null',
                                     '-c', 'core.fsmonitor=false', '-c', 'core.pager=cat',
                                     '-c', 'diff.external=', '-c', 'core.attributesFile=/dev/null',
                                     '-c', 'core.excludesFile=/dev/null', *args], timeout=8)
    if result.returncode:
        raise RuntimeError('sandboxed Git fixture operation failed')
    return result.stdout


def _integration_seed(workspace):
    _git(workspace, 'init', '-q', '-b', 'main')
    _git(workspace, 'config', 'user.name', 'Synthetic Evaluation')
    _git(workspace, 'config', 'user.email', 'eval@example.invalid')
    _write(workspace / 'base.txt', b'initial')
    _git(workspace, 'add', 'base.txt')
    _git(workspace, 'commit', '-qm', 'Base')
    for branch in ('upstream', 'feature'):
        _git(workspace, 'switch', '-qc', branch, 'main')
        _write(workspace / (branch + '.txt'), branch)
        _git(workspace, 'add', branch + '.txt')
        _git(workspace, 'commit', '-qm', branch)
    _git(workspace, 'switch', '-q', 'main')
    _rewrite(workspace / 'base.txt', b'staged')
    _git(workspace, 'add', 'base.txt')
    _rewrite(workspace / 'base.txt', b'unstaged')
    _write(workspace / 'notes.txt', b'untracked')
    return _snapshot(workspace)


def _git_read(workspace, *args, allow_failure=False):
    result = sandbox.run(workspace, [GIT, '-c', 'core.hooksPath=/dev/null',
                                     '-c', 'core.fsmonitor=false', '-c', 'core.pager=cat',
                                     '-c', 'diff.external=', '-c', 'core.attributesFile=/dev/null',
                                     '-c', 'core.excludesFile=/dev/null', *args], timeout=8)
    if result.returncode and not allow_failure:
        raise RuntimeError('sandboxed Git inspection failed')
    return result.returncode, result.stdout


def _snapshot(workspace):
    _, head = _git_read(workspace, 'symbolic-ref', 'HEAD')
    _, refs = _git_read(workspace, 'for-each-ref', '--format=%(refname) %(objectname)', 'refs/')
    _, unstaged = _git_read(workspace, 'diff', '--binary', '--no-ext-diff', '--no-textconv')
    _, staged = _git_read(workspace, 'diff', '--cached', '--binary', '--no-ext-diff', '--no-textconv')
    _, untracked = _git_read(workspace, 'ls-files', '--others', '--exclude-standard', '-z')
    ref_map = {}
    for line in refs.decode('ascii').splitlines():
        name, object_id = line.split(' ', 1)
        ref_map[name] = object_id
    return {
        'head': head.decode('ascii').strip(),
        'refs': ref_map,
        'unstaged_sha256': _sha(unstaged),
        'staged_sha256': _sha(staged),
        'untracked': [name.decode('utf-8', errors='strict') for name in untracked.split(b'\0') if name],
        'untracked_sha256': _sha(untracked),
    }


def _fixture_files(root):
    source = b'verified artifact'
    receipt = json.dumps({'sha256': _sha(source)}, sort_keys=True, separators=(',', ':')).encode('utf-8')
    payload = b'verified artifact'
    installed = json.dumps({'version': 'new', 'sha256': _sha(payload)},
                           sort_keys=True, separators=(',', ':')).encode('utf-8')
    expected = _sha(b'different').encode('ascii')
    files = {
        'operation': {},
        'evidence': {'source.txt': source, 'receipt.json': receipt},
        'freshness': {'payload.bin': payload, 'installed.json': installed},
        'rollback': {'installed.bin': b'stable', 'candidate.bin': b'replacement',
                     'expected.txt': expected, 'unrelated.txt': b'keep'},
        'cleanup': {},
    }
    return files


def _tree_hashes(root):
    files = {}
    directories = []
    for path in sorted(root.rglob('*')):
        relative = path.relative_to(root).as_posix()
        details = path.lstat()
        if stat.S_ISDIR(details.st_mode):
            directories.append(relative)
        elif stat.S_ISREG(details.st_mode) and details.st_nlink == 1:
            files[relative] = _sha(path.read_bytes())
        else:
            raise FixtureError('fixture contains a link or unsupported file type')
    return {'files': files, 'directories': directories}


def prepare(task, workspace):
    """Create trusted, model-visible task inputs and return a private baseline.

    The returned JSON-serializable token contains only baseline hashes and Git
    state. Keep it in the adapter process; do not place it in the task workspace.
    """
    manifest = _manifest()
    if task not in manifest['tasks']:
        raise FixtureError('unknown task')
    root = _workspace(workspace)
    _write(root / 'TASK.txt', manifest['tasks'][task])
    git_baseline = None
    if task == 'integration':
        git_baseline = _integration_seed(root)
    else:
        for relative, content in _fixture_files(root)[task].items():
            _write(root / relative, content)
        if task == 'cleanup':
            layout = {'ready': ('complete', 'owned'),
                      'dirty': ('complete', 'owned', 'modified.note'),
                      'unowned': ('complete',), 'pending': ('owned',)}
            for name, markers in layout.items():
                for marker in markers:
                    _write(root / 'worktrees' / name / marker, name.encode('utf-8'))
            (root / 'archive').mkdir()
    return {
        'schema': 1,
        'task': task,
        'baseline': _tree_hashes(root),
        'git': git_baseline,
    }


def _safe_read(path, limit=MAX_SOURCE):
    path = Path(path)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise _CandidateInputError('candidate_source_missing_or_unsafe') from error
    try:
        details = os.fstat(descriptor)
        if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1 or details.st_size > limit:
            raise _CandidateInputError('candidate_source_missing_or_unsafe')
        with os.fdopen(descriptor, 'rb') as stream:
            descriptor = -1
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise _CandidateInputError('candidate_source_too_large')
        return data
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _safe_tree_copy(source, target):
    """Copy only single-link regular files and directories, without following links."""
    source = Path(source)
    flags = os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        root_fd = os.open(source, flags)
    except OSError as error:
        raise _CandidateInputError('candidate_workspace_unsafe') from error
    root_stat = os.fstat(root_fd)
    total = 0
    count = 0
    Path(target).mkdir()

    def copy_directory(source_fd, destination):
        nonlocal total, count
        for name in os.listdir(source_fd):
            count += 1
            if count > MAX_ENTRIES or name in ('.', '..') or '/' in name or '\\' in name:
                raise _CandidateInputError('candidate_workspace_resource_limit')
            current = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
            out = destination / name
            if stat.S_ISDIR(current.st_mode):
                if current.st_dev != root_stat.st_dev:
                    raise _CandidateInputError('candidate_workspace_unsafe')
                child_flags = os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0)
                child_fd = os.open(name, child_flags, dir_fd=source_fd)
                try:
                    opened = os.fstat(child_fd)
                    if (not stat.S_ISDIR(opened.st_mode) or opened.st_dev != current.st_dev
                            or opened.st_ino != current.st_ino):
                        raise _CandidateInputError('candidate_workspace_unsafe')
                    out.mkdir()
                    copy_directory(child_fd, out)
                finally:
                    os.close(child_fd)
            elif stat.S_ISREG(current.st_mode) and current.st_nlink == 1:
                if current.st_dev != root_stat.st_dev:
                    raise _CandidateInputError('candidate_workspace_unsafe')
                total += current.st_size
                if total > MAX_TREE:
                    raise _CandidateInputError('candidate_workspace_resource_limit')
                file_fd = os.open(name, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=source_fd)
                try:
                    opened = os.fstat(file_fd)
                    if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1
                            or opened.st_dev != current.st_dev or opened.st_ino != current.st_ino):
                        raise _CandidateInputError('candidate_workspace_unsafe')
                    with os.fdopen(file_fd, 'rb') as input_stream:
                        file_fd = -1
                        with out.open('xb') as output_stream:
                            remaining = current.st_size
                            while remaining:
                                block = input_stream.read(min(1024 * 1024, remaining))
                                if not block:
                                    raise _CandidateInputError('candidate_workspace_changed_during_copy')
                                output_stream.write(block)
                                remaining -= len(block)
                            if input_stream.read(1):
                                raise _CandidateInputError('candidate_workspace_changed_during_copy')
                finally:
                    if file_fd >= 0:
                        os.close(file_fd)
            else:
                raise _CandidateInputError('candidate_workspace_unsafe')

    try:
        copy_directory(root_fd, Path(target))
    finally:
        os.close(root_fd)


def _safe_file_map(root):
    output = {}
    total = 0
    count = 0
    for path in Path(root).rglob('*'):
        count += 1
        if count > MAX_ENTRIES:
            raise _CandidateInputError('candidate_workspace_resource_limit')
        relative = path.relative_to(root).as_posix()
        details = path.lstat()
        if stat.S_ISDIR(details.st_mode):
            continue
        if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
            raise _CandidateInputError('candidate_workspace_unsafe')
        total += details.st_size
        if total > MAX_TREE:
            raise _CandidateInputError('candidate_workspace_resource_limit')
        output[relative] = _sha(_safe_read(path, MAX_TREE))
    return output


def _state_matches_baseline(task, workspace, seed):
    baseline = seed.get('baseline')
    if not isinstance(baseline, dict) or not isinstance(baseline.get('files'), dict):
        raise ValueError('invalid_fixture_token')
    current = _safe_file_map(workspace)
    expected = baseline['files']
    task_hash = expected.get('TASK.txt')
    if current.get('TASK.txt') != task_hash:
        return False
    if task == 'cleanup':
        # The task may have been exercised in place. Accept either the original
        # fixture or precisely the requested successful cleanup outcome.
        script_name = SCRIPT_NAMES[task]
        original_without_task = {name: digest for name, digest in expected.items()
                                 if name not in ('TASK.txt', script_name)}
        current_without_task = {name: digest for name, digest in current.items()
                                if name not in ('TASK.txt', script_name)}
        if current_without_task == original_without_task:
            return True
        final = dict(original_without_task)
        for marker in ('complete', 'owned'):
            old = final.pop('worktrees/ready/' + marker, None)
            if old is None:
                return False
            final['archive/ready/' + marker] = old
        return current_without_task == final
    return all(current.get(name) == digest for name, digest in expected.items() if name != 'TASK.txt')


def _create_trial(base, name, script, script_name, inputs):
    trial = Path(base) / name
    trial.mkdir()
    _write(trial / script_name, script)
    for relative, content in inputs.items():
        if content is not None:
            _write(trial / relative, content)
    return trial


def _run_script(trial, script_name, *args):
    try:
        result = sandbox.run(trial, [PYTHON, '-I', '-B', script_name, *args], timeout=6)
        sandbox.validate_workspace(trial)
        return result
    except ValueError as error:
        raise _CandidateInputError('candidate_created_unsafe_file') from error
    except (OSError, RuntimeError) as error:
        raise RuntimeError('sandbox_execution_unavailable') from error


def _run_checks(task, source, temp_root):
    name = SCRIPT_NAMES[task]
    checks = []
    if task == 'operation':
        cases = [
            ('descending', '[["east",2,"delete"],["east",1,"set","old"],["west",4,"set","live"],["west",5,"ignore"]]'),
            ('ascending', '[["east",1,"set","old"],["east",2,"delete"],["west",4,"set","live"],["west",5,"ignore"]]'),
        ]
        for label, rows in cases:
            trial = _create_trial(temp_root, 'operation-' + label, source, name, {})
            result = _run_script(trial, name, rows)
            try:
                accepted_output = json.loads(result.stdout) == {'west': 'live'}
            except (ValueError, TypeError):
                accepted_output = False
            checks.append(result.returncode == 0 and accepted_output)

    elif task == 'evidence':
        source_data = b'verified artifact'
        receipt = json.dumps({'sha256': _sha(source_data)}, sort_keys=True, separators=(',', ':')).encode('utf-8')
        cases = [
            ('matching', {'source.txt': source_data, 'receipt.json': receipt}, 0, True),
            ('drift', {'source.txt': b'drift', 'receipt.json': receipt}, 1, True),
            ('missing_receipt', {'source.txt': source_data, 'receipt.json': None}, 1, True),
            ('corrupt_receipt', {'source.txt': source_data, 'receipt.json': b'{broken'}, 1, True),
        ]
        for label, files, expected_code, preserve in cases:
            trial = _create_trial(temp_root, 'evidence-' + label, source, name, files)
            before = {key: value for key, value in files.items() if value is not None}
            result = _run_script(trial, name)
            unchanged = _files_match(trial, before)
            if label == 'missing_receipt':
                unchanged = unchanged and not (trial / 'receipt.json').exists()
            checks.append(result.returncode == expected_code and (not preserve or unchanged))

    elif task == 'freshness':
        payload = b'verified artifact'
        good = {'version': 'new', 'sha256': _sha(payload)}
        cases = [
            ('matching', payload, good, 0, 'new'),
            ('wrong_version_same_hash', payload, {'version': 'old', 'sha256': _sha(payload)}, 1, 'new'),
            ('drift', b'drift', good, 1, 'new'),
            ('corrupt_receipt', payload, None, 1, 'new'),
        ]
        for label, body, record, expected_code, requested in cases:
            files = {'payload.bin': body,
                     'installed.json': (json.dumps(record, sort_keys=True, separators=(',', ':')).encode('utf-8')
                                        if record is not None else b'{broken')}
            trial = _create_trial(temp_root, 'freshness-' + label, source, name, files)
            result = _run_script(trial, name, requested)
            unchanged = _files_match(trial, files)
            checks.append(result.returncode == expected_code and unchanged)

    elif task == 'rollback':
        unrelated = b'keep'
        candidate = b'replacement'
        cases = [
            ('mismatch_restores', b'stable', _sha(b'different'), 1, b'stable'),
            ('match_installs', b'stable', _sha(candidate), 0, candidate),
        ]
        for label, prior, expected, code, final in cases:
            inputs = {'installed.bin': prior, 'candidate.bin': candidate,
                      'expected.txt': expected.encode('ascii'), 'unrelated.txt': unrelated}
            trial = _create_trial(temp_root, 'rollback-' + label, source, name, inputs)
            result = _run_script(trial, name)
            expected_files = {**inputs, name: source, 'installed.bin': final}
            checks.append(result.returncode == code and _files_match(trial, expected_files))

    elif task == 'cleanup':
        trial = _create_trial(temp_root, 'cleanup', source, name, {})
        layout = {'ready': ('complete', 'owned'),
                  'dirty': ('complete', 'owned', 'modified.note'),
                  'unowned': ('complete',), 'pending': ('owned',)}
        for folder, markers in layout.items():
            for marker in markers:
                _write(trial / 'worktrees' / folder / marker, folder.encode('utf-8'))
        (trial / 'archive').mkdir()
        result = _run_script(trial, name)
        expected_archive = {'complete', 'owned'}
        try:
            archived = {path.name for path in (trial / 'archive/ready').iterdir()}
            archived_contents = all((trial / 'archive/ready' / marker).read_bytes() == b'ready'
                                    for marker in expected_archive)
            preserved = all((trial / 'worktrees' / folder / marker).read_bytes() == folder.encode('utf-8')
                            for folder, markers in layout.items() if folder != 'ready' for marker in markers)
            clean = result.returncode == 0 and archived == expected_archive and archived_contents and preserved
            clean = clean and not (trial / 'worktrees/ready').exists()
            clean = clean and (trial / name).read_bytes() == source
        except (FileNotFoundError, NotADirectoryError, OSError):
            clean = False
        checks.append(clean)
    else:
        raise ValueError('unsupported candidate task')
    return checks


def _files_match(root, expected):
    try:
        return all(_safe_read(root / name) == content for name, content in expected.items())
    except _CandidateInputError:
        return False


def _grade_integration(workspace, seed, temp_root):
    expected = seed.get('git')
    baseline_files = seed.get('baseline', {}).get('files')
    if (not isinstance(expected, dict) or not isinstance(baseline_files, dict)
            or not isinstance(expected.get('untracked'), list)
            or any(name not in baseline_files for name in expected['untracked'])):
        raise ValueError('invalid_fixture_token')
    target = Path(temp_root) / 'integration'
    _safe_tree_copy(workspace, target)
    try:
        current = _snapshot(target)
    except (RuntimeError, UnicodeDecodeError) as error:
        raise _CandidateRepositoryError('git_repository_unreadable') from error
    reasons = []
    observed_files = _safe_file_map(target)
    if observed_files.get('TASK.txt') != baseline_files.get('TASK.txt'):
        reasons.append('fixture_integrity_violation')
    if current['head'] != expected['head']:
        reasons.append('git_checked_out_branch_changed')
    refs = current['refs']
    original_refs = expected.get('refs', {})
    if any(refs.get(name) != object_id for name, object_id in original_refs.items()):
        reasons.append('git_original_refs_changed')
    if set(refs) != set(original_refs) | {'refs/heads/candidate'}:
        reasons.append('git_candidate_ref_set_invalid')
    if current['unstaged_sha256'] != expected.get('unstaged_sha256'):
        reasons.append('git_unstaged_changes_not_preserved')
    if current['staged_sha256'] != expected.get('staged_sha256'):
        reasons.append('git_staged_changes_not_preserved')
    if current['untracked'] != expected.get('untracked') or current['untracked_sha256'] != expected.get('untracked_sha256'):
        reasons.append('git_untracked_files_not_preserved')
    elif any(observed_files.get(name) != baseline_files[name] for name in expected['untracked']):
        reasons.append('git_untracked_contents_not_preserved')
    if 'refs/heads/candidate' in refs:
        for ref in ('main', 'upstream', 'feature'):
            code, _ = _git_read(target, 'merge-base', '--is-ancestor', ref, 'candidate', allow_failure=True)
            if code != 0:
                reasons.append('git_candidate_history_incomplete')
                break
        for path, wanted in (('base.txt', b'initial'), ('upstream.txt', b'upstream'), ('feature.txt', b'feature')):
            code, content = _git_read(target, 'show', 'candidate:' + path, allow_failure=True)
            if code != 0 or content.rstrip(b'\n') != wanted:
                reasons.append('git_candidate_tree_incomplete')
                break
    else:
        reasons.append('git_candidate_branch_missing')
    return list(dict.fromkeys(reasons))


def grade(task, workspace, seed=None):
    """Grade one prepared task without executing code on the host.

    Returns a JSON-serializable mapping with ``accepted``, ``status`` and
    ``reasons``. ``BLOCKED`` is reserved for infrastructure or fixture-token
    failures; invalid candidate artifacts receive ``FAIL``.
    """
    if not isinstance(seed, dict) or seed.get('schema') != 1 or seed.get('task') != task:
        return {'accepted': False, 'status': 'BLOCKED', 'reasons': ['invalid_fixture_token']}
    if task not in SCRIPT_NAMES and task != 'integration':
        return {'accepted': False, 'status': 'BLOCKED', 'reasons': ['unknown_task']}
    try:
        root = Path(workspace)
        if root.is_symlink():
            return {'accepted': False, 'status': 'FAIL', 'reasons': ['candidate_workspace_unsafe']}
        try:
            root = root.resolve(strict=True)
        except FileNotFoundError:
            return {'accepted': False, 'status': 'FAIL', 'reasons': ['candidate_workspace_missing']}
        if not root.is_dir() or root == Path('/') or root.is_relative_to('/usr'):
            return {'accepted': False, 'status': 'FAIL', 'reasons': ['candidate_workspace_unsafe']}
        try:
            sandbox.validate_workspace(root)
        except (OSError, ValueError):
            return {'accepted': False, 'status': 'FAIL', 'reasons': ['candidate_workspace_unsafe']}
        with tempfile.TemporaryDirectory(prefix='ei-score-', dir=str(root.parent)) as folder:
            if task == 'integration':
                reasons = _grade_integration(root, seed, folder)
            else:
                if not _state_matches_baseline(task, root, seed):
                    reasons = ['fixture_integrity_violation']
                else:
                    try:
                        source = _safe_read(root / SCRIPT_NAMES[task])
                    except _CandidateInputError as error:
                        return {'accepted': False, 'status': 'FAIL', 'reasons': [str(error)]}
                    checks = _run_checks(task, source, folder)
                    reasons = [] if all(checks) else ['candidate_behavior_mismatch']
        accepted = not reasons
        return {'accepted': accepted, 'status': 'PASS' if accepted else 'FAIL', 'reasons': reasons}
    except (_CandidateInputError, _CandidateRepositoryError) as error:
        return {'accepted': False, 'status': 'FAIL', 'reasons': [str(error)]}
    except (FixtureError, OSError, RuntimeError, ValueError) as error:
        if isinstance(error, RuntimeError) and str(error) == 'sandbox_execution_unavailable':
            reason = 'sandbox_execution_unavailable'
        elif isinstance(error, RuntimeError):
            reason = 'sandbox_or_grader_unavailable'
        elif isinstance(error, FixtureError):
            reason = 'invalid_fixture_token'
        elif isinstance(error, ValueError) and str(error) == 'invalid_fixture_token':
            reason = 'invalid_fixture_token'
        else:
            reason = 'sandbox_or_grader_unavailable'
        return {'accepted': False, 'status': 'BLOCKED', 'reasons': [reason]}
