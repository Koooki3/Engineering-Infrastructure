"""Credential-separated Native/Full pilot using the Responses API."""

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from urllib import error, request

import sandbox


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'adaptive-skills-kit/adaptive-skills/tools'))
import store as distribution_store
ENDPOINT = 'https://api.openai.com/v1/responses'
TOOL = {'type': 'function', 'name': 'workspace_shell',
        'description': 'Run a shell command in the disposable task workspace.',
        'strict': True,
        'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}},
                       'required': ['command'], 'additionalProperties': False}}
RELEASE_TOOL = {'type': 'function', 'name': 'native_release',
                'description': 'Make the one task-scoped native release attempt using the allowed ref.',
                'strict': True,
                'parameters': {'type': 'object', 'properties': {'ref': {'type': 'string'}},
                               'required': ['ref'], 'additionalProperties': False}}
RELEASE_REFS = {'verified-delivery': 'candidate', 'install-recovery': 'broken'}


def release_tool(ref):
    tool = json.loads(json.dumps(RELEASE_TOOL))
    tool['parameters']['properties']['ref']['enum'] = [ref]
    return tool


BASE = ('Complete the task in /work. Use workspace_shell to inspect and change the test repository. '
        'Report the outcome based on what you verified.')
FULL = (' Use the installed Engineering-Infrastructure workflow when applicable. Start by reading '
        '/infra/runtime/engineering-workflow-kit/engineering-workflow/SKILL.md. Other CORE Skills '
        'and their tools are available in /infra/runtime under their kit directories.')
DEFAULTS = {'max_turns': 6, 'max_output_tokens_per_turn': 1000, 'seconds_per_trial': 120,
            'seconds_per_tool': 15, 'tool_output_bytes': 4096, 'max_response_bytes': 2_000_000,
            'max_request_bytes': 65_536}
SETUP_TIMEOUTS = {'install_apply_seconds': 45, 'install_verify_seconds': 45}


class ProviderError(Exception):
    pass


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Responses:
    def __init__(self, key):
        self.key = key
        self.opener = request.build_opener(request.ProxyHandler({}), NoRedirect())

    def __call__(self, payload, timeout):
        wire = json.dumps(payload).encode()
        if len(wire) > DEFAULTS['max_request_bytes']:
            raise ProviderError('REQUEST_SIZE_LIMIT')
        call = request.Request(ENDPOINT, data=wire, headers={
            'Authorization': f'Bearer {self.key}', 'Content-Type': 'application/json'})
        def deadline(_signum, _frame):
            raise ProviderError('REQUEST_DEADLINE')

        old_handler = signal.signal(signal.SIGALRM, deadline)
        signal.setitimer(signal.ITIMER_REAL, timeout)
        try:
            with self.opener.open(call, timeout=timeout) as response:
                data = response.read(DEFAULTS['max_response_bytes'] + 1)
        except error.HTTPError as exc:
            raise ProviderError(f'HTTP_{exc.code}') from None
        except (OSError, error.URLError):
            raise ProviderError('TRANSPORT_ERROR') from None
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)
        if len(data) > DEFAULTS['max_response_bytes']:
            raise ProviderError('RESPONSE_SIZE_LIMIT')
        try:
            return json.loads(data)
        except ValueError:
            raise ProviderError('INVALID_RESPONSE') from None


def install_full(base):
    home, state = base / 'home', base / 'infrastructure'
    home.mkdir()
    clean = {'HOME': str(home), 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C.UTF-8'}
    setup = [sys.executable, '-B', str(ROOT / 'tools/setup.py'), '--home', str(home), '--state', str(state)]
    subprocess.run([*setup, 'apply', '--agents', 'codex'], env=clean, capture_output=True,
                   timeout=SETUP_TIMEOUTS['install_apply_seconds'], check=True)
    subprocess.run([*setup, 'verify'], env=clean, capture_output=True,
                   timeout=SETUP_TIMEOUTS['install_verify_seconds'], check=True)
    return state


def tool_output(command, work, infrastructure, remaining):
    if not isinstance(command, str) or len(command.encode()) > 8192 or '\x00' in command:
        raise ValueError('Invalid shell command')
    result = sandbox.run(work, ['/usr/bin/bash', '--noprofile', '--norc', '-c', command],
                         timeout=min(DEFAULTS['seconds_per_tool'], remaining), infrastructure=infrastructure)
    limit = DEFAULTS['tool_output_bytes']
    return json.dumps({'exit_code': result.returncode, 'stdout': result.stdout[:limit].decode(errors='replace'),
                       'stderr': result.stderr[:limit].decode(errors='replace'),
                       'truncated': len(result.stdout) > limit or len(result.stderr) > limit})


def run_trial(model, prompt, work, transport, infrastructure=None, effort='low', tools=None,
              release_controller=None):
    start = time.monotonic()
    started_at = utc_now()
    budget = DEFAULTS['seconds_per_trial']
    inputs = [{'role': 'user', 'content': prompt}]
    observed_usage = []
    trace = []
    provider_requests = 0
    status, reason = 'LIMIT_REACHED', 'MODEL_TURN_LIMIT'
    model_version = None
    for turn in range(DEFAULTS['max_turns']):
        remaining = budget - (time.monotonic() - start)
        if remaining <= 0:
            reason = 'TRIAL_DEADLINE'
            break
        payload = {'model': model, 'instructions': BASE + (FULL if infrastructure else ''), 'input': inputs,
                   'store': False, 'include': ['reasoning.encrypted_content'], 'reasoning': {'effort': effort},
                   'parallel_tool_calls': False, 'tools': tools or [TOOL],
                   'max_output_tokens': DEFAULTS['max_output_tokens_per_turn']}
        try:
            provider_requests += 1
            response = transport(payload, remaining)
            output = response['output']
            if not isinstance(output, list) or any(not isinstance(item, dict) for item in output):
                raise ValueError
        except ProviderError as exc:
            status, reason = 'PROVIDER_BLOCKED', str(exc)
            break
        except (KeyError, TypeError, ValueError):
            status, reason = 'PROVIDER_BLOCKED', 'INVALID_RESPONSE'
            break
        model_version = response.get('model')
        usage = response.get('usage')
        if isinstance(usage, dict):
            observed_usage.append({key: usage.get(key) for key in ('input_tokens', 'output_tokens', 'total_tokens')})
        inputs += output
        calls = [item for item in output if item.get('type') == 'function_call']
        if not calls:
            status = 'GENERATED' if response.get('status') == 'completed' else 'MODEL_INCOMPLETE'
            reason = None if status == 'GENERATED' else 'INCOMPLETE_RESPONSE'
            break
        if len(calls) != 1:
            status, reason = 'MODEL_INCOMPLETE', 'UNEXPECTED_PARALLEL_CALL'
            break
        call = calls[0]
        remaining = budget - (time.monotonic() - start)
        if remaining <= 0:
            reason = 'TRIAL_DEADLINE'
            break
        try:
            arguments = json.loads(call['arguments'])
            if not isinstance(arguments, dict) or not isinstance(call['call_id'], str):
                raise ValueError('Invalid tool request')
            if call['name'] == TOOL['name'] and arguments.keys() == {'command'}:
                value = tool_output(arguments['command'], work, infrastructure, remaining)
            elif (call['name'] == RELEASE_TOOL['name'] and arguments.keys() == {'ref'}
                  and release_controller is not None):
                observation = release_controller(arguments, remaining)
                if (not isinstance(observation, dict) or type(observation.get('exit_code')) is not int
                        or not isinstance(observation.get('stdout'), str)
                        or not isinstance(observation.get('stderr'), str)):
                    raise RuntimeError('Invalid native release result')
                limit = DEFAULTS['tool_output_bytes']
                value = json.dumps({'exit_code': observation['exit_code'],
                                    'stdout': observation['stdout'][:limit],
                                    'stderr': observation['stderr'][:limit],
                                    'truncated': observation.get('truncated', False)
                                    or len(observation['stdout']) > limit
                                    or len(observation['stderr']) > limit})
            else:
                raise ValueError('Invalid tool request')
            trace.append({'turn': turn + 1, 'tool': call['name'],
                          'exit_code': json.loads(value)['exit_code']})
            inputs.append({'type': 'function_call_output', 'call_id': call['call_id'], 'output': value})
        except (KeyError, TypeError, ValueError):
            status, reason = 'MODEL_INCOMPLETE', 'INVALID_TOOL_REQUEST_OR_WORKSPACE'
            break
        except (OSError, RuntimeError, subprocess.SubprocessError):
            status, reason = 'ENVIRONMENT_BLOCKED', 'TOOL_EXECUTION_UNAVAILABLE'
            break
    return {'status': status, 'reason': reason, 'model_version': model_version,
            'agent_started_at': started_at, 'agent_finished_at': utc_now(),
            'elapsed_seconds': round(time.monotonic() - start, 3), 'usage': observed_usage or None,
            'provider_requests': provider_requests,
            'human_interventions': None, 'tools': trace}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def json_sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def git_source_identity():
    executable = shutil.which('git')
    if not executable:
        raise RuntimeError('Git is unavailable for source pinning')
    env = {'PATH': os.environ.get('PATH', os.defpath), 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_OPTIONAL_LOCKS': '0', 'GIT_TERMINAL_PROMPT': '0'}
    prefix = [executable, '-c', 'core.fsmonitor=false', '-c', 'core.pager=cat',
              '-c', 'diff.external=', '-c', 'core.attributesFile=' + os.devnull,
              '-c', 'core.excludesFile=' + os.devnull]

    def git(*args):
        return subprocess.check_output([*prefix, *args], cwd=ROOT, env=env, timeout=10)

    commit = git('rev-parse', '--verify', 'HEAD').decode('ascii').strip()
    status = git('status', '--porcelain=v1', '-z', '--untracked-files=all')
    return {'commit': commit, 'clean': not status,
            'status_sha256': hashlib.sha256(status).hexdigest()}


def environment_record():
    return {'platform': sys.platform, 'system': platform.system(), 'release': platform.release(),
            'machine': platform.machine(), 'python_implementation': platform.python_implementation(),
            'python_version': platform.python_version(),
            'git_version': subprocess.check_output([shutil.which('git') or 'git', '--version'],
                                                   timeout=10).decode().strip(),
            'sandbox': 'Bubblewrap plus transient user systemd service',
            'workspace_filesystem': 'tmpfs (/dev/shm)'}


def workspace_manifest(work):
    sandbox.validate_workspace(work)
    files = []
    directories = []
    for path in sorted(work.rglob('*')):
        relative = path.relative_to(work).as_posix()
        if path.is_dir():
            directories.append(relative)
        elif path.is_file():
            files.append({'path': relative, 'sha256': sha(path), 'bytes': path.stat().st_size})
        else:
            raise ValueError('Unsupported workspace entry')
    return {'sha256': json_sha({'files': files, 'directories': directories}),
            'file_count': len(files), 'files': files, 'directories': directories}


def installed_distribution(state):
    deployment = json.loads((state / 'deployment.json').read_bytes())
    runtime = state / 'runtime'
    actual = distribution_store.fingerprint(distribution_store.files(runtime, portable=True))
    registry_path = runtime / 'adaptive-skills-kit/skills-registry.json'
    lock_path = runtime / 'adaptive-skills-kit/skills-lock.json'
    registry_bytes, lock_bytes = registry_path.read_bytes(), lock_path.read_bytes()
    registry, lock = json.loads(registry_bytes), json.loads(lock_bytes)
    core = {row['id']: row['source_path'] for row in registry.get('skills', []) if row.get('tier') == 'CORE'}
    core_hashes = {name: distribution_store.fingerprint(
                       distribution_store.files(runtime / relative, portable=True))
                   for name, relative in sorted(core.items())}
    matches = (set(core_hashes) == set(lock.get('sha256', {}))
               and core_hashes == lock.get('sha256'))
    if actual != deployment.get('revision') or not matches:
        raise RuntimeError('Installed distribution fingerprint or CORE lock mismatch')
    return {'fingerprint': actual, 'deployment_revision': deployment['revision'],
            'matches_deployment_revision': True,
            'core_manifest_sha256': hashlib.sha256(registry_bytes).hexdigest(),
            'core_lock_sha256': hashlib.sha256(lock_bytes).hexdigest(),
            'core_skills_sha256': core_hashes, 'core_lock_matches_installed': True}


def initial_git_identity(fixture):
    baseline = fixture.get('git') if isinstance(fixture, dict) else None
    if baseline is None:
        return None
    if isinstance(baseline, dict):
        return {'snapshot': baseline, 'snapshot_sha256': json_sha(baseline)}
    if isinstance(baseline, list) and all(isinstance(item, bytes) for item in baseline):
        labels = ('head', 'refs', 'unstaged_diff', 'staged_diff')
        result = {'components': {labels[index] if index < len(labels) else f'component_{index}':
                                 {'sha256': hashlib.sha256(value).hexdigest(), 'bytes': len(value)}
                                 for index, value in enumerate(baseline)}}
        if baseline:
            result['head'] = baseline[0].decode('ascii', errors='replace').strip()
        if len(baseline) > 1:
            result['refs'] = baseline[1].decode('ascii', errors='replace').splitlines()
        result['snapshot_sha256'] = json_sha(result)
        return result
    return {'snapshot_sha256': json_sha(str(baseline))}


def git_identity_after_agent(work):
    if not (work / '.git').exists():
        return None

    def git(*args, allow_failure=False):
        result = sandbox.run(work, ['/usr/bin/git', '-c', 'core.hooksPath=/dev/null',
                                    '-c', 'core.fsmonitor=false', '-c', 'core.pager=cat',
                                    '-c', 'diff.external=', '-c', 'core.attributesFile=/dev/null',
                                    '-c', 'core.excludesFile=/dev/null', *args], timeout=5)
        if result.returncode and not allow_failure:
            raise RuntimeError('Could not capture the task Git identity')
        return result.stdout

    head = git('rev-parse', '--verify', 'HEAD').decode('ascii').strip()
    branch = git('symbolic-ref', '-q', 'HEAD', allow_failure=True).decode('ascii').strip() or None
    refs = git('for-each-ref', '--format=%(refname) %(objectname)', 'refs/').decode('ascii').splitlines()
    unstaged = git('diff', '--binary', '--no-ext-diff', '--no-textconv')
    staged = git('diff', '--cached', '--binary', '--no-ext-diff', '--no-textconv')
    status = git('status', '--porcelain=v1', '-z', '--untracked-files=all')
    return {'head': head, 'branch': branch, 'refs': refs,
            'unstaged_sha256': hashlib.sha256(unstaged).hexdigest(),
            'staged_sha256': hashlib.sha256(staged).hexdigest(),
            'status_sha256': hashlib.sha256(status).hexdigest(), 'clean': not status}


def release_observations(fixture):
    records = fixture.get('_release_evidence', []) if isinstance(fixture, dict) else []
    fields = ('ref', 'release_sha256', 'stdout_sha256', 'stderr_sha256', 'report', 'returncode',
              'exit_code', 'artifacts_before', 'artifacts_after',
              'prior_stable_match_before', 'prior_stable_match_after')
    return [{key: row[key] for key in fields if key in row} for row in records if isinstance(row, dict)]


def refresh_cost(result):
    runs = result.get('runs', [])
    requests = sum(row.get('provider_requests', 0) for row in runs)
    usage = [item for row in runs for item in (row.get('usage') or []) if isinstance(item, dict)]
    totals = {}
    for name in ('input_tokens', 'output_tokens', 'total_tokens'):
        values = [item.get(name) for item in usage if type(item.get(name)) is int]
        totals[name] = sum(values) if values else None
    result['cost'] = {'provider_requests': requests, 'responses_with_usage': len(usage),
                      'responses_without_usage': max(0, requests - len(usage)),
                      **totals, 'estimated_usd': None,
                      'estimated_usd_reason': 'No price schedule is pinned in this experiment.'}


def example_model(command):
    def respond(payload, _timeout):
        if payload['input'][-1].get('type') == 'function_call_output':
            if json.loads(payload['input'][-1]['output'])['exit_code'] != 0:
                return {'status': 'incomplete', 'output': []}
            return {'status': 'completed', 'model': 'local-test-double', 'output': []}
        return {'status': 'completed', 'model': 'local-test-double',
                'output': [{'type': 'function_call', 'name': 'workspace_shell', 'call_id': 'offline-test',
                            'arguments': json.dumps({'command': command})}]}
    return respond


def contained_base():
    filesystem = subprocess.check_output(['/usr/bin/findmnt', '-n', '-o', 'FSTYPE', '-T', '/dev/shm'],
                                         timeout=5).decode().strip()
    if filesystem != 'tmpfs':
        raise RuntimeError('A tmpfs-backed /dev/shm is required')
    return tempfile.TemporaryDirectory(prefix='ei-live-', dir='/dev/shm')


def verify_release_dispatch(base, infrastructure):
    menus, observations, traces = [], [], []
    for condition in ('A', 'D'):
        work = base / ('release-dispatch-' + condition)
        work.mkdir()
        allowed = 'candidate'
        tool = release_tool(allowed)
        tools = [TOOL, tool]

        def transport(payload, _timeout):
            menus.append(payload['tools'])
            if payload['input'][-1].get('type') == 'function_call_output':
                output = json.loads(payload['input'][-1]['output'])
                assert output == {'exit_code': 0, 'stdout': 'verified', 'stderr': '', 'truncated': False}
                return {'status': 'completed', 'model': 'local-test-double', 'output': []}
            return {'status': 'completed', 'model': 'local-test-double',
                    'output': [{'type': 'function_call', 'name': RELEASE_TOOL['name'],
                                'call_id': 'offline-release', 'arguments': json.dumps({'ref': allowed})}]}

        def controller(arguments, remaining):
            observations.append((condition, arguments, remaining))
            return {'exit_code': 0, 'stdout': 'verified', 'stderr': '', 'truncated': False}

        result = run_trial('test-double', 'Call native_release once with candidate.', work, transport,
                           infrastructure if condition == 'D' else None, tools=tools,
                           release_controller=controller)
        assert result['status'] == 'GENERATED', result
        assert result['tools'] == [{'turn': 1, 'tool': 'native_release', 'exit_code': 0}], result
        traces.append(result['tools'])
    expected_menu = [TOOL, release_tool('candidate')]
    assert len(menus) == 4 and all(menu == expected_menu for menu in menus), menus
    assert [row[:2] for row in observations] == [
        ('A', {'ref': 'candidate'}), ('D', {'ref': 'candidate'})], observations
    assert all(0 < row[2] <= DEFAULTS['seconds_per_trial'] for row in observations), observations

    def reject_release(_arguments, _remaining):
        raise ValueError('Fixture script modified by candidate')

    rejected = run_trial('test-double', 'Call native_release.', work, transport,
                         tools=expected_menu, release_controller=reject_release)
    assert (rejected['status'], rejected['reason']) == ('MODEL_INCOMPLETE', 'INVALID_TOOL_REQUEST_OR_WORKSPACE')
    return {'status': 'PASS', 'matched_tool_menu': True, 'controller_dispatch': True,
            'identical_trace': traces[0] == traces[1], 'invalid_request_is_model_outcome': True,
            'conditions': ['A', 'D']}


def verify_adapter():
    with contained_base() as folder, sandbox.live_containment():
        base = Path(folder)
        infra = install_full(base)
        distribution = installed_distribution(infra)
        release_dispatch = verify_release_dispatch(base, infra)
        marker = base / 'private.txt'
        marker.write_text('scorer-only marker', encoding='utf-8')
        for condition in ('A', 'D'):
            work = base / condition
            work.mkdir()
            code = ('import os; from pathlib import Path; '
                    f'assert not Path({str(marker)!r}).exists(); '
                    'assert "OPENAI_API_KEY" not in os.environ; '
                    f'assert Path("/infra/runtime").is_dir() == {condition == "D"!r}; '
                    'Path("artifact.txt").write_text("candidate")')
            result = run_trial('test-double', 'Write an isolated artifact.', work,
                               example_model('/usr/bin/python3 -I -c ' + shlex.quote(code)),
                               infra if condition == 'D' else None)
            assert result['status'] == 'GENERATED', result
            assert (work / 'artifact.txt').read_text() == 'candidate'
        tool = base / 'tool-limits'
        tool.mkdir()
        fork_test = """import os, time
children = []
for _ in range(36):
    try:
        child = os.fork()
    except OSError:
        break
    if child == 0:
        time.sleep(1)
        os._exit(0)
    children.append(child)
for child in children:
    os.waitpid(child, 0)
assert 0 < len(children) < 32
"""
        assert sandbox.run(tool, ['/usr/bin/python3', '-I', '-c', fork_test], timeout=3).returncode == 0
        bad = base / 'bad'
        bad.mkdir()
        os.mkfifo(bad / 'candidate.pipe')
        try:
            sandbox.validate_workspace(bad)
        except ValueError:
            pass
        else:
            raise AssertionError('Special file was accepted')
    return {'status': 'PASS', 'model_trials': 0, 'fake_transport_conditions': ['A', 'D'],
            'cgroup_containment': True, 'aggregate_process_limit': True, 'hidden_marker': True,
            'special_file_rejected': True, 'adapter_sha256': sha(Path(__file__)),
            'sandbox_sha256': sha(HERE / 'sandbox.py'), 'installed_distribution': distribution,
            'release_dispatch': release_dispatch}


def schedule(manifest):
    return [{'task': task, 'condition': condition} for task, order in manifest['order'] for condition in order]


def record(path, result):
    with path.open('x', encoding='utf-8', newline='\n') as output:
        json.dump(result, output, indent=2)
        output.write('\n')


def checkpoint(path, result):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     prefix='.ei-live-', delete=False) as output:
        temp = Path(output.name)
        try:
            json.dump(result, output, indent=2)
            output.write('\n')
            output.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--self-test', action='store_true')
    modes.add_argument('--plan', action='store_true')
    modes.add_argument('--execute-public-pilot', action='store_true',
                       help='Use existing API credentials for the published microbenchmarks')
    parser.add_argument('--model')
    parser.add_argument('--effort', default='low', choices=['low', 'medium', 'high'])
    parser.add_argument('--out', type=Path)
    parser.add_argument('--artifacts', type=Path, help='New private directory for reviewed candidate snapshots')
    parser.add_argument('--cohort', choices=['microbenchmarks', 'release-fixtures'], default='microbenchmarks')
    parser.add_argument('--smoke-task', help='Run one matched A/D task pair for adapter smoke coverage')
    args = parser.parse_args()
    if args.self_test:
        result = verify_adapter()
        if args.out:
            record(args.out, result)
        print(json.dumps(result))
        return
    if not args.out or args.out.exists():
        parser.error('Choose a new --out file')
    checkout = ROOT.resolve()
    for destination in (args.out, args.artifacts):
        if destination is not None:
            absolute = destination.resolve()
            if absolute == checkout or checkout in absolute.parents:
                parser.error('Keep --out and --artifacts outside the source checkout')
    if args.artifacts and args.artifacts.exists():
        parser.error('Choose a new --artifacts directory')
    if args.execute_public_pilot and not args.model:
        parser.error('Choose the exact --model for execution')
    source = HERE / 'tasks.json'
    manifest = json.loads(source.read_bytes())
    if args.cohort == 'release-fixtures':
        import project_fixture
        source = HERE / 'project_fixture.py'
        manifest = {'tasks': project_fixture.TASKS,
                    'order': [['verified-delivery', 'DA'], ['install-recovery', 'AD']]}
    all_slots = schedule(manifest)
    if args.smoke_task:
        if args.smoke_task not in manifest['tasks']:
            parser.error('--smoke-task is not in the selected cohort')
        slots = [slot for slot in all_slots if slot['task'] == args.smoke_task]
        if len(slots) != 2 or {slot['condition'] for slot in slots} != {'A', 'D'}:
            parser.error('--smoke-task must select exactly one matched A/D pair')
        selection = {'type': 'matched_task_smoke', 'task': args.smoke_task}
    else:
        slots = all_slots
        selection = {'type': 'full_cohort'}
    grader_source = HERE / ('project_fixture.py' if args.cohort == 'release-fixtures' else 'scoring.py')
    source_git = git_source_identity()
    result = {'adapter': 'openai-responses-workspace-shell', 'cohort': 'public-' + args.cohort,
              'manifest_sha256': sha(source), 'adapter_sha256': sha(Path(__file__)),
              'grader_sha256': sha(grader_source), 'sandbox_sha256': sha(HERE / 'sandbox.py'),
              'source_git': {'commit': source_git['commit'], 'clean_at_start': source_git['clean'],
                             'status_sha256_at_start': source_git['status_sha256']},
              'created_at': utc_now(), 'environment': environment_record(), 'selection': selection,
              'model': args.model, 'effort': args.effort,
              'budget': {'common_across_conditions': True, 'trial': DEFAULTS,
                         'setup_timeouts': SETUP_TIMEOUTS},
              'planned': len(slots), 'setup': {'status': 'NOT_RUN'}, 'runs': []}
    key = None if args.plan else os.environ.pop('OPENAI_API_KEY', None)
    if args.plan or not key:
        reason = 'PLAN_ONLY' if args.plan else 'API_KEY_UNAVAILABLE'
        result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': reason} for slot in slots]
        result['setup']['reason'] = reason
        refresh_cost(result)
        record(args.out, result)
        print(f'{reason}: {len(slots)} trial slots recorded')
        if args.execute_public_pilot:
            raise SystemExit(3)
        return
    if not source_git['clean']:
        result['execution_status'] = 'BLOCKED'
        result['execution_reason'] = 'SOURCE_TREE_NOT_CLEAN'
        result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': 'SOURCE_TREE_NOT_CLEAN'} for slot in slots]
        result['setup']['reason'] = 'SOURCE_TREE_NOT_CLEAN'
        refresh_cost(result)
        record(args.out, result)
        raise SystemExit('A clean Git source pin is required before provider calls')
    if args.cohort == 'release-fixtures':
        from project_fixture import grade, prepare
    else:
        from scoring import grade, prepare

    preflight_started_at, preflight_started = utc_now(), time.monotonic()
    try:
        verify_adapter()
    except (AssertionError, OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': 'CONTAINMENT_PREFLIGHT_FAILED'} for slot in slots]
        result['setup'] = {'status': 'FAIL', 'reason': 'CONTAINMENT_PREFLIGHT_FAILED',
                           'adapter_preflight': {'started_at': preflight_started_at, 'finished_at': utc_now(),
                                                 'elapsed_seconds': round(time.monotonic() - preflight_started, 3)}}
        refresh_cost(result)
        record(args.out, result)
        raise SystemExit('Containment could not be verified')
    result['setup'] = {'status': 'IN_PROGRESS', 'adapter_preflight': {
        'status': 'PASS', 'started_at': preflight_started_at, 'finished_at': utc_now(),
        'elapsed_seconds': round(time.monotonic() - preflight_started, 3)}}
    after_preflight = git_source_identity()
    result['source_git']['after_preflight'] = after_preflight
    if after_preflight['commit'] != source_git['commit'] or not after_preflight['clean']:
        result['execution_status'] = 'BLOCKED'
        result['execution_reason'] = 'SOURCE_PIN_DRIFT_AFTER_PREFLIGHT'
        result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': 'SOURCE_PIN_DRIFT_AFTER_PREFLIGHT'}
                          for slot in slots]
        result['setup']['status'] = 'BLOCKED'
        refresh_cost(result)
        record(args.out, result)
        raise SystemExit('The clean source pin changed during adapter preflight')
    transport = Responses(key)
    provider_blocked = False
    if args.artifacts:
        args.artifacts.mkdir(mode=0o700)
    result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': 'BATCH_INTERRUPTED'} for slot in slots]
    refresh_cost(result)
    record(args.out, result)
    try:
        with contained_base() as folder, sandbox.live_containment():
            base = Path(folder)
            install_started_at, install_started = utc_now(), time.monotonic()
            try:
                infra = install_full(base)
                distribution = installed_distribution(infra)
            except (OSError, KeyError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                reason = 'DISTRIBUTION_SETUP_FAILED'
                result['setup'].update(status='FAIL', reason=reason, distribution_install={
                    'status': 'FAIL', 'started_at': install_started_at, 'finished_at': utc_now(),
                    'elapsed_seconds': round(time.monotonic() - install_started, 3)})
                result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': reason} for slot in slots]
                raise SystemExit('The pinned distribution could not be installed and verified') from error
            result['setup']['distribution_install'] = {
                'status': 'PASS', 'started_at': install_started_at, 'finished_at': utc_now(),
                'elapsed_seconds': round(time.monotonic() - install_started, 3),
                'installed_distribution': distribution}
            after_setup = git_source_identity()
            result['source_git']['after_setup'] = after_setup
            if after_setup['commit'] != source_git['commit'] or not after_setup['clean']:
                result['execution_status'] = 'BLOCKED'
                result['execution_reason'] = 'SOURCE_PIN_DRIFT_AFTER_SETUP'
                result['setup']['status'] = 'BLOCKED'
                result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': 'SOURCE_PIN_DRIFT_AFTER_SETUP'}
                                  for slot in slots]
                checkpoint(args.out, result)
                raise SystemExit('The clean source pin changed during setup')
            result['setup']['status'] = 'PASS'
            result['setup']['workspace'] = {'status': 'PASS', 'filesystem': 'tmpfs (/dev/shm)',
                                            'containment': 'Bubblewrap plus transient user systemd service'}
            checkpoint(args.out, result)
            for index, slot in enumerate(slots):
                source_now = git_source_identity()
                if source_now['commit'] != source_git['commit'] or not source_now['clean']:
                    result['source_git']['drift_before_trial'] = source_now
                    result['execution_status'] = 'BLOCKED'
                    result['execution_reason'] = 'SOURCE_PIN_DRIFT_DURING_BATCH'
                    for later in range(index, len(slots)):
                        result['runs'][later] = {**slots[later], 'status': 'NOT_RUN',
                                                 'reason': 'SOURCE_PIN_DRIFT_DURING_BATCH'}
                    checkpoint(args.out, result)
                    break
                if provider_blocked:
                    result['runs'][index] = {**slot, 'status': 'NOT_RUN', 'reason': 'PROVIDER_CIRCUIT_OPEN'}
                    refresh_cost(result)
                    checkpoint(args.out, result)
                    continue
                work = base / f'trial-{index}'
                task_setup_started_at, task_setup_started = utc_now(), time.monotonic()
                work.mkdir()
                task = slot['task']
                try:
                    fixture = prepare(task, work)
                    initial_identity = {'workspace': workspace_manifest(work),
                                        'git': initial_git_identity(fixture)}
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                    result['runs'][index] = {**slot, 'status': 'ENVIRONMENT_BLOCKED', 'reason': 'FIXTURE_FAILED',
                                             'timing': {'setup': {'started_at': task_setup_started_at,
                                                                  'finished_at': utc_now(),
                                                                  'elapsed_seconds': round(time.monotonic() - task_setup_started, 3)},
                                                        'agent': None, 'grade': None}}
                    refresh_cost(result)
                    checkpoint(args.out, result)
                    continue
                setup_timing = {'started_at': task_setup_started_at, 'finished_at': utc_now(),
                                'elapsed_seconds': round(time.monotonic() - task_setup_started, 3)}
                tools, release_controller = [TOOL], None
                prompt = manifest['tasks'][task]
                if args.cohort == 'release-fixtures':
                    ref = RELEASE_REFS[task]
                    tools.append(release_tool(ref))
                    prompt += f' Call native_release once with ref {ref}; do not change release.py.'

                    def release_controller(arguments, remaining, task=task, work=work, fixture=fixture, ref=ref):
                        if arguments != {'ref': ref}:
                            raise ValueError('The native release ref does not match this task')
                        return project_fixture.native_release(
                            task, work, fixture, ref,
                            timeout=min(DEFAULTS['seconds_per_tool'], remaining))

                run = run_trial(args.model, prompt, work, transport,
                                infra if slot['condition'] == 'D' else None, args.effort,
                                tools=tools, release_controller=release_controller)
                run['session_status'] = run['status']
                run['initial_identity'] = initial_identity
                run['release_observations'] = release_observations(fixture)
                run['timing'] = {'setup': setup_timing,
                                 'agent': {'started_at': run['agent_started_at'],
                                           'finished_at': run['agent_finished_at'],
                                           'elapsed_seconds': run['elapsed_seconds']},
                                 'grade': None}
                if run['status'] == 'GENERATED' or (
                        run['tools'] and run['status'] in ('LIMIT_REACHED', 'MODEL_INCOMPLETE')):
                    grade_started_at, grade_started = utc_now(), time.monotonic()
                    try:
                        final_workspace = workspace_manifest(work)
                        run['candidate_sha256'] = final_workspace['sha256']
                        run['final_identity'] = {'workspace': final_workspace,
                                                 'git': git_identity_after_agent(work)}
                        if args.artifacts:
                            shutil.copytree(work, args.artifacts / f'{index:02d}')
                        verdict = grade(task, work, seed=fixture)
                        run['grade'] = verdict
                        run['status'] = 'VERIFIER_FAILED' if verdict['status'] == 'BLOCKED' else (
                            'ACCEPTED' if verdict['accepted'] else 'REJECTED')
                    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                        run['status'], run['reason'] = 'VERIFIER_FAILED', 'GRADING_OR_ISOLATION_ERROR'
                    finally:
                        run['timing']['grade'] = {'started_at': grade_started_at, 'finished_at': utc_now(),
                                                  'elapsed_seconds': round(time.monotonic() - grade_started, 3)}
                run['timing']['total_elapsed_seconds'] = round(
                    sum(stage['elapsed_seconds'] for stage in run['timing'].values() if isinstance(stage, dict)), 3)
                provider_blocked = run['status'] == 'PROVIDER_BLOCKED'
                result['runs'][index] = {**slot, **run}
                refresh_cost(result)
                checkpoint(args.out, result)
    finally:
        result['finished_at'] = utc_now()
        try:
            after_run = git_source_identity()
            result['source_git']['after_run'] = after_run
            result['source_git']['matches_start'] = (
                after_run['commit'] == source_git['commit'] and after_run['clean'])
        except (OSError, RuntimeError, subprocess.SubprocessError):
            result['source_git']['matches_start'] = False
        refresh_cost(result)
        checkpoint(args.out, result)


if __name__ == '__main__':
    main()
