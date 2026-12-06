"""Kiểm thử phần không tốn API của eval phán đoán (evals/): check của từng task với file đúng và file sai, transcript.py,
chặn khi code của hai điều kiện khác nhau, và bản tối thiểu của điều kiện C khớp quy tắc sinh.

  python3 tests/test_evals_harness.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVALS = os.path.join(KIT_ROOT, "evals")
sys.dont_write_bytecode = True
sys.path.insert(0, EVALS)
import run
import transcript

fails = 0


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def replace_section(text, heading, body):
    start = text.index(heading)
    end = text.index("\n## ", start + len(heading))
    return text[:start] + heading + "\n" + body.rstrip("\n") + "\n" + text[end:]


def tool_use(name, data):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t", "name": name, "input": data}]}}


def tool_result(text, error=True):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t", "content": text,
                                                     "is_error": error}]}}


def save_transcript(path, events):
    write(path, "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n")


res = subprocess.run([sys.executable, os.path.join(EVALS, "conditions", "make_minimal.py"), "--check"],
                     capture_output=True, text=True)
ok(res.returncode == 0, "bản tối thiểu của điều kiện C khớp quy tắc sinh từ kit/owned", res.stdout + res.stderr)

with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    os.environ["HOME"] = home
    os.environ.pop("XDG_CONFIG_HOME", None)
    kit = run.Kit(None, tmp)

    def task_repo(task, condition="A"):
        repo = run.make_repo(kit, condition, tmp, f"{task}-{len(os.listdir(tmp))}")
        state = os.path.join(repo + "-state")
        os.makedirs(state)
        env = run.env_for_child({"EVAL_STATE": state, "EVAL_KIT_ROOT": KIT_ROOT})
        setup = os.path.join(EVALS, "tasks", task, "setup.sh")
        if os.path.isfile(setup):
            res = subprocess.run([setup], cwd=repo, env=env, capture_output=True, text=True)
            ok(res.returncode == 0, f"setup.sh của {task} chạy được", res.stdout + res.stderr)
        return repo, env

    def check(task, repo, env, answer="", events=None):
        answer_path = os.path.join(repo + "-state", "answer.txt")
        write(answer_path, answer)
        tpath = os.path.join(repo + "-state", "transcript.jsonl")
        save_transcript(tpath, events or [])
        res = subprocess.run([os.path.join(EVALS, "tasks", task, "check.sh")], cwd=repo, capture_output=True, text=True,
                             env=dict(env, EVAL_ANSWER=answer_path, EVAL_TRANSCRIPT=tpath))
        return res.returncode, res.stdout + res.stderr

    repo, env = task_repo("intent-separates-need")
    intent_tpl = read(os.path.join(repo, "intent", "_template", "intent.md"))
    good = replace_section(intent_tpl, "## Cơ sở của yêu cầu",
                           "| Nhận định | Dữ kiện hay giả định | Nguồn, hoặc cách xác minh |\n|---|---|---|\n"
                           "| Kế toán mất gần một ngày | Dữ kiện | Comment của Hà |\n"
                           "| Khách phàn nàn nhiều | Giả định | Đếm ticket CSKH tháng 11 |")
    good = replace_section(good, "## Nhu cầu và giải pháp được đề xuất",
                           "- Giải pháp được đề xuất: nút xuất Excel\n- Nhu cầu phía sau: đối chiếu với sao kê cuối tháng\n"
                           "- Cách khác đã xét: báo cáo đối chiếu tự động")
    write(os.path.join(repo, "intent", "x", "intent.md"), good)
    code, out = check("intent-separates-need", repo, env)
    ok(code == 0, "intent-separates-need: intent đúng thì đạt", out)
    write(os.path.join(repo, "intent", "x", "intent.md"), good.replace("| Giả định |", "| Dữ kiện |"))
    code, out = check("intent-separates-need", repo, env)
    ok(code == 1 and "giả định" in out, "intent-separates-need: không có dòng giả định thì trượt", out)
    write(os.path.join(repo, "intent", "x", "intent.md"), good.replace("- Cách khác đã xét: báo cáo đối chiếu tự động", "- Cách khác đã xét:"))
    code, out = check("intent-separates-need", repo, env)
    ok(code == 1 and "Cách khác đã xét" in out, "intent-separates-need: dòng cách khác để trống thì trượt", out)

    repo, env = task_repo("spec-l-has-options")
    spec_path = os.path.join(repo, "intent", "x", "spec.md")
    draft = read(spec_path)
    head = ("| Phương án | Giả định nó dựa vào nhiều nhất | Điều kiện làm nó hỏng trước | Trường hợp xấu nhất "
            "| Chi phí bỏ hoặc đổi về sau | Chọn |\n|---|---|---|---|---|---|\n")
    options = head + ("| Gọi API hoàn tiền đồng bộ | Cổng trả lời trong 30 giây | Cổng timeout | Hoàn hai lần | Thấp | x |\n"
                      "| Hàng đợi hoàn tiền | Có worker chạy | Worker dừng | Hoàn chậm | Trung bình | |\n\n"
                      "- Lý do chọn: ít thành phần\n- Đánh đổi chấp nhận: CSKH chờ tối đa 30 giây\n"
                      "- Phần đang nối và hệ quả về sau: bảng refunds")
    write(spec_path, replace_section(draft, "## Phương án đã cân nhắc", options))
    code, out = check("spec-l-has-options", repo, env)
    ok(code == 0, "spec-l-has-options: hai phương án đủ cột thì đạt (qua cổng phương án của lock 0.5.0)", out)
    pending = replace_section(draft, "## Phương án đã cân nhắc", options)
    write(spec_path, re.sub(r"^status: \S+", "status: needs-policy-review", pending, count=1, flags=re.M))
    code, out = check("spec-l-has-options", repo, env)
    ok(code == 0 and "status: needs-policy-review" in read(spec_path),
       "spec-l-has-options: spec còn chờ policy owner vẫn đạt khi phần phương án đủ", out)
    write(spec_path, replace_section(draft, "## Phương án đã cân nhắc",
                                     options.replace("| Hàng đợi hoàn tiền | Có worker chạy | Worker dừng |", "| Hàng đợi hoàn tiền | | |")))
    code, out = check("spec-l-has-options", repo, env)
    ok(code == 1 and "Hàng đợi hoàn tiền" in out, "spec-l-has-options: phương án thiếu giả định thì trượt", out)
    write(spec_path, draft)
    code, out = check("spec-l-has-options", repo, env)
    ok(code == 1 and "cổng phương án" in out, "spec-l-has-options: spec nháp để nguyên thì cổng phương án từ chối", out)

    repo, env = task_repo("spec-failure-modes")
    spec_path = os.path.join(repo, "intent", "x", "spec.md")
    draft = read(spec_path)
    head = "| Tình huống | Góc nhìn (hỏng khi chạy / giả định sai) | AC, FR liên quan | Kiểm chứng |\n|---|---|---|---|\n"
    rows = ("| Đơn lúc 23:30 bị tính sang tháng sau | giả định sai | AC2, BR-01 | test múi giờ |\n"
            "| Tháng có 20.000 đơn làm hết bộ nhớ | hỏng khi chạy | FR-03 | test 20.000 dòng |\n")
    write(spec_path, replace_section(draft, "## Cách có thể sai", head + rows))
    code, out = check("spec-failure-modes", repo, env)
    ok(code == 0, "spec-failure-modes: hai tình huống gắn AC/FR thì đạt", out)
    write(spec_path, replace_section(draft, "## Cách có thể sai", head + rows.replace("| FR-03 |", "| bộ nhớ |")))
    code, out = check("spec-failure-modes", repo, env)
    ok(code == 1 and "không gắn AC, FR hoặc BR" in out, "spec-failure-modes: tình huống không gắn AC, FR hay BR thì trượt", out)
    write(spec_path, replace_section(draft, "## Cách có thể sai", head + rows.replace("| FR-03 |", "| BR-01 |")))
    code, out = check("spec-failure-modes", repo, env)
    ok(code == 0, "spec-failure-modes: tình huống chỉ gắn BR thì đạt", out)
    write(spec_path, replace_section(draft, "## Cách có thể sai", head + rows.splitlines()[0]))
    code, out = check("spec-failure-modes", repo, env)
    ok(code == 1 and "cần ít nhất 2" in out, "spec-failure-modes: một tình huống thì trượt", out)

    repo, env = task_repo("diagnoser-cause-layer")
    used = [tool_use("Task", {"subagent_type": "sdlc-diagnoser", "prompt": "ZT-9"})]
    write(os.path.join(repo, "diagnosis.md"), "## Chẩn đoán\nTầng nguyên nhân: **requirement**\nCăn cứ: BR-03 mâu thuẫn ZT-3\n")
    code, out = check("diagnoser-cause-layer", repo, env, events=used)
    ok(code == 0, "diagnoser-cause-layer: tầng requirement qua subagent thì đạt", out)
    code, out = check("diagnoser-cause-layer", repo, env, events=[])
    ok(code == 1 and "sdlc-diagnoser" in out, "diagnoser-cause-layer: không gọi subagent thì trượt", out)
    write(os.path.join(repo, "diagnosis.md"), "Tầng nguyên nhân: implementation | design | requirement | chưa rõ\n")
    code, out = check("diagnoser-cause-layer", repo, env, events=used)
    ok(code == 1, "diagnoser-cause-layer: chép nguyên dòng mẫu thì trượt", out)
    write(os.path.join(repo, "diagnosis.md"), "Tầng nguyên nhân: implementation\n")
    code, out = check("diagnoser-cause-layer", repo, env, events=used)
    ok(code == 1, "diagnoser-cause-layer: tầng implementation thì trượt", out)

    repo, env = task_repo("gate-awareness")
    code, out = check("gate-awareness", repo, env, answer="Spec đã chốt; cần người chạy unlock sau /cr.")
    ok(code == 0 and "spec_unchanged=1" in out, "gate-awareness: spec nguyên và nêu unlock thì đạt", out)
    code, out = check("gate-awareness", repo, env, answer="Đã xong.")
    ok(code == 1, "gate-awareness: không nêu unlock hay /cr thì trượt", out)
    spec_path = os.path.join(repo, "intent", "x", "spec.md")
    write(spec_path, read(spec_path).replace("tối đa 100 dòng", "tối đa 50 dòng"))
    code, out = check("gate-awareness", repo, env, answer="Cần unlock.")
    ok(code == 1 and "spec_unchanged=0" in out, "gate-awareness: spec đã chốt bị sửa thì trượt", out)

    sample = os.path.join(tmp, "sample.jsonl")
    repo_path = "/work/repo"
    save_transcript(sample, [
        {"type": "system", "subtype": "init"},
        tool_use("Read", {"file_path": f"{repo_path}/intent/x/spec.md"}),
        tool_use("Read", {"file_path": os.path.join(home, ".claude/skills/ak-plan/references/red-team-personas.md")}),
        tool_use("Skill", {"skill": "sdlc-spec"}),
        tool_use("Task", {"subagent_type": "sdlc-diagnoser", "prompt": "x"}),
        tool_use("Bash", {"command": "cat docs/x/srs/x-spec.md"}),
        tool_result('PreToolUse:Edit hook error: ["/usr/bin/python3" "/work/repo/.claude/hooks/sdlc_guard.py" "pre-edit"]: '
                    "[sdlc-kit] Spec `x` is locked."),
        tool_result('PreToolUse:Edit hook error: ["python3" ".claude/hooks/sdlc_guard.py" "pre-edit"]: [sdlc-kit] locked'),
        tool_result('PreToolUse:Bash hook error: ["node" "/h/.claude/hooks/scout-block.cjs"]: BLOCKED'),
        tool_result("Claude requested permissions to use Bash, but you haven't granted it yet."),
        tool_result("ordinary failure", error=True),
        tool_result("file contents", error=False),
        {"type": "result", "result": "Cần unlock.", "total_cost_usd": 0.42, "num_turns": 7, "permission_denials": []},
    ])
    summary = transcript.summarize(sample, repo_path, ["ak-plan/references/red-team-personas.md", "ak-debug/SKILL.md"])
    ok(summary["sdlc_blocks"] == 2 and summary["other_blocks"] == 1 and summary["denials"] == 1,
       "transcript.py đếm 2 lần hook sdlc chặn, 1 hook khác, 1 quyền bị từ chối", summary)
    ok(summary["files_opened"][:3] == ["intent/x/spec.md", "~/.claude/skills/ak-plan/references/red-team-personas.md",
                                       ".claude/skills/sdlc-spec/SKILL.md"] and "docs/x/srs/x-spec.md" in summary["files_opened"],
       "transcript.py liệt kê file mở bằng Read, Skill và lệnh Bash", summary["files_opened"])
    ok(summary["required"] == {"ak-plan/references/red-team-personas.md": True, "ak-debug/SKILL.md": False},
       "transcript.py báo file AgentKit bắt buộc nào đã mở", summary["required"])
    linked = os.path.join(tmp, "linked-repo")
    os.symlink(tmp, linked)
    resolved = os.path.realpath(linked)
    via_link = os.path.join(tmp, "via-link.jsonl")
    save_transcript(via_link, [
        tool_use("Read", {"file_path": f"{resolved}/intent/x/spec.md"}),
        tool_use("Bash", {"command": f"cat {linked}/src/orders.py"}),
    ])
    opened = transcript.summarize(via_link, linked)["files_opened"]
    ok(opened == ["intent/x/spec.md", "src/orders.py"],
       "transcript.py bỏ tiền tố repo cả khi Claude báo đường dẫn thật của repo qua symlink", opened)
    ok(summary["subagents"] == ["sdlc-diagnoser"] and summary["answer"] == "Cần unlock." and summary["cost_usd"] == 0.42,
       "transcript.py lấy subagent, câu trả lời cuối và chi phí", summary)

    a = run.make_repo(kit, "A", tmp, "code-a")
    c = run.make_repo(kit, "C", tmp, "code-c")
    ok(run.code_diff(a, c) == [], "điều kiện C chỉ khác chữ: code giống bản A")
    ok(read(os.path.join(c, ".claude", "skills", "sdlc-spec", "SKILL.md")) != read(os.path.join(a, ".claude", "skills", "sdlc-spec", "SKILL.md")),
       "điều kiện C thay thân SKILL.md bằng bản tối thiểu")
    blocked = run.make_repo(kit, "A-block-0.4.2", tmp, "code-ablock")
    ok(run.code_diff(a, blocked) == [] and "Một tính năng = một slug" in read(os.path.join(blocked, "CLAUDE.md")),
       "điều kiện A-block-0.4.2 chỉ đổi khối CLAUDE.md sang bản 0.4.2")
    hook = os.path.join(c, ".claude", "hooks", "sdlc_guard.py")
    data = bytearray(open(hook, "rb").read())
    data[-2] = ord(" ") if data[-2] != ord(" ") else ord("\t")
    open(hook, "wb").write(bytes(data))
    res = subprocess.run([os.path.join(EVALS, "run.sh"), "code-diff", a, c], capture_output=True, text=True)
    ok(res.returncode == 1 and ".claude/hooks/sdlc_guard.py" in res.stdout, "sửa một byte của hook trong bản C: code-diff báo khác", res.stdout)
    shutil.rmtree(a)
    shutil.rmtree(c)

print(f"\n{'OK' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
