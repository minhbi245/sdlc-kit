"""Kiểm thử .sdlc/python: hook gọi thẳng interpreter đã ghi, quay về python3 khi file thiếu hoặc hỏng.

  python3 tests/test_python_path.py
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


with tempfile.TemporaryDirectory() as tmp:
    stub_bin = os.path.join(tmp, "bin")
    os.makedirs(stub_bin)
    with open(os.path.join(stub_bin, "ak"), "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\nexit 0\n")
    os.chmod(os.path.join(stub_bin, "ak"), 0o755)
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    env = {k: v for k, v in os.environ.items() if k != "XDG_CONFIG_HOME"}
    env.update(HOME=home, PATH=stub_bin + os.pathsep + os.environ["PATH"])
    real_python = subprocess.run(["python3", "-c", "import sys; print(sys.executable)"],
                                 capture_output=True, text=True, env=env).stdout.strip()

    def new_repo(name):
        repo = os.path.join(tmp, name)
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, env=env)
        subprocess.run(["git", "config", "core.excludesFile", os.devnull], cwd=repo, env=env)
        return repo

    def kit(cmd, repo, *args):
        return subprocess.run([os.path.join(KIT_ROOT, cmd), *args], cwd=repo, capture_output=True, text=True, env=env)

    def recorded(repo):
        try:
            return open(os.path.join(repo, ".sdlc/python"), encoding="utf-8").read().strip()
        except OSError:
            return None

    def record(repo, value):
        with open(os.path.join(repo, ".sdlc/python"), "w", encoding="utf-8") as fh:
            fh.write(value + "\n")

    def hook_commands(repo, rel):
        data = json.load(open(os.path.join(repo, rel), encoding="utf-8"))
        return {h["command"].split()[-1]: h["command"]
                for groups in data["hooks"].values() for g in groups for h in g["hooks"]
                if "sdlc_guard.py" in h["command"]}

    def run_hook(repo, command):
        payload = {"tool_name": "Write", "cwd": repo,
                   "tool_input": {"file_path": os.path.join(repo, ".sdlc/config.json"), "content": "{}"}}
        return subprocess.run(["sh", "-c", command], input=json.dumps(payload), capture_output=True, text=True,
                              env=dict(env, CLAUDE_PROJECT_DIR=repo))

    repo = new_repo("local")
    r = kit("install.sh", repo, "--local", "--jira", "no", "--agentkit", "no")
    ok(r.returncode == 0, "cài --local", r.stdout[-1500:])
    ok(recorded(repo) == real_python, f".sdlc/python ghi interpreter thật ({real_python})", recorded(repo))
    commands = hook_commands(repo, ".claude/settings.local.json")
    ok(set(commands) == {"pre-edit", "pre-bash", "pre-skill", "pre-mcp", "post-edit", "prompt"},
       "đủ 6 hook trong settings.local.json", commands)
    ok(all(".sdlc/python" in c for c in commands.values()), "mọi lệnh hook đọc .sdlc/python", commands)

    log = os.path.join(tmp, "used.log")
    wrapper = os.path.join(tmp, "py-wrapper")
    with open(wrapper, "w", encoding="utf-8") as fh:
        fh.write(f'#!/bin/sh\necho used >> "{log}"\nexec "{real_python}" "$@"\n')
    os.chmod(wrapper, 0o755)
    pre_edit = commands["pre-edit"]

    record(repo, wrapper)
    res = run_hook(repo, pre_edit)
    ok(res.returncode == 2 and os.path.exists(log), "đường dẫn hợp lệ: gọi đúng interpreter đã ghi, vẫn chặn",
       f"rc={res.returncode} log={os.path.exists(log)} {res.stderr[-300:]}")

    for label, value in (("đường dẫn không còn", "/nonexistent/python3"), ("đường dẫn là thư mục", tmp),
                         ("file rỗng", "")):
        os.remove(log) if os.path.exists(log) else None
        record(repo, value)
        res = run_hook(repo, pre_edit)
        ok(res.returncode == 2 and not os.path.exists(log), f"{label}: quay về python3, vẫn chặn",
           f"rc={res.returncode} {res.stderr[-300:]}")
    os.remove(os.path.join(repo, ".sdlc/python"))
    res = run_hook(repo, pre_edit)
    ok(res.returncode == 2, "không có .sdlc/python: quay về python3, vẫn chặn", f"rc={res.returncode} {res.stderr[-300:]}")

    record(repo, wrapper)
    r = kit("install.sh", repo, "--jira", "no", "--agentkit", "no")
    ok(r.returncode == 0 and recorded(repo) == wrapper, "cài lại giữ đường dẫn còn chạy được", recorded(repo))
    r = kit("doctor.sh", repo)
    ok(f"Hook gọi thẳng {wrapper}" in r.stdout, "doctor báo interpreter đang dùng", r.stdout[-800:])

    record(repo, "/nonexistent/python3")
    r = kit("doctor.sh", repo)
    ok(".sdlc/python trỏ tới /nonexistent/python3" in r.stdout, "doctor cảnh báo đường dẫn hỏng", r.stdout[-800:])
    r = kit("install.sh", repo, "--jira", "no", "--agentkit", "no")
    ok(r.returncode == 0 and recorded(repo) == real_python, "cài lại thay đường dẫn hỏng", recorded(repo))

    r = kit("uninstall.sh", repo)
    ok(r.returncode == 0 and recorded(repo) is None, "gỡ cài đặt xóa .sdlc/python", r.stdout[-800:])

    shared = new_repo("shared")
    r = kit("install.sh", shared, "--shared", "--jira", "no", "--agentkit", "no")
    ok(r.returncode == 0 and recorded(shared) == real_python, "cài --shared ghi .sdlc/python", r.stdout[-1500:])
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=shared,
                            capture_output=True, text=True, env=env).stdout
    ok(".sdlc/python" not in status, "--shared: .sdlc/python không vào git", status)
    commands = hook_commands(shared, ".claude/settings.json")
    ok(all(real_python not in c for c in commands.values()),
       "--shared: settings.json không chứa đường dẫn riêng của máy", commands)
    res = run_hook(shared, commands["pre-edit"])
    ok(res.returncode == 2, "--shared: hook chạy và chặn", f"rc={res.returncode} {res.stderr[-300:]}")

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
