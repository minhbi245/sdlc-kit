"""Kiểm thử bộ chặn MCP 3 mức của profile company và lệnh allow-close.

  python3 tests/test_mcp_guard.py
"""
import json
import os
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
fails = 0
ATL = "mcp__claude_ai_Atlassian_MCP__"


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
    repo = os.path.join(tmp, "repo")
    os.makedirs(repo)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, env=env)
    subprocess.run(["git", "config", "core.excludesFile", os.devnull], cwd=repo, env=env)
    r = subprocess.run([os.path.join(KIT_ROOT, "install.sh"), "--profile", "company", "--jira", "no"],
                       cwd=repo, capture_output=True, text=True, env=env)
    ok(r.returncode == 0, "cài sdlc-kit profile company", r.stdout[-1500:])
    cfg_path = os.path.join(repo, ".sdlc", "config.json")

    def guard(mode, payload):
        res = subprocess.run([sys.executable, os.path.join(repo, ".claude/hooks/sdlc_guard.py"), mode],
                             input=json.dumps(dict(payload, cwd=repo)), capture_output=True, text=True,
                             env=dict(env, CLAUDE_PROJECT_DIR=repo))
        decision = None
        if res.stdout.strip():
            decision = json.loads(res.stdout)["hookSpecificOutput"]
        return res.returncode, decision, res.stderr

    def mcp(action, **ti):
        return guard("pre-mcp", {"tool_name": ATL + action, "tool_input": ti})

    def allowed(res):
        return res[0] == 0 and res[1] is None

    def asked(res, *needles):
        code, d, _ = res
        return code == 0 and d is not None and d.get("hookEventName") == "PreToolUse" \
            and d.get("permissionDecision") == "ask" and all(n in d.get("permissionDecisionReason", "") for n in needles)

    def blocked(res, needle=""):
        return res[0] == 2 and res[1] is None and needle in res[2]

    def trace(*args):
        res = subprocess.run([sys.executable, os.path.join(repo, ".sdlc/bin/sdlc_trace.py"), "--root", repo, *args],
                             capture_output=True, text=True, env=env)
        return res.returncode, res.stdout + res.stderr

    ok(allowed(mcp("getJiraIssue", issueIdOrKey="ZT-1")), "đọc Jira: cho qua")
    ok(allowed(mcp("searchConfluence", cql="x")), "đọc Confluence: cho qua")
    ok(allowed(mcp("addOrEditJiraIssueComment", issueIdOrKey="ZT-1", commentBody="hi")), "comment Jira: cho qua")
    ok(allowed(guard("pre-mcp", {"tool_name": "mcp__kanzo__update_task", "tool_input": {}})), "MCP khác Atlassian: cho qua")

    res = mcp("transitionJiraIssue", issueIdOrKey="ZT-7", transitionName="To Work")
    ok(asked(res, "ZT-7", "To Work"), "transition To Work: hỏi người, nêu ticket và transition", res)
    res = mcp("transitionJiraIssue", issueIdOrKey="ZT-7", transitionName="Request-Test")
    ok(asked(res, "Request-Test"), "transition Request-Test: hỏi người", res)
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-7", transitionId="12"), "transitionName"),
       "transition chỉ có id: chặn, đòi transitionName")
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-7"), "transitionName"),
       "transition không có tên lẫn id: chặn")
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-7", transitionName="To Work", sprintId=12), "sprint"),
       "transition kèm đưa vào sprint: chặn")
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-7", assignToBacklog=True), "sprint"),
       "đưa vào backlog: chặn")
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-7", transitionName="To Cancel"), "allow-close"),
       "To Cancel chưa có allow-close: chặn")
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-7", transitionName="Done"), "allow-close"),
       "Done chưa có allow-close: chặn")

    ok(blocked(mcp("editJiraIssue", issueIdOrKey="ZT-7")), "sửa ticket: chặn")
    ok(blocked(mcp("createJiraIssue", projectKey="ZT", summary="x"), "issueType"), "tạo ticket thiếu issueType: chặn")
    for kind in ("Bug", "Task", "Sub-task", "Subtask", "Sub-bug"):
        ok(allowed(mcp("createJiraIssue", projectKey="ZT", summary="x", issueType=kind, parent="ZT-7")),
           f"tạo ticket {kind}: cho qua")
    ok(allowed(mcp("createJiraIssue", projectKey="ZT", summary="x", issueTypeName="bug")),
       "tạo ticket dùng issueTypeName, chữ thường: cho qua")
    for kind in ("Story", "Epic", "Bugfix Story"):
        ok(blocked(mcp("createJiraIssue", projectKey="ZT", summary="x", issueType=kind), "BA/PO"),
           f"tạo ticket {kind}: chặn")
    ok(blocked(mcp("createJiraIssue", projectKey="ZT", summary="x", issueType="Bug", assignToSprint="active"), "sprint"),
       "tạo Bug kèm assignToSprint: chặn")
    ok(allowed(mcp("executeWrite", name="createJiraIssue", inputs={"issueType": "Sub-task", "parent": "ZT-7"})),
       "executeWrite tạo Sub-task: cho qua")
    ok(blocked(mcp("executeWrite", name="createJiraIssue", inputs={"issueType": "Story"}), "BA/PO"),
       "executeWrite tạo Story: chặn")
    res = mcp("executeWrite", name="createJiraIssueLink",
              inputs={"linkType": "Relates", "inwardIssue": "ZT-9", "outwardIssue": "ZT-7"})
    ok(asked(res, "createJiraIssueLink", "ZT-9"), "executeWrite link ticket: hỏi người", res)
    ok(blocked(mcp("executeWrite", name="createJiraIssueRemoteIssueLink", inputs={})), "web link ra ngoài: chặn")
    ok(blocked(mcp("addGraphContext")), "addGraphContext: chặn")
    ok(blocked(mcp("createConfluenceContent")), "tạo trang Confluence: chặn")
    ok(blocked(mcp("updateConfluenceContent")), "sửa trang Confluence: chặn")
    ok(blocked(mcp("executeDestructive", name="deleteComment", inputs={})), "executeDestructive: chặn")
    ok(blocked(mcp("executeWrite", name="editJiraIssue", inputs={"issueIdOrKey": "ZT-7"})),
       "executeWrite sửa ticket: chặn")
    ok(blocked(mcp("executeWrite", name="setIssueProperty", inputs={})), "executeWrite set...: chặn")
    ok(allowed(mcp("executeWrite", name="addCommentToJiraIssue", inputs={})), "executeWrite comment: cho qua")
    res = mcp("executeWrite", name="transitionJiraIssue", inputs={"issueIdOrKey": "ZT-7", "transitionName": "To Pend"})
    ok(asked(res, "ZT-7", "To Pend"), "executeWrite transition thường: hỏi người", res)
    ok(blocked(mcp("executeWrite", name="transitionJiraIssue", inputs={"issueIdOrKey": "ZT-7", "transitionName": "Done"}),
               "allow-close"), "executeWrite transition Done: chặn")
    res = mcp("executeWrite", name="watchIssue", inputs={})
    ok(asked(res, "watchIssue"), "executeWrite thao tác lạ: hỏi người", res)
    ok(allowed(mcp("executeRead", name="getJiraIssue", inputs={})), "executeRead: cho qua")

    code, err = guard("pre-bash", {"tool_name": "Bash", "tool_input": {
        "command": ".sdlc/bin/sdlc_trace.py allow-close ZT-7 --to done --evidence x --by QA"}})[0::2]
    ok(code == 2, "Claude tự chạy allow-close: chặn", err)
    code, _, err = guard("pre-edit", {"tool_name": "Write", "tool_input": {
        "file_path": os.path.join(repo, ".sdlc/jira-close.json"), "content": "{}"}})
    ok(code == 2, "Claude tự ghi .sdlc/jira-close.json: chặn", err)

    code, out = trace("allow-close", "ZT-7", "--to", "done", "--evidence", "https://jira/ZT-7?focusedCommentId=1", "--by", "Miles")
    ok(code == 0, "người chạy allow-close --to done", out)
    code, out = trace("allow-close", "ZT-7", "--to", "maybe", "--evidence", "x", "--by", "Miles")
    ok(code != 0, "allow-close với --to sai: lỗi", out)
    res = mcp("transitionJiraIssue", issueIdOrKey="zt-7", transitionName="Done")
    ok(asked(res, "ZT-7", "focusedCommentId=1", "Miles"), "Done sau allow-close: hỏi người, nêu bằng chứng", res)
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-7", transitionName="To Cancel"), "allow-close"),
       "allow-close done không mở Cancel")
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-8", transitionName="Done"), "allow-close"),
       "allow-close của ZT-7 không mở ZT-8")
    code, out = trace("allow-close", "ZT-8", "--to", "cancel", "--evidence", "https://jira/ZT-8?focusedCommentId=2", "--by", "Miles")
    ok(code == 0, "người chạy allow-close --to cancel", out)
    ok(asked(mcp("transitionJiraIssue", issueIdOrKey="ZT-8", transitionName="To Cancel"), "ZT-8"),
       "To Cancel sau allow-close cancel: hỏi người")

    cfg = json.load(open(cfg_path, encoding="utf-8"))
    cfg["mcp_guard"] = {"servers": ["atlassian"], "allow": "(?i)comment",
                        "block": "(?i)^(create|edit|update|transition|delete|move|archive|assign|add|link|set|post|put|remove|upload)"}
    json.dump(cfg, open(cfg_path, "w", encoding="utf-8"))
    ok(asked(mcp("transitionJiraIssue", issueIdOrKey="ZT-9", transitionName="To Work")),
       "config cũ (transition nằm trong block): transition thường vẫn hỏi người")
    ok(blocked(mcp("transitionJiraIssue", issueIdOrKey="ZT-9", transitionName="Done")), "config cũ: Done vẫn chặn")
    ok(blocked(mcp("executeWrite", name="editJiraIssue", inputs={})), "config cũ: executeWrite sửa ticket bị chặn")
    ok(allowed(mcp("createJiraIssue", issueType="Bug")), "config cũ: tạo Bug cho qua")
    ok(blocked(mcp("createJiraIssue", issueType="Story")), "config cũ: tạo Story vẫn chặn")
    ok(asked(mcp("executeWrite", name="createJiraIssueLink", inputs={})), "config cũ: link ticket hỏi người")

    cfg["profile"] = "personal"
    json.dump(cfg, open(cfg_path, "w", encoding="utf-8"))
    ok(allowed(mcp("transitionJiraIssue", issueIdOrKey="ZT-9", transitionName="Done")), "profile personal: không can thiệp")

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
