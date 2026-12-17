"""Kiểm thử chế độ cài --local: file của kit chỉ nằm trên máy, không vào git, không sửa file đã được git theo dõi.

  python3 tests/test_local.py
"""
import json
import os
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(KIT_ROOT, "install.sh")
UNINSTALL = os.path.join(KIT_ROOT, "uninstall.sh")
DOCTOR = os.path.join(KIT_ROOT, "doctor.sh")
sys.dont_write_bytecode = True
fails = 0


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def run(cmd, cwd, env):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)


def commit(repo, msg):
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg)


def new_repo(base, name, files):
    repo = os.path.join(base, name)
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "core.excludesFile", os.devnull)
    for rel, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(repo, rel)) or repo, exist_ok=True)
        with open(os.path.join(repo, rel), "w", encoding="utf-8") as fh:
            fh.write(text)
    commit(repo, "init")
    return repo


def ignored(repo, rel):
    return git(repo, "check-ignore", "-q", "--no-index", rel).returncode == 0


def untracked(repo):
    out = git(repo, "status", "--porcelain", "--untracked-files=all").stdout
    return [line[3:] for line in out.splitlines()]


def read(repo, rel):
    path = os.path.join(repo, rel)
    return open(path, encoding="utf-8").read() if os.path.exists(path) else None


def has_sdlc_hooks(repo, rel):
    text = read(repo, rel)
    return bool(text) and "sdlc_guard.py" in text


def guard(repo, mode, payload):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=repo)
    r = subprocess.run([sys.executable, os.path.join(repo, ".claude/hooks/sdlc_guard.py"), mode],
                       input=json.dumps(dict(payload, cwd=repo)), capture_output=True, text=True, env=env)
    return r.returncode


with tempfile.TemporaryDirectory() as tmp:
    stub_bin = os.path.join(tmp, "bin")
    os.makedirs(stub_bin)
    with open(os.path.join(stub_bin, "ak"), "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\nexit 0\n")
    os.chmod(os.path.join(stub_bin, "ak"), 0o755)
    env = dict(os.environ, PATH=stub_bin + os.pathsep + os.environ["PATH"])

    repo = new_repo(tmp, "personal", {"src/calc.py": "def add(a, b):\n    return a + b\n"})
    with open(os.path.join(repo, ".worktreeinclude"), "w", encoding="utf-8") as fh:
        fh.write(".env\n")
    r = run([INSTALL, "--local"], repo, env)
    ok(r.returncode == 0, "install --local chạy thành công", r.stdout[-2000:] + r.stderr[-2000:])
    ok(untracked(repo) == [], "sau khi cài, git status sạch (mọi file kit bị exclude)", untracked(repo))
    for rel in ("intent/x/spec.md", "knowledge/x.md", "docs/x/srs/x-spec.md", "design/x/a.png", "plans/p/plan.md",
                ".sdlc/config.json", ".claude/hooks/sdlc_guard.py", ".claude/skills/sdlc-flow/SKILL.md",
                ".claude/settings.local.json", "CLAUDE.local.md", "REVIEW.md", "LESSONS.md", "ops/bands.yaml",
                ".worktreeinclude"):
        ok(ignored(repo, rel), f"exclude che {rel}")
    include = (read(repo, ".worktreeinclude") or "").splitlines()
    for line in ("/intent/", "/docs/", "/plans/", "/.sdlc/", "/CLAUDE.local.md", "/.claude/settings.local.json",
                 "/.claude/hooks/sdlc_guard.py", "/.claude/skills/sdlc-flow/SKILL.md"):
        ok(line in include, f".worktreeinclude chép {line} sang worktree", include)
    for line in ("/.claude/worktrees/", "/evals/results/", "/.worktreeinclude"):
        ok(line not in include, f".worktreeinclude không chép {line}", include)
    ok(include[:1] == [".env"], ".worktreeinclude giữ dòng sẵn có của người dùng", include)
    ok(not ignored(repo, "ops/other.yaml"), "exclude không che file khác trong ops/")
    ok(not ignored(repo, "src/new.py"), "exclude không che code của repo")
    ok(not os.path.exists(os.path.join(repo, ".github")), "không cài workflow CI")
    ok(read(repo, ".gitignore") is None, "không tạo hay sửa .gitignore")
    ok(has_sdlc_hooks(repo, ".claude/settings.local.json"), "hook nằm trong .claude/settings.local.json")
    ok(not os.path.exists(os.path.join(repo, ".claude/settings.json")), "không tạo .claude/settings.json")
    ok("sdlc-kit:start" in (read(repo, "CLAUDE.local.md") or ""), "khối luật nằm trong CLAUDE.local.md")
    ok(not os.path.exists(os.path.join(repo, "CLAUDE.md")), "không tạo CLAUDE.md")
    ok(guard(repo, "pre-edit", {"tool_name": "Write", "tool_input": {
        "file_path": ".claude/settings.local.json", "content": "{}"}}) == 2,
       "hook chặn Claude sửa .claude/settings.local.json")
    ok(guard(repo, "pre-bash", {"tool_name": "Bash", "tool_input": {
        "command": "rm .claude/settings.local.json"}}) == 2, "hook chặn lệnh xóa .claude/settings.local.json")
    ok("git add -f" in (read(repo, "CLAUDE.local.md") or ""), "khối luật local cấm git add -f")
    for cmd in ("git add -f intent/x/spec.md", "git add --force docs/", "git -C . add -nf .sdlc/config.json"):
        ok(guard(repo, "pre-bash", {"tool_name": "Bash", "tool_input": {"command": cmd}}) == 2,
           f"hook chặn `{cmd}` ở chế độ local")
    for cmd in ("git add src/calc.py", "git add -A", "git diff --name-only -- foo"):
        ok(guard(repo, "pre-bash", {"tool_name": "Bash", "tool_input": {"command": cmd}}) == 0,
           f"hook cho phép `{cmd}`")
    r = run([DOCTOR], repo, env)
    ok(r.returncode == 0, "doctor ổn ở chế độ local", r.stdout[-2500:])

    r = run([INSTALL], repo, env)
    ok(r.returncode == 0 and "local" in r.stdout, "cài lại không cờ: giữ chế độ local", r.stdout[-1500:])
    ok(untracked(repo) == [] and not os.path.exists(os.path.join(repo, ".github")),
       "cài lại không cờ: vẫn không có CI, git status vẫn sạch", untracked(repo))

    git(repo, "add", "-f", "intent/_template/intent.md")
    r = run([DOCTOR], repo, env)
    ok(r.returncode != 0 and "intent/_template/intent.md" in r.stdout,
       "doctor báo lỗi khi file kit đã được stage", r.stdout[-1500:])
    git(repo, "rm", "-q", "--cached", "intent/_template/intent.md")

    r = run([INSTALL, "--shared"], repo, env)
    ok(r.returncode == 0, "chuyển sang --shared chạy thành công", r.stdout[-1500:])
    ok(not ignored(repo, "intent/x/spec.md"), "--shared gỡ khối exclude")
    ok(read(repo, ".worktreeinclude") == ".env\n", "--shared gỡ khối sdlc-kit khỏi .worktreeinclude, giữ dòng của người dùng",
       read(repo, ".worktreeinclude"))
    ok(has_sdlc_hooks(repo, ".claude/settings.json") and not has_sdlc_hooks(repo, ".claude/settings.local.json"),
       "--shared chuyển hook sang .claude/settings.json")
    ok("sdlc-kit:start" in (read(repo, "CLAUDE.md") or "") and "sdlc-kit:start" not in (read(repo, "CLAUDE.local.md") or ""),
       "--shared chuyển khối luật sang CLAUDE.md")
    ok("git add -f" not in (read(repo, "CLAUDE.md") or ""), "--shared: khối luật không còn dòng của chế độ local")
    ok(guard(repo, "pre-bash", {"tool_name": "Bash", "tool_input": {"command": "git add -f build/x"}}) == 0,
       "--shared: hook không chặn git add -f")

    repo = new_repo(tmp, "company", {
        "src/app.py": "print(1)\n",
        "CLAUDE.md": "# Team rules\n",
        ".claude/settings.json": json.dumps({"permissions": {"allow": ["Bash(make test)"]}}, indent=2) + "\n",
        ".mcp.json": json.dumps({"mcpServers": {"team": {"type": "http", "url": "https://example.invalid/mcp"}}}) + "\n",
        ".agentkit/config.yaml": "paths:\n  plans: team-plans\n",
        ".worktreeinclude": "node_modules/\n",
    })
    os.makedirs(os.path.join(repo, ".claude", "skills", "ak-plan"))
    open(os.path.join(repo, ".claude", "skills", "ak-plan", "SKILL.md"), "w").close()
    commit(repo, "ak")
    r = run([INSTALL, "--local", "--jira", "yes", "--agentkit-docs", "docs/_engineering"], repo, env)
    ok(r.returncode == 0, "repo công ty: install --local chạy thành công", r.stdout[-2000:] + r.stderr[-2000:])
    diff = git(repo, "diff", "--name-only").stdout.split()
    ok(diff == [], "repo công ty: không sửa file đã được git theo dõi", diff)
    ok(untracked(repo) == [], "repo công ty: git status sạch", untracked(repo))
    ok(has_sdlc_hooks(repo, ".claude/settings.local.json"), "repo công ty: hook ở settings.local.json")
    ok(".worktreeinclude đã nằm trong git" in r.stdout, "repo công ty: cảnh báo .worktreeinclude đã commit", r.stdout[-1500:])

    r = run([UNINSTALL], repo, env)
    ok(r.returncode == 0, "uninstall chạy thành công", r.stdout[-1500:])
    ok(not ignored(repo, "intent/x/spec.md"), "uninstall gỡ khối exclude")
    ok(not has_sdlc_hooks(repo, ".claude/settings.local.json"), "uninstall gỡ hook khỏi settings.local.json")
    ok("sdlc-kit:start" not in (read(repo, "CLAUDE.local.md") or ""), "uninstall gỡ khối luật khỏi CLAUDE.local.md")
    ok(git(repo, "diff", "--name-only").stdout.split() == [], "uninstall không sửa file đã được git theo dõi")

    repo = new_repo(tmp, "kept-data", {"src/app.py": "print(1)\n"})
    r = run([INSTALL, "--local"], repo, env)
    ok(r.returncode == 0, "repo có spec: install --local chạy thành công", r.stdout[-2000:] + r.stderr[-2000:])
    os.makedirs(os.path.join(repo, "intent", "demo"))
    with open(os.path.join(repo, "intent", "demo", "spec.md"), "w", encoding="utf-8") as fh:
        fh.write("# spec\n")
    r = run([UNINSTALL], repo, env)
    ok(r.returncode == 0, "repo có spec: uninstall chạy thành công", r.stdout[-1500:])
    ok(os.path.exists(os.path.join(repo, "intent", "demo", "spec.md")), "uninstall giữ spec trong intent/")
    ok(not os.path.exists(os.path.join(repo, ".claude", "hooks", "sdlc_guard.py")), "uninstall xóa hook của kit")
    ok(untracked(repo) == [], "uninstall chế độ local: file còn lại vẫn nằm ngoài git", untracked(repo))
    exclude = read(repo, ".git/info/exclude") or ""
    ok("/intent/" in exclude and "/.claude/hooks/sdlc_guard.py" not in exclude,
       "uninstall chỉ giữ dòng exclude cho file còn lại", exclude)

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
