"""Kiểm thử hộp xác nhận cho lock, unlock, approve-plan, allow-close: hỏi người ở chế độ có hộp thoại, chặn ở chế độ khác
và với lệnh ghép, script giả hay interpreter lạ.

  python3 tests/test_human_confirm.py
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
    env.update(HOME=home, PATH=stub_bin + os.pathsep + os.environ["PATH"])

    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, env=env)
    subprocess.run(["git", "config", "core.excludesFile", os.devnull], cwd=repo, env=env)
    r = subprocess.run([os.path.join(KIT_ROOT, "install.sh"), "--local", "--jira", "no", "--agentkit", "no"],
                       cwd=repo, capture_output=True, text=True, env=env)
    ok(r.returncode == 0, "cài --local", r.stdout[-1500:])

    write(repo, "intent/feat/intent.md", "---\nid: feat\nstatus: accepted\n---\n# Intent\n")
    write(repo, "intent/feat/spec.md", "---\nstatus: draft\ntier: M\n---\n# Spec\n")
    write(repo, "intent/feat/plan-ref.md", "plans/260101-feat/plan.md\n")
    write(repo, "plans/260101-feat/plan.md", "# Plan\n")
    write(repo, "docs/feat/srs/feat-srs-review.md", "Verdict: PASS\n")
    guard = os.path.join(repo, ".claude", "hooks", "sdlc_guard.py")
    recorded = open(os.path.join(repo, ".sdlc", "python"), encoding="utf-8").read().strip()

    def hook(cmd, mode="default", cwd=repo, runner=None):
        payload = {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd}
        if mode is not None:
            payload["permission_mode"] = mode
        res = subprocess.run(runner or [sys.executable, guard, "pre-bash"], input=json.dumps(payload),
                             capture_output=True, text=True, env=dict(env, CLAUDE_PROJECT_DIR=repo))
        if res.returncode == 2:
            return "block", res.stderr
        if res.returncode == 0 and res.stdout.strip():
            out = json.loads(res.stdout)["hookSpecificOutput"]
            return out["permissionDecision"], out.get("permissionDecisionReason", "")
        return ("allow" if res.returncode == 0 else f"rc={res.returncode}"), res.stderr

    def expect(cmd, want, label, mode="default", has=(), **kw):
        got, text = hook(cmd, mode, **kw)
        ok(got == want and all(h in text for h in has), label, f"{got}: {text[-500:]}")

    lock = '.sdlc/bin/sdlc_trace.py lock feat --by "Lan (Tech Lead)"'
    expect(lock, "ask", "lock ở chế độ default: hỏi người, nêu tính năng, người chốt, hạng, review, intent, plan",
           has=("Lock the spec of `feat` as Lan (Tech Lead)", "Tier M", "SRS review PASS", "intent status accepted",
                "also approves plan `plans/260101-feat/plan.md`"))
    for mode in ("acceptEdits", "plan", "auto"):
        expect(lock, "ask", f"lock ở chế độ {mode}: hỏi người", mode=mode)
    for mode in ("bypassPermissions", "dontAsk", None):
        expect(lock, "block", f"lock ở chế độ {mode or 'không rõ'}: chặn", mode=mode, has=("own terminal",))

    expect("python3 .sdlc/bin/sdlc_trace.py approve-plan feat --by Lan", "ask", "approve-plan qua python3: hỏi, nêu plan",
           has=("Approve plan `plans/260101-feat/plan.md` for `feat` as Lan",))
    expect(f'python3 {repo}/.sdlc/bin/sdlc_trace.py --root {repo} unlock feat --by Lan --reason "CR-3 thêm XLSX"', "ask",
           "unlock với đường dẫn tuyệt đối và --root đúng repo: hỏi, nêu lý do", has=("reason: CR-3 thêm XLSX",))
    expect(".sdlc/bin/sdlc_trace.py allow-close zt-7 --to done --evidence https://jira/x/comment/1 --by Lan", "ask",
           "allow-close: hỏi, nêu ticket, trạng thái và bằng chứng",
           has=("Jira `ZT-7` to done", "evidence: https://jira/x/comment/1"))
    expect(f"{recorded} .sdlc/bin/sdlc_trace.py lock feat --by Lan", "ask", "interpreter ghi trong .sdlc/python: hỏi")
    expect(".sdlc/bin/sdlc_trace.py lock feat --by Lan --override=hotfix", "ask", "lock --override: hộp thoại nêu override",
           has=("Override: hotfix.",))
    expect(".sdlc/bin/sdlc_trace.py lock other --by Lan", "ask", "tính năng chưa có review: nêu thiếu",
           has=("SRS review missing", "intent status missing"))
    sub = os.path.join(repo, "intent")
    expect("../.sdlc/bin/sdlc_trace.py lock feat --by Lan", "ask", "chạy từ thư mục con với đường dẫn tương đối: hỏi",
           cwd=sub)

    for cmd, label in (
        (lock + " && echo ok", "nối thêm lệnh bằng &&"),
        (lock + "; rm -rf build", "nối thêm lệnh bằng ;"),
        (lock + " | tee out.txt", "pipe"),
        (lock + " > /dev/null", "chuyển hướng output"),
        ('.sdlc/bin/sdlc_trace.py lock feat --by "$USER"', "biến môi trường"),
        (".sdlc/bin/sdlc_trace.py lock feat --by `whoami`", "backtick"),
        (".sdlc/bin/sdlc_trace.py lock feat --by $(whoami)", "$(...)"),
        (lock + "\necho ok", "xuống dòng"),
        ("(.sdlc/bin/sdlc_trace.py lock feat --by Lan)", "subshell"),
        (lock + " &", "chạy nền"),
        ("env X=1 python3 .sdlc/bin/sdlc_trace.py lock feat --by Lan", "tiền tố env"),
        (f"{tmp}/bin/python3 .sdlc/bin/sdlc_trace.py lock feat --by Lan", "interpreter ở đường dẫn lạ"),
        ("bash .sdlc/bin/sdlc_trace.py lock feat --by Lan", "chạy bằng bash"),
        ("python3 -c 'print(1)' .sdlc/bin/sdlc_trace.py lock feat --by Lan", "cờ của python"),
        (f"python3 {tmp}/fake/sdlc_trace.py lock feat --by Lan", "sdlc_trace.py giả ngoài repo"),
        (f"python3 .sdlc/bin/sdlc_trace.py --root {tmp} lock feat --by Lan", "--root trỏ ra ngoài repo"),
        ('.sdlc/bin/sdlc_trace.py lock feat --by "Lan', "dấu nháy không đóng"),
    ):
        expect(cmd, "block", f"{label}: chặn", has=("sdlc_trace.py",))

    expect(".sdlc/bin/sdlc_trace.py check feat", "allow", "lệnh check không cần hỏi")
    expect(".sdlc/bin/sdlc_trace.py status", "allow", "lệnh status không cần hỏi")
    expect("echo x > intent/feat/spec.lock.json", "block", "ghi thẳng spec.lock.json vẫn bị chặn ở chế độ default")
    expect("rm docs/feat/srs/ba/srs-v1.md", "block", "xóa bản chụp SRS của BA vẫn bị chặn")
    expect("cp x .sdlc/bin/sdlc_trace.py && .sdlc/bin/sdlc_trace.py lock feat --by Lan", "block",
           "sửa script rồi lock: bị chặn bởi luật chống sửa guardrail")

    settings = json.load(open(os.path.join(repo, ".claude", "settings.local.json"), encoding="utf-8"))
    pre_bash = next(h["command"] for g in settings["hooks"]["PreToolUse"] for h in g["hooks"]
                    if h["command"].endswith(" pre-bash"))
    expect(lock, "ask", "qua lệnh hook trong settings.local.json: Claude Code nhận được ask", runner=["sh", "-c", pre_bash])
    ok(not os.path.exists(os.path.join(repo, "intent", "feat", "spec.lock.json")), "hook không tự chốt spec")
    bin_dir = os.path.join(repo, ".sdlc", "bin")
    ok(not os.path.exists(os.path.join(bin_dir, "__pycache__")), "hook không để lại bytecode trong .sdlc/bin",
       os.listdir(bin_dir))

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
