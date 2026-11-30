"""Kiểm thử vòng đời một tính năng: intake → SRS review → chốt spec → cổng /ak-plan, /ak-cook → drift → unlock.

  python3 tests/test_lifecycle.py <repo-đã-cài-sdlc-kit>
"""
import json
import os
import subprocess
import sys

REPO = os.path.realpath(sys.argv[1])
GUARD = os.path.join(REPO, ".claude", "hooks", "sdlc_guard.py")
TRACE = os.path.join(REPO, ".sdlc", "bin", "sdlc_trace.py")
F = "export-csv"
fails = 0


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def guard(mode, payload, env_extra=None):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=REPO, **(env_extra or {}))
    r = subprocess.run([sys.executable, GUARD, mode], input=json.dumps(payload), capture_output=True, text=True, env=env)
    return r.returncode, r.stderr


def prompt(text):
    return guard("prompt", {"hook_event_name": "UserPromptSubmit", "prompt": text})


def trace(*args):
    r = subprocess.run([sys.executable, TRACE, "--root", REPO, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def write(rel, text):
    path = os.path.join(REPO, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def edit_payload(rel):
    return {"tool_name": "Edit", "tool_input": {"file_path": rel, "old_string": "a", "new_string": "b"}}


# 1. Intake artifacts (what /sdlc-intake + /sdlc-design-import + BA-Kit would produce)
tmpl = open(os.path.join(REPO, "intent/_template/intent.md"), encoding="utf-8").read()
write(f"intent/{F}/intent.md", tmpl.replace("id: feature-slug", f"id: {F}").replace("source: []", "source: [PROJ-12, PROJ-15]"))
write(f"docs/{F}/jira/snapshot.md", "## PROJ-12 Export orders to CSV\nupdated: 2026-11-28T10:00\n")
write(f"design/{F}/handoff/index.html", "<html><body>Export screen</body></html>")
write(f"docs/{F}/design/design-inventory.md", "SCR-01 Export dialog\n")
write(f"docs/{F}/srs/{F}-spec.md", "# SRS\nFR-01 Export orders as CSV\n")
write(f"docs/{F}/userstories/us-001.md", "US-001\nAC-1 Given ... When ... Then ...\n")
write(f"intent/{F}/spec.md", open(os.path.join(REPO, "intent/_template/spec.md"), encoding="utf-8").read())

code, out = trace("sources", F)
ok(code == 0 and f"docs/{F}/srs/{F}-spec.md" in out and f"design/{F}/handoff/index.html" in out
   and f"docs/{F}/jira/snapshot.md" in out, "sources gồm SRS, user story, Jira snapshot, design bundle", out)

# 2. Gate before lock
code, err = prompt(f"/ak-plan --tdd intent/{F}/spec.md")
ok(code == 0, "hạng M: /ak-plan được phép khi đã có spec (spec + plan duyệt một lần lúc chốt)", err)
code, err = prompt(f"/ak-cook intent/{F}/spec.md")
ok(code == 2 and "not locked" in err, "/ak-cook bị chặn khi spec chưa chốt", err)
code, err = prompt(f"/ak-cook docs/{F}/srs/{F}-spec.md")
ok(code == 2, "/ak-cook trỏ docs/<feature>/ cũng bị chặn", err)
code, err = guard("pre-skill", {"tool_name": "Skill", "tool_input": {"skill": "ak-cook", "args": f"intent/{F}/spec.md"}})
ok(code == 2, "Claude gọi Skill ak-cook cũng bị chặn", err)
code, err = guard("pre-skill", {"tool_name": "Skill", "tool_input": {"skill": "agentkit:ak-cook", "args": f"intent/{F}/spec.md"}})
ok(code == 2, "Skill có namespace plugin (agentkit:ak-cook) bị chặn", err)
code, _ = prompt('/ak-cook "sửa typo ở footer"')
ok(code == 0, "/ak-cook việc nhỏ không gắn tính năng: cho qua")
code, _ = prompt(f"/ak-cook intent/{F}/spec.md --sdlc-skip-gate")
ok(code == 0, "người bỏ qua cổng có chủ đích bằng --sdlc-skip-gate")
code, _ = guard("pre-skill", {"tool_name": "Skill", "tool_input": {"skill": "ak-cook", "args": f"intent/{F}/spec.md --sdlc-skip-gate"}})
ok(code == 2, "Claude KHÔNG dùng được --sdlc-skip-gate")
code, _ = prompt("/srs export-csv")
ok(code == 0, "lệnh BA-Kit không bị cổng chặn")
code, _ = prompt("viết giúp tôi intent cho export csv")
ok(code == 0, "prompt thường không bị ảnh hưởng")

# 3. Lock preconditions
code, out = trace("lock", F, "--by", "Lan (Tech Lead)")
ok(code == 1 and "intent.md chưa" in out and "SRS review chưa PASS" in out, "lock từ chối khi intent chưa accepted và chưa có review", out)
p = os.path.join(REPO, f"intent/{F}/intent.md")
text = open(p, encoding="utf-8").read()
open(p, "w", encoding="utf-8").write(text.replace("status: draft ", "status: accepted "))
write(f"docs/{F}/srs/{F}-srs-review.md", "# SRS review\nVerdict: BLOCKED\n")
code, out = trace("lock", F, "--by", "Lan")
ok(code == 1 and "BLOCKED" in out, "lock từ chối khi review BLOCKED", out)
write(f"docs/{F}/srs/{F}-srs-review.md", "# SRS review\n**Verdict:** PASS-WITH-NOTES\n")

# 4. Claude cannot lock
code, err = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f"python3 .sdlc/bin/sdlc_trace.py lock {F} --by Claude"}})
ok(code == 2, "Claude chạy lệnh lock: bị chặn", err)
code, _ = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f".sdlc/bin/sdlc_trace.py check {F}"}})
ok(code == 0, "Claude chạy check/status: được phép")

# 5. Human locks
code, out = trace("lock", F, "--by", "Lan (Tech Lead)", "--note", "sprint 24")
ok(code == 0, "người chốt spec thành công", out)
spec_text = open(os.path.join(REPO, f"intent/{F}/spec.md"), encoding="utf-8").read()
ok("status: accepted" in spec_text and "by Lan (Tech Lead)" in spec_text, "spec.md được đặt accepted + locked by")
lock = json.load(open(os.path.join(REPO, f"intent/{F}/spec.lock.json"), encoding="utf-8"))
ok(f"docs/{F}/srs/{F}-srs-review.md" not in lock["files"], "file review không nằm trong dấu vân tay (tránh tự drift)")
ok(os.path.exists(os.path.join(REPO, f"intent/{F}/lock-log.md")), "có lock-log.md")
code, out = trace("check", F)
ok(code == 0, "check: đã chốt và khớp", out)

# 6. Gate opens; locked files protected
code, err = prompt(f"/ak-plan --tdd intent/{F}/spec.md")
ok(code == 0, "/ak-plan được phép sau khi chốt", err)
write(f"intent/{F}/plan-ref.md", f"plans/261130-gh-12-{F}/plan.md\n")
code, _ = trace("check", F)
ok(code == 0, "ghi plan-ref.md không gây drift")
code, err = prompt(f"/ak-cook plans/261130-gh-12-{F}/plan.md --tdd")
ok(code == 0, "/ak-cook theo plan-ref được phép", err)
code, err = guard("pre-edit", edit_payload(f"intent/{F}/spec.md"))
ok(code == 2 and "locked" in err, "Claude sửa spec đã chốt: bị chặn", err)
code, _ = guard("pre-edit", edit_payload(f"intent/{F}/spec.lock.json"))
ok(code == 2, "Claude sửa spec.lock.json: bị chặn")
code, _ = guard("pre-edit", edit_payload(f"intent/{F}/lock-log.md"))
ok(code == 2, "Claude sửa lock-log.md: bị chặn")
code, _ = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f"rm intent/{F}/spec.lock.json"}})
ok(code == 2, "Claude xóa spec.lock.json bằng Bash: bị chặn")
code, _ = guard("pre-edit", edit_payload(f"intent/{F}/plan-ref.md"))
ok(code == 0, "Claude ghi plan-ref.md: được phép")

# 7. Drift: BA changes SRS after lock
write(f"docs/{F}/srs/{F}-spec.md", "# SRS\nFR-01 Export orders as CSV\nFR-02 Also export to XLSX\n")
code, out = trace("check", F)
ok(code == 1 and f"docs/{F}/srs/{F}-spec.md" in out, "check phát hiện drift khi SRS đổi", out)
code, err = prompt(f"/ak-cook plans/261130-gh-12-{F}/plan.md")
ok(code == 2 and "changed after the spec was locked" in err, "/ak-cook bị chặn khi drift", err)
write(f"design/{F}/handoff/new-screen.html", "<html>v2</html>")
code, out = trace("check", F)
ok(code == 1 and "thêm: design/" in out, "drift ghi nhận file thiết kế mới", out)

# 8. Unlock (human, after /cr) → spec editable → relock
code, out = trace("unlock", F, "--by", "Lan", "--reason", "CR-3 thêm XLSX")
ok(code == 0, "người mở khóa với lý do CR", out)
code, _ = guard("pre-edit", edit_payload(f"intent/{F}/spec.md"))
ok(code == 0, "sau unlock Claude sửa spec được")
spec_text = open(os.path.join(REPO, f"intent/{F}/spec.md"), encoding="utf-8").read()
ok("status: draft" in spec_text, "unlock đưa spec về draft")
code, out = trace("lock", F, "--by", "Lan")
ok(code == 0, "chốt lại sau CR", out)
log = open(os.path.join(REPO, f"intent/{F}/lock-log.md"), encoding="utf-8").read()
ok(log.count("**LOCK**") == 2 and "CR-3" in log, "lock-log ghi đủ LOCK, UNLOCK, LOCK")
code, out = trace("status")
ok(code == 0 and F in out and "locked" in out, "status hiển thị tính năng", out)

print(f"\n{'ALL PASSED' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
