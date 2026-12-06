"""Kiểm thử 0.3: profile company (SRS của BA trên Confluence), phân hạng M/L, duyệt plan, chặn ghi Jira.

  python3 tests/test_company.py <repo-đã-cài-sdlc-kit-với---profile-company-và-đã-commit>
"""
import json
import os
import subprocess
import sys

REPO = os.path.realpath(sys.argv[1])
fails = 0


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def guard(mode, payload):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=REPO)
    r = subprocess.run([sys.executable, os.path.join(REPO, ".claude/hooks/sdlc_guard.py"), mode],
                       input=json.dumps(dict(payload, cwd=REPO)), capture_output=True, text=True, env=env)
    return r.returncode, r.stderr


def trace(*args):
    r = subprocess.run([sys.executable, os.path.join(REPO, ".sdlc/bin/sdlc_trace.py"), "--root", REPO, *args],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def write(rel, text):
    path = os.path.join(REPO, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)


def read(rel):
    return open(os.path.join(REPO, rel), encoding="utf-8").read()


def prompt(text):
    return guard("prompt", {"prompt": text})


cfg = json.load(open(os.path.join(REPO, ".sdlc/config.json")))
ok(cfg.get("profile") == "company", "installer đặt profile = company")

# --- MCP guard (company)
for tool, want, label in [
    ("mcp__atlassian__getJiraIssue", 0, "đọc ticket"),
    ("mcp__atlassian__searchJiraIssuesUsingJql", 0, "tìm JQL"),
    ("mcp__atlassian__getConfluencePage", 0, "đọc trang Confluence"),
    ("mcp__atlassian__getTransitionsForJiraIssue", 0, "đọc danh sách transition"),
    ("mcp__atlassian__addCommentToJiraIssue", 0, "comment Jira"),
    ("mcp__atlassian__createConfluenceFooterComment", 0, "comment Confluence"),
    ("mcp__atlassian__editJiraIssue", 2, "sửa ticket"),
    ("mcp__atlassian__transitionJiraIssue", 2, "chuyển trạng thái"),
    ("mcp__atlassian__createJiraIssue", 2, "tạo ticket không nêu loại"),
    ("mcp__atlassian__updateConfluencePage", 2, "sửa trang SRS"),
    ("mcp__atlassian__addWorklogToJiraIssue", 2, "ghi worklog"),
    ("mcp__github__create_pull_request", 0, "server khác không bị ảnh hưởng"),
]:
    code, _ = guard("pre-mcp", {"tool_name": tool, "tool_input": {}})
    ok(code == want, f"company MCP: {label} → {'chặn' if want else 'cho phép'}")

# --- Company feature: BA snapshot, readiness, lock rules
F = "voucher-apply"
tmpl = read("intent/_template/intent.md").replace("id: feature-slug", f"id: {F}").replace("status: draft ", "status: accepted ")
write(f"intent/{F}/intent.md", tmpl.replace("srs_owner:           #", "srs_owner: ba         #"))
write(f"docs/{F}/jira/snapshot.md", "## SHOP-88 Apply voucher\nSRS: https://acme.atlassian.net/wiki/spaces/SHOP/pages/123 (v12, SRS 1.3)\n")
code, err = guard("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": f"docs/{F}/srs/ba/2026-11-30-v12.md", "content": "---\nowner: BA\n---\nFR-01 apply voucher\n"}})
ok(code == 0, "tạo bản chụp SRS mới (file mới) được phép", err)
write(f"docs/{F}/srs/ba/2026-11-30-v12.md", "---\nowner: BA\nconfluence_version: 12\n---\nFR-01 apply voucher\n")
code, _ = guard("pre-edit", {"tool_name": "Edit", "tool_input": {"file_path": f"docs/{F}/srs/ba/2026-11-30-v12.md", "old_string": "a", "new_string": "b"}})
ok(code == 2, "sửa bản chụp SRS của BA bị chặn")
code, _ = guard("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": f"docs/{F}/srs/ba/2026-11-30-v12.md", "content": "x"}})
ok(code == 2, "ghi đè bản chụp SRS bị chặn")
code, _ = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f"sed -i s/FR-01/FR-09/ docs/{F}/srs/ba/2026-11-30-v12.md"}})
ok(code == 2, "sửa bản chụp SRS bằng Bash bị chặn")
code, _ = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f"cat docs/{F}/srs/ba/2026-11-30-v12.md"}})
ok(code == 0, "đọc bản chụp SRS bằng Bash được phép")
code, _ = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f"ls docs 2>/dev/null; cat docs/{F}/srs/ba/2026-11-30-v12.md"}})
ok(code == 0, "đọc bản chụp SRS sau lệnh có 2>/dev/null được phép")
code, _ = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f"echo x 2>/dev/null >> docs/{F}/srs/ba/2026-11-30-v12.md"}})
ok(code == 2, "ghi vào bản chụp SRS sau 2>/dev/null vẫn bị chặn")

write(f"docs/{F}/srs/{F}-srs-review.md", "# review\nVerdict: PASS-WITH-NOTES\n")
write(f"docs/{F}/analysis/questions-for-ba.md", "Q1 voucher stacking? → BA: không (comment 2026-11-30)\n")
write(f"intent/{F}/spec.md", read("intent/_template/spec.md"))
code, out = trace("lock", F, "--by", "Anh")
ok(code == 1 and "srs_version" in out, "company: lock từ chối khi spec chưa ghi srs_version", out)
write(f"intent/{F}/spec.md", read(f"intent/{F}/spec.md").replace('srs_version: -  ', 'srs_version: "Confluence v12 (SRS 1.3)"  '))
code, out = trace("lock", F, "--by", "Anh")
ok(code == 1 and "SRS review không ghi" in out, "company: lock từ chối review không ghi bản chụp SRS đã đọc", out)
write(f"docs/{F}/srs/{F}-srs-review.md",
      f"# review\nNgày: 2026-11-30 · Chế độ: readiness · SRS: docs/{F}/srs/ba/2026-11-30-v12.md (v12)\nVerdict: PASS-WITH-NOTES\n")

# tier M: plan before lock, approved with lock
code, err = prompt(f"/ak-plan --tdd intent/{F}/spec.md")
ok(code == 0, "hạng M: /ak-plan trước khi chốt được phép", err)
write(f"plans/261130-{F}/plan.md", "# plan\n- [ ] step 1\n")
write(f"intent/{F}/plan-ref.md", f"plans/261130-{F}/plan.md\n")
code, err = prompt(f"/ak-cook plans/261130-{F}/plan.md")
ok(code == 2, "hạng M: /ak-cook vẫn chặn trước khi chốt", err)
code, out = trace("lock", F, "--by", "Anh")
ok(code == 0 and "hạng M" in out and "duyệt cùng lần chốt" in out, "hạng M: lock duyệt luôn plan", out)
lock = json.load(open(os.path.join(REPO, f"intent/{F}/spec.lock.json")))
ok(lock.get("srs_owner") == "ba" and "v12" in lock.get("srs_version", "") and lock.get("plan_approved"),
   "lock ghi srs_owner=ba, srs_version, plan_approved")
ok(any(k.startswith(f"docs/{F}/srs/ba/") for k in lock["files"]) and any(k.startswith(f"docs/{F}/analysis/") for k in lock["files"]),
   "dấu vân tay gồm bản chụp SRS của BA và file analysis")
code, err = prompt(f"/ak-cook plans/261130-{F}/plan.md --tdd")
ok(code == 0, "hạng M: /ak-cook được phép sau khi chốt", err)
write(f"plans/261130-{F}/plan.md", "# plan\n- [x] step 1\n")
code, _ = trace("check", F)
ok(code == 0, "AgentKit tick tiến độ trong plan không gây drift")

# BA publishes a new SRS version → new snapshot file → drift
write(f"docs/{F}/srs/ba/2026-12-03-v13.md", "---\nowner: BA\nconfluence_version: 13\n---\nFR-01 apply voucher\nFR-02 voucher expiry\n")
code, out = trace("check", F)
ok(code == 1 and "v13" in out, "BA ra version mới → DRIFT", out)
code, err = prompt(f"/ak-cook plans/261130-{F}/plan.md")
ok(code == 2 and "ask the BA" in err, "DRIFT: /ak-cook bị chặn, gợi ý hỏi BA / import version mới", err)
code, _ = guard("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f".sdlc/bin/sdlc_trace.py approve-plan {F} --by x"}})
ok(code == 2, "Claude không tự approve-plan được")

S = "voucher-stale"
write(f"intent/{S}/intent.md", read("intent/_template/intent.md").replace("id: feature-slug", f"id: {S}").replace("status: draft ", "status: accepted ").replace("srs_owner:           #", "srs_owner: ba         #"))
write(f"docs/{S}/srs/ba/2026-11-30-v12.md", "---\nowner: BA\nconfluence_version: 12\n---\nFR-01 export, max 10000 rows\n")
write(f"docs/{S}/srs/{S}-srs-review.md", f"# review\nSRS: docs/{S}/srs/ba/2026-11-30-v12.md (v12)\nVerdict: PASS\n")
write(f"intent/{S}/spec.md", read("intent/_template/spec.md").replace('srs_version: -  ', 'srs_version: "Confluence v12 (SRS 1.3)"  '))
write(f"docs/{S}/srs/ba/2026-12-03-v13.md", "---\nowner: BA\nconfluence_version: 13\n---\nFR-01 export, max 100 rows\n")
code, out = trace("lock", S, "--by", "Anh")
ok(code == 1 and "2026-12-03-v13.md" in out and not os.path.exists(os.path.join(REPO, f"intent/{S}/spec.lock.json")),
   "review viết cho bản chụp v12 không chốt được khi đã có bản chụp v13", out)
write(f"docs/{S}/srs/{S}-srs-review.md", f"# review\nSRS: docs/{S}/srs/ba/2026-12-03-v13.md (v13)\nVerdict: PASS\n")
code, out = trace("lock", S, "--by", "Anh")
ok(code == 1 and "Confluence v13" in out, "spec còn ghi srs_version v12 thì không chốt được với bản chụp v13", out)
write(f"intent/{S}/spec.md", read(f"intent/{S}/spec.md").replace('"Confluence v12 (SRS 1.3)"', '"Confluence v13 (SRS 1.4)"'))
code, out = trace("lock", S, "--by", "Anh")
ok(code == 0, "review và spec cùng bản chụp mới nhất thì chốt được", out)

# --- Tier L
L = "payment-refund"
write(f"intent/{L}/intent.md", read("intent/_template/intent.md").replace("id: feature-slug", f"id: {L}").replace("status: draft ", "status: accepted ").replace("srs_owner:           #", "srs_owner: ba         #"))
write(f"docs/{L}/srs/ba/2026-11-30-v4.md", "---\nowner: BA\n---\nFR-01 refund\n")
write(f"docs/{L}/srs/{L}-srs-review.md", f"SRS: docs/{L}/srs/ba/2026-11-30-v4.md\nVerdict: PASS\n")
spec = read("intent/_template/spec.md").replace("risk: []  ", "risk: [payment]  ").replace('srs_version: -  ', 'srs_version: "v4"  ').replace("| <phương án A> |", "| Dùng lại luồng hiện có |").replace("| <phương án B> |", "| Viết luồng mới |")
write(f"intent/{L}/spec.md", spec)
code, err = prompt(f"/ak-plan --hard intent/{L}/spec.md")
ok(code == 2 and "tier L" in err, "hạng L (có risk): /ak-plan chặn trước khi chốt", err)
code, out = trace("lock", L, "--by", "Anh")
ok(code == 0 and "hạng L" in out, "hạng L: chốt spec", out)
code, err = prompt(f"/ak-plan --hard intent/{L}/spec.md")
ok(code == 0, "hạng L: /ak-plan được phép sau khi chốt", err)
write(f"plans/261130-{L}/plan.md", "# plan\n")
write(f"intent/{L}/plan-ref.md", f"plans/261130-{L}/plan.md\n")
code, err = prompt(f"/ak-cook plans/261130-{L}/plan.md")
ok(code == 2 and "approve-plan" in err, "hạng L: /ak-cook chặn khi plan chưa duyệt", err)
code, out = trace("approve-plan", L, "--by", "Lan (Tech Lead)")
ok(code == 0, "người duyệt plan hạng L", out)
code, err = prompt(f"/ak-cook plans/261130-{L}/plan.md")
ok(code == 0, "hạng L: /ak-cook được phép sau approve-plan", err)
ok("PLAN APPROVED" in read(f"intent/{L}/lock-log.md"), "lock-log ghi PLAN APPROVED")
code, out = trace("status")
ok(code == 0 and "L" in out and "approved" in out and "ba" in out, "status có cột tier, srs, plan", out)

# --- Tier S: no feature → no gate
code, _ = prompt('/ak-cook "đổi màu nút Lưu"')
ok(code == 0, "hạng S: việc không gắn tính năng không bị cổng")

print(f"\n{'ALL PASSED' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
