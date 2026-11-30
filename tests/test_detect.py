"""Kiểm thử phát hiện BA-Kit và AgentKit ở scope project (<repo>/.claude/skills) và scope user (~/.claude/skills).

  python3 tests/test_detect.py
"""
import contextlib
import importlib.util
import io
import os
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
fails = 0


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def load_kit():
    spec = importlib.util.spec_from_file_location("sdlc_kit", os.path.join(KIT_ROOT, "lib", "sdlc_kit.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def add_skills(base, names):
    for name in names:
        os.makedirs(os.path.join(base, ".claude", "skills", name), exist_ok=True)
        with open(os.path.join(base, ".claude", "skills", name, "SKILL.md"), "w", encoding="utf-8") as fh:
            fh.write(f"---\nname: {name}\n---\n")


def fresh(tmp, label):
    home = os.path.join(tmp, label, "home")
    repo = os.path.join(tmp, label, "repo")
    os.makedirs(home)
    os.makedirs(repo)
    os.environ["HOME"] = home
    return home, repo


kit = load_kit()
BA_PREFIXED = ["ba-srs", "ba-user-flow", "ba-userstory", "ba-ac", "ba-gap", "ba-jira", "ba-cr", "ba-doc-drift",
               "ba-brainstorm"]
AK = ["ak-plan", "ak-cook", "ak-test", "ak-code-review", "ak-ship"]

with tempfile.TemporaryDirectory() as tmp:
    home, repo = fresh(tmp, "none")
    ok(not kit.detect_bakit(repo)["present"], "không có BA-Kit ở đâu: không nhận")
    ok(not kit.agentkit_present(kit.detect_agentkit(repo)), "không có AgentKit ở đâu: không nhận")

    home, repo = fresh(tmp, "user-prefixed")
    add_skills(home, BA_PREFIXED + AK)
    bk = kit.detect_bakit(repo)
    ok(bk["present"], "BA-Kit ở ~/.claude/skills với tiền tố ba-: nhận", bk)
    ok(bk["commands"].get("srs") == "ba-srs", "tên lệnh thật của srs là ba-srs", bk)
    ok(bk["scopes"] == ["user"], "BA-Kit ghi nhận scope user", bk)
    ak = kit.detect_agentkit(repo)
    ok(kit.agentkit_present(ak), "AgentKit ở ~/.claude/skills: nhận", ak)
    ok(all(s in ak["skills"] for s in AK), "đủ ak-plan/ak-cook/ak-test/ak-code-review/ak-ship", ak)
    ok(ak["scopes"] == ["user"], "AgentKit ghi nhận scope user", ak)

    home, repo = fresh(tmp, "project-plain")
    add_skills(repo, ["srs", "userstory", "ac", "gap"])
    bk = kit.detect_bakit(repo)
    ok(bk["present"] and bk["commands"].get("srs") == "srs" and bk["scopes"] == ["project"],
       "BA-Kit ở repo, tên không tiền tố: vẫn nhận như cũ", bk)

    home, repo = fresh(tmp, "both")
    add_skills(home, BA_PREFIXED)
    add_skills(repo, ["srs"])
    bk = kit.detect_bakit(repo)
    ok(bk["commands"].get("srs") == "srs", "scope project được ưu tiên hơn scope user", bk)
    ok(bk["scopes"] == ["project", "user"], "ghi nhận cả hai scope", bk)

    home, repo = fresh(tmp, "too-few")
    add_skills(home, ["ba-srs", "ba-ac"])
    ok(not kit.detect_bakit(repo)["present"], "chỉ 2 skill BA-Kit: chưa đủ để nhận (ngưỡng 3 như cũ)")

    home, repo = fresh(tmp, "home-is-repo")
    add_skills(home, BA_PREFIXED + AK)
    bk = kit.detect_bakit(home)
    ok(bk["scopes"] == ["project"], "repo chính là HOME: không đếm trùng hai scope", bk)

    home, repo = fresh(tmp, "doctor")
    add_skills(home, BA_PREFIXED + AK)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        kit.doctor(repo)
    text = out.getvalue()
    ok("không thấy /ak-plan" not in text and "có /ak-plan" in text, "doctor: thấy /ak-plan ở scope user", text)
    ok("có /ba-srs" in text and "không thấy /srs" not in text, "doctor: báo đúng tên /ba-srs", text)
    ok("Không thấy BA-Kit" not in text, "doctor: không báo thiếu BA-Kit", text)

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
