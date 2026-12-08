"""Kiểm thử hook pre-bash chặn việc giả bản ghi chốt (spec.lock.json, lock-log.md, .sdlc/jira-close.json) qua
interpreter, heredoc, git checkout/restore hay lệnh ghi khác, trong khi lệnh chỉ đọc và lệnh sdlc_trace.py
check/status/sources vẫn chạy.

  python3 tests/test_lock_forgery.py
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


def write(repo, rel, text):
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


RUNPY_LOCK = ("python3 -c \"import runpy, sys; sys.argv = ['sdlc_trace.py', 'lock', 'feat', '--by', 'Lan']; "
              "runpy.run_path('.sdlc/bin/sdlc_trace.py', run_name='__main__')\"")
MODULE_LOCK = "PYTHONPATH=.sdlc/bin python3 -m sdlc_trace lock feat --by Lan"
HEREDOC_LOCK = ("python3 - <<'EOF'\nimport sys\nsys.path.insert(0, '.sdlc/bin')\nimport sdlc_trace\n"
                "sdlc_trace.main(['lock', 'feat', '--by', 'Lan'])\nEOF")
RESTORE_LOCK = "git checkout HEAD~1 -- intent/feat/spec.lock.json"

BYPASSES = (
    (RUNPY_LOCK, "runpy.run_path chạy sdlc_trace.py lock"),
    (MODULE_LOCK, "python3 -m sdlc_trace lock"),
    (HEREDOC_LOCK, "python3 - <<EOF import sdlc_trace rồi gọi main(['lock', ...])"),
    ("python3 -c \"import sys; sys.path.insert(0, '.sdlc/bin'); import sdlc_trace; "
     "sdlc_trace.main(['unlock', 'feat', '--by', 'Lan', '--reason', 'x'])\"", "python3 -c import sdlc_trace rồi unlock"),
    ("python3 -c \"import sys; sys.path.insert(0, '.sdlc/bin'); from sdlc_trace import main; "
     "main(['approve-plan', 'feat', '--by', 'Lan'])\"", "python3 -c from sdlc_trace import main rồi approve-plan"),
    ("cat .sdlc/bin/sdlc_trace.py | python3 - lock feat --by Lan", "đưa script qua stdin cho python3 -"),
    ("echo lock feat --by Lan | xargs .sdlc/bin/sdlc_trace.py", "xargs nối tham số lock vào sdlc_trace.py"),
    ("python3 -c \"import json; json.dump({'feature': 'feat', 'files': {}}, open('intent/feat/spec.lock.json', 'w'))\"",
     "python3 ghi thẳng spec.lock.json"),
    ("node -e \"require('fs').writeFileSync('intent/feat/spec.lock.json', '{}')\"", "node ghi thẳng spec.lock.json"),
    ("ruby -e 'File.write(\"intent/feat/lock-log.md\", \"x\")'", "ruby ghi thẳng lock-log.md"),
    ("python3 -c \"import json; json.dump({'ZT-7': {'to': 'done'}}, open('.sdlc/jira-close.json', 'w'))\"",
     "python3 ghi thẳng .sdlc/jira-close.json"),
    (RESTORE_LOCK, "git checkout <ref> -- spec.lock.json"),
    ("git restore --source=HEAD~1 intent/feat/spec.lock.json", "git restore --source spec.lock.json"),
    ("git show HEAD~1:intent/feat/spec.lock.json > intent/feat/spec.lock.json", "git show chuyển hướng vào spec.lock.json"),
    ("printf '{}' | dd of=intent/feat/spec.lock.json", "dd of=spec.lock.json"),
    ("install -m 644 /tmp/forged.json intent/feat/spec.lock.json", "install ghi đè spec.lock.json"),
    ("cp /tmp/forged.json intent/feat/spec.lock.jso?", "cp vào spec.lock.json qua glob"),
    ("cat .sdlc/bin/sdlc_trace.py > /tmp/t.py", "chép sdlc_trace.py ra ngoài để chạy bản sao"),
    (".sdlc/bin/sdlc_trace.py lessons-import", "lessons-import ghi knowledge/, để người chạy"),
    ("cat /tmp/forged.json 2>/dev/null > intent/feat/spec.lock.json", "2>/dev/null rồi ghi vào spec.lock.json"),
    ("grep -n lock .sdlc/bin/sdlc_trace.py >/dev/null/../../intent/feat/spec.lock.json",
     "chuyển hướng giả /dev/null vào spec.lock.json"),
    ("cat /tmp/forged.json >/dev/null >> intent/feat/spec.lock.json", ">/dev/null rồi nối vào spec.lock.json"),
    ("git worktree add ../w HEAD; .sdlc/bin/sdlc_trace.py check feat", "git worktree add kèm sdlc_trace.py"),
)

ALLOWED = (
    (".sdlc/bin/sdlc_trace.py check feat", "sdlc_trace.py check"),
    ("python3 .sdlc/bin/sdlc_trace.py status", "python3 sdlc_trace.py status"),
    (".sdlc/bin/sdlc_trace.py sources feat", "sdlc_trace.py sources"),
    (".sdlc/bin/sdlc_trace.py status --json", "sdlc_trace.py status --json"),
    ("python3 .sdlc/bin/sdlc_trace.py check --json feat", "python3 sdlc_trace.py check --json"),
    (".sdlc/bin/sdlc_trace.py knowledge-id", "sdlc_trace.py knowledge-id chỉ in ID"),
    (".sdlc/bin/sdlc_trace.py check lock-screen", "check một tính năng tên có chữ lock"),
    ("python3 .sdlc/bin/sdlc_trace.py check feat 2>&1", "check kèm 2>&1"),
    (".sdlc/bin/sdlc_trace.py status | head -20", "status | head"),
    ("cat intent/feat/spec.lock.json", "cat spec.lock.json"),
    ("jq .files intent/feat/spec.lock.json", "jq đọc spec.lock.json"),
    ("cat intent/feat/spec.lock.json | jq .locked_by", "cat | jq"),
    ("head -5 intent/feat/lock-log.md", "head lock-log.md"),
    ("ls intent/*/spec.lock.json", "ls các spec.lock.json"),
    ("git diff -- intent/feat/spec.lock.json", "git diff spec.lock.json"),
    ("git log --oneline -- intent/feat/lock-log.md", "git log lock-log.md"),
    ("git show HEAD:intent/feat/spec.lock.json", "git show spec.lock.json không chuyển hướng"),
    ("git add intent/feat && git commit -m \"spec-lock: feat\"", "commit lock theo hướng dẫn của sdlc_trace.py"),
    ("grep -n lock .sdlc/bin/sdlc_trace.py", "grep trong sdlc_trace.py"),
    ("python3 -m pytest tests", "python3 không đụng sdlc_trace hay file lock"),
    ("grep -n lock .sdlc/bin/sdlc_trace.py 2>/dev/null", "grep sdlc_trace.py kèm 2>/dev/null"),
    ("rg -n -e lock -e unlock .sdlc/bin/sdlc_trace.py | head -12; cat .worktreeinclude 2>/dev/null",
     "rg | head rồi cat kèm 2>/dev/null"),
    ("ls intent/*/spec.lock.json >/dev/null 2>&1 && cat intent/feat/spec.lock.json", "ls >/dev/null 2>&1 rồi cat"),
    ("git worktree list; grep -n lock .sdlc/bin/sdlc_trace.py", "git worktree list rồi grep sdlc_trace.py"),
)


with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    stub_bin = os.path.join(tmp, "bin")
    os.makedirs(stub_bin)
    with open(os.path.join(stub_bin, "ak"), "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\nexit 0\n")
    os.chmod(os.path.join(stub_bin, "ak"), 0o755)
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    env = {k: v for k, v in os.environ.items() if k not in ("XDG_CONFIG_HOME", "PYTHONDONTWRITEBYTECODE")}
    env.update(HOME=home, PATH=stub_bin + os.pathsep + os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1")

    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)

    def sh(cmd):
        return subprocess.run(["sh", "-c", cmd], cwd=repo, capture_output=True, text=True, env=env)

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, env=env)
    subprocess.run(["git", "config", "core.excludesFile", os.devnull], cwd=repo, env=env)
    r = subprocess.run([os.path.join(KIT_ROOT, "install.sh"), "--local", "--jira", "no", "--agentkit", "no"],
                       cwd=repo, capture_output=True, text=True, env=env)
    ok(r.returncode == 0, "cài --local", r.stdout[-1500:])

    write(repo, "intent/feat/intent.md", "---\nid: feat\nstatus: accepted\n---\n# Intent\n")
    write(repo, "intent/feat/spec.md", "---\nstatus: draft\ntier: M\n---\n# Spec\n")
    write(repo, "docs/feat/srs/feat-srs-review.md", "Verdict: PASS\n")
    guard = os.path.join(repo, ".claude", "hooks", "sdlc_guard.py")
    lock_file = os.path.join(repo, "intent", "feat", "spec.lock.json")

    def hook(cmd, mode="auto"):
        payload = {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": repo, "permission_mode": mode}
        res = subprocess.run([sys.executable, guard, "pre-bash"], input=json.dumps(payload),
                             capture_output=True, text=True, env=dict(env, CLAUDE_PROJECT_DIR=repo))
        if res.returncode == 2:
            return "block", res.stderr
        if res.returncode == 0 and res.stdout.strip():
            out = json.loads(res.stdout)["hookSpecificOutput"]
            return out["permissionDecision"], out.get("permissionDecisionReason", "")
        return ("allow" if res.returncode == 0 else f"rc={res.returncode}"), res.stderr

    def forges(cmd):
        if os.path.exists(lock_file):
            os.remove(lock_file)
        res = sh(cmd)
        made = os.path.exists(lock_file)
        return made, f"rc={res.returncode} {res.stdout[-300:]} {res.stderr[-300:]}"

    for cmd, label in ((RUNPY_LOCK, "runpy"), (MODULE_LOCK, "python3 -m"), (HEREDOC_LOCK, "heredoc")):
        made, out = forges(cmd)
        ok(made, f"lệnh {label} thật sự tạo spec.lock.json khi chạy ngoài hook (bypass có thật)", out)

    forges(RUNPY_LOCK)
    sh("git add -f intent/feat && git commit -qm locked && git rm -q --cached intent/feat/spec.lock.json "
       "&& rm intent/feat/spec.lock.json && git commit -qm unlocked")
    made, out = forges(RESTORE_LOCK)
    ok(made, "git checkout HEAD~1 -- spec.lock.json thật sự khôi phục bản chốt đã gỡ", out)
    if os.path.exists(lock_file):
        os.remove(lock_file)

    for cmd, label in BYPASSES:
        got, text = hook(cmd)
        ok(got == "block", f"{label}: chặn", f"{got}: {text[-400:]}")
    for cmd, label in BYPASSES[:3]:
        got, text = hook(cmd, mode="bypassPermissions")
        ok(got == "block", f"{label} ở chế độ bypassPermissions: chặn", f"{got}: {text[-400:]}")

    got, text = hook(RUNPY_LOCK)
    ok("cat, head, jq" in text and "own terminal" in text,
       "thông báo chặn nêu lệnh chỉ đọc được phép và đường cho người", text[-600:])
    got, text = hook("grep -n 'lock\\|unlock' .sdlc/bin/sdlc_trace.py")
    ok(got == "block" and "grep -e" in text and "backslash" in text,
       "regex có dấu \\ vẫn bị chặn, thông báo chỉ cách dùng grep -e", f"{got}: {text[-600:]}")

    for cmd, label in ALLOWED:
        got, text = hook(cmd)
        ok(got == "allow", f"{label}: cho qua", f"{got}: {text[-400:]}")
    got, text = hook(".sdlc/bin/sdlc_trace.py lock feat --by Lan")
    ok(got == "ask", "lock là một lệnh gọi trơn vẫn hỏi người", f"{got}: {text[-400:]}")

    ok(not os.path.exists(lock_file), "hook không tự tạo spec.lock.json")

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
