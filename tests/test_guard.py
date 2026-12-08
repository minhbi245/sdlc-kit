"""Kiểm thử luật hook sdlc_guard.py trên một repo mẫu đã cài sdlc-kit.

  mkdir -p /tmp/t/repo && cd /tmp/t/repo && git init -b main
  mkdir src tests && echo "def add(a,b): return a-b" > src/calc.py
  echo "def test_add(): assert add(1,2)==3" > tests/test_calc.py
  /path/to/sdlc-kit/install.sh && git add -A && git commit -m init
  python3 /path/to/sdlc-kit/tests/test_guard.py /tmp/t/repo
"""
import json
import os
import shutil
import subprocess
import sys

REPO = os.path.realpath(sys.argv[1])
GUARD = os.path.join(REPO, ".claude", "hooks", "sdlc_guard.py")
fails = 0


def git(*a):
    subprocess.run(["git", "-C", REPO, *a], check=True, capture_output=True)


def run(mode, tool, tool_input, want, label, env_extra=None):
    global fails
    env = dict(os.environ, CLAUDE_PROJECT_DIR=REPO)
    env.pop("SDLC_ALLOW_TEST_EDIT", None)
    env.update(env_extra or {})
    res = subprocess.run([sys.executable, GUARD, mode], input=json.dumps({"tool_name": tool, "tool_input": tool_input}),
                         capture_output=True, text=True, env=env)
    ok = res.returncode == want
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'} exit={res.returncode} want={want} :: {label}")
    if not ok and res.stderr:
        print("     ", res.stderr.strip()[:300])
    return res


def edit(path, new="x"):
    return {"file_path": path, "old_string": "a", "new_string": new}


def bash(cmd, want):
    run("pre-bash", "Bash", {"command": cmd}, want, cmd)


# test lock on fix branches
git("checkout", "-q", "-b", "fix/calc")
run("pre-edit", "Edit", edit("tests/test_calc.py"), 0, "fix branch, no commits yet: test edit allowed")
with open(os.path.join(REPO, "tests/test_calc.py"), "a") as fh:
    fh.write("def test_add_neg(): assert add(-1, 1) == 0\n")
git("commit", "-qam", "test: reproduce")
r = run("pre-edit", "Edit", edit("tests/test_calc.py"), 2, "after failing-test commit: tracked test locked")
run("pre-edit", "Edit", edit(os.path.join(REPO, "src/calc.py"), "return a + b"), 0, "source edit (absolute path) allowed")
run("pre-edit", "Write", {"file_path": "tests/test_new.py", "content": "def test_x(): pass"}, 0, "new untracked test allowed")
run("pre-edit", "Edit", edit("tests/test_calc.py"), 0, "SDLC_ALLOW_TEST_EDIT=1 override", {"SDLC_ALLOW_TEST_EDIT": "1"})
git("checkout", "-q", "main")
run("pre-edit", "Edit", edit("tests/test_calc.py"), 0, "main branch: test edit allowed")

# protected paths and secrets
run("pre-edit", "Write", {"file_path": ".env.example", "content": "API_KEY=changeme"}, 0, ".env.example (negated) allowed")
run("pre-edit", "Write", {"file_path": ".env.production", "content": "x"}, 2, ".env.production blocked")
run("pre-edit", "Edit", edit(".agentkit/config.yaml"), 2, ".agentkit/ blocked")
run("pre-edit", "Edit", edit("ops/bands.yaml"), 2, "ops/bands.yaml blocked")
run("pre-edit", "Edit", edit(".claude/settings.json"), 2, ".claude/settings.json blocked")
run("pre-edit", "Edit", edit(".claude/hooks/sdlc_guard.py"), 2, ".claude/hooks/ blocked")
run("pre-edit", "Write", {"file_path": ".github/workflows/ci.yml", "content": "x"}, 2, ".github/workflows/ blocked")
run("pre-edit", "Edit", edit("REVIEW.md"), 2, "REVIEW.md blocked")
run("pre-edit", "Edit", edit(".sdlc/config.json"), 2, ".sdlc/ blocked")
run("pre-edit", "Write", {"file_path": "/tmp/outside.txt", "content": "x"}, 0, "outside project ignored")
run("pre-edit", "Write", {"file_path": "src/cfg.py", "content": 'password = "hunter2hunter2xx"'}, 2, "hard-coded password blocked")
run("pre-edit", "Write", {"file_path": "src/cfg.py", "content": 'password = os.environ["DB_PASSWORD"]'}, 0, "env lookup allowed")
run("pre-edit", "Write", {"file_path": "tests/fixtures.py", "content": 'password = "test-password-123"'}, 0, "test placeholder allowed")
run("pre-edit", "MultiEdit", {"file_path": "src/cfg.py", "edits": [{"old_string": "a", "new_string": "tok='ghp_" + "a" * 36 + "'"}]}, 2, "MultiEdit GitHub token blocked")
run("pre-edit", "Write", {"file_path": "k.pem", "content": "-----BEGIN OPENSSH PRIVATE KEY-----\nabc"}, 2, "private key blocked")

# bash
bash("git push origin main", 2)
bash("git push origin HEAD:main", 2)
bash("git push -u origin fix/main-thing", 0)
bash("git push -u origin release/1.2.0", 0)
bash("git push --force origin x", 2)
bash("git push -q origin --delete fix/x && git pull -q --ff-only origin main", 0)
bash("git push -u origin fix/x; git diff main --stat", 0)
bash("git push -u origin fix/x | tail -1; git fetch origin main", 0)
bash("git fetch origin && git push origin main", 2)
bash("git push origin HEAD:main && echo done", 2)
bash("echo start; git push --force origin x", 2)
bash("git status\ngit push origin main", 2)
bash("git -C /tmp/repo push origin main", 2)
bash("git -C \"my repo\" push origin HEAD:main", 2)
bash("git -c core.sshCommand=ssh --no-pager push --force origin x", 2)
bash("git --git-dir=.git --work-tree=. push origin main", 2)
bash("cd /tmp && git -C repo tag v1.2.0", 2)
bash("git -C /tmp/repo push -u origin fix/x", 0)
bash("git -C /tmp/repo log --oneline main", 0)
bash("git -C /tmp/repo tag -l", 0)
bash("git tag v1.2.0", 2)
bash("npm publish", 2)
bash("terraform plan", 0)
bash("kubectl apply -f k8s/ --context prod-cluster", 2)
bash("kubectl get pods --context prod-cluster", 0)
bash("sed -i s/a/b/ .claude/hooks/sdlc_guard.py", 2)
bash("echo '{}' > .claude/settings.json", 2)
bash("cat .sdlc/config.json", 0)
bash("git ls-files && cat .sdlc/config.json 2>/dev/null; ls -la .claude 2>/dev/null; cat .claude/settings.json 2>/dev/null", 0)
bash("ls .claude 2>&1 | head; cat .claude/settings.json >&2", 0)
bash("ls .claude &>/dev/null; cat .sdlc/config.json", 0)
bash("echo x 2>/dev/null > .claude/settings.json", 2)
bash("echo x >/dev/null/../../.claude/settings.json", 2)
bash("ls 2>/dev/null; rm .claude/hooks/sdlc_guard.py", 2)
bash("echo x 2>&1 >> .sdlc/config.json", 2)
bash("rm -r" + "f " + "~", 2)
bash("rm -rf build", 0)
bash("npm test", 0)

# broken config fails closed
cfg = os.path.join(REPO, ".sdlc/config.json")
shutil.copy(cfg, cfg + ".bak")
open(cfg, "w").write("{bad")
run("pre-edit", "Write", {"file_path": "src/a.py", "content": "x"}, 2, "broken config fails closed")
shutil.move(cfg + ".bak", cfg)

# post-edit linter feedback (fake ruff on PATH)
bindir = os.path.join(os.path.dirname(REPO), "bin")
os.makedirs(bindir, exist_ok=True)
with open(os.path.join(bindir, "ruff"), "w") as fh:
    fh.write('#!/bin/sh\nif [ "$1" = check ]; then echo "E999 bad thing in $2"; exit 1; fi\nexit 0\n')
os.chmod(os.path.join(bindir, "ruff"), 0o755)
env_path = {"PATH": bindir + os.pathsep + os.environ["PATH"]}
run("post-edit", "Edit", edit("src/calc.py"), 2, "post-edit: lint failure fed back to Claude", env_path)
run("post-edit", "Edit", edit("README-none.md"), 0, "post-edit: missing file ignored", env_path)
os.remove(os.path.join(bindir, "ruff"))
run("post-edit", "Edit", edit("src/calc.py"), 0, "post-edit: no linter installed -> silent")

print(f"\n{'ALL PASSED' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
