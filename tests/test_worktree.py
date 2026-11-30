"""Kiểm thử hook trong sub-session có worktree (app desktop, claude --worktree, EnterWorktree).

Claude Code giữ CLAUDE_PROJECT_DIR ở thư mục chính, còn `cwd` của hook là worktree.
  python3 tests/test_worktree.py <repo-đã-cài-sdlc-kit-và-đã-commit>
"""
import json
import os
import subprocess
import sys

MAIN = os.path.realpath(sys.argv[1])
F = "loyalty"
fails = 0


def sh(*cmd, cwd=MAIN):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def guard(mode, payload, cwd):
    payload = dict(payload, cwd=cwd)
    env = dict(os.environ, CLAUDE_PROJECT_DIR=MAIN)  # stays at the main checkout, as in Claude Code
    env.pop("SDLC_ALLOW_TEST_EDIT", None)
    r = subprocess.run([sys.executable, os.path.join(MAIN, ".claude/hooks/sdlc_guard.py"), mode],
                       input=json.dumps(payload), capture_output=True, text=True, env=env)
    return r.returncode, r.stderr


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)


def edit(path):
    return {"tool_name": "Edit", "tool_input": {"file_path": path, "old_string": "a", "new_string": "b"}}


# Feature branch with a locked spec, as the human leaves it before starting sub-sessions
sh("git", "checkout", "-q", "-b", f"feat/{F}")
tmpl = open(os.path.join(MAIN, "intent/_template/intent.md"), encoding="utf-8").read()
write(MAIN, f"intent/{F}/intent.md", tmpl.replace("id: feature-slug", f"id: {F}").replace("status: draft ", "status: accepted "))
write(MAIN, f"intent/{F}/spec.md", open(os.path.join(MAIN, "intent/_template/spec.md"), encoding="utf-8").read())
write(MAIN, f"docs/{F}/srs/{F}-spec.md", "FR-01 earn points\n")
write(MAIN, f"docs/{F}/srs/{F}-srs-review.md", "Verdict: PASS\n")
sh(sys.executable, ".sdlc/bin/sdlc_trace.py", "lock", F, "--by", "Lan")
sh("git", "add", "-A"); sh("git", "commit", "-qm", f"spec-lock: {F}")

# Sub-session worktree branched from HEAD (worktree.baseRef = head)
WT = os.path.join(MAIN, ".claude", "worktrees", "build-loyalty")
sh("git", "worktree", "add", "-q", "-b", f"worktree-build-{F}", WT, "HEAD")
WT = os.path.realpath(WT)

code, err = guard("pre-edit", edit(os.path.join(WT, f"intent/{F}/spec.md")), WT)
ok(code == 2 and "locked" in err, "sub-session: sửa spec đã chốt trong worktree bị chặn", err)
code, _ = guard("pre-edit", edit(f"intent/{F}/spec.md"), WT)
ok(code == 2, "sub-session: đường dẫn tương đối cũng bị chặn")
code, _ = guard("pre-edit", edit(os.path.join(WT, ".claude/hooks/sdlc_guard.py")), WT)
ok(code == 2, "sub-session: sửa bản hook trong worktree bị chặn")
code, _ = guard("pre-edit", edit(os.path.join(WT, ".sdlc/config.json")), WT)
ok(code == 2, "sub-session: sửa .sdlc/config.json trong worktree bị chặn")
code, _ = guard("pre-edit", edit(os.path.join(WT, f".claude/worktrees/x/../../../intent/{F}/spec.lock.json")), WT)
ok(code == 2, "sub-session: sửa spec.lock.json (đường dẫn vòng) bị chặn")
code, _ = guard("pre-edit", edit(os.path.join(WT, "src/points.py")), WT)
ok(code == 0, "sub-session: sửa code thường được phép")
code, _ = guard("pre-edit", edit(os.path.join(WT, f"intent/{F}/spec.md")), MAIN)
ok(code == 2, "phiên chính sửa spec trong .claude/worktrees/... cũng bị chặn")

code, err = guard("prompt", {"prompt": f"/ak-cook intent/{F}/spec.md --tdd"}, WT)
ok(code == 0, "sub-session: /ak-cook được phép (spec đã chốt trên nhánh của worktree)", err)
r = subprocess.run([sys.executable, os.path.join(WT, ".sdlc/bin/sdlc_trace.py"), "check", F],
                   cwd=WT, capture_output=True, text=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=MAIN))
ok(r.returncode == 0, "sdlc_trace.py check chạy trong worktree đọc đúng lock của worktree", r.stdout + r.stderr)

# Drift inside the worktree only
write(WT, f"docs/{F}/srs/{F}-spec.md", "FR-01 earn points\nFR-02 redeem\n")
code, err = guard("prompt", {"prompt": f"/ak-cook intent/{F}/spec.md"}, WT)
ok(code == 2 and "changed after" in err, "sub-session: SRS đổi trong worktree → /ak-cook bị chặn", err)
code, _ = guard("prompt", {"prompt": f"/ak-cook intent/{F}/spec.md"}, MAIN)
ok(code == 0, "phiên chính (nhánh khác, chưa đổi) không bị ảnh hưởng")

# Bug-fix worktree: test lock follows the worktree's branch, not the main checkout's
WT2 = os.path.realpath(os.path.join(MAIN, ".claude", "worktrees", "fix-calc"))
sh("git", "worktree", "add", "-q", "-b", "fix/calc", WT2, "HEAD")
code, _ = guard("pre-edit", edit(os.path.join(WT2, "tests/test_calc.py")), WT2)
ok(code == 0, "worktree fix/*: chưa commit test → được sửa test")
with open(os.path.join(WT2, "tests/test_calc.py"), "a") as fh:
    fh.write("def test_neg(): assert add(-1, 1) == 0\n")
sh("git", "commit", "-qam", "test: reproduce", cwd=WT2)
code, err = guard("pre-edit", edit(os.path.join(WT2, "tests/test_calc.py")), WT2)
ok(code == 2, "worktree fix/*: sau commit test → file test bị khóa", err)
code, _ = guard("pre-edit", edit(os.path.join(MAIN, "tests/test_calc.py")), MAIN)
ok(code == 0, "phiên chính (nhánh feat/*) không bị khóa test")

code, _ = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f".sdlc/bin/sdlc_trace.py unlock {F} --by x --reason y"}}, WT)
ok(code == 2, "sub-session không tự unlock được")

print(f"\n{'ALL PASSED' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
