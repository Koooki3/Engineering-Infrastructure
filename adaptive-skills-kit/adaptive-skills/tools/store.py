"""Native-user store and recoverable, drift-checked file transactions."""

import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def read_json(path):
    return json.loads(path.read_bytes())


def link(path):
    return is_link(path.lstat())


def is_link(attrs):
    return stat.S_ISLNK(attrs.st_mode) or bool(getattr(attrs, "st_file_attributes", 0) & 1024)


def check_path(path, include_leaf=True):
    for part in (*reversed(path.parents), *((path,) if include_leaf else ())):
        if os.path.lexists(part) and link(part):
            raise ValueError(f"Linked path requires an explicit migration or native real path: {part}")


def portable_bytes(suffix, data):
    return data.replace(b'\r\n', b'\n') if suffix in {'.md', '.py', '.json'} else data


def _ignored_entry(path):
    return path.name == "__pycache__" or path.suffix == ".pyc"


def files(root, portable=False, *, normalize=True, _checked=False):
    if not _checked:
        check_path(root)
    if not root.is_dir():
        raise ValueError(f"Expected directory: {root}")
    result = {}
    portable_names = set()
    with os.scandir(root) as scan:
        entries = list(scan)
    for entry in entries:
        path = root / entry.name
        attrs = entry.stat(follow_symlinks=False)
        if is_link(attrs):
            raise ValueError(f"Unexpected link: {path}")
        if _ignored_entry(path):
            continue
        if portable:
            if path.name.startswith('.') or '\\' in path.name or ':' in path.name:
                raise ValueError(f"Unsupported distribution path: {path}")
            folded = path.name.casefold()
            if folded in portable_names:
                raise ValueError(f"Case-insensitive path collision: {path}")
            portable_names.add(folded)
        if stat.S_ISDIR(attrs.st_mode):
            children = files(path, portable, normalize=normalize, _checked=True)
            result.update({f"{path.name}/{name}": content for name, content in children.items()})
        elif stat.S_ISREG(attrs.st_mode):
            if attrs.st_size > 8_000_000:
                raise ValueError(f"File exceeds size limit: {path}")
            data = path.read_bytes()
            result[path.name] = portable_bytes(path.suffix, data) if portable and normalize else data
        else:
            raise ValueError(f"Unsupported file: {path}")
    return result


def _file_digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _tree_digests(root, prefix='', _checked=False, strict_dirs=False):
    if not _checked:
        check_path(root)
    if not root.is_dir():
        raise ValueError(f"Expected directory: {root}")
    hashes = {}
    with os.scandir(root) as scan:
        entries = list(scan)
    for entry in entries:
        name = entry.name
        path = root / name
        attrs = entry.stat(follow_symlinks=False)
        if is_link(attrs):
            raise ValueError(f"Unexpected link: {path}")
        if _ignored_entry(path):
            continue
        rel = f"{prefix}{name}"
        if stat.S_ISDIR(attrs.st_mode):
            children = _tree_digests(path, f"{rel}/", _checked=True, strict_dirs=strict_dirs)
            if strict_dirs and not children:
                raise ValueError(f"Transaction tree drift: directory has no tracked files: {path}")
            hashes.update(children)
        elif stat.S_ISREG(attrs.st_mode):
            if attrs.st_size > 8_000_000:
                raise ValueError(f"File exceeds size limit: {path}")
            hashes[rel] = _file_digest(path)
        else:
            raise ValueError(f"Unsupported file: {path}")
    return hashes


def fingerprint(payload):
    return digest(encode({name: digest(content) for name, content in payload.items()}))


def signature(path, *, strict_dirs=False):
    if not os.path.lexists(path):
        return None
    if link(path):
        return ["link", os.readlink(path)]
    if path.is_dir():
        return ["tree", digest(encode(_tree_digests(path, strict_dirs=strict_dirs)))]
    if not path.is_file():
        raise ValueError(f"Unsupported target: {path}")
    return ["file", _file_digest(path)]


_RENAMEAT2 = None


def _linux_renameat2():
    global _RENAMEAT2
    if _RENAMEAT2 is None:
        if sys.platform.startswith('linux'):
            try:
                libc = ctypes.CDLL(None, use_errno=True)
                fn = libc.renameat2
                fn.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
                fn.restype = ctypes.c_int
                _RENAMEAT2 = fn
            except (AttributeError, OSError):
                _RENAMEAT2 = False
        else:
            _RENAMEAT2 = False
    return _RENAMEAT2


def _move_vacant(source, destination):
    """Atomically move source to a vacant destination; fail closed if unsupported."""
    if os.name == 'nt':
        try:
            os.rename(source, destination)
            return
        except FileExistsError:
            raise ValueError(f'Transaction destination appeared unexpectedly: {destination}') from None
    fn = _linux_renameat2()
    if fn:
        rc = fn(-100, os.fsencode(source), -100, os.fsencode(destination), 1)
        if rc == 0:
            return
        err = ctypes.get_errno()
        if err == errno.EEXIST:
            raise ValueError(f'Transaction destination appeared unexpectedly: {destination}')
        if err in (errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP):
            raise OSError(
                err,
                f'Atomic no-clobber move (renameat2 RENAME_NOREPLACE) is unsupported on this filesystem ({os.strerror(err)})',
                str(source), None, str(destination),
            )
        raise OSError(err, os.strerror(err), str(source), None, str(destination))
    raise OSError(
        getattr(errno, 'ENOTSUP', errno.EOPNOTSUPP),
        'Atomic no-clobber move primitive is unavailable on this platform',
        str(source), None, str(destination),
    )


def replace(source, destination, *, vacant=False):
    for delay in (0.04, 0.08, 0.16, 0.32, 0.64, None):
        try:
            if vacant:
                _move_vacant(source, destination)
            else:
                os.replace(source, destination)
            return
        except OSError as exc:
            if delay is None or getattr(exc, 'winerror', None) not in {5, 32, 33}:
                raise
            time.sleep(delay)


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".ei-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def locked(root):
    check_path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / 'writer.lock'
    check_path(path)
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def stage(path, payload):
    if isinstance(payload, bytes):
        path.write_bytes(payload)
    elif payload is not None:
        path.mkdir()
        for name, contents in payload.items():
            dest = path / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(contents)


def describe(payload):
    if isinstance(payload, bytes):
        return ['file', digest(payload)]
    if payload is not None:
        return ['tree', fingerprint(payload)]
    return None


def check_disjoint_targets(root, paths, records):
    # Cleanup owns entire scratch subtrees. Neither they nor the writer's
    # control paths may contain a payload, even an unchanged one.
    paths = [*paths, *(rec['scratch'] for rec in records),
             root / 'pending.json', root / 'history', root / 'writer.lock']
    normalized = [Path(os.path.abspath(path)) for path in paths]
    unique = set(normalized)
    if len(unique) != len(normalized) or any(parent in unique for path in unique for parent in path.parents):
        raise ValueError('Transaction destinations overlap or repeat')


def read_journal(journal):
    check_path(journal)
    records = read_json(journal)
    if not isinstance(records, list) or not records:
        raise ValueError('Invalid transaction journal')
    seen = set()
    transaction = None
    for index, rec in enumerate(records):
        if not isinstance(rec, dict) or not {'dest', 'scratch', 'before', 'after'} <= rec.keys():
            raise ValueError('Invalid transaction record')
        dest, scratch = Path(rec['dest']), Path(rec['scratch'])
        match = re.fullmatch(r'\.ei-([a-f0-9]{32})-' + str(index), scratch.name)
        if (not dest.is_absolute() or dest in seen
                or scratch.parent != dest.parent or not match or transaction not in (None, match[1])):
            raise ValueError('Invalid transaction paths')
        transaction = match[1]
        seen.add(dest)
        for sig in (rec['before'], rec['after']):
            if sig is not None and (not isinstance(sig, list) or len(sig) != 2
                                    or sig[0] not in ('file', 'tree', 'link') or not isinstance(sig[1], str)):
                raise ValueError('Invalid transaction signature')
    root = journal.parent if journal.name == 'pending.json' else journal.parent.parent
    if journal.name != 'pending.json' and journal != root / 'history' / f'{transaction}.json':
        raise ValueError('Transaction history path does not match its records')
    check_disjoint_targets(root, seen, records)
    return records


def recovery_target(rec, dest, scratch):
    check_path(dest, include_leaf=False)
    check_path(scratch)
    before, after = rec['before'], rec['after']
    current, backup = signature(dest, strict_dirs=True), signature(scratch / 'old', strict_dirs=True)
    held = signature(scratch / 'holding', strict_dirs=True)
    if backup is not None and backup != before:
        raise ValueError(f"Rollback backup drift: {dest}")
    if ((current != before and (current not in (after, None) or backup != before))
            or (held is not None and (current is not None or held != after))):
        raise ValueError(f"Rollback refused because target drifted: {dest}")
    return current, held


def validate_recovery(journal, check_all=False):
    records = read_journal(journal)
    for rec in reversed(records):
        dest, scratch = Path(rec['dest']), Path(rec['scratch'])
        current, held = recovery_target(rec, dest, scratch)
        after = rec['after']
        if check_all and (current != after or held is not None):
            raise ValueError(f"Rollback refused because target drifted: {dest}")
    return records


def _move_verified(dest, saved, expected, error):
    replace(dest, saved, vacant=True)
    try:
        if signature(saved, strict_dirs=True) != expected:
            raise ValueError(f"{error}: {dest}")
    except (OSError, ValueError):
        if not os.path.lexists(dest):
            replace(saved, dest, vacant=True)
        raise


def recover(journal):
    records = validate_recovery(journal)
    for rec in reversed(records):
        dest, scratch = Path(rec['dest']), Path(rec['scratch'])
        old, holding = scratch / 'old', scratch / 'holding'
        current, held = recovery_target(rec, dest, scratch)
        if current != rec['before'] and current is not None:
            scratch.mkdir(mode=0o700, exist_ok=True)
            held = rec['after']
            _move_verified(dest, holding, held, "Rollback refused because target drifted")
            current = None
        if held is not None:
            # Only verified replacement bytes can enter resumable scratch cleanup.
            replace(holding, scratch / 'discarded', vacant=True)
        if current != rec['before']:
            replace(old, dest, vacant=True)
    for rec in records:
        scratch = Path(rec['scratch'])
        if scratch.exists():
            shutil.rmtree(scratch)
    journal.unlink()


def rollback(root, journal):
    if journal.parent != root / 'history':
        raise ValueError('Rollback journal belongs to a different store')
    validate_recovery(journal, check_all=True)
    pending = root / 'pending.json'
    replace(journal, pending, vacant=True)
    recover(pending)


def transact(root, changes):
    """changes contains (absolute Path, expected signature, replacement bytes/tree/None)."""
    txn = uuid.uuid4().hex
    journal = root / 'pending.json'
    if journal.exists():
        raise ValueError('An interrupted transaction needs recover first')
    records = []
    payloads = []
    changes = list(changes)
    for dest, before, payload in changes:
        after = describe(payload)
        if before != after:
            records.append({'dest': str(dest), 'scratch': str(dest.parent / f'.ei-{txn}-{len(records)}'),
                            'before': before, 'after': after})
            payloads.append(payload)
    # A replacement can change an unchanged child target even if no child record was staged.
    check_disjoint_targets(root, (dest for dest, _, _ in changes), records)
    for dest, before, _ in changes:
        check_path(dest, include_leaf=False)
        if signature(dest, strict_dirs=True) != before:
            raise ValueError(f"Target changed since planning: {dest}")
    if not records:
        return None
    if any(os.path.lexists(rec['scratch']) for rec in records):
        raise ValueError('Transaction scratch already exists')
    check_path(root / 'history')
    atomic(journal, encode(records))
    try:
        for rec, payload in zip(records, payloads):
            dest, scratch = Path(rec['dest']), Path(rec['scratch'])
            scratch.mkdir(mode=0o700, parents=True)
            stage(scratch / 'new', payload)
            if isinstance(payload, bytes) and os.name != 'nt':
                mode = stat.S_IMODE(dest.stat().st_mode) if rec['before'] and rec['before'][0] == 'file' else 0o600
                (scratch / 'new').chmod(mode)
            if signature(scratch / 'new', strict_dirs=True) != rec['after'] or signature(dest, strict_dirs=True) != rec['before']:
                raise ValueError(f"Pre-activation integrity check failed: {dest}")
            if rec['before'] is not None:
                _move_verified(dest, scratch / 'old', rec['before'], "Saved target drifted during activation")
            if payload is not None:
                replace(scratch / 'new', dest, vacant=True)
        for rec in records:
            if signature(Path(rec['dest']), strict_dirs=True) != rec['after']:
                raise ValueError(f"Post-activation integrity check failed: {rec['dest']}")
        history = root / 'history' / f'{txn}.json'
        history.parent.mkdir(exist_ok=True)
        replace(journal, history, vacant=True)
    except BaseException:
        recover(journal)
        raise
    for rec in records:
        if rec['before'] is None:
            try:
                Path(rec['scratch']).rmdir()
            except OSError:
                pass  # Retained scratch is still covered by the history journal.
    return txn
