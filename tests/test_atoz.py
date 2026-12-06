"""Kiểm thử cổng /sdlc-atoz (hạng M, L), cấu hình verification và kiểm tra ak-atoz của doctor.

  python3 tests/test_atoz.py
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


def sh(cmd, cwd, env):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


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
    os.makedirs(os.path.join(repo, "src"))
    sh(["git", "init", "-q", "-b", "main"], repo, env)
    sh(["git", "config", "core.excludesFile", os.devnull], repo, env)
    with open(os.path.join(repo, "src", "a.py"), "w", encoding="utf-8") as fh:
        fh.write("x = 1\n")
    r = sh([os.path.join(KIT_ROOT, "install.sh")], repo, env)
    ok(r.returncode == 0, "cài sdlc-kit", r.stdout[-1500:])

    def path(rel):
        return os.path.join(repo, rel)

    def read(rel):
        with open(path(rel), encoding="utf-8") as fh:
            return fh.read()

    def write(rel, text):
        os.makedirs(os.path.dirname(path(rel)), exist_ok=True)
        with open(path(rel), "w", encoding="utf-8") as fh:
            fh.write(text)

    def guard(mode, payload):
        g = dict(env, CLAUDE_PROJECT_DIR=repo)
        res = subprocess.run([sys.executable, path(".claude/hooks/sdlc_guard.py"), mode],
                             input=json.dumps(dict(payload, cwd=repo)), capture_output=True, text=True, env=g)
        return res.returncode, res.stderr

    def prompt(text):
        return guard("prompt", {"prompt": text})

    def skill(name, args):
        return guard("pre-skill", {"tool_name": "Skill", "tool_input": {"skill": name, "args": args}})

    def trace(*args):
        res = sh([sys.executable, path(".sdlc/bin/sdlc_trace.py"), "--root", repo, *args], repo, env)
        return res.returncode, res.stdout + res.stderr

    ok(os.path.exists(path(".claude/skills/sdlc-atoz/SKILL.md")), "kit cài skill sdlc-atoz")
    cfg = json.loads(read(".sdlc/config.json"))
    ok(cfg.get("verification") == {"tests": "ak-test", "app": "auto"}, "config có verification mặc định", cfg.get("verification"))

    def feature(slug, risk=False):
        tmpl = read("intent/_template/intent.md")
        write(f"intent/{slug}/intent.md", tmpl.replace("id: feature-slug", f"id: {slug}").replace("status: draft ", "status: accepted "))
        write(f"docs/{slug}/srs/{slug}-spec.md", "# SRS\nFR-01 Do the thing\n")
        write(f"docs/{slug}/srs/{slug}-srs-review.md", "# SRS review\nVerdict: PASS\n")
        spec = read("intent/_template/spec.md")
        if risk:
            spec = spec.replace("risk: []  ", "risk: [payment]  ").replace("| <phương án A> |", "| Dùng lại luồng hiện có |").replace("| <phương án B> |", "| Viết luồng mới |")
        write(f"intent/{slug}/spec.md", spec)

    M, L = "export-csv", "payments"
    feature(M)
    feature(L, risk=True)

    code, err = prompt("/sdlc-atoz")
    ok(code == 2 and "feature" in err, "/sdlc-atoz không có tính năng: bị chặn", err)
    code, err = prompt("/sdlc-atoz khong-ton-tai")
    ok(code == 2, "/sdlc-atoz với tính năng không tồn tại: bị chặn", err)
    code, err = prompt(f"/sdlc-atoz {M}")
    ok(code == 2 and "not locked" in err, "hạng M chưa chốt: /sdlc-atoz bị chặn (không có ngoại lệ như /ak-plan)", err)
    code, err = skill("sdlc-atoz", M)
    ok(code == 2, "Claude tự gọi skill sdlc-atoz khi chưa chốt: bị chặn", err)

    code, out = trace("lock", M, "--by", "Tester")
    ok(code == 0, "chốt spec hạng M", out)
    for text in (f"/sdlc-atoz {M}", f"/sdlc-atoz intent/{M}/spec.md", f"/sdlc-atoz {M} --yagni"):
        code, err = prompt(text)
        ok(code == 0, f"hạng M đã chốt: `{text}` được phép", err)
    code, err = skill("sdlc-kit:sdlc-atoz", M)
    ok(code == 0, "hạng M đã chốt: skill có namespace được phép", err)

    ok(cfg.get("ba_contact") == {"name": "", "account_id": ""}, "config có ba_contact rỗng", cfg.get("ba_contact"))
    issue_ref = f"intent/{M}/issue-ref.md"
    code, err = guard("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": path(issue_ref), "content": "ZT-1 o/r#5 u\n"}})
    ok(code == 0, "Claude được ghi issue-ref.md sau khi chốt", err)
    write(issue_ref, "ZT-1 secuwall-com/repo#5 https://github.com/secuwall-com/repo/issues/5\n")
    code, out = trace("check", M)
    ok(code == 0 and "DRIFT" not in out, "ghi issue-ref.md sau khi chốt không gây DRIFT", out)

    write(f"docs/{M}/srs/{M}-spec.md", "# SRS\nFR-01 Changed\n")
    code, err = prompt(f"/sdlc-atoz {M}")
    ok(code == 2 and "changed after the spec was locked" in err, "DRIFT: /sdlc-atoz bị chặn", err)

    code, out = trace("lock", L, "--by", "Tester")
    ok(code == 0, "chốt spec hạng L", out)
    code, err = prompt(f"/sdlc-atoz {L}")
    ok(code == 2 and "approve-plan" in err, "hạng L chưa duyệt plan: /sdlc-atoz bị chặn", err)
    write(f"plans/261130-{L}/plan.md", "# Plan\nPhase 1\n")
    write(f"intent/{L}/plan-ref.md", f"plans/261130-{L}/plan.md\n")
    code, out = trace("approve-plan", L, "--by", "Tester")
    ok(code == 0, "duyệt plan hạng L", out)
    code, err = prompt(f"/sdlc-atoz {L}")
    ok(code == 0, "hạng L đã duyệt plan: /sdlc-atoz được phép", err)
    write(f"plans/261130-{L}/plan.md", "# Plan\nPhase 1\nPhase 2 added after approval\n")
    code, err = prompt(f"/sdlc-atoz {L}")
    ok(code == 2 and "changed after it was approved" in err, "hạng L: plan sửa sau khi duyệt thì /sdlc-atoz bị chặn", err)

    cfg["gated_commands"] = ["ak-plan", "ak-cook"]
    write(".sdlc/config.json", json.dumps(cfg, indent=2))
    code, err = prompt(f"/sdlc-atoz {L}")
    ok(code == 2, "config cũ không liệt kê sdlc-atoz: vẫn bị cổng", err)

    r = sh([os.path.join(KIT_ROOT, "doctor.sh")], repo, env)
    ok("ak-atoz" in r.stdout and "/sdlc-atoz" in r.stdout and r.returncode == 0,
       "doctor cảnh báo (không fail) khi thiếu ak-atoz", r.stdout[-1500:])
    ok("phương pháp mượn" not in r.stdout and "Không thấy AgentKit" in r.stdout,
       "không có AgentKit: doctor giữ dòng info, không cảnh báo file mượn", r.stdout[-1500:])
    ref_dir = os.path.join(home, ".claude", "skills", "ak-atoz", "references")
    os.makedirs(ref_dir)
    for name in ("autonomous-orchestration.md", "prerequisites-checklist.md"):
        open(os.path.join(ref_dir, name), "w").close()
    open(os.path.join(home, ".claude", "skills", "ak-atoz", "SKILL.md"), "w").close()
    r = sh([os.path.join(KIT_ROOT, "doctor.sh")], repo, env)
    ok("có ak-atoz cho /sdlc-atoz" in r.stdout, "doctor thấy ak-atoz ở scope user", r.stdout[-1500:])
    ok(r.stdout.count("phương pháp mượn") == 2 and "/sdlc-spec" in r.stdout and "sdlc-diagnoser" in r.stdout,
       "có AgentKit mà thiếu file mượn: doctor cảnh báo cho /sdlc-spec và sdlc-diagnoser", r.stdout[-1500:])

    user_skills = os.path.join(home, ".claude", "skills")
    personas = os.path.join(user_skills, "ak-plan", "references", "red-team-personas.md")
    debugging = os.path.join(user_skills, "ak-debug", "references", "systematic-debugging.md")
    for path, text in ((personas, "| **Failure Mode Analyst** | x |\n| **Assumption Destroyer** | x |\n"),
                       (debugging, "## Phase 1: Root Cause\n## Phase 2: Pattern\n## Phase 3: Hypothesis\n")):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    r = sh([os.path.join(KIT_ROOT, "doctor.sh")], repo, env)
    ok("phương pháp mượn" not in r.stdout and "có ak-plan/references/red-team-personas.md" in r.stdout
       and "có ak-debug/references/systematic-debugging.md" in r.stdout,
       "đủ file và mục mượn: doctor không cảnh báo", r.stdout[-1500:])
    with open(personas, "w", encoding="utf-8") as fh:
        fh.write("| **Failure Analyst** | x |\n| **Assumption Destroyer** | x |\n")
    r = sh([os.path.join(KIT_ROOT, "doctor.sh")], repo, env)
    ok(r.stdout.count("phương pháp mượn") == 1 and "Failure Mode Analyst" in r.stdout and "/sdlc-spec" in r.stdout,
       "mục Failure Mode Analyst bị đổi tên: doctor cảnh báo cho /sdlc-spec", r.stdout[-1500:])
    os.remove(personas)
    r = sh([os.path.join(KIT_ROOT, "doctor.sh")], repo, env)
    ok(r.stdout.count("phương pháp mượn") == 1 and "red-team-personas.md" in r.stdout and r.returncode == 0,
       "xóa red-team-personas.md: doctor cảnh báo, không fail", r.stdout[-1500:])
    os.remove(debugging)
    with open(debugging, "w", encoding="utf-8") as fh:
        fh.write("## Phase 1: Root Cause\n## Phase 2: Pattern\n")
    r = sh([os.path.join(KIT_ROOT, "doctor.sh")], repo, env)
    ok("## Phase 3" in r.stdout and "sdlc-diagnoser" in r.stdout, "thiếu Phase 3: doctor cảnh báo cho sdlc-diagnoser",
       r.stdout[-1500:])

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
