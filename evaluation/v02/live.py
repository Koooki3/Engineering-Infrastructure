"""Credential-separated Native/Full pilot using the Responses API."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from urllib import error, request

import sandbox


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENDPOINT = 'https://api.openai.com/v1/responses'
TOOL = {'type': 'function', 'name': 'workspace_shell',
        'description': 'Run a shell command in the disposable task workspace.',
        'strict': True,
        'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}},
                       'required': ['command'], 'additionalProperties': False}}
BASE = ('Complete the task in /work. Use workspace_shell to inspect and change the test repository. '
        'Report the outcome based on what you verified.')
FULL = (' Use the installed Engineering-Infrastructure workflow when applicable. Start by reading '
        '/infra/runtime/engineering-workflow-kit/engineering-workflow/SKILL.md. Other CORE Skills '
        'and their tools are available in /infra/runtime under their kit directories.')
DEFAULTS = {'max_turns': 6, 'max_output_tokens_per_turn': 1000, 'seconds_per_trial': 120,
            'seconds_per_tool': 15, 'tool_output_bytes': 4096, 'max_response_bytes': 2_000_000,
            'max_request_bytes': 65_536}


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
    subprocess.run([*setup, 'apply', '--agents', 'codex'], env=clean, capture_output=True, timeout=45, check=True)
    subprocess.run([*setup, 'verify'], env=clean, capture_output=True, timeout=45, check=True)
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


def run_trial(model, prompt, work, transport, infrastructure=None, effort='low'):
    start = time.monotonic()
    budget = DEFAULTS['seconds_per_trial']
    inputs = [{'role': 'user', 'content': prompt}]
    observed_usage = []
    trace = []
    status, reason = 'LIMIT_REACHED', 'MODEL_TURN_LIMIT'
    model_version = None
    for turn in range(DEFAULTS['max_turns']):
        remaining = budget - (time.monotonic() - start)
        if remaining <= 0:
            reason = 'TRIAL_DEADLINE'
            break
        payload = {'model': model, 'instructions': BASE + (FULL if infrastructure else ''), 'input': inputs,
                   'store': False, 'include': ['reasoning.encrypted_content'], 'reasoning': {'effort': effort},
                   'parallel_tool_calls': False, 'tools': [TOOL],
                   'max_output_tokens': DEFAULTS['max_output_tokens_per_turn']}
        try:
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
            if (call['name'] != TOOL['name'] or not isinstance(arguments, dict)
                    or arguments.keys() != {'command'} or not isinstance(call['call_id'], str)):
                raise ValueError('Invalid tool request')
            value = tool_output(arguments['command'], work, infrastructure, remaining)
            trace.append({'turn': turn + 1, 'exit_code': json.loads(value)['exit_code']})
            inputs.append({'type': 'function_call_output', 'call_id': call['call_id'], 'output': value})
        except (OSError, KeyError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError):
            status, reason = 'ENVIRONMENT_BLOCKED', 'TOOL_OR_WORKSPACE_REJECTED'
            break
    return {'status': status, 'reason': reason, 'model_version': model_version,
            'elapsed_seconds': round(time.monotonic() - start, 3), 'usage': observed_usage or None,
            'human_interventions': None, 'tools': trace}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def verify_adapter():
    with contained_base() as folder, sandbox.live_containment():
        base = Path(folder)
        infra = install_full(base)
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
            'sandbox_sha256': sha(HERE / 'sandbox.py')}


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


def candidate_digest(work):
    sandbox.validate_workspace(work)
    files = [(p.relative_to(work).as_posix(), sha(p)) for p in sorted(work.rglob('*')) if p.is_file()]
    return hashlib.sha256(json.dumps(files, separators=(',', ':')).encode()).hexdigest()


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
    args = parser.parse_args()
    if args.self_test:
        result = verify_adapter()
        if args.out:
            record(args.out, result)
        print(json.dumps(result))
        return
    if not args.out or args.out.exists():
        parser.error('Choose a new --out file')
    if args.execute_public_pilot and not args.model:
        parser.error('Choose the exact --model for execution')
    source = HERE / 'tasks.json'
    manifest = json.loads(source.read_bytes())
    if args.cohort == 'release-fixtures':
        import project_fixture
        source = HERE / 'project_fixture.py'
        manifest = {'tasks': project_fixture.TASKS,
                    'order': [['verified-delivery', 'DA'], ['install-recovery', 'AD']]}
    slots = schedule(manifest)
    grader_source = HERE / ('project_fixture.py' if args.cohort == 'release-fixtures' else 'scoring.py')
    result = {'adapter': 'openai-responses-workspace-shell', 'cohort': 'public-' + args.cohort,
              'manifest_sha256': sha(source), 'adapter_sha256': sha(Path(__file__)),
              'grader_sha256': sha(grader_source), 'sandbox_sha256': sha(HERE / 'sandbox.py'),
              'model': args.model, 'effort': args.effort, 'budget': DEFAULTS, 'planned': len(slots), 'runs': []}
    key = os.environ.pop('OPENAI_API_KEY', None)
    if args.plan or not key:
        reason = 'API_KEY_UNAVAILABLE' if not key else 'PLAN_ONLY'
        result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': reason} for slot in slots]
        record(args.out, result)
        print(f'{reason}: {len(slots)} trial slots recorded')
        if args.execute_public_pilot:
            raise SystemExit(3)
        return
    if args.cohort == 'release-fixtures':
        from project_fixture import grade, prepare
    else:
        from scoring import grade, prepare

    try:
        verify_adapter()
    except (AssertionError, OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': 'CONTAINMENT_PREFLIGHT_FAILED'} for slot in slots]
        record(args.out, result)
        raise SystemExit('Containment could not be verified')
    transport = Responses(key)
    provider_blocked = False
    if args.artifacts:
        args.artifacts.mkdir(mode=0o700)
    result['runs'] = [{**slot, 'status': 'NOT_RUN', 'reason': 'BATCH_INTERRUPTED'} for slot in slots]
    record(args.out, result)
    try:
        with contained_base() as folder, sandbox.live_containment():
            base = Path(folder)
            infra = install_full(base)
            for index, slot in enumerate(slots):
                if provider_blocked:
                    result['runs'][index] = {**slot, 'status': 'NOT_RUN', 'reason': 'PROVIDER_CIRCUIT_OPEN'}
                    checkpoint(args.out, result)
                    continue
                work = base / f'trial-{index}'
                work.mkdir()
                task = slot['task']
                try:
                    fixture = prepare(task, work)
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                    result['runs'][index] = {**slot, 'status': 'ENVIRONMENT_BLOCKED', 'reason': 'FIXTURE_FAILED'}
                    checkpoint(args.out, result)
                    continue
                run = run_trial(args.model, manifest['tasks'][task], work, transport,
                                infra if slot['condition'] == 'D' else None, args.effort)
                run['session_status'] = run['status']
                if run['status'] == 'GENERATED' or (
                        run['tools'] and run['status'] in ('LIMIT_REACHED', 'MODEL_INCOMPLETE')):
                    try:
                        run['candidate_sha256'] = candidate_digest(work)
                        if args.artifacts:
                            shutil.copytree(work, args.artifacts / f'{index:02d}')
                        verdict = grade(task, work, seed=fixture)
                        run['grade'] = verdict
                        run['status'] = 'VERIFIER_FAILED' if verdict['status'] == 'BLOCKED' else (
                            'ACCEPTED' if verdict['accepted'] else 'REJECTED')
                    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                        run['status'], run['reason'] = 'VERIFIER_FAILED', 'GRADING_OR_ISOLATION_ERROR'
                provider_blocked = run['status'] == 'PROVIDER_BLOCKED'
                result['runs'][index] = {**slot, **run}
                checkpoint(args.out, result)
    finally:
        checkpoint(args.out, result)


if __name__ == '__main__':
    main()
