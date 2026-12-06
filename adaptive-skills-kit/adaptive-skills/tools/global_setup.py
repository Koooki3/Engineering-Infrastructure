"""Global deployment across native agent discovery directories."""

import json
import os
from pathlib import Path

from catalog import ID, catalog, core_snapshot, reference
from store import check_path, describe, digest, encode, files, fingerprint, link, portable_bytes, read_json, signature


START, END = '<!-- engineering-infrastructure:begin -->', '<!-- engineering-infrastructure:end -->'
LEGACY_START, LEGACY_END = '<!-- ewk:begin -->', '<!-- ewk:end -->'
CORE = {'engineering-workflow', 'adaptive-skills', 'pr-authoring'}
ADAPTER_IDS = {'codex', 'claude', 'opencode', 'antigravity'}


def _sha256(value):
    return (isinstance(value, str) and len(value) == 64
            and all(character in '0123456789abcdef' for character in value))


def _path_key(value):
    return os.path.normcase(os.path.abspath(value))


def env_path(home, name, fallback):
    return Path(os.environ.get(name) or home / fallback).absolute()


def adapters(home):
    codex = env_path(home, 'CODEX_HOME', '.codex')
    claude = env_path(home, 'CLAUDE_CONFIG_DIR', '.claude')
    xdg = env_path(home, 'XDG_CONFIG_HOME', '.config')
    opencode = xdg / 'opencode'
    gemini = home / '.gemini'
    return {'codex': (home / '.agents/skills', codex / 'AGENTS.md'),
            'claude': (claude / 'skills', claude / 'CLAUDE.md'),
            'opencode': (opencode / 'skills', opencode / 'AGENTS.md'),
            'antigravity': (gemini / 'config/skills', gemini / 'GEMINI.md')}


def selected_adapters(home, agents):
    available = adapters(home)
    return {agent: available[agent] for agent in agents}


def state_at(root):
    return read_state(root / 'deployment.json')


def read_state(path):
    return read_state_snapshot(path)[0]


def read_state_snapshot(path):
    check_path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, None
    result = json.loads(raw)
    if not isinstance(result, dict) or type(result.get('schema')) is not int or result['schema'] != 1:
        raise ValueError('Unsupported deployment state')
    adapters = result.get('adapters')
    managed = result.get('managed')
    promoted = result.get('promoted', {})
    docs = result.get('docs')
    if (not _sha256(result.get('revision'))
            or not isinstance(adapters, dict) or not adapters or not set(adapters).issubset(ADAPTER_IDS)
            or any(not isinstance(pair, list) or len(pair) != 2
                   or any(not isinstance(value, str) or not Path(value).is_absolute() for value in pair)
                   for pair in adapters.values())
            or not isinstance(managed, dict) or not CORE.issubset(managed)
            or any(not isinstance(name, str) or len(name) > 64 or not ID.fullmatch(name)
                   or not isinstance(sig, list) or len(sig) != 2 or sig[0] != 'tree' or not _sha256(sig[1])
                   for name, sig in managed.items())
            or not isinstance(promoted, dict)
            or not set(managed).difference(CORE).issubset(promoted)):
        raise ValueError('Unsupported deployment state')
    if (not isinstance(docs, dict)
            or any(not isinstance(name, str) or not Path(name).is_absolute() or not isinstance(block, str)
                   for name, block in docs.items())):
        raise ValueError('Unsupported deployment state')
    expected_docs = {_path_key(pair[1]) for pair in adapters.values()}
    actual_docs = {_path_key(name) for name in docs}
    try:
        valid_blocks = (len(actual_docs) == len(docs)
                        and bool(docs)
                        and len(set(docs.values())) == 1
                        and all(extract_block(value) == value for value in docs.values()))
    except ValueError:
        valid_blocks = False
    if actual_docs != expected_docs or not valid_blocks:
        raise ValueError('Unsupported deployment state')
    return result, raw


def block(runtime):
    cli = runtime / 'tools/setup.py'
    return ('For engineering work, including defect fixes of any size, load `engineering-workflow` and use its risk and evidence rules; '
            'route by impact and risk, not line count. '
            'Run its repository lifecycle inspection when starting or resuming substantive Git work. '
            'Use `adaptive-skills` when a required capability is missing or an existing one needs evaluation. '
            'For pull request work, load `pr-authoring` and follow upstream policy. Keep project-specific rules in the project.\n\n'
            f'Global maintenance entry point: `{cli}`. Use native Python and consult its `--help`, '
            '`BOOTSTRAP.md` or `OPTIMIZE.md` when maintaining the global environment.')


def patch_rules(raw, runtime, prior=None, migrate=False, obsolete_line=None):
    text = raw.decode('utf-8-sig')
    nl = '\r\n' if '\r\n' in text else '\n'
    current = extract_block(text)
    if prior is not None and (current is None or current.replace('\r\n', '\n') != prior):
        raise ValueError('Managed instruction block is missing or edited')
    if prior is None and current is not None:
        raise ValueError('Managed instruction block already exists outside this deployment')
    target = f'{START}\n{block(runtime)}\n{END}'
    legacy = extract_block(text, LEGACY_START, LEGACY_END)
    if current is not None:
        if legacy is not None:
            raise ValueError('Unexpected legacy EWK block beside the managed block')
        result = text.replace(current, target.replace('\n', nl), 1)
    elif legacy is not None:
        if not migrate:
            raise ValueError('Existing EWK block requires explicit migration')
        result = text.replace(legacy, target.replace('\n', nl), 1)
    else:
        sep = '' if not text else nl if text.endswith(nl) else nl * 2
        result = text + sep + target.replace('\n', nl) + nl
    if obsolete_line is not None:
        if not migrate or not obsolete_line or '\n' in obsolete_line or '\r' in obsolete_line:
            raise ValueError('Expected one exact legacy instruction line during migration')
        lines = result.splitlines(keepends=True)
        matches = [line for line in lines if line.rstrip('\r\n') == obsolete_line]
        if len(matches) != 1:
            raise ValueError('Exact migration line missing or repeated')
        lines.remove(matches[0])
        result = ''.join(lines)
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    return bom + result.encode(), target


def extract_block(text, start=START, end=END):
    if start not in text and end not in text:
        return None
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError('Invalid or duplicate managed instruction markers')
    return text[text.index(start):text.index(end) + len(end)]


def _check_relative(root, rel, verified):
    current = root
    for part in Path(rel).parts:
        current = current / part
        if current not in verified:
            if os.path.lexists(current) and link(current):
                raise ValueError(f"Linked path requires an explicit migration or native real path: {current}")
            verified.add(current)
    return current


def bundle(source):
    check_path(source)
    verified = {source}
    registry_dir = source / 'adaptive-skills-kit'
    entries = catalog(registry_dir)
    lock, payloads = core_snapshot(source, entries)
    if set(lock['sha256']) != CORE:
        raise ValueError('Unexpected protected CORE set')
    reference_bytes = reference(entries, lock)
    if (read_json(registry_dir / 'skills-lock.json') != lock or
            (registry_dir / 'skills reference.md').read_bytes().replace(b'\r\n', b'\n') != reference_bytes):
        raise ValueError('Catalog lock or reference drift. Run sync-reference and review the diff.')
    skills = {name: payloads[name] for name in sorted(CORE)}
    shared = {}
    for name, payload in skills.items():
        shared.update({f"{entries[name]['source_path']}/{path}": data for path, data in payload.items()})
    for rel in ['BOOTSTRAP.md', 'OPTIMIZE.md', 'LICENSE', 'README.md', 'README.zh-CN.md',
                'CONTRIBUTING.md', 'AGENTS.md', 'CHANGELOG.md', 'tools/setup.py',
                'adaptive-skills-kit/README.md', 'engineering-workflow-kit/README.md',
                'engineering-workflow-kit/deploy/plan.example.json', 'engineering-workflow-kit/deploy/block-claude.md',
                'engineering-workflow-kit/deploy/block-codex.md', 'engineering-workflow-kit/tools/deploy.py',
                'engineering-workflow-kit/CHANGELOG.md', 'engineering-workflow-kit/reports/vnext.md',
                'engineering-workflow-kit/reports/evidence-and-decisions.md',
                'engineering-workflow-kit/reports/recovery.md',
                'engineering-workflow-kit/reports/validation-and-deployment.md',
                'pr-authoring-kit/README.md', 'adaptive-skills-kit/skills-registry.json',
                'adaptive-skills-kit/skills-lock.json', 'adaptive-skills-kit/skills reference.md']:
        path = _check_relative(source, rel, verified)
        shared[rel] = path.read_bytes().replace(b'\r\n', b'\n')
    for rel in ('docs/diagrams/engineering-infrastructure.png', 'docs/diagrams/ei-eval-pilot.png'):
        path = _check_relative(source, rel, verified)
        shared[rel] = path.read_bytes()
    for rel in ('engineering-workflow-kit/tests', 'adaptive-skills-kit/tests'):
        for path, data in files(source / rel, portable=True).items():
            shared[f'{rel}/{path}'] = data
    return shared, skills


def migration_signature(path, name, desired, pin=None, desired_hash=None):
    check_path(path, include_leaf=False)
    target = os.readlink(path) if link(path) else None
    canonical = (path.parent / target).resolve(strict=True) if target is not None else path
    if not canonical.is_dir():
        return None
    legacy = canonical / '.ewk-manifest.json'
    if name == 'engineering-workflow' and legacy.is_file() and not link(legacy):
        observed = files(canonical)
        recorded = json.loads(observed[legacy.name])
        current = {p: digest(data) for p, data in observed.items() if p != legacy.name}
        verified = recorded.get('name') == name and recorded.get('files') == current
    else:
        observed = files(canonical, portable=True, normalize=False)
        actual = fingerprint({rel: portable_bytes(Path(rel).suffix, data) for rel, data in observed.items()})
        expected_hash = desired_hash if desired_hash is not None else fingerprint(desired)
        verified = actual == expected_hash or actual == pin
    if not verified:
        return None
    return ['link', target] if target is not None else describe(observed)


def deployment_plan(source, root, home, agent_names, migrate=False, retire=(), obsolete_rules=None, adoption=None):
    runtime = root / 'runtime'
    shared, skills = bundle(source)
    state_path = root / 'deployment.json'
    previous, state_bytes = read_state_snapshot(state_path)
    revision = fingerprint(shared)
    targets = selected_adapters(home, agent_names)
    for parent, doc in targets.values():
        if root == parent or parent in root.parents or root in parent.parents or root in doc.parents:
            raise ValueError('State must be separate from discovery and instruction paths')
    paths = {name: [str(p) for p in pair] for name, pair in targets.items()}
    if previous and previous['adapters'] != paths:
        raise ValueError('Adapter set changed. Roll back the previous deployment before changing scope.')
    current_runtime = signature(runtime)
    expected_runtime = ['tree', previous['revision']] if previous else None
    if current_runtime != expected_runtime:
        raise ValueError('Shared runtime is unowned or has drifted')
    changes = [(runtime, current_runtime, shared)]
    managed = dict(previous['managed']) if previous else {}
    roots = list(dict.fromkeys(pair[0] for pair in targets.values()))
    adoption = adoption or {}
    if set(adoption).difference(str(parent / name) for parent in roots for name in CORE):
        raise ValueError('Adoption fingerprints must name exact selected CORE paths')
    core_hashes = {}
    for name, payload in skills.items():
        desired = describe(payload)
        core_hashes[name] = desired[1]
        for parent in roots:
            dest = parent / name
            expected = managed.get(name)
            adopting = expected is None and migrate and os.path.lexists(dest)
            existing = (migration_signature(dest, name, payload, adoption.get(str(dest)), core_hashes[name])
                        if adopting else signature(dest))
            if (adopting and existing is None) or (not adopting and existing != expected):
                raise ValueError(f'Unowned or drifted skill: {dest}')
            changes.append((dest, existing, payload))
        managed[name] = desired
    if retire:
        if not migrate:
            raise ValueError('Retiring a compatibility alias requires --migrate')
        legacy_roots = {env_path(home, 'CODEX_HOME', '.codex') / 'skills', home / '.gemini/antigravity/skills'}
        for dest in map(Path, dict.fromkeys(retire)):
            dest = dest.absolute()
            if dest.parent not in legacy_roots or dest.name not in CORE or dest.parent in roots:
                raise ValueError(f'Not a supported legacy CORE alias: {dest}')
            if not os.path.lexists(dest):
                continue
            existing = migration_signature(dest, dest.name, skills[dest.name], desired_hash=core_hashes[dest.name])
            if existing is None:
                raise ValueError(f'Refusing to retire an unverified alias: {dest}')
            changes.append((dest, existing, None))
    docs = {}
    obsolete_rules = obsolete_rules or {}
    if set(obsolete_rules).difference(targets):
        raise ValueError('Rule migration must name a selected adapter')
    for path in dict.fromkeys(pair[1] for pair in targets.values()):
        check_path(path)
        if path.name == 'AGENTS.md' and path.with_name('AGENTS.override.md').exists():
            raise ValueError(f'Global Codex override must be reconciled explicitly: {path.parent}')
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            raw = None
        obsolete_line = next((obsolete_rules[agent] for agent in obsolete_rules if targets[agent][1] == path), None)
        requested, docs[str(path)] = patch_rules(raw or b'', runtime, previous['docs'][str(path)] if previous else None,
                                                migrate, obsolete_line)
        changes.append((path, describe(raw), requested))
    state = {'schema': 1, 'revision': revision, 'adapters': paths, 'managed': managed,
             'promoted': previous.get('promoted', {}) if previous else {}, 'docs': docs}
    changes.append((state_path, describe(state_bytes), encode(state)))
    return state, changes


def verify(root, state, observed=None):
    if state is None:
        raise ValueError('No global deployment found')
    issues = []
    observed = observed or {}
    expected = {root / 'runtime': ['tree', state['revision']]}
    for name, digest in state['managed'].items():
        expected.update({Path(pair[0]) / name: digest for pair in state['adapters'].values()})
    for path, sig in expected.items():
        check_path(path, include_leaf=False)
        current = observed[path] if path in observed else signature(path)
        if current != sig:
            issues.append(str(path))
    for name, value in state['docs'].items():
        path = Path(name)
        check_path(path)
        if not path.is_file() or extract_block(path.read_text(encoding='utf-8-sig')) != value:
            issues.append(name)
    return issues
