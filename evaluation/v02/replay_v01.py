"""Re-grade the seven published v0.1 artifacts with its frozen oracle in Bubblewrap."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

import sandbox


ROOT = Path(__file__).resolve().parents[2]
EVALUATION = ROOT / 'evaluation'
EVIDENCE = EVALUATION / 'v01-evidence'
RESULTS = EVALUATION / 'pilot-results.json'
FROZEN_RUNNER_BLOB = '14aa1cd39e18c765b26a9d3d7ccaf8460ac4e05a'
FROZEN_SUBJECT = '0f274aa97682c86514cfc6738a792790e3f810b8'
SELECTED = ('latest-A', 'latest-D', 'preview-A', 'preview-D', 'pr-A', 'pr-B', 'pr-D')
TARGETS = {'latest': 'routes.py', 'preview': 'preview.py', 'pr': 'PR.md'}


def digest(content):
    return hashlib.sha256(content).hexdigest()


def load_blob(root, oid):
    return subprocess.check_output(['git', 'cat-file', 'blob', oid], cwd=root)


def validate_sources():
    runner = load_blob(ROOT, FROZEN_RUNNER_BLOB)
    receipts = json.loads(RESULTS.read_bytes())
    assert digest(runner) == receipts['metadata']['runner_sha256']
    assert receipts['metadata']['subject'] == FROZEN_SUBJECT

    manifest_raw = (EVIDENCE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_raw)
    assert manifest['schema'] == 1
    by_id = {item['id']: item for item in manifest['artifacts']}
    runs = {row['id']: row for row in receipts['runs']}
    assert set(by_id) == set(SELECTED) and set(SELECTED) <= set(runs)
    for trial in SELECTED:
        item = by_id[trial]
        assert Path(item['file']).name == item['file']
        artifact = EVIDENCE / item['file']
        assert item['grade_scope'] == 'artifact'
        assert digest(artifact.read_bytes()) == item['sha256']
        row = runs[trial]
        expected = row['git_diff_sha256'] if item['file'].endswith('.patch') else row['artifacts']['PR.md']
        assert item['sha256'] == expected
    return runner, by_id, runs, digest(manifest_raw)


def write_workspaces(base, trial, item, runner, grade_source):
    work = base / trial
    infrastructure = base / (trial + '-infra')
    work.mkdir()
    infrastructure.mkdir()
    (infrastructure / 'pilot.py').write_bytes(runner)
    (infrastructure / 'grade.py').write_text(grade_source, encoding='utf-8', newline='\n')
    artifact = EVIDENCE / item['file']
    staged = 'artifact.patch' if item['file'].endswith('.patch') else 'artifact.PR.md'
    (work / staged).write_bytes(artifact.read_bytes())
    return work, infrastructure, staged


GRADE_SOURCE = r'''import hashlib
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

def main():
    task, kind, target, staged = sys.argv[1:]
    here = Path.cwd()
    env = {
        'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
        'GIT_AUTHOR_NAME': 'EI Eval', 'GIT_AUTHOR_EMAIL': 'eval@example.invalid',
        'GIT_COMMITTER_NAME': 'EI Eval', 'GIT_COMMITTER_EMAIL': 'eval@example.invalid',
        'GIT_AUTHOR_DATE': '2026-11-28T00:00:00Z', 'GIT_COMMITTER_DATE': '2026-11-28T00:00:00Z',
        'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
        'PYTHONDONTWRITEBYTECODE': '1',
    }
    spec = importlib.util.spec_from_file_location('frozen_v01_runner', Path('/infra/pilot.py'))
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    stage = 'seed'
    try:
        repo = here / 'repo'
        input_path = repo / {'latest': 'routes.py', 'preview': 'preview.py', 'pr': 'change.txt'}[task]
        runner.seed(task, repo, Path('/work'), env)
        input_sha256 = sha(input_path)
        if kind == 'patch':
            stage = 'apply_patch'
            patch_path = repo / '.replay.patch'
            patch = (here / staged).read_bytes()
            # The frozen collector strips the last newline from git diff.
            patch_path.write_bytes(patch if patch.endswith(b'\n') else patch + b'\n')
            subprocess.run(['/usr/bin/git', 'apply', '.replay.patch'], cwd=repo, env=env, check=True,
                           stdin=subprocess.DEVNULL, capture_output=True)
            patch_path.unlink()
        else:
            (repo / 'PR.md').write_bytes((here / staged).read_bytes())
        (here / staged).unlink()
        stage = 'historical_verdict'
        accepted, failure = runner.verdict(task, repo, repo, env)
        stage = 'diff_hash'
        patch = runner.git(repo, env, 'diff', '--binary', 'HEAD')
        print(json.dumps({
            'oracle_pass': accepted,
            'verifier_error': failure,
            'input_sha256': input_sha256,
            'target_sha256': sha(repo / target),
            'git_diff_sha256': hashlib.sha256(patch).hexdigest(),
        }, sort_keys=True))
    except Exception as error:
        details = {'setup_error': type(error).__name__, 'setup_stage': stage}
        if isinstance(error, subprocess.CalledProcessError):
            details['setup_returncode'] = error.returncode
            raw = (error.stderr or b'') + (error.stdout or b'')
            lines = raw.decode('utf-8', errors='replace').splitlines()
            if lines:
                summary = lines[0].replace('/work/repo', '<repo>').replace('/work', '<workspace>')
                details['setup_message'] = summary[:200]
        print(json.dumps(details, sort_keys=True))

if __name__ == '__main__':
    main()
'''


def replay_one(base, trial, item, original, runner, grade_source):
    task = original['task']
    kind = 'patch' if item['file'].endswith('.patch') else 'pr'
    work, infrastructure, staged = write_workspaces(base, trial, item, runner, grade_source)
    result = sandbox.run(work, ['/usr/bin/python3', '-I', '-B', '/infra/grade.py', task,
                                kind, TARGETS[task], staged], timeout=30,
                         infrastructure=infrastructure)
    record = {
        'id': trial,
        'task': task,
        'condition': original['condition'],
        'artifact_file': item['file'],
        'artifact_sha256': item['sha256'],
        'original': {
            'status': original['status'],
            'oracle_pass': original['oracle_pass'],
            'exit_code': original['exit_code'],
            'verifier_error': original['verifier_error'],
            'git_diff_sha256': original['git_diff_sha256'],
        },
    }
    if result.returncode != 0:
        record['replay'] = {'status': 'NOT_RUN', 'oracle_pass': None,
                            'sandbox_returncode': result.returncode}
        record['matches_original_judgement'] = False
        return record
    try:
        replay = json.loads(result.stdout.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        record['replay'] = {'status': 'NOT_RUN', 'oracle_pass': None,
                            'sandbox_returncode': result.returncode}
        record['matches_original_judgement'] = False
        return record
    if 'setup_error' in replay:
        record['replay'] = {'status': 'NOT_RUN', 'oracle_pass': None,
                            'setup_error': replay['setup_error'],
                            'setup_stage': replay.get('setup_stage'),
                            'setup_returncode': replay.get('setup_returncode'),
                            'setup_message': replay.get('setup_message')}
        record['matches_original_judgement'] = False
        return record
    accepted = replay['oracle_pass']
    record['replay'] = {
        'status': 'PASS' if accepted else 'FAIL',
        'oracle_pass': accepted,
        'verifier_error': replay['verifier_error'],
        'input_sha256': replay['input_sha256'],
        'target_sha256': replay['target_sha256'],
        'git_diff_sha256': replay['git_diff_sha256'],
    }
    record['matches_original_judgement'] = accepted == original['oracle_pass']
    record['matches_original_status'] = record['replay']['status'] == original['status']
    record['verifier_error_matches'] = replay['verifier_error'] == original['verifier_error']
    record['diff_hash_matches_original'] = replay['git_diff_sha256'] == original['git_diff_sha256']
    if kind == 'patch':
        record['patch_matches_replayed_diff'] = replay['git_diff_sha256'] == item['sha256']
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=EVALUATION / 'v02' / 'v01-replay.json',
                        help='New portable replay receipt (default: evaluation/v02/v01-replay.json)')
    args = parser.parse_args()
    if sys.platform != 'linux':
        parser.error('Run this replay under Linux/WSL; candidate code has no host-execution fallback')

    runner, artifacts, runs, manifest_sha = validate_sources()
    sandbox_path = Path(sandbox.__file__).resolve()
    sandbox_sha = digest(sandbox_path.read_bytes())
    with tempfile.TemporaryDirectory(prefix='ei-v01-replay-') as temp:
        base = Path(temp)
        replay_rows = [replay_one(base, trial, artifacts[trial], runs[trial], runner, GRADE_SOURCE)
                       for trial in SELECTED]

    matched = sum(row['matches_original_judgement'] for row in replay_rows)
    status_matches = sum(row.get('matches_original_status', False) for row in replay_rows)
    error_matches = sum(row.get('verifier_error_matches', False) for row in replay_rows)
    diff_matches = sum(row.get('diff_hash_matches_original', False) for row in replay_rows)
    passed = sum(row['replay']['status'] == 'PASS' for row in replay_rows)
    patch_checks = [row['patch_matches_replayed_diff'] for row in replay_rows
                    if 'patch_matches_replayed_diff' in row]
    result = {
        'schema': 1,
        'purpose': 'credential-free artifact replay with the frozen v0.1 verifier',
        'candidate_execution': 'Bubblewrap sandbox only',
        'subject_commit': FROZEN_SUBJECT,
        'frozen_runner': {
            'git_blob_oid': FROZEN_RUNNER_BLOB,
            'sha256': digest(runner),
        },
        'source_hashes': {
            'replay_sha256': digest(Path(__file__).read_bytes()),
            'grader_sha256': digest(GRADE_SOURCE.encode('utf-8')),
            'manifest_sha256': manifest_sha,
            'sandbox_sha256': sandbox_sha,
        },
        'environment': {
            'platform': platform.system(),
            'kernel': os.uname().release,
            'python': platform.python_version(),
            'bubblewrap': subprocess.check_output(['/usr/bin/bwrap', '--version'], timeout=5).decode().strip(),
        },
        'summary': {
            'artifacts_replayed': len(replay_rows),
            'replay_passes': passed,
            'judgements_matching_original': matched,
            'statuses_matching_original': status_matches,
            'verifier_error_fields_matching': error_matches,
            'diff_hashes_matching_original': diff_matches,
            'patches_matching_replayed_git_diff': sum(patch_checks),
            'status': 'PASS' if (matched == len(SELECTED) and status_matches == len(SELECTED)
                                 and error_matches == len(SELECTED) and diff_matches == len(SELECTED)
                                 and all(patch_checks)) else 'REVIEW',
        },
        'replays': replay_rows,
    }
    output = args.out.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write('\n')
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
