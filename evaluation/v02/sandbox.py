"""Bubblewrap execution, with an opt-in systemd resource boundary for live work."""

from contextlib import contextmanager
from contextvars import ContextVar
import math
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import uuid


OUTPUT_LIMIT = 4 * 1024 * 1024
TMP_LIMIT = 64 * 1024 * 1024
WORK_LIMIT = 32 * 1024 * 1024
_LIVE = ContextVar('live_containment', default=False)


@contextmanager
def live_containment():
    token = _LIVE.set(True)
    try:
        yield
    finally:
        _LIVE.reset(token)


def validate_workspace(root):
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('Expected a real workspace directory')
    remaining = WORK_LIMIT
    count = 0
    pending = [root]
    while pending:
        for entry in pending.pop().iterdir():
            count += 1
            details = entry.lstat()
            if stat.S_ISDIR(details.st_mode):
                pending.append(entry)
            elif stat.S_ISREG(details.st_mode) and details.st_nlink == 1:
                remaining -= details.st_size
            else:
                raise ValueError('Candidate created a link or unsupported file type')
            if remaining < 0 or count > 4096:
                raise ValueError('Workspace resource budget exceeded')


def limits():
    import resource
    for name, cap in (('RLIMIT_CPU', 12), ('RLIMIT_AS', 512 * 1024 * 1024),
                      ('RLIMIT_FSIZE', OUTPUT_LIMIT), ('RLIMIT_NOFILE', 128), ('RLIMIT_CORE', 0)):
        kind = getattr(resource, name)
        _, hard = resource.getrlimit(kind)
        bounded = cap if hard == resource.RLIM_INFINITY else min(cap, hard)
        resource.setrlimit(kind, (bounded, bounded))


def run(workspace, argv, timeout=20, *, infrastructure=None):
    """Run argv from /work. The caller supplies one disposable, credential-free workspace."""
    if sys.platform != 'linux':
        raise RuntimeError('The v0.2 verifier requires Linux/WSL and Bubblewrap')
    bwrap = shutil.which('bwrap', path='/usr/bin:/bin')
    if not bwrap:
        raise RuntimeError('Bubblewrap is required; no host execution fallback is available')
    workspace = Path(workspace)
    if workspace.is_symlink():
        raise ValueError('Workspace root is a symlink')
    workspace = workspace.resolve(strict=True)
    if not workspace.is_dir() or workspace == Path('/') or workspace.is_relative_to('/usr'):
        raise ValueError('Use a disposable workspace outside the system runtime')
    if any(path.is_symlink() for path in workspace.rglob('*')):
        raise ValueError('Workspace contains a symlink')
    if not argv or not argv[0].startswith('/usr/bin/'):
        raise ValueError('Choose an explicit system executable')
    command = [
        bwrap, '--unshare-all', '--unshare-user', '--disable-userns', '--die-with-parent',
        '--new-session', '--cap-drop', 'ALL', '--clearenv',
        '--ro-bind', '/usr/bin', '/usr/bin', '--ro-bind', '/usr/lib', '/usr/lib',
        '--ro-bind-try', '/usr/lib64', '/usr/lib64', '--ro-bind-try', '/usr/share/git-core', '/usr/share/git-core',
        '--ro-bind-try', '/usr/share/locale', '/usr/share/locale',
        '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib64', '/lib64',
        '--dev', '/dev', '--size', str(TMP_LIMIT), '--tmpfs', '/tmp', '--dir', '/home',
        '--bind', str(workspace), '/work', '--setenv', 'HOME', '/home',
        '--setenv', 'TMPDIR', '/tmp', '--setenv', 'PATH', '/usr/bin:/bin',
        '--setenv', 'LC_ALL', 'C.UTF-8', '--setenv', 'GIT_CONFIG_NOSYSTEM', '1',
        '--setenv', 'GIT_CONFIG_GLOBAL', '/dev/null', '--chdir', '/work',
    ]
    if infrastructure is not None:
        infrastructure = Path(infrastructure)
        validate_workspace(infrastructure)
        command.extend(['--ro-bind', str(infrastructure.resolve(strict=True)), '/infra'])
    command += ['--', *argv]
    unit = None
    env = {'PATH': '/usr/bin:/bin'}
    if _LIVE.get():
        if not workspace.is_relative_to('/dev/shm') or not shutil.which('systemd-run', path='/usr/bin:/bin'):
            raise RuntimeError('Live containment requires a tmpfs workspace and systemd user scopes')
        validate_workspace(workspace)
        # The systemd client needs its user bus. Bubblewrap clears the tool's environment again.
        env.update({name: os.environ[name] for name in ('XDG_RUNTIME_DIR', 'DBUS_SESSION_BUS_ADDRESS')
                    if name in os.environ})
        unit = f'ei-eval-{uuid.uuid4().hex}.service'
        command = ['/usr/bin/systemd-run', '--user', '--quiet', '--wait', '--pipe', '--collect', '--service-type=exec',
                   f'--unit={unit}', '-p', 'TasksMax=32', '-p', 'MemoryMax=768M', '-p', 'MemorySwapMax=0',
                   '-p', 'LimitCPU=12', '-p', 'LimitAS=536870912', '-p', 'LimitFSIZE=4194304',
                   '-p', 'LimitNOFILE=128', '-p', 'LimitCORE=0',
                   '-p', f'RuntimeMaxSec={math.ceil(timeout)}s', '-p', 'TimeoutStopSec=2s',
                   '-p', 'KillMode=control-group', *command]
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        with subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                              stdout=stdout, stderr=stderr, preexec_fn=limits, start_new_session=True) as proc:
            try:
                code = proc.wait(timeout=timeout + (2 if unit else 0))
            except BaseException as error:
                if unit:
                    subprocess.run(['/usr/bin/systemctl', '--user', 'stop', unit], env=env,
                                   capture_output=True, timeout=5, check=False)
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait(timeout=5)
                if not isinstance(error, subprocess.TimeoutExpired):
                    raise
                code = 124
        stdout.seek(0)
        stderr.seek(0)
        result = subprocess.CompletedProcess(argv, code, stdout.read(OUTPUT_LIMIT), stderr.read(OUTPUT_LIMIT))
    if unit:
        validate_workspace(workspace)
    return result
