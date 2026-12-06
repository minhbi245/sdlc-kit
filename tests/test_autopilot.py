"""Kiểm thử chế độ tự chạy sau khi chốt spec: lock --autopilot ghi quyền, hộp xác nhận nêu quyền, hook dùng quyền.

  python3 tests/test_autopilot.py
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


def read_json(repo, rel):
    try:
        with open(os.path.join(repo, rel), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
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
    env.update(HOME=home, PATH=stub_bin + os.pathsep + os.environ["PATH"])

    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, env=env)
    subprocess.run(["git", "config", "core.excludesFile", os.devnull], cwd=repo, env=env)
    r = subprocess.run([os.path.join(KIT_ROOT, "install.sh"), "--local", "--jira", "no", "--agentkit", "no",
                        "--profile", "company"], cwd=repo, capture_output=True, text=True, env=env)
    ok(r.returncode == 0, "cài --local --profile company", r.stdout[-1500:])
    cfg = read_json(repo, ".sdlc/config.json") or {}
    ok((cfg.get("autopilot") or {}).get("default_grants") == ["push", "pr", "qa-comment", "qa-transition"],
       "config có autopilot.default_grants", cfg.get("autopilot"))

    def feature(name, tier, source):
        write(repo, f"intent/{name}/intent.md",
              f"---\nid: {name}\nstatus: accepted\nsource: [{source}]\n---\n# Intent\n")
        write(repo, f"intent/{name}/spec.md", f"---\nstatus: draft\ntier: {tier}\nsrs_version: v1\n---\n# Spec\n"
              "## Phương án đã cân nhắc\n| Phương án |\n|---|\n| Dùng lại luồng hiện có |\n| Viết luồng mới |\n")
        write(repo, f"docs/{name}/srs/{name}-srs-review.md", f"SRS: docs/{name}/srs/ba/srs-v1.md\nVerdict: PASS\n")
        write(repo, f"docs/{name}/srs/ba/srs-v1.md", "# SRS v1\n")

    feature("feat", "M", "ZT-7")
    feature("big", "L", "ZT-9")
    trace = os.path.join(repo, ".sdlc", "bin", "sdlc_trace.py")
    guard = os.path.join(repo, ".claude", "hooks", "sdlc_guard.py")

    def run_trace(*args):
        return subprocess.run([sys.executable, trace, *args], cwd=repo, capture_output=True, text=True, env=env)

    def hook(mode, payload, permission="default"):
        payload = dict(payload, cwd=payload.get("cwd", repo))
        if permission is not None:
            payload["permission_mode"] = permission
        res = subprocess.run([sys.executable, guard, mode], input=json.dumps(payload), capture_output=True,
                             text=True, env=dict(env, CLAUDE_PROJECT_DIR=repo))
        if res.returncode == 2:
            return "block", res.stderr
        if res.returncode == 0 and res.stdout.strip():
            out = json.loads(res.stdout)["hookSpecificOutput"]
            return out["permissionDecision"], out.get("permissionDecisionReason", "")
        return ("allow" if res.returncode == 0 else f"rc={res.returncode}"), res.stderr

    def bash(cmd):
        return hook("pre-bash", {"tool_name": "Bash", "tool_input": {"command": cmd}})

    def lock_of(name):
        return read_json(repo, f"intent/{name}/spec.lock.json") or {}

    r = run_trace("lock", "feat", "--by", "Lan", "--autopilot")
    auto = lock_of("feat").get("autopilot") or {}
    ok(r.returncode == 0 and auto.get("grants") == ["push", "pr", "qa-comment", "qa-transition"],
       "lock --autopilot ghi quyền mặc định", r.stdout + r.stderr)
    ok(auto.get("tickets") == ["ZT-7"] and auto.get("by") == "Lan", "khối autopilot ghi ticket và người cấp", auto)
    log = open(os.path.join(repo, "intent", "feat", "lock-log.md"), encoding="utf-8").read()
    ok("autopilot: push, pr, qa-comment, qa-transition" in log, "lock-log ghi các quyền", log)
    status = json.loads(run_trace("status", "--json").stdout)
    rec = next(f for f in status["features"] if f["feature"] == "feat")
    ok(rec["lock"]["autopilot"] == auto, "status --json có lock.autopilot", rec["lock"])

    r = run_trace("lock", "feat", "--by", "Lan", "--autopilot=push")
    ok((lock_of("feat").get("autopilot") or {}).get("grants") == ["push"], "--autopilot=push chỉ cấp push",
       lock_of("feat"))
    before = lock_of("feat")
    r = run_trace("lock", "feat", "--by", "Lan", "--autopilot=push,deploy")
    ok(r.returncode == 1 and "deploy" in r.stdout and lock_of("feat") == before,
       "quyền lạ bị từ chối, lock giữ nguyên", r.stdout)
    r = run_trace("lock", "feat", "--by", "Lan", "--autopilot=plan-review")
    ok(r.returncode == 0 and "autopilot" not in lock_of("feat") and "plan-review" in r.stdout,
       "hạng M bỏ quyền plan-review kèm cảnh báo", r.stdout)
    r = run_trace("lock", "feat", "--by", "Lan")
    ok(r.returncode == 0 and "autopilot" not in lock_of("feat"), "lock lại không --autopilot thì bỏ quyền", lock_of("feat"))
    status = json.loads(run_trace("status", "--json").stdout)
    rec = next(f for f in status["features"] if f["feature"] == "feat")
    ok(rec["lock"]["autopilot"] is None, "status --json: lock.autopilot null khi không cấp", rec["lock"])

    got, text = bash(".sdlc/bin/sdlc_trace.py lock feat --by Lan --autopilot")
    ok(got == "ask" and "push the branch of feature `feat`" in text and "open the PR" in text and "`ZT-7`" in text
       and "waiting-for-test" in text and "plan review" not in text,
       "hộp xác nhận liệt kê quyền mặc định và ticket", f"{got}: {text}")
    got, text = bash(".sdlc/bin/sdlc_trace.py lock feat --autopilot --by Lan")
    ok(got == "ask" and "as Lan" in text and "push the branch of feature" in text,
       "--autopilot đứng trước --by không nuốt tên người chốt", f"{got}: {text}")
    got, text = bash(".sdlc/bin/sdlc_trace.py lock feat --by Lan --autopilot=push")
    ok(got == "ask" and "push the branch of feature" in text and "open the PR" not in text,
       "hộp xác nhận chỉ nêu quyền được cấp", f"{got}: {text}")
    got, text = bash(".sdlc/bin/sdlc_trace.py lock feat --by Lan --autopilot=push,deploy")
    ok(got == "ask" and "`push,deploy` is not a valid grant list" in text, "hộp xác nhận báo quyền lạ bằng tiếng Anh",
       f"{got}: {text}")
    got, text = bash(".sdlc/bin/sdlc_trace.py lock feat --by Lan --autopilot=push,plan-review")
    ok(got == "ask" and "plan-review is dropped" in text, "hạng M: hộp xác nhận nói bỏ plan-review", f"{got}: {text}")
    before = json.dumps(lock_of("feat"), sort_keys=True)
    r = run_trace("lock", "feat", "--by", "Lan", "--auto")
    ok(r.returncode != 0 and json.dumps(lock_of("feat"), sort_keys=True) == before,
       "viết tắt --auto bị từ chối, lock giữ nguyên", r.stdout + r.stderr)
    r = run_trace("lock", "feat", "--by", "Lan", "--autopilot=push", "--autop=push,pr,qa-comment,qa-transition")
    ok(r.returncode != 0 and json.dumps(lock_of("feat"), sort_keys=True) == before,
       "--autop viết tắt kèm --autopilot bị từ chối", r.stdout + r.stderr)
    got, text = bash(".sdlc/bin/sdlc_trace.py lock feat --by Lan")
    ok(got == "ask" and "Autopilot" not in text, "lock thường không nhắc autopilot", f"{got}: {text}")
    got, text = bash(".sdlc/bin/sdlc_trace.py lock big --by Lan --autopilot=push,plan-review")
    ok(got == "ask" and "automated plan review" in text, "hạng L: hộp xác nhận nêu quyền review plan tự động",
       f"{got}: {text}")

    def mcp(key, name, **extra):
        ti = dict({"issueIdOrKey": key, "transitionName": name}, **extra)
        return hook("pre-mcp", {"tool_name": "mcp__atlassian__transitionJiraIssue", "tool_input": ti})

    run_trace("lock", "feat", "--by", "Lan", "--autopilot")
    ok(mcp("ZT-7", "Ready for Test")[0] == "allow", "quyền qa-transition: chuyển chờ test đúng ticket không hỏi")
    ok(mcp("zt-7", "Ready for Test")[0] == "allow", "key viết thường vẫn khớp ticket")
    ok(mcp("ZT-8", "Ready for Test")[0] == "ask", "ticket khác vẫn hỏi")
    ok(mcp("ZT-7", "In Progress")[0] == "ask", "transition không phải chờ test vẫn hỏi")
    ok(mcp("ZT-7", "Ready for Test", fields={"assignee": "x"})[0] == "ask", "transition kèm sửa field vẫn hỏi")
    ok(mcp("ZT-7", "Done")[0] == "block", "Done vẫn cần allow-close")
    for name in ("Failed in QA", "Back to test", "Reopen in QA"):
        ok(mcp("ZT-7", name)[0] == "ask", f"regex mặc định không khớp `{name}`: vẫn hỏi")
    ok(mcp("ZT-7", "Request-Test")[0] == "allow", "regex mặc định khớp Request-Test")
    write(repo, ".ba-kit/config", "docs_dir=../outside\n")
    got, text = mcp("ZT-7", "Ready for Test")
    ok(got == "ask", "config BA hỏng: transition vẫn hỏi, hook không lỗi", f"{got}: {text}")
    os.remove(os.path.join(repo, ".ba-kit", "config"))
    write(repo, "intent/feat/intent.md", "---\nid: feat\nstatus: accepted\nsource: [ZT-7]\n---\n# Intent đổi\n")
    ok(mcp("ZT-7", "Ready for Test")[0] == "ask", "spec DRIFT thì quyền không còn hiệu lực")
    write(repo, "intent/feat/intent.md", "---\nid: feat\nstatus: accepted\nsource: [ZT-7]\n---\n# Intent\n")
    run_trace("lock", "feat", "--by", "Lan", "--autopilot=push,pr")
    ok(mcp("ZT-7", "Ready for Test")[0] == "ask", "không cấp qa-transition thì vẫn hỏi")

    def gate(prompt):
        return hook("prompt", {"prompt": prompt}, permission=None)

    write(repo, "intent/big/plan-ref.md", "plans/big/plan.md\n")
    write(repo, "plans/big/plan.md", "# Plan big\n")
    run_trace("lock", "big", "--by", "Lan", "--autopilot=push,pr,plan-review")
    ok((lock_of("big").get("autopilot") or {}).get("grants") == ["push", "pr", "plan-review"],
       "hạng L giữ quyền plan-review", lock_of("big"))
    got, text = gate("/ak-cook intent/big/spec.md")
    ok(got == "block" and "automated review" in text, "hạng L chưa có review tự động: /ak-cook bị chặn", text)
    write(repo, "plans/big/review.md", "# Review\nVerdict: BLOCKED\n")
    r = run_trace("plan-review", "big", "--report", "plans/big/review.md")
    ok(r.returncode == 1 and not os.path.exists(os.path.join(repo, "intent", "big", "plan-review.json")),
       "review BLOCKED không được ghi", r.stdout)
    write(repo, "plans/big/review.md", "# Review\nVerdict: PASS\n")
    r = run_trace("plan-review", "big", "--report", "plans/big/review.md")
    ok(r.returncode == 0 and (read_json(repo, "intent/big/plan-review.json") or {}).get("verdict") == "PASS",
       "review PASS được ghi", r.stdout + r.stderr)
    ok(gate("/ak-cook intent/big/spec.md")[0] == "allow", "review tự động khớp plan: /ak-cook mở")
    ok(gate("/sdlc-atoz big")[0] == "allow", "review tự động khớp plan: /sdlc-atoz mở")
    write(repo, "plans/big/plan.md", "# Plan big, sửa sau review\n")
    got, text = gate("/ak-cook intent/big/spec.md")
    ok(got == "block" and "automated review" in text, "plan đổi sau review: /ak-cook bị chặn lại", text)
    write(repo, "plans/big/plan.md", "# Plan big\n")
    ok(gate("/ak-cook intent/big/spec.md")[0] == "allow", "plan trở lại đúng bản đã review: mở lại")
    review = read_json(repo, "intent/big/plan-review.json")
    write(repo, "intent/big/plan-review.json", json.dumps(dict(review, verdict="BLOCKED")))
    ok(gate("/ak-cook intent/big/spec.md")[0] == "block", "bản ghi review sửa thành BLOCKED: cổng không mở")
    write(repo, "intent/big/plan-review.json", json.dumps({k: v for k, v in review.items() if k != "lock"}))
    ok(gate("/ak-cook intent/big/spec.md")[0] == "block", "bản ghi review không gắn lần chốt: cổng không mở")
    write(repo, "intent/big/plan-review.json", json.dumps(review))
    r = run_trace("unlock", "big", "--by", "Lan", "--reason", "CR-1")
    r2 = run_trace("lock", "big", "--by", "Lan", "--autopilot=push,pr,plan-review")
    got, text = gate("/ak-cook intent/big/spec.md")
    ok(got == "block" and "automated review" in text and not os.path.exists(os.path.join(repo, "intent", "big", "plan-review.json")),
       "chốt lại sau CR: review cũ bị xóa, không còn mở cổng", f"{got}: {text} | {r.stdout} | {r2.stdout}{r2.stderr}")
    r = run_trace("plan-review", "big", "--report", "plans/big/review.md")
    ok(r.returncode == 0 and gate("/ak-cook intent/big/spec.md")[0] == "allow", "review lại sau khi chốt lại: mở",
       r.stdout + r.stderr)
    r = run_trace("plan-review", "../big", "--report", "plans/big/review.md")
    ok(r.returncode == 1 and "không hợp lệ" in r.stdout, "plan-review từ chối tên tính năng lạ", r.stdout)
    review_path = os.path.join(repo, "intent", "big", "plan-review.json")
    ok(hook("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": review_path, "content": "{}"}})[0] == "block",
       "hook: Write plan-review.json bị chặn")
    ok(hook("pre-edit", {"tool_name": "Edit", "tool_input": {"file_path": review_path, "old_string": "PASS",
                                                             "new_string": "PASS"}})[0] == "block",
       "hook: Edit plan-review.json bị chặn")
    ok(bash("cp /tmp/x.json intent/big/plan-review.json")[0] == "block", "hook: cp đè plan-review.json bị chặn")
    ok(bash("cat intent/big/plan-review.json")[0] == "allow", "hook: đọc plan-review.json vẫn được")
    run_trace("lock", "big", "--by", "Lan", "--autopilot=push")
    r = run_trace("plan-review", "big", "--report", "plans/big/review.md")
    ok(r.returncode == 1 and "approve-plan" in r.stdout, "không cấp plan-review: lệnh từ chối", r.stdout)
    got, text = gate("/ak-cook intent/big/spec.md")
    ok(got == "block" and "approve-plan" in text, "không cấp plan-review: vẫn đòi người approve-plan", text)

    ok(bash(".sdlc/bin/sdlc_trace.py plan-review big --report plans/big/review.md")[0] == "allow",
       "Claude chạy được plan-review như lời gọi đơn")
    ok(bash(".sdlc/bin/sdlc_trace.py checks")[0] == "allow", "Claude chạy được checks")
    ok(bash(".sdlc/bin/sdlc_trace.py plan-review big --report x && echo ok")[0] == "block",
       "plan-review nối thêm lệnh bị chặn")
    ok(bash("python3 -c 'print(1)' .sdlc/bin/sdlc_trace.py checks")[0] == "block", "checks qua cờ python lạ bị chặn")

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
