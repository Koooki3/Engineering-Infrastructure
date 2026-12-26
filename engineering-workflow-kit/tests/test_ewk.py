"""Tests for scripts/ewk.py. Real git repos in temp dirs; no network; no writes outside temp."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
EWK = os.path.join(HERE, "..", "engineering-workflow", "scripts", "ewk.py")
PY = sys.executable


def ewk(*args, cwd=None, stdin=None):
    return subprocess.run([PY, EWK, *args], cwd=cwd, input=stdin, capture_output=True,
                          text=True, encoding="utf-8")


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def jdump(path, obj, raw=None):
    with open(path, "w", encoding="utf-8") as f:
        f.write(raw if raw is not None else json.dumps(obj))


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "commit.gpgsign=false", *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ewk test 项目 ")  # spaces + CJK on purpose
        self.repo = os.path.join(self.tmp.name, "repo")
        os.mkdir(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        self.write("a.txt", "one\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "init")
        self.ev = os.path.join(self.tmp.name, "evidence.json")  # outside repo

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, content, mode="w", **kw):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if mode == "wb":
            with open(p, "wb") as f:
                f.write(content)
        else:
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
        return p

    def run_ok(self, id_, code="pass", timeout="20"):
        return ewk("run", "--evidence", self.ev, "--id", id_, "--repo", self.repo,
                   "--timeout", timeout, "--", PY, "-c",
                   "import sys; sys.exit(0 if %r=='pass' else 3)" % code)


class TestRunCheck(Repo):
    @unittest.skipIf(os.name == "nt", "POSIX permission bits")
    def test_untracked_execution_mode_invalidates_evidence(self):
        path = self.write("probe", "#!/bin/sh\nexit 0\n")
        os.chmod(path, 0o644)
        self.assertEqual(self.run_ok("mode").returncode, 0)
        for mode, valid in ((0o644, True), (0o755, False), (0o644, True)):
            os.chmod(path, mode)
            result = ewk("check", "--evidence", self.ev, "--repo", self.repo)
            self.assertEqual(result.returncode == 0, valid, result.stdout + result.stderr)

    def test_pass_then_check_ok(self):
        self.assertEqual(self.run_ok("t1").returncode, 0)
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 0)

    def test_pass_requires_integer_exit_code_and_command_arguments(self):
        self.assertEqual(self.run_ok("t1").returncode, 0)
        original = jload(self.ev)["records"][0]
        for changes in ({"exit_code": False}, {"exit_code": 0.0}, {"cmd": [None]}, {"cmd": [""]}):
            with self.subTest(changes=changes):
                jdump(self.ev, {"version": 1, "records": [{**original, **changes}]})
                result = ewk("check", "--evidence", self.ev, "--repo", self.repo, "--require", "t1")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_failure_is_fail_and_never_passes_check(self):
        r = self.run_ok("t1", code="fail")
        self.assertEqual(r.returncode, 3)
        rec = jload(self.ev)["records"][0]
        self.assertEqual(rec["status"], "FAIL")
        c = ewk("check", "--evidence", self.ev, "--repo", self.repo, "--require", "t1")
        self.assertEqual(c.returncode, 1)

    def test_stale_after_new_commit(self):
        self.run_ok("t1")
        self.write("a.txt", "two\n")
        git(self.repo, "commit", "-qam", "next")
        c = ewk("check", "--evidence", self.ev, "--repo", self.repo)
        self.assertEqual(c.returncode, 1)
        self.assertIn("STALE", c.stdout)

    def test_stale_after_uncommitted_edit_and_untracked(self):
        self.run_ok("t1")
        self.write("a.txt", "dirty\n")
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 1)
        git(self.repo, "checkout", "--", "a.txt")
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 0)
        self.write("new.txt", "x\n")
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 1)

    def test_state_distinguishes_tagged_untracked_names_from_gitlinks(self):
        git(self.repo, "update-index", "--skip-worktree", "a.txt")
        name = "160000 notes [1].txt"
        data = bytes(1024 * 1024) + b"untracked data\n"
        self.write(name, data, mode="wb")
        self.assertEqual(self.run_ok("tagged-state").returncode, 0)
        digest = hashlib.sha256(b"U")
        for part in (os.fsencode(name), data):
            digest.update(len(part).to_bytes(8, "big"))
            digest.update(part)
        expected = git(self.repo, "rev-parse", "HEAD").strip() + "+" + digest.hexdigest()[:12]
        self.assertEqual(jload(self.ev)["records"][0]["state"], expected)
        self.write(name, b"changed data\n", mode="wb")
        result = ewk("check", "--evidence", self.ev, "--repo", self.repo)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("STALE", result.stdout)

    @unittest.skipIf(os.name == "nt", "literal backslash in a POSIX filename")
    def test_state_keeps_literal_backslashes_distinct_from_evidence_directory(self):
        note = r"notes\.ewk\draft.txt"
        self.write(note, "before\n")
        self.assertEqual(self.run_ok("posix-name").returncode, 0)
        self.write(".ewk/draft.txt", "local evidence\n")
        args = ("check", "--evidence", self.ev, "--repo", self.repo, "--require", "posix-name")
        self.assertEqual(ewk(*args).returncode, 0)
        self.write(note, "after\n")
        result = ewk(*args)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("STALE", result.stdout)

    def test_submodule_with_space_in_path_changes_state(self):
        sub = os.path.join(self.tmp.name, "subsrc")
        os.mkdir(sub)
        git(sub, "init", "-q", "-b", "main")
        with open(os.path.join(sub, "s.txt"), "w") as f:
            f.write("1\n")
        git(sub, "add", "-A")
        git(sub, "commit", "-q", "-m", "s")
        git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "dir with space")
        git(self.repo, "commit", "-qam", "add sub")
        self.run_ok("t1")
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 0)
        with open(os.path.join(self.repo, "dir with space", "s.txt"), "w") as f:
            f.write("changed\n")
        c = ewk("check", "--evidence", self.ev, "--repo", self.repo)
        self.assertEqual(c.returncode, 1, c.stdout)
        self.assertIn("STALE", c.stdout)

    def test_git_state_failure_is_not_a_pass_but_non_git_still_works(self):
        broken = os.path.join(self.tmp.name, "broken")
        os.mkdir(broken)
        with open(os.path.join(broken, ".git"), "w") as f:
            f.write("gitdir: nowhere\n")  # looks like a repo, git cannot read it
        ev = os.path.join(self.tmp.name, "e2.json")
        r = ewk("run", "--evidence", ev, "--id", "t", "--repo", broken, "--", PY, "-c", "pass")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertEqual(jload(ev)["records"][0]["status"], "FAIL")
        plain = os.path.join(self.tmp.name, "plain")
        os.mkdir(plain)
        ev2 = os.path.join(self.tmp.name, "e3.json")
        r = ewk("run", "--evidence", ev2, "--id", "t", "--repo", plain, "--", PY, "-c", "pass")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(jload(ev2)["records"][0]["status"], "PASS")

    def test_pass_record_with_non_list_cmd_is_not_evidence(self):
        jdump(self.ev, {"version": 1, "records": [
            {"id": "x", "status": "PASS", "exit_code": 0, "cmd": "true", "state": None}]})
        c = ewk("check", "--evidence", self.ev, "--repo", self.repo, "--allow-unbound")
        self.assertEqual(c.returncode, 1)

    def test_evidence_file_inside_repo_does_not_self_invalidate(self):
        ev = os.path.join(self.repo, "ev.json")
        subprocess.run([PY, EWK, "run", "--evidence", ev, "--id", "t", "--repo", self.repo,
                        "--", PY, "-c", "pass"], capture_output=True)
        self.assertEqual(ewk("check", "--evidence", ev, "--repo", self.repo).returncode, 0)

    def test_interrupted_evidence_write_preserves_last_commit_and_blocks_new_command(self):
        ev = os.path.join(self.repo, "ev.json")
        args = ("--evidence", ev, "--repo", self.repo)
        self.assertEqual(ewk("run", *args, "--id", "first", "--", PY, "-c", "pass").returncode, 0)
        original = jload(ev)
        temporary = ev + ".tmp"
        fragment = b'{"records": ['
        crash = ("import os, runpy, sys\n"
                 "ewk = runpy.run_path(sys.argv[1])\n"
                 "def interrupt(data, stream, **kwargs):\n"
                 "    stream.write(sys.argv[3]); stream.flush(); os._exit(71)\n"
                 "ewk['json'].dump = interrupt\n"
                 "ewk['append_evidence'](sys.argv[2], ewk['load_evidence'](sys.argv[2]), {'id': 'partial'})\n")
        child = subprocess.run([PY, "-I", "-B", "-c", crash, EWK, ev, fragment.decode("ascii")],
                               capture_output=True, timeout=15)
        self.assertEqual(child.returncode, 71, child.stderr)
        check = ewk("check", *args, "--require", "first")
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        marker = os.path.join(self.tmp.name, "ran")
        run = ("run", *args, "--id", "second", "--", PY, "-c",
               "import pathlib, sys; pathlib.Path(sys.argv[1]).touch()", marker)
        result = ewk(*run)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("evidence write", result.stderr)
        self.assertFalse(os.path.exists(marker))
        self.assertEqual(jload(ev), original)
        with open(temporary, "rb") as source:
            self.assertEqual(source.read(), fragment)
        os.replace(temporary, os.path.join(self.tmp.name, "archived-fragment"))
        self.assertEqual(ewk(*run).returncode, 0)
        self.assertTrue(os.path.exists(marker))
        self.assertEqual(ewk("check", *args, "--require", "first,second").returncode, 0)

    def test_forged_pass_without_exit_code_rejected(self):
        jdump(self.ev, {"records": [{"id": "x", "status": "PASS", "cmd": ["true"], "state": None}]})
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 1)

    def test_not_run_needs_note_and_required_missing_fails(self):
        jdump(self.ev, {"records": [{"id": "x", "status": "NOT_RUN"}]})
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 1)
        jdump(self.ev, {"records": []})
        r = ewk("check", "--evidence", self.ev, "--repo", self.repo, "--require", "unit")
        self.assertEqual(r.returncode, 1)

    def test_required_ids_cannot_disappear(self):
        jdump(self.ev, {"records": []})
        check = ("check", "--evidence", self.ev, "--repo", self.repo)
        for value in ("", ",", " ", ",,"):
            with self.subTest(value=value):
                self.assertEqual(ewk(*check, "--require", value).returncode, 1)
        self.assertEqual(ewk("run", "--repo", self.repo, "--evidence", self.ev, "--id", "batch",
                             "--", sys.executable, "-c", "import subprocess,sys; "
                             "subprocess.call([sys.executable,'-c','exit(1)']); print('subcheck')").returncode, 0)
        self.assertEqual(ewk(*check, "--require", "batch").returncode, 0)
        self.assertEqual(ewk(*check, "--require", "subcheck").returncode, 1)
        for value in ("batch,", "subcheck", "batch,,batch"):
            with self.subTest(value=value):
                self.assertEqual(ewk(*check, "--require", value, "--require", "batch").returncode, 1)

    def test_missing_or_corrupt_evidence_is_exit_2(self):
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 2)
        jdump(self.ev, None, raw="{not json")
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 2)

    def test_timeout_kills_process_tree_and_does_not_hang(self):
        marker = os.path.join(self.tmp.name, "child-alive")
        child = os.path.join(self.tmp.name, "child.py")
        parent = os.path.join(self.tmp.name, "parent.py")
        with open(child, "w", encoding="utf-8") as f:
            f.write("import sys, time, pathlib\ntime.sleep(3)\npathlib.Path(sys.argv[1]).write_text('x')\n")
        with open(parent, "w", encoding="utf-8") as f:
            f.write("import subprocess, sys, time\n"
                    "subprocess.Popen([sys.executable, sys.argv[1], sys.argv[2]])\ntime.sleep(60)\n")
        t0 = time.time()
        r = subprocess.run([PY, EWK, "run", "--evidence", self.ev, "--id", "slow", "--repo", self.repo,
                            "--timeout", "1", "--", PY, parent, child, marker], capture_output=True, text=True)
        self.assertLess(time.time() - t0, 20)
        self.assertEqual(r.returncode, 124)
        self.assertEqual(jload(self.ev)["records"][0]["status"], "FAIL")
        time.sleep(4)
        self.assertFalse(os.path.exists(marker), "grandchild survived the timeout")

    def test_missing_executable_is_blocked_not_pass(self):
        r = ewk("run", "--evidence", self.ev, "--id", "n", "--repo", self.repo, "--", "no-such-tool-xyz")
        self.assertEqual(r.returncode, 127)
        rec = jload(self.ev)["records"][0]
        self.assertEqual(rec["status"], "BLOCKED")

    def test_duplicate_id_refused(self):
        self.run_ok("t1")
        self.assertEqual(self.run_ok("t1").returncode, 2)

    def test_stale_writer_does_not_replace_another_receipt(self):
        ready = os.path.join(self.tmp.name, "ready")
        release = os.path.join(self.tmp.name, "release")
        worker = ("from pathlib import Path; import sys,time\n"
                  "ready,release=map(Path,sys.argv[1:]);ready.touch()\n"
                  "while not release.exists():time.sleep(.02)\n")
        argv = [PY, EWK, "run", "--repo", self.repo, "--evidence", self.ev, "--id", "slow",
                "--timeout", "20", "--", PY, "-c", worker, ready, release]
        with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as pending:
            try:
                deadline = time.monotonic() + 12
                while not os.path.exists(ready) and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(os.path.exists(ready))
                self.assertEqual(self.run_ok("first").returncode, 0)
            finally:
                with open(release, "w"):
                    pass
                _, error = pending.communicate(timeout=25)
        self.assertEqual(pending.returncode, 2, error)
        self.assertIn(b"evidence changed", error)
        self.assertEqual([record["id"] for record in jload(self.ev)["records"]], ["first"])
        self.assertFalse(os.path.exists(self.ev + ".tmp"))

    def test_check_rejects_duplicate_and_malformed_ids(self):
        self.assertEqual(self.run_ok("test").returncode, 0)
        data = jload(self.ev)
        record = data["records"][0]
        args = ("check", "--repo", self.repo, "--evidence", self.ev, "--require", "test")
        for invalid in (record.copy(), {**record, "id": []}):
            with self.subTest(invalid=invalid):
                data["records"] = [record, invalid]
                with open(self.ev, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                result = ewk(*args)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("ewk check: FAIL", result.stdout)

    def test_allow_unbound_does_not_accept_unbound_evidence_in_git(self):
        self.assertEqual(self.run_ok("test").returncode, 0)
        data = jload(self.ev)
        data["records"][0]["state"] = None
        with open(self.ev, "w", encoding="utf-8") as f:
            json.dump(data, f)
        result = ewk("check", "--repo", self.repo, "--evidence", self.ev, "--allow-unbound")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_non_git_dir_is_unbound_and_strict_rejects(self):
        d = os.path.join(self.tmp.name, "plain")
        os.mkdir(d)
        ev = os.path.join(self.tmp.name, "e2.json")
        subprocess.run([PY, EWK, "run", "--evidence", ev, "--id", "t", "--repo", d, "--", PY, "-c", "pass"],
                       capture_output=True)
        self.assertEqual(ewk("check", "--evidence", ev, "--repo", d).returncode, 1)
        self.assertEqual(ewk("check", "--evidence", ev, "--repo", d, "--allow-unbound").returncode, 0)


class TestReviewRegressions(Repo):
    def test_nested_repo_argument_binds_untracked_files_from_root(self):
        self.write("folder space/测试.txt", "first")
        nested = os.path.join(self.repo, "folder space")
        run = ewk("run", "--repo", nested, "--evidence", self.ev, "--id", "nested",
                  "--", PY, "-c", "pass")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        check = ("check", "--evidence", self.ev, "--require", "nested")
        self.assertEqual(ewk(*check, "--repo", self.repo).returncode, 0)
        self.write("outside.txt", "new")
        self.assertEqual(ewk(*check, "--repo", nested).returncode, 1)

    def test_nested_relative_input_rechecks_from_root(self):
        self.write(".gitignore", "*.bin\n")
        self.write("folder space/probe.txt", "tracked")
        artifact = self.write("folder space/输入.bin", b"first", mode="wb")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "track probe inputs")
        nested = os.path.dirname(artifact)
        run = ewk("run", "--repo", nested, "--evidence", self.ev, "--id", "nested",
                  "--input", "输入.bin", "--", PY, "-c", "pass")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        check = ("check", "--evidence", self.ev, "--require", "nested", "--repo")
        self.assertEqual(ewk(*check, self.repo).returncode, 0)
        args = ("check", "--evidence", self.ev, "--repo", self.repo, "--require-input")
        self.assertEqual(ewk(*args, "nested", "folder space/输入.bin").returncode, 0)
        self.write("输入.bin", b"first", mode="wb")
        self.assertIn("missing required input", ewk(*args, "nested", "输入.bin").stdout)
        self.assertIn("NOT_RUN", ewk(*args, "absent", artifact).stdout)
        other = ewk("run", "--repo", self.repo, "--evidence", self.ev, "--id", "other",
                    "--", PY, "-c", "pass")
        self.assertEqual(other.returncode, 0, other.stderr)
        missing = ewk(*args, "nested", artifact, "--require-input", "other", artifact)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("other: missing required input", missing.stdout)
        elsewhere = os.path.join(self.tmp.name, "another worktree")
        git(self.repo, "worktree", "add", "--detach", elsewhere)
        self.assertEqual(ewk(*check, elsewhere).returncode, 1)
        self.write("folder space/输入.bin", b"changed", mode="wb")
        self.assertEqual(ewk(*check, self.repo).returncode, 1)

    def test_index_change_canceled_in_worktree_invalidates_evidence(self):
        self.assertEqual(self.run_ok("index").returncode, 0)
        self.write("a.txt", "staged\n")
        git(self.repo, "add", "a.txt")
        self.write("a.txt", "one\n")
        self.assertEqual(git(self.repo, "diff", "HEAD"), "")
        self.assertEqual(ewk("check", "--repo", self.repo, "--evidence", self.ev).returncode, 1)

    def test_clean_submodule_head_drift_and_deinit_invalidate_evidence(self):
        source = os.path.join(self.tmp.name, "source module")
        os.mkdir(source)
        git(source, "init", "-q", "-b", "main")
        git(source, "commit", "-qm", "initial", "--allow-empty")
        git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", source, "module space")
        git(self.repo, "commit", "-qm", "pin module")
        self.assertEqual(self.run_ok("module").returncode, 0)
        check = ("check", "--repo", self.repo, "--evidence", self.ev, "--require", "module")
        self.assertEqual(ewk(*check).returncode, 0)
        module = os.path.join(self.repo, "module space")
        git(module, "commit", "-qm", "different clean head", "--allow-empty")
        self.assertEqual(git(module, "status", "--porcelain"), "")
        self.assertEqual(ewk(*check).returncode, 1)
        git(self.repo, "submodule", "deinit", "--force", "--", "module space")
        self.assertEqual(ewk(*check).returncode, 1)

    def test_ignored_artifact_is_bound_by_content(self):
        self.write(".gitignore", "dist/\n")
        self.write("dist/package.bin", b"first", mode="wb")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-qm", "ignore distribution")
        command = ("run", "--evidence", self.ev, "--id", "probe", "--repo", self.repo,
                   "--input", "dist/package.bin", "--", PY, "-c", "pass")
        run = ewk(*command, cwd=self.tmp.name)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        check = ("check", "--evidence", self.ev, "--repo", self.repo, "--require", "probe")
        self.assertEqual(ewk(*check).returncode, 0)
        self.write("dist/package.bin", b"other", mode="wb")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        stale = ewk(*check)
        self.assertEqual(stale.returncode, 1)
        self.assertIn("STALE input", stale.stdout)
        os.unlink(os.path.join(self.repo, "dist", "package.bin"))
        self.assertEqual(ewk(*check).returncode, 1)

    def test_input_change_during_command_and_missing_input_block_pass(self):
        self.write(".gitignore", "artifact.bin\n")
        self.write("artifact.bin", b"before", mode="wb")
        args = ("run", "--evidence", self.ev, "--repo", self.repo, "--input", "artifact.bin")
        r = ewk(*args, "--id", "mutates", "--", PY, "-c", "open('artifact.bin','wb').write(b'after')")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("input changed", jload(self.ev)["records"][0]["note"])
        os.unlink(os.path.join(self.repo, "artifact.bin"))
        r = ewk(*args, "--id", "missing", "--", PY, "-c", "print('unexpected execution')")
        self.assertNotEqual(r.returncode, 0)
        record = jload(self.ev)["records"][1]
        self.assertEqual(record["status"], "BLOCKED")
        self.assertEqual(record["output_tail"], "")

    @unittest.skipIf(os.name == "nt", "POSIX executable with an unavailable interpreter")
    def test_spawn_failure_is_recorded(self):
        self.write("probe", "#!/nonexistent/ewk-test-interpreter\n")
        os.chmod(os.path.join(self.repo, "probe"), 0o755)
        result = ewk("run", "--evidence", self.ev, "--repo", self.repo, "--id", "spawn", "--", "./probe")
        self.assertEqual(result.returncode, 126, result.stdout + result.stderr)
        self.assertEqual(jload(self.ev)["records"][0]["status"], "BLOCKED")

    @unittest.skipUnless(os.name == "nt", "Windows loader failure")
    def test_windows_spawn_failure_is_recorded(self):
        self.write("probe.exe", b"not a Windows executable\n", mode="wb")
        result = ewk("run", "--evidence", self.ev, "--repo", self.repo, "--id", "spawn",
                     "--", "./probe.exe")
        self.assertEqual(result.returncode, 126, result.stdout + result.stderr)
        record = jload(self.ev)["records"][0]
        self.assertEqual(record["status"], "BLOCKED")
        self.assertIn("executable could not start", record["note"])

    def test_command_that_mutates_tree_is_not_a_pass(self):
        r = ewk("run", "--evidence", self.ev, "--id", "m", "--repo", self.repo, "--", PY, "-c",
                "open('made.txt','w').write('x')")
        self.assertNotEqual(r.returncode, 0)
        rec = jload(self.ev)["records"][0]
        self.assertEqual(rec["status"], "FAIL")
        self.assertTrue(rec["mutated_tree"])

    def test_forged_unbound_pass_rejected_by_default(self):
        jdump(self.ev, {"records": [{"id": "x", "status": "PASS", "cmd": ["t"], "exit_code": 0, "state": None}]})
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 1)

    def test_malformed_record_is_reported_not_crash(self):
        jdump(self.ev, {"records": [1]})
        r = ewk("check", "--evidence", self.ev, "--repo", self.repo)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)

    def test_dirty_submodule_changes_state(self):
        sub = os.path.join(self.tmp.name, "subsrc")
        os.mkdir(sub)
        git(sub, "init", "-q", "-b", "main")
        with open(os.path.join(sub, "f.txt"), "w") as f:
            f.write("1\n")
        git(sub, "add", "-A"); git(sub, "commit", "-qm", "s")
        git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", sub, "m")
        git(self.repo, "commit", "-qm", "add sub")
        self.run_ok("t")
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 0)
        with open(os.path.join(self.repo, "m", "f.txt"), "w") as f:
            f.write("2\n")
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo).returncode, 1)
        with open(os.path.join(self.repo, "m", "f.txt"), "w") as f:
            f.write("3\n")
        with open(os.path.join(self.repo, "m", "new.txt"), "w") as f:
            f.write("n\n")
        self.run_ok("t2")
        with open(os.path.join(self.repo, "m", "new.txt"), "w") as f:
            f.write("changed\n")
        self.assertEqual(ewk("check", "--evidence", self.ev, "--repo", self.repo, "--require", "t2").returncode, 1)

    def test_guard_sees_deleted_and_renamed_protected_files(self):
        self.write(".ewk.json", json.dumps({"protected_paths": ["src/"]}))
        self.write("src/a.txt", "a\n"); self.write("src/b.txt", "b\n")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "src")
        git(self.repo, "rm", "-q", "src/a.txt")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 1)
        git(self.repo, "reset", "-q", "--hard")
        git(self.repo, "mv", "src/b.txt", "moved.txt")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 1)

    def test_guard_secret_on_line_starting_with_plus_plus(self):
        key = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
        self.write("p.txt", "++ " + key + "\n")
        git(self.repo, "add", "-A")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 1)

        git(self.repo, "config", "color.ui", "always")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 1)

    def test_relative_executable_resolves_against_repo(self):
        name = "tool.cmd" if os.name == "nt" else "tool.sh"
        header = "@echo off\n" if os.name == "nt" else "#!/bin/sh\n"
        self.write(name, header + "echo target_repo\n")
        other = os.path.join(self.tmp.name, name)
        with open(other, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(header + "echo caller_directory\n")
        if os.name != "nt":
            os.chmod(os.path.join(self.repo, name), 0o755)
            os.chmod(other, 0o755)
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "tool")
        r = subprocess.run([PY, EWK, "run", "--evidence", self.ev, "--id", "rel", "--repo", self.repo, "--", "./" + name],
                           cwd=self.tmp.name, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(jload(self.ev)["records"][0]["output_tail"].strip(), "target_repo")


class TestGuard(Repo):
    def branch(self):
        git(self.repo, "branch", "base")  # base == current main commit

    def test_clean_ok_and_read_only(self):
        self.branch()
        before = git(self.repo, "status", "--porcelain")
        r = ewk("guard", "--repo", self.repo, "--base", "base")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(before, git(self.repo, "status", "--porcelain"))

    def test_unresolvable_base_is_exit_2(self):
        self.assertEqual(ewk("guard", "--repo", self.repo, "--base", "nope").returncode, 2)

    def test_no_base_found_needs_flag(self):
        git(self.repo, "branch", "-m", "trunk")
        self.assertEqual(ewk("guard", "--repo", self.repo).returncode, 2)
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)

    def test_not_a_repo_is_exit_2(self):
        self.assertEqual(ewk("guard", "--repo", self.tmp.name, "--worktree-only").returncode, 2)

    def test_protected_path(self):
        self.branch()
        self.write(".ewk.json", json.dumps({"protected_paths": ["releases/"]}))
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "conf")
        self.write("releases/x.md", "x\n")
        r = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("releases/", r.stdout)
        self.assertIn("fix:", r.stdout)

    def test_mojibake_and_bom(self):
        self.write("m.md", "bad \ufffd char\n")
        self.write("zh.ps1", "Write-Host '中文'\n")
        r = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("U+FFFD", r.stdout)
        self.assertIn("BOM", r.stdout)

    def test_bom_present_and_ascii_ps1_pass(self):
        self.write("ok.ps1", b"\xef\xbb\xbfWrite-Host '\xe4\xb8\xad'\n", mode="wb")
        self.write("ascii.ps1", "Write-Host 'x'\n")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)

    def test_invalid_utf8_text_file(self):
        self.write("bad.md", b"\xff\xfe\xfa", mode="wb")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 1)

    def test_binary_ignored(self):
        self.write("img.bin", b"\x00\xff\xfe\x00", mode="wb")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)

    def test_secret_in_added_line_untracked_and_committed(self):
        key = "AK" + "IA" + "ABCDEFGHIJKLMNOP"  # built at runtime so this file never matches itself
        self.write("cfg.py", f'KEY = "{key}"\n')
        r = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("secret", r.stdout)

    def test_secret_in_old_line_not_flagged(self):
        key = "gh" + "p_" + "a" * 36
        self.write("old.txt", key + "\n")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "old")
        self.branch()
        self.write("a.txt", "two\n")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--base", "base").returncode, 0)

    def test_local_path_regex(self):
        self.write(".ewk.json", json.dumps({"local_path_re": r"C:[/\\]Users[/\\]someone"}))
        self.write("n.md", "see C:\\Users\\someone\\x\n")
        r = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("local path", r.stdout)

    def test_bad_conf_is_exit_2(self):
        self.write(".ewk.json", "{oops")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 2)

    def test_committed_change_vs_base(self):
        self.branch()
        self.write("m.md", "bad \ufffd\n")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "oops")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--base", "base").returncode, 1)

    def test_ps1_mixed_eol_rejected_consistent_eol_accepted(self):
        self.write("lf.ps1", b"Write-Host 'a'\nWrite-Host 'b'\n", mode="wb")
        self.write("crlf.ps1", b"Write-Host 'a'\r\nWrite-Host 'b'\r\n", mode="wb")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)
        self.write("mixed.ps1", b"Write-Host 'a'\r\nWrite-Host 'b'\n", mode="wb")
        r = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("mixes CRLF and LF", r.stdout)

    def test_ps1_native_exit_hygiene_positive_and_negative(self):
        # Negative 1: $ErrorActionPreference='Stop' around & $exe + $LASTEXITCODE without 'Continue'
        self.write("stop_bad.ps1",
                   "$ErrorActionPreference = 'Stop'\n& $dotnet test\nif ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n")
        r = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("ErrorActionPreference='Stop'", r.stdout)
        os.unlink(os.path.join(self.repo, "stop_bad.ps1"))

        # Positive 1: scoped 'Continue' around native invocation + fail-closed $null check
        self.write("stop_ok.ps1", (
            "$ErrorActionPreference = 'Stop'\n"
            "$prev = $ErrorActionPreference\n"
            "$ErrorActionPreference = 'Continue'\n"
            "try {\n"
            "    $global:LASTEXITCODE = 0\n"
            "    & $dotnet test\n"
            "    $code = if ($null -eq $LASTEXITCODE) { 1 } else { [int]$LASTEXITCODE }\n"
            "} finally {\n"
            "    $ErrorActionPreference = $prev\n"
            "}\n"
            "exit $code\n"
        ))
        # Positive 2: commented-out Stop + scriptblock invocation without LASTEXITCODE
        self.write("comment_ok.ps1", "# $ErrorActionPreference = 'Stop'\n& $action\n")
        self.write("else_ok.ps1", "if ($null -eq $LASTEXITCODE) {\n    exit 1\n} else {\n    exit 0\n}\n")
        r_ok = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout)

        # Negative 2: fail-open $null -eq $LASTEXITCODE variants
        for idx, snippet in enumerate((
            "if ($null -eq $LASTEXITCODE) { exit 0 }\n",
            "if ($LASTEXITCODE -eq $null) {\n    $code = 0\n}\n",
            "$code = if ($null -eq $global:LASTEXITCODE) { 0 } else { $global:LASTEXITCODE }\n",
        )):
            with self.subTest(idx=idx):
                p = self.write("failopen.ps1", snippet)
                rf = ewk("guard", "--repo", self.repo, "--worktree-only")
                self.assertEqual(rf.returncode, 1, rf.stdout)
                self.assertIn("fail-open", rf.stdout)
                os.unlink(p)

        # Negative 3: invokes native '& $...' + checks $LASTEXITCODE without resetting $LASTEXITCODE = 0
        self.write("no_reset.ps1", (
            "$ErrorActionPreference = 'Continue'\n"
            "& $dotnet test\n"
            "if ($null -eq $LASTEXITCODE) { exit 1 }\n"
            "exit $LASTEXITCODE\n"
        ))
        rn = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(rn.returncode, 1, rn.stdout)
        self.assertIn("resetting $global:LASTEXITCODE = 0", rn.stdout)
        os.unlink(os.path.join(self.repo, "no_reset.ps1"))

    def test_reset_must_precede_each_dynamic_call(self):
        reset = "$global:LASTEXITCODE = 0\n"
        call = "& $dotnet test\nif ($LASTEXITCODE) { exit 1 }\n"
        for script, expected in ((call + reset, 1), (reset + call * 2, 1), ((reset + call) * 2, 0)):
            with self.subTest(script=script):
                self.write("calls.ps1", script)
                result = ewk("guard", "--repo", self.repo, "--worktree-only")
                self.assertEqual(result.returncode, expected, result.stdout)

    def test_code_bom_rejected_but_preexisting_base_bom_preserved(self):
        # Pre-existing UTF-8 BOM file committed in base is preserved unless another file introduces BOM.
        self.write("legacy.py", b"\xef\xbb\xbfprint('legacy')\n", mode="wb")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "legacy bom")
        self.branch()
        self.write("legacy.py", b"\xef\xbb\xbfprint('legacy updated')\n", mode="wb")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--base", "base").returncode, 0)
        # Newly introduced UTF-8 BOM in code/config fails guard.
        self.write("new_mod.py", b"\xef\xbb\xbfprint('oops')\n", mode="wb")
        r = ewk("guard", "--repo", self.repo, "--base", "base")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("UTF-8 BOM", r.stdout)
        os.unlink(os.path.join(self.repo, "new_mod.py"))

    def test_strict_instruction_inventory_rejects_unreviewed_files(self):
        self.write("AGENTS.md", "lean root\n")
        self.write(".ewk.json", json.dumps({
            "max_instruction_bytes": 200,
            "instruction_files": ["AGENTS.md"],
            "strict_instruction_inventory": True,
        }))
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "strict inventory")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)
        # Unreviewed nested CLAUDE.md and .cursor/rules/extra.md fail guard.
        self.write("sub/CLAUDE.md", "shadow rules\n")
        self.write(".cursor/rules/extra.md", "more rules\n")
        r = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("sub/CLAUDE.md", r.stdout)
        self.assertIn(".cursor/rules/extra.md", r.stdout)
        os.unlink(os.path.join(self.repo, "sub", "CLAUDE.md"))
        os.unlink(os.path.join(self.repo, ".cursor", "rules", "extra.md"))
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)
        os.unlink(os.path.join(self.repo, "AGENTS.md"))
        missing = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(missing.returncode, 1, missing.stdout)
        self.assertIn("AGENTS.md", missing.stdout)
        self.write(".ewk.json", json.dumps({"strict_instruction_inventory": True}))
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)
        # Invalid non-boolean strict_instruction_inventory fails closed with exit 2.
        self.write(".ewk.json", json.dumps({"strict_instruction_inventory": "yes"}))
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 2)

    def test_instruction_byte_budget_config_cli_and_validation(self):
        self.write("AGENTS.md", "a" * 300 + "\n")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "agents")
        # Default: no budget configured -> OK
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)
        # CLI budget exceeded even on clean worktree -> FAIL (exit 1)
        r_cli = ewk("guard", "--repo", self.repo, "--worktree-only", "--max-instruction-bytes", "200")
        self.assertEqual(r_cli.returncode, 1, r_cli.stdout)
        self.assertIn("max_instruction_bytes=200", r_cli.stdout)
        # CLI budget within limit -> OK
        self.assertEqual(
            ewk("guard", "--repo", self.repo, "--worktree-only", "--max-instruction-bytes", "400").returncode, 0
        )
        # .ewk.json budget + custom instruction_files
        self.write("docs/RULES.md", "b" * 150 + "\n")
        self.write(".ewk.json", json.dumps({
            "max_instruction_bytes": 100,
            "instruction_files": ["AGENTS.md", "docs/RULES.md"],
        }))
        r_cfg = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r_cfg.returncode, 1, r_cfg.stdout)
        self.assertIn("AGENTS.md", r_cfg.stdout)
        self.assertIn("docs/RULES.md", r_cfg.stdout)
        # CLI overrides .ewk.json
        self.assertEqual(
            ewk("guard", "--repo", self.repo, "--worktree-only", "--max-instruction-bytes", "500").returncode, 0
        )
        # Invalid CLI/config values fail closed with exit 2
        self.assertEqual(
            ewk("guard", "--repo", self.repo, "--worktree-only", "--max-instruction-bytes", "0").returncode, 2
        )
        for bad_conf in (
            {"bases": "main"},
            {"protected_paths": "work/"},
            {"local_path_re": "["},
            {"max_instruction_bytes": True},
            {"max_instruction_bytes": -10},
            {"instruction_files": ["../escape.md"]},
            {"instruction_files": ["C:AGENTS.md"]},
            ["not-an-object"],
        ):
            with self.subTest(bad_conf=bad_conf):
                self.write(".ewk.json", json.dumps(bad_conf))
                self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 2)

    def test_guard_rejects_utf16_bom_sh_crlf_and_strict_instruction_inventory(self):
        # 1. UTF-16LE BOM in text file (PowerShell 5.1 Out-File/Tee-Object pitfall) must not be skipped as binary
        self.write("notes.md", "hello\n".encode("utf-16"), mode="wb")
        r_u16 = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r_u16.returncode, 1, r_u16.stdout)
        self.assertIn("UTF-16", r_u16.stdout)
        os.remove(os.path.join(self.repo, "notes.md"))

        # 2. .sh script with CRLF must fail
        self.write("run.sh", b"#!/usr/bin/env bash\r\necho hi\r\n", mode="wb")
        r_sh = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r_sh.returncode, 1, r_sh.stdout)
        self.assertIn("CRLF", r_sh.stdout)
        self.write("run.sh", b"#!/usr/bin/env bash\necho hi\n", mode="wb")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)

        # 3. strict_instruction_inventory rejects unlisted rogue instruction files & invalid non-bool config
        self.write("AGENTS.md", "Minimal.\n")
        self.write(".ewk.json", json.dumps({
            "instruction_files": ["AGENTS.md"],
            "strict_instruction_inventory": True,
        }))
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 0)
        self.write(".cursorrules", "extra rules\n")
        r_rogue = ewk("guard", "--repo", self.repo, "--worktree-only")
        self.assertEqual(r_rogue.returncode, 1, r_rogue.stdout)
        self.assertIn("strict_instruction_inventory", r_rogue.stdout)
        os.remove(os.path.join(self.repo, ".cursorrules"))
        self.write(".ewk.json", "{}".encode("utf-16"), mode="wb")
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 2)
        self.write(".ewk.json", json.dumps({"strict_instruction_inventory": "yes"}))
        self.assertEqual(ewk("guard", "--repo", self.repo, "--worktree-only").returncode, 2)


class TestRoute(unittest.TestCase):
    def route(self, files, *flags):
        r = ewk("route", "--files-from", "-", *flags, stdin="\n".join(files))
        self.assertEqual(r.returncode, 0)
        return json.loads(r.stdout)

    def test_docs_only_is_fast(self):
        self.assertEqual(self.route(["README.md", "docs/guide.md", "docs/a.png"])["tier"], "Fast")
        self.assertEqual(self.route(["README.md", "src/a.png"])["tier"], "Standard")

    def test_code_is_standard(self):
        self.assertEqual(self.route(["src/app.py"])["tier"], "Standard")

    def test_sensitive_paths_are_critical(self):
        for p in ["db/migrations/001.sql", ".github/workflows/ci.yml", "src/auth/login.py", "tools/deploy.ps1"]:
            self.assertEqual(self.route([p])["tier"], "Critical", p)

    def test_flag_escalates_docs(self):
        self.assertEqual(self.route(["README.md"], "--irreversible")["tier"], "Critical")

    def test_empty_input_not_fast(self):
        self.assertEqual(self.route([])["tier"], "Standard")

    def test_windows_separators(self):
        self.assertEqual(self.route([".github\\workflows\\ci.yml"])["tier"], "Critical")

    def test_dependency_manifest_noted(self):
        out = self.route(["package-lock.json"])
        self.assertEqual(out["tier"], "Standard")
        self.assertTrue(any("dependency" in r for r in out["reasons"]))

    def test_documentation_paths_do_not_hide_scripts_or_dependencies(self):
        for path in ("docs/promotion/render_hero.py", "docs/package-lock.json", "requirements-dev.txt"):
            self.assertEqual(self.route([path])["tier"], "Standard", path)

    def test_route_without_task_type_preserves_legacy_schema(self):
        out = self.route(["src/app.py"])
        self.assertNotIn("task_type", out)
        self.assertNotIn("recommended_methods", out)

    def test_route_task_type_perf_and_ui_methods(self):
        perf_fast = self.route(["README.md"], "--task-type", "perf")
        self.assertEqual(perf_fast["tier"], "Fast")
        self.assertEqual(perf_fast["recommended_methods"], ["benchmark-checklist"])
        perf_std = self.route(["src/app.py"], "--task-type", "perf")
        self.assertEqual(perf_std["tier"], "Standard")
        self.assertEqual(perf_std["recommended_methods"], ["benchmark-checklist", "hillclimb"])
        ui_crit = self.route(["src/app.py"], "--task-type", "ui", "--irreversible")
        self.assertEqual(ui_crit["tier"], "Critical")
        self.assertEqual(ui_crit["recommended_methods"],
                         ["project-local-verification", "visual-parity", "interrogate-evidence"])

    def test_route_task_type_concurrency_and_release_prohibit_fast(self):
        for tt in ("concurrency", "release"):
            out = self.route(["README.md"], "--task-type", tt)
            self.assertEqual(out["tier"], "Standard")
            self.assertTrue(any("prohibits Fast" in r for r in out["reasons"]))
        crit = self.route(["src/lock.py"], "--task-type", "concurrency", "--concurrency")
        self.assertEqual(crit["tier"], "Critical")
        self.assertEqual(crit["recommended_methods"],
                         ["formal-verification-contract", "interrogate-evidence"])

    def test_append_evidence_retries_transient_windows_replace_lock(self):
        sys.path.insert(0, os.path.dirname(EWK))
        try:
            import ewk as ewk_mod
            from unittest.mock import patch
            with tempfile.TemporaryDirectory() as tmp:
                ev = os.path.join(tmp, "ev.json")
                real_replace = os.replace
                attempts = []

                def flaky_replace(src, dst):
                    attempts.append((src, dst))
                    if len(attempts) == 1:
                        err = PermissionError(13, "locked")
                        err.winerror = 5
                        raise err
                    return real_replace(src, dst)

                with patch.object(ewk_mod.os, "replace", side_effect=flaky_replace), \
                     patch.object(ewk_mod.time, "sleep"):
                    ewk_mod.append_evidence(ev, {"version": 1, "records": []}, {"id": "r1", "status": "PASS"})
                self.assertEqual(len(attempts), 2)
                self.assertEqual(jload(ev)["records"][0]["id"], "r1")
                self.assertFalse(os.path.exists(ev + ".tmp"))
        finally:
            sys.path.pop(0)


if __name__ == "__main__":
    unittest.main()
