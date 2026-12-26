#!/usr/bin/env python3
"""Run an independent, read-only EI guard check from a trusted controller."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


GUARD = (Path(__file__).resolve().parents[1] /
         "engineering-workflow-kit/engineering-workflow/scripts/ewk.py")
CONTROLS = (
    ".ewk.json",
    ".gitattributes",
    ".github/workflows/",
    "tools/setup.py",
    "tools/verify_candidate.py",
    "tools/test_invariants.py",
    "tools/test_recovery_model.py",
    "tools/test_transaction_crashes.py",
    "tools/test_verify_candidate.py",
    "engineering-workflow-kit/engineering-workflow/scripts/ewk.py",
    "engineering-workflow-kit/engineering-workflow/scripts/lifecycle.py",
    "engineering-workflow-kit/tests/",
    "adaptive-skills-kit/adaptive-skills/tools/",
    "adaptive-skills-kit/skills-lock.json",
    "adaptive-skills-kit/skills-registry.json",
    "adaptive-skills-kit/tests/",
)
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def sha256(value):
    return hashlib.sha256(value).hexdigest()


def read_blobs(git, ids):
    ids = tuple(dict.fromkeys(ids))
    if not ids:
        return {}
    raw = git("cat-file", "--batch", input=b"\n".join(ids) + b"\n")
    data = memoryview(raw)
    blobs = {}
    cursor = 0
    for oid in ids:
        header_end = raw.find(b"\n", cursor)
        if header_end < 0:
            raise ValueError("Incomplete batched blob header")
        header = raw[cursor:header_end].split()
        if len(header) != 3 or header[:2] != [oid, b"blob"] or not header[2].isdigit():
            raise ValueError("Unable to verify batched blob header")
        start = header_end + 1
        end = start + int(header[2])
        if raw[end:end + 1] != b"\n":
            raise ValueError("Invalid batched blob boundary")
        blobs[oid] = data[start:end]
        cursor = end + 1
    if cursor != len(raw):
        raise ValueError("Unexpected batched blob data")
    return blobs


def verify(args):
    from ewk import guard_findings

    if not all(OID.fullmatch(value) and int(value, 16) for value in (args.base, args.candidate)):
        raise ValueError("Supply full nonzero commit IDs for the trusted base and candidate")
    env = {name: value for name, value in os.environ.items() if not name.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_NO_LAZY_FETCH="1",
               GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")

    def git(*argv, input=None):
        proc = subprocess.run(["git", "--no-replace-objects", "-C", str(args.repo), *argv],
                              env=env, input=input, stdin=subprocess.DEVNULL if input is None else None,
                              capture_output=True, timeout=60)
        if proc.returncode:
            raise ValueError(f"Unable to verify committed objects using git {argv[0]}")
        return proc.stdout

    if git("rev-parse", "--is-bare-repository").strip() != b"true":
        raise ValueError("Use a controller-owned bare repository")
    for value in (args.base, args.candidate):
        if git("cat-file", "-t", value).strip() != b"commit":
            raise ValueError("Both supplied IDs must name available commit objects")
    git("merge-base", "--is-ancestor", args.base, args.candidate)

    policy_bytes = git("cat-file", "blob", args.base + ":.ewk.json")
    policy = json.loads(policy_bytes)
    if not isinstance(policy, dict):
        raise ValueError("Trusted policy must be a JSON object")
    protected = policy.get("protected_paths", [])
    local_re = policy.get("local_path_re", "")
    max_instruction_bytes = policy.get("max_instruction_bytes")
    instruction_files = policy.get("instruction_files", ["AGENTS.md", "CLAUDE.md"])
    strict_inventory = policy.get("strict_instruction_inventory", False)
    if not isinstance(protected, list) or not all(isinstance(path, str) and path for path in protected):
        raise ValueError("Invalid protected paths in the trusted policy")
    if not isinstance(local_re, str):
        raise ValueError("Invalid local path pattern in the trusted policy")
    if max_instruction_bytes is not None and (type(max_instruction_bytes) is not int or max_instruction_bytes <= 0):
        raise ValueError("Invalid max_instruction_bytes in the trusted policy")
    if type(strict_inventory) is not bool:
        raise ValueError("Invalid strict_instruction_inventory in the trusted policy")
    if (not isinstance(instruction_files, list)
            or not all(isinstance(path, str) and path.strip() and not os.path.isabs(path)
                       and not re.match(r"^[A-Za-z]:", path)
                       and not any(part in ("", ".", "..") for part in path.replace("\\", "/").split("/"))
                       for path in instruction_files)):
        raise ValueError("Invalid instruction_files in the trusted policy")
    instruction_files = [path.replace("\\", "/") for path in instruction_files]
    diff_flags = ("--no-renames", "--no-ext-diff", "--no-textconv", "--no-color",
                  "--ignore-submodules=none")
    files = {os.fsdecode(path) for path in git("diff", *diff_flags, "--name-only", "-z",
                                              args.base, args.candidate, "--").split(b"\0") if path}
    patch = git("diff", *diff_flags, "--unified=0", args.base, args.candidate, "--")
    added = []
    in_hunk = False
    for line in patch.decode("utf-8", "replace").splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line.startswith("+"):
            added.append(line[1:])

    needed_blobs = set(files) | (set(instruction_files) if max_instruction_bytes is not None else set())
    blob_ids = {}
    repo_files = set() if strict_inventory else None
    if needed_blobs or strict_inventory:
        for entry in git("ls-tree", "-rz", args.candidate).split(b"\0"):
            if not entry:
                continue
            metadata, name = entry.split(b"\t", 1)
            _, kind, oid = metadata.split()
            path = os.fsdecode(name)
            if kind == b"blob":
                if strict_inventory:
                    repo_files.add(path)
                if path in needed_blobs:
                    blob_ids[path] = oid
    by_id = read_blobs(git, blob_ids.values())
    blobs = {path: by_id[oid] for path, oid in blob_ids.items()}

    base_bom_candidates = {
        path for path in files
        if path in blobs and blobs[path][:3].tobytes() == b"\xef\xbb\xbf"
    }
    base_blobs = {}
    if base_bom_candidates:
        base_ids = {}
        for entry in git("ls-tree", "-rz", args.base).split(b"\0"):
            if not entry:
                continue
            metadata, name = entry.split(b"\t", 1)
            _, kind, oid = metadata.split()
            path = os.fsdecode(name)
            if kind == b"blob" and path in base_bom_candidates:
                base_ids[path] = oid
        by_base_id = read_blobs(git, base_ids.values())
        base_blobs = {path: by_base_id[oid] for path, oid in base_ids.items()}

    def read_blob(path):
        view = blobs.get(path)
        return None if view is None else view.tobytes()

    def read_base_blob(path):
        view = base_blobs.get(path)
        return None if view is None else view.tobytes()

    findings = guard_findings(
        files,
        added,
        protected,
        local_re,
        read_blob,
        max_instruction_bytes=max_instruction_bytes,
        instruction_files=instruction_files if "instruction_files" in policy else None,
        strict_instruction_inventory=strict_inventory,
        repo_files=repo_files,
        read_base_blob=read_base_blob,
    )
    controls = {
        path: sha256(blobs[path]) if path in blobs else None
        for path in sorted(files)
        if any(path.startswith(item) if item.endswith("/") else path == item for item in CONTROLS)
    }
    identities = {
        "base": args.base,
        "candidate": args.candidate,
        "policy_sha256": sha256(policy_bytes),
        "controller_sha256": sha256(Path(__file__).resolve().read_bytes()),
        "guard_sha256": sha256(GUARD.read_bytes()),
    }
    reviewed = json.loads(args.review.read_bytes()) if args.review else None
    review_matches = reviewed == {**identities, "controls": controls}
    if findings:
        status = "FAIL"
    elif (controls or args.review) and not review_matches:
        status = "REVIEW_REQUIRED"
    else:
        status = "PASS"
    return {**identities, "status": status, "mode": "OBSERVE",
            "scope": "committed guardrails", "controls": controls, "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path, help="controller-owned bare repository")
    parser.add_argument("--base", required=True, help="trusted baseline commit")
    parser.add_argument("--candidate", required=True, help="exact candidate commit")
    parser.add_argument("--review", type=Path, help="independent control review manifest")
    args = parser.parse_args()
    sys.path.insert(0, str(GUARD.parent))
    try:
        result = verify(args)
    except (OSError, ValueError, subprocess.SubprocessError, re.error) as exc:
        result = {"status": "BLOCKED", "mode": "OBSERVE", "reason": str(exc)}
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return {"PASS": 0, "FAIL": 1, "REVIEW_REQUIRED": 2, "BLOCKED": 2}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
