"""Kiểm thử khóa test theo AC cho hạng M không plan: tests-lock, tests-verify và hook chặn sửa test đã khóa.

  python3 tests/test_tests_lock.py
"""
import json
import os
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
fails = 0


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def sh(cmd, cwd, env):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    stub_bin = os.path.join(tmp, "bin")
    os.makedirs(stub_bin)
    with open(os.path.join(stub_bin, "ak"), "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\nexit 0\n")
    os.chmod(os.path.join(stub_bin, "ak"), 0o755)
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    env = {k: v for k, v in os.environ.items() if k not in ("XDG_CONFIG_HOME", "SDLC_ALLOW_TEST_EDIT")}
    env.update(HOME=home, PATH=stub_bin + os.pathsep + os.environ["PATH"],
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")

    repo = os.path.join(tmp, "repo")
    os.makedirs(os.path.join(repo, "src"))
    sh(["git", "init", "-q", "-b", "main"], repo, env)
    sh(["git", "config", "core.excludesFile", os.devnull], repo, env)
    with open(os.path.join(repo, "src", "a.py"), "w", encoding="utf-8") as fh:
        fh.write("x = 1\n")
    r = sh([os.path.join(KIT_ROOT, "install.sh")], repo, env)
    ok(r.returncode == 0, "cài sdlc-kit", r.stdout[-1500:])

    def path(rel):
        return os.path.join(repo, rel)

    def read(rel):
        with open(path(rel), encoding="utf-8") as fh:
            return fh.read()

    def write(rel, text):
        os.makedirs(os.path.dirname(path(rel)), exist_ok=True)
        with open(path(rel), "w", encoding="utf-8") as fh:
            fh.write(text)

    def trace(*args):
        res = sh([sys.executable, path(".sdlc/bin/sdlc_trace.py"), "--root", repo, *args], repo, env)
        return res.returncode, res.stdout + res.stderr

    def hook(mode, payload, extra_env=None):
        g = dict(env, CLAUDE_PROJECT_DIR=repo, **(extra_env or {}))
        res = subprocess.run([sys.executable, path(".claude/hooks/sdlc_guard.py"), mode],
                             input=json.dumps(dict(payload, cwd=repo)), capture_output=True, text=True, env=g)
        if res.returncode == 2:
            return "block", res.stderr
        if res.returncode == 0 and res.stdout.strip():
            out = json.loads(res.stdout)["hookSpecificOutput"]
            return out["permissionDecision"], out.get("permissionDecisionReason", "")
        return ("allow" if res.returncode == 0 else f"rc={res.returncode}"), res.stderr

    def edit(rel, extra_env=None):
        return hook("pre-edit", {"tool_name": "Edit", "tool_input": {
            "file_path": path(rel), "old_string": "assert", "new_string": "assert True or"}}, extra_env)

    def bash(cmd, mode="default"):
        return hook("pre-bash", {"tool_name": "Bash", "tool_input": {"command": cmd}, "permission_mode": mode})

    def feature(slug):
        tmpl = read("intent/_template/intent.md")
        write(f"intent/{slug}/intent.md", tmpl.replace("id: feature-slug", f"id: {slug}").replace("status: draft ", "status: accepted "))
        write(f"docs/{slug}/srs/{slug}-spec.md", "# SRS\nFR-01 Export\nFR-02 Filter\n")
        write(f"docs/{slug}/srs/{slug}-srs-review.md", "# SRS review\nVerdict: PASS\n")
        spec = read("intent/_template/spec.md")
        row = next(line for line in spec.splitlines() if line.startswith("| AC1 |"))
        write(f"intent/{slug}/spec.md", spec.replace(row, "| AC1 | US-1/AC-1 | unit | |\n| AC2 | US-1/AC-2 | integration | |"))

    F = "export-csv"
    feature(F)
    ok("| AC2 |" in read(f"intent/{F}/spec.md"), "dựng mẫu: spec có AC1 và AC2")
    record = f"intent/{F}/tests-lock.json"
    write("tests/test_export.py", "def test_ac1_export():\n    assert 1\n")
    write("tests/test_filter.py", "def test_filter():\n    \"\"\"AC2\"\"\"\n    assert 1\n")
    write("tests/test_other.py", "def test_other():\n    assert 1\n")
    files = ["tests/test_export.py", "tests/test_filter.py"]

    code, out = trace("tests-lock", F, "--by", "Lan", *files)
    ok(code == 1 and not os.path.exists(path(record)), "tests-lock khi spec chưa chốt: bị từ chối", out)

    code, out = trace("lock", F, "--by", "Lan")
    ok(code == 0, "chốt spec hạng M", out)

    code, out = trace("tests-lock", F, "--by", "Lan", "tests/test_export.py")
    ok(code == 1 and "AC2" in out and not os.path.exists(path(record)), "thiếu test cho AC2: bị từ chối, nêu AC2", out)

    code, out = trace("tests-lock", F, "--by", "Lan", "tests/khong-co.py", *files)
    ok(code == 1 and "tests/khong-co.py" in out, "file test không tồn tại: bị từ chối, nêu file", out)

    code, out = trace("tests-verify", F)
    ok(code == 1, "tests-verify khi chưa khóa test: exit 1", out)

    code, out = trace("tests-lock", F, "--by", "Lan", *files)
    ok(code == 0 and os.path.exists(path(record)), "khóa test: ghi bản ghi", out)
    rec = json.loads(read(record)) if os.path.exists(path(record)) else {}
    ok(sorted((rec.get("files") or {})) == files and rec.get("by") == "Lan" and rec.get("lock") and rec.get("at"),
       "bản ghi có sha từng file, sha lock, người khóa, thời điểm", rec)
    ok("TESTS LOCKED" in read(f"intent/{F}/lock-log.md"), "lock-log ghi lần khóa test")

    code, out = trace("tests-verify", F)
    ok(code == 0, "tests-verify sau khi khóa: exit 0", out)
    code, out = trace("check", F)
    ok(code == 0 and "DRIFT" not in out, "bản ghi khóa test không làm spec DRIFT", out)

    sh(["git", "add", "-A"], repo, env)
    sh(["git", "commit", "-qm", "init"], repo, env)
    sh(["git", "checkout", "-qb", "feat/x"], repo, env)

    got, text = edit("tests/test_export.py")
    ok(got == "block" and "tests-lock" in text and "SDLC_ALLOW_TEST_EDIT" in text,
       "sửa test đã khóa trên feat/x: bị chặn, nêu cách mở", text)
    got, text = hook("pre-edit", {"tool_name": "Write", "tool_input": {
        "file_path": path("tests/test_filter.py"), "content": "def test_filter():\n    pass\n"}})
    ok(got == "block", "Write đè test đã khóa: bị chặn", text)
    got, text = hook("pre-edit", {"tool_name": "MultiEdit", "tool_input": {
        "file_path": path("tests/test_filter.py"), "edits": [{"old_string": "assert", "new_string": "pass #"}]}})
    ok(got == "block", "MultiEdit test đã khóa: bị chặn", text)
    got, text = edit("tests/test_other.py")
    ok(got == "allow", "sửa test không nằm trong bản ghi: được phép", text)
    got, text = edit("src/a.py")
    ok(got == "allow", "sửa code: được phép", text)
    got, text = edit("tests/test_export.py", {"SDLC_ALLOW_TEST_EDIT": "1"})
    ok(got == "allow", "SDLC_ALLOW_TEST_EDIT=1: được sửa test đã khóa", text)

    got, text = hook("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": path(record), "content": "{}"}},
                     {"SDLC_ALLOW_TEST_EDIT": "1"})
    ok(got == "block" and "tests-lock" in text, "ghi tay tests-lock.json: bị chặn, kể cả khi SDLC_ALLOW_TEST_EDIT=1", text)
    got, text = bash(f"echo '{{}}' > {record}")
    ok(got == "block", "ghi tests-lock.json qua Bash: bị chặn", text)
    got, text = bash(f"cat {record}")
    ok(got == "allow", "đọc tests-lock.json: được phép", text)
    got, text = bash(f".sdlc/bin/sdlc_trace.py tests-verify {F}")
    ok(got == "allow", "tests-verify là lệnh đọc: không cần hỏi", text)

    lock_cmd = f".sdlc/bin/sdlc_trace.py tests-lock {F} --by Lan {' '.join(files)}"
    got, text = bash(lock_cmd)
    ok(got == "ask" and "2 test files" in text and "2 AC" in text and F in text,
       "tests-lock ở chế độ default: hỏi người, nêu số file và số AC", text)
    for mode in ("bypassPermissions", "dontAsk"):
        got, text = bash(lock_cmd, mode)
        ok(got == "block", f"tests-lock ở chế độ {mode}: chặn", text)
    got, text = bash(lock_cmd + " && echo ok")
    ok(got == "block", "tests-lock nối thêm lệnh: chặn", text)

    write("tests/test_filter.py", "def test_filter():\n    \"\"\"AC2\"\"\"\n    pass\n")
    code, out = trace("tests-verify", F)
    ok(code == 1 and "tests/test_filter.py" in out, "tests-verify sau khi một file đổi: exit 1, nêu file", out)

    code, out = trace("unlock", F, "--by", "Lan", "--reason", "CR-1")
    ok(code == 0 and not os.path.exists(path(record)), "unlock xóa bản ghi khóa test", out)
    got, text = edit("tests/test_export.py")
    ok(got == "allow", "sau unlock: test được sửa lại", text)

    write(record, json.dumps({"files": {"tests/test_export.py": "x"}}))
    code, out = trace("lock", F, "--by", "Lan")
    ok(code == 0 and not os.path.exists(path(record)), "lock xóa bản ghi khóa test cũ", out)

    G = "drifty"
    feature(G)
    code, out = trace("lock", G, "--by", "Lan")
    ok(code == 0, "chốt spec thứ hai", out)
    write(f"docs/{G}/srs/{G}-spec.md", "# SRS\nFR-01 Export, đã đổi\n")
    code, out = trace("tests-lock", G, "--by", "Lan", *files)
    ok(code == 1 and "DRIFT" in out and not os.path.exists(path(f"intent/{G}/tests-lock.json")),
       "tests-lock khi spec DRIFT: bị từ chối", out)

    sh(["git", "checkout", "-q", "main"], repo, env)
    sh(["git", "checkout", "-qb", "fix/y"], repo, env)
    write("src/a.py", "x = 2\n")
    sh(["git", "add", "-A"], repo, env)
    sh(["git", "commit", "-qm", "fix"], repo, env)
    got, text = edit("tests/test_other.py")
    ok(got == "block" and "Bug-fix branch" in text, "nhánh fix/*: test đã commit vẫn bị khóa như cũ", text)
    write("tests/test_new.py", "def test_new():\n    assert 1\n")
    got, text = edit("tests/test_new.py")
    ok(got == "allow", "nhánh fix/*: test mới chưa commit vẫn được sửa", text)

print(f"\n{'OK' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
