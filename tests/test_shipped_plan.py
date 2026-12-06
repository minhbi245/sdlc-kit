"""Kiểm thử tính năng đã ship mà thư mục plan đã bị xóa: plan-ref.md trỏ tới đường dẫn không còn, status, check và hook
vẫn chạy được.

  python3 tests/test_shipped_plan.py
"""
import json
import os
import shutil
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
    env = {k: v for k, v in os.environ.items() if k != "XDG_CONFIG_HOME"}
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

    def guard(mode, payload):
        res = subprocess.run([sys.executable, path(".claude/hooks/sdlc_guard.py"), mode],
                             input=json.dumps(dict(payload, cwd=repo)), capture_output=True, text=True,
                             env=dict(env, CLAUDE_PROJECT_DIR=repo))
        return res.returncode, res.stdout + res.stderr

    F = "export-csv"
    plan_dir = "plans/260101-export-csv"
    write(f"intent/{F}/intent.md", read("intent/_template/intent.md").replace("id: feature-slug", f"id: {F}")
          .replace("status: draft ", "status: accepted "))
    write(f"docs/{F}/srs/{F}-spec.md", "# SRS\nFR-01 Export\n")
    write(f"docs/{F}/srs/{F}-srs-review.md", "# SRS review\nVerdict: PASS\n")
    write(f"intent/{F}/spec.md", read("intent/_template/spec.md"))
    write(f"{plan_dir}/plan.md", "# Plan\n")
    write(f"intent/{F}/plan-ref.md", f"{plan_dir}/plan.md\n")
    code, out = trace("lock", F, "--by", "Lan")
    ok(code == 0, "chốt spec hạng M có plan-ref.md", out)
    sh(["git", "add", "-A"], repo, env)
    sh(["git", "commit", "-qm", "ship"], repo, env)

    shutil.rmtree(path("plans"))
    ok(read(f"intent/{F}/plan-ref.md").strip() == f"{plan_dir}/plan.md", "plan-ref.md giữ đường dẫn plan đã xóa")

    for args, label in ((("status",), "status"), (("status", "--json"), "status --json"),
                        (("check", F), f"check {F}"), (("check",), "check mọi tính năng"),
                        (("check", "--json", F), f"check --json {F}")):
        code, out = trace(*args)
        ok(code == 0 and "Traceback" not in out and "DRIFT" not in out, f"{label} sau khi xóa thư mục plan: exit 0", out)
    code, out = trace("status", "--json")
    data = json.loads(out) if code == 0 else {}
    ok(isinstance(data, (dict, list)), "status --json vẫn là JSON hợp lệ", out)

    for payload, label in (
        ({"prompt": "/sdlc-bug ZT-1"}, "/sdlc-bug"),
        ({"prompt": f"/sdlc-bug ZT-1 intent/{F}/spec.md"}, "/sdlc-bug trỏ tới spec của tính năng"),
        ({"prompt": "/sdlc-flow status"}, "/sdlc-flow status"),
    ):
        code, out = guard("prompt", payload)
        ok(code == 0 and "Traceback" not in out, f"hook với `{label}` sau khi xóa thư mục plan: cho qua", out)
    code, out = guard("pre-skill", {"tool_name": "Skill", "tool_input": {"skill": "sdlc-bug", "args": f"ZT-1 {F}"}})
    ok(code == 0 and "Traceback" not in out, "Claude gọi skill sdlc-bug cho tính năng đã ship: cho qua", out)
    code, out = guard("pre-edit", {"tool_name": "Edit", "tool_input": {
        "file_path": path("src/a.py"), "old_string": "x = 1", "new_string": "x = 2"}})
    ok(code == 0 and "Traceback" not in out, "sửa code của tính năng đã ship: cho qua", out)

print(f"\n{'OK' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
