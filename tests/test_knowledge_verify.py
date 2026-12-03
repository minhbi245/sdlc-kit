"""Kiểm thử vòng học: knowledge-verify kích hoạt bài học khi check fail trước và pass sau, checks chạy lại
mọi check của bài học active, hook chặn Claude tự đặt status: active.

  python3 tests/test_knowledge_verify.py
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


def write(repo, rel, text, mode=None):
    path = os.path.join(repo, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    if mode:
        os.chmod(path, mode)


def read(repo, rel):
    with open(os.path.join(repo, rel), encoding="utf-8") as fh:
        return fh.read()


def fm(text, key):
    for line in text.split("\n---", 1)[0].splitlines():
        if line.startswith(key + ":"):
            return line.split(":", 1)[1].split("#")[0].strip().strip('"')
    return None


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
    env.update(HOME=home, PATH=stub_bin + os.pathsep + os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1",
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")

    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)

    def git(*args):
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=env).stdout.strip()

    git("init", "-q", "-b", "main")
    git("config", "core.excludesFile", os.devnull)
    r = subprocess.run([os.path.join(KIT_ROOT, "install.sh"), "--local", "--jira", "no", "--agentkit", "no"],
                       cwd=repo, capture_output=True, text=True, env=env)
    ok(r.returncode == 0, "cài --local", r.stdout[-1500:])
    tpl = read(repo, "knowledge/_template.md")
    ok(all(fm(tpl, k) == "" for k in ("verified_before", "verified_after", "verified_at")),
       "template có verified_before, verified_after, verified_at")

    write(repo, "src/calc.py", "def add(a, b):\n    return a - b\n")
    git("add", "src")
    git("commit", "-qm", "init")
    write(repo, "tests/test_calc.py",
          "import sys\nsys.path.insert(0, 'src')\nfrom calc import add\nsys.exit(0 if add(2, 3) == 5 else 1)\n")
    git("add", "tests")
    git("commit", "-qm", "test: reproduce add bug")
    before = git("rev-parse", "HEAD")
    write(repo, "src/calc.py", "def add(a, b):\n    return a + b\n")
    git("add", "src")
    git("commit", "-qm", "fix: add")
    after = git("rev-parse", "HEAD")

    write(repo, "evals/tasks/add/check.sh", "#!/bin/sh\npython3 -B tests/test_calc.py\n", 0o755)
    write(repo, "evals/tasks/always/check.sh", "#!/bin/sh\nexit 0\n", 0o755)
    write(repo, "evals/tasks/slow/check.sh", "#!/bin/sh\nsleep 7.317 &\nwait\n", 0o755)
    write(repo, "evals/tasks/broken/check.sh", "#!/bin/sh\nexit 3\n", 0o755)

    def record(name, rid, check_ref, check_type="deterministic", status="proposed"):
        text = tpl.replace("id: K-   ", f"id: {rid}", 1)
        text = text.replace("status: proposed ", f"status: {status} ", 1)
        text = text.replace("check_type: none ", f"check_type: {check_type} ", 1)
        text = text.replace('check_ref: ""   ', f"check_ref: {check_ref}", 1)
        write(repo, f"knowledge/{name}.md", text.replace("## problem\n", "## problem\n\nadd trừ thay vì cộng\n", 1))
        return f"knowledge/{name}.md"

    trace = os.path.join(repo, ".sdlc", "bin", "sdlc_trace.py")
    guard = os.path.join(repo, ".claude", "hooks", "sdlc_guard.py")

    def run_trace(*args):
        return subprocess.run([sys.executable, trace, *args], cwd=repo, capture_output=True, text=True, env=env)

    def hook(mode, tool, ti):
        payload = {"tool_name": tool, "tool_input": ti, "cwd": repo, "permission_mode": "default"}
        res = subprocess.run([sys.executable, guard, mode], input=json.dumps(payload), capture_output=True,
                             text=True, env=dict(env, CLAUDE_PROJECT_DIR=repo))
        if res.returncode == 2:
            return "block", res.stderr
        if res.returncode == 0 and res.stdout.strip():
            out = json.loads(res.stdout)["hookSpecificOutput"]
            return out["permissionDecision"], out.get("permissionDecisionReason", "")
        return ("allow" if res.returncode == 0 else f"rc={res.returncode}"), res.stderr

    def worktrees():
        return len(git("worktree", "list").splitlines())

    r = run_trace("checks")
    ok(r.returncode == 0 and "Không có check" in r.stdout, "checks không có bài học active → exit 0",
       r.stdout + r.stderr)

    rec = record("2026-12-03-add", "K-ADD", "evals/tasks/add/")
    original = read(repo, rec)
    r = run_trace("knowledge-verify", "K-ADD", "--before", after, "--after", before)
    ok(r.returncode == 1 and read(repo, rec) == original, "đảo before/after → từ chối, bản ghi giữ nguyên",
       r.stdout + r.stderr)
    r = run_trace("knowledge-verify", "K-ADD", "--before", before, "--after", before)
    ok(r.returncode == 1 and "cùng một commit" in r.stdout, "before trùng after → từ chối", r.stdout)
    r = run_trace("knowledge-verify", "K-ADD", "--before", "khong-co", "--after", after)
    ok(r.returncode == 1 and "không phải commit" in r.stdout, "commit không tồn tại → từ chối", r.stdout)
    r = run_trace("knowledge-verify", "K-NONE", "--before", before, "--after", after)
    ok(r.returncode == 1 and "Không có bản ghi" in r.stdout, "id không có → từ chối", r.stdout)

    r = run_trace("knowledge-verify", "K-ADD", "--before", before, "--after", after)
    text = read(repo, rec)
    ok(r.returncode == 0 and fm(text, "status") == "active", "fail trước, pass sau → active", r.stdout + r.stderr)
    ok(fm(text, "verified_before") == before and fm(text, "verified_after") == after and fm(text, "verified_at"),
       "ghi verified_before, verified_after, verified_at", text.split("\n---", 1)[0])
    evidence = text.split("## evidence_note", 1)[-1]
    ok("evals/tasks/add/check.sh fail ở " + before[:12] in evidence, "nối dòng bằng chứng vào evidence_note", evidence)
    ok("add trừ thay vì cộng" in text and "## example_before" in text, "giữ nội dung khác của bản ghi")
    ok(worktrees() == 1, "không còn worktree tạm sau lệnh", git("worktree", "list"))

    always = record("2026-12-03-always", "K-ALWAYS", "evals/tasks/always/")
    r = run_trace("knowledge-verify", "K-ALWAYS", "--before", before, "--after", after)
    ok(r.returncode == 1 and fm(read(repo, always), "status") == "proposed" and "đã pass" in r.stdout,
       "check luôn pass → từ chối", r.stdout)
    broken = record("2026-12-03-broken", "K-BROKEN", "evals/tasks/broken/")
    r = run_trace("knowledge-verify", "K-BROKEN", "--before", before, "--after", after)
    ok(r.returncode == 1 and fm(read(repo, broken), "status") == "proposed" and "còn fail" in r.stdout,
       "check fail cả hai → từ chối", r.stdout)
    review = record("2026-12-03-review", "K-REVIEW", "evals/tasks/add/", check_type="review")
    r = run_trace("knowledge-verify", "K-REVIEW", "--before", before, "--after", after)
    ok(r.returncode == 1 and "deterministic" in r.stdout, "check_type không deterministic → từ chối", r.stdout)
    record("2026-12-03-missing", "K-MISSING", "evals/tasks/khong-co/")
    r = run_trace("knowledge-verify", "K-MISSING", "--before", before, "--after", after)
    ok(r.returncode == 1 and "evals/tasks/khong-co/check.sh" in r.stdout, "check_ref không có file → từ chối",
       r.stdout)
    record("2026-12-03-elsewhere", "K-ELSEWHERE", "scripts/check.sh")
    write(repo, "scripts/check.sh", "#!/bin/sh\npython3 -B tests/test_calc.py\n", 0o755)
    r = run_trace("knowledge-verify", "K-ELSEWHERE", "--before", before, "--after", after)
    ok(r.returncode == 1 and "evals/tasks/<slug>/check.sh" in r.stdout, "check_ref ngoài evals/tasks/ → từ chối", r.stdout)
    record("2026-12-03-escape", "K-ESCAPE", "../outside/")
    r = run_trace("knowledge-verify", "K-ESCAPE", "--before", before, "--after", after)
    ok(r.returncode == 1, "check_ref ra ngoài repo → từ chối", r.stdout)

    cfg_path = os.path.join(repo, ".sdlc", "config.json")
    cfg = json.loads(read(repo, ".sdlc/config.json"))
    ok((cfg.get("autopilot") or {}).get("check_timeout_sec") == 600, "config có autopilot.check_timeout_sec")
    cfg["autopilot"]["check_timeout_sec"] = 1
    write(repo, ".sdlc/config.json", json.dumps(cfg))
    slow = record("2026-12-03-slow", "K-SLOW", "evals/tasks/slow/check.sh")
    r = run_trace("knowledge-verify", "K-SLOW", "--before", before, "--after", after)
    ok(r.returncode == 1 and fm(read(repo, slow), "status") == "proposed" and "quá 1s" in r.stdout,
       "check quá thời gian → từ chối", r.stdout)
    ok(worktrees() == 1, "từ chối cũng không để lại worktree", git("worktree", "list"))
    left = subprocess.run(["pgrep", "-f", "sleep 7.317"], capture_output=True, text=True).stdout.split()
    ok(not left, "quá thời gian: tiến trình con của check.sh bị dừng", left)
    cfg["autopilot"]["check_timeout_sec"] = 600
    write(repo, ".sdlc/config.json", json.dumps(cfg))

    r = run_trace("checks")
    ok(r.returncode == 0 and "[ok] K-ADD" in r.stdout, "checks: check của bài học active pass → exit 0", r.stdout)
    record("2026-12-03-human", "K-HUMAN", "evals/tasks/broken/", status="active")
    r = run_trace("checks")
    ok(r.returncode == 1 and "[FAIL] K-HUMAN" in r.stdout, "checks: một check fail → exit 1 và nêu id", r.stdout)
    r = run_trace("checks", "--json")
    data = json.loads(r.stdout or "{}")
    ok(r.returncode == 1 and data.get("failed") == 1 and {c["id"] for c in data.get("checks", [])} == {"K-ADD", "K-HUMAN"},
       "checks --json chỉ gồm bài học active, đếm số fail", r.stdout)

    r = subprocess.run([os.path.join(KIT_ROOT, "doctor.sh")], cwd=repo, capture_output=True, text=True, env=env)
    ok("7 proposed, 1 active có bằng chứng" in r.stdout and "1 active do người kích hoạt" in r.stdout,
       "doctor đếm bài học proposed, active có và không có bằng chứng",
       (r.stdout + r.stderr)[-3000:])

    path = os.path.join(repo, always)
    edit = lambda old, new, p=path: hook("pre-edit", "Edit", {"file_path": p, "old_string": old, "new_string": new})
    ok(edit("status: proposed", "status: active")[0] == "block", "hook: Edit đặt status: active → chặn")
    ok(edit("scope: repo ", "scope: repo\nstatus: active\nx: ")[0] == "block", "hook: chèn status active trước status cũ → chặn")
    ok(edit("supersedes: ", "status: active\nsupersedes: ")[0] == "block", "hook: chèn status active sau status cũ → chặn")
    ok(edit("## problem\n", "## problem\n\nthêm mô tả\n")[0] == "allow", "hook: Edit mục problem của bản ghi proposed → cho")
    ok(edit('verified_after: ""', f"verified_after: {after}")[0] == "block", "hook: Edit điền verified_after → chặn")
    ok(hook("pre-edit", "MultiEdit", {"file_path": path, "edits": [
        {"old_string": "## problem\n", "new_string": "## problem\nx\n"},
        {"old_string": "status: proposed", "new_string": "status: active"}]})[0] == "block",
       "hook: MultiEdit có bước đặt active → chặn")
    new_path = os.path.join(repo, "knowledge", "2026-12-03-new.md")
    ok(hook("pre-edit", "Write", {"file_path": new_path, "content": tpl.replace("status: proposed", "status: active")})[0]
       == "block", "hook: Write bản ghi mới với status: active → chặn")
    res = hook("pre-edit", "Write", {"file_path": new_path, "content": tpl})
    ok(res[0] == "allow", "hook: Write bản ghi mới proposed → cho", res)
    active_path = os.path.join(repo, rec)
    ok(edit(f"verified_before: {before}", "verified_before: abc", active_path)[0] == "block",
       "hook: Edit sửa verified_before của bản ghi active → chặn")
    ok(edit("status: active", "status: retired", active_path)[0] == "allow",
       "hook: Edit chuyển bản ghi active sang retired → cho")
    ok(edit("add trừ thay vì cộng", "add trừ thay vì cộng (đã sửa)", active_path)[0] == "allow",
       "hook: Edit nội dung bản ghi active, không đổi status → cho")
    ok(hook("pre-edit", "Edit", {"file_path": os.path.join(repo, "src", "calc.py"), "old_string": "a + b",
                                  "new_string": "status: active"})[0] == "allow",
       "hook: file ngoài knowledge/ không bị luật này chặn")

    bash = lambda cmd: hook("pre-bash", "Bash", {"command": cmd})[0]
    ok(bash(f"sed -i '' 's/status: proposed/status: active/' {always}") == "block", "hook: sed -i đặt active → chặn")
    ok(bash(f"python3 -c \"open('{always}','a').write('verified_after: x')\" knowledge/") == "block",
       "hook: python -c ghi verified_ vào knowledge/ → chặn")
    ok(bash("grep -l 'status: active' knowledge/*.md") == "allow", "hook: grep tìm bài học active → cho")
    ok(bash(f"perl -pi -e 's/proposed/active/' {always}") == "block", "hook: perl -pi đặt active → chặn")
    ok(bash(f"sed --in-place 's/proposed/active/' {always}") == "block", "hook: sed --in-place → chặn")
    ok(bash(f"python3 -I -c \"open('{always}','a').write('active')\"") == "block", "hook: python3 -I -c → chặn")
    ok(bash(f"cp /tmp/staged.md {always}") == "block", "hook: cp file ngoài đè bản ghi → chặn")
    ok(bash(f"cat /tmp/staged.md > {always}") == "block", "hook: chuyển hướng vào knowledge/ → chặn")
    ok(bash(f"git checkout other -- {always}") == "block", "hook: git checkout bản ghi → chặn")
    ok(bash("cp knowledge/_template.md knowledge/2026-12-03-new.md") == "allow", "hook: chép template trong knowledge/ → cho")
    ok(bash("rm -f build.log && rg 'status: active' knowledge/") == "allow", "hook: lệnh khác không đụng knowledge/ → cho")
    ok(bash(f".sdlc/bin/sdlc_trace.py knowledge-verify K-ADD --before {before} --after {after}") == "allow",
       "hook: Claude chạy knowledge-verify như lời gọi đơn")

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
