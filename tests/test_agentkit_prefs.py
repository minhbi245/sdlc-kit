"""Kiểm thử prefs AgentKit: chỉ đặt khóa đang sai, in đoạn YAML khi `ak` không cho đặt, giữ cách cũ khi `ak` không resolve được.

  python3 tests/test_agentkit_prefs.py
"""
import json
import os
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
fails = 0

STUB_AK = r'''#!/bin/sh
if [ "$1 $2 $3" = "config prefs resolve" ]; then
  [ -n "$STUB_RESOLVE_FAIL" ] && { echo "unknown command" >&2; exit 1; }
  printf '{"schema_version":1,"prefs":%s}\n' "$STUB_PREFS"
  exit 0
fi
if [ "$1 $2 $3" = "config prefs set" ]; then
  echo "$4=$5" >> "$STUB_LOG"
  case " $STUB_REFUSE " in *" $4 "*)
    echo "Error: config prefs: key \"$4\" is not settable" >&2; exit 1;;
  esac
  exit 0
fi
exit 0
'''


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


with tempfile.TemporaryDirectory() as tmp:
    stub_bin = os.path.join(tmp, "bin")
    os.makedirs(stub_bin)
    with open(os.path.join(stub_bin, "ak"), "w", encoding="utf-8") as fh:
        fh.write(STUB_AK)
    os.chmod(os.path.join(stub_bin, "ak"), 0o755)
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    log = os.path.join(tmp, "set.log")
    base_env = {k: v for k, v in os.environ.items() if k != "XDG_CONFIG_HOME"}
    base_env.update(HOME=home, PATH=stub_bin + os.pathsep + os.environ["PATH"], STUB_LOG=log)
    count = 0

    def install(prefs, *args, refuse="", resolve_fail=False):
        global count
        count += 1
        repo = os.path.join(tmp, f"repo{count}")
        os.makedirs(os.path.join(repo, ".claude", "skills", "ak-plan"))
        open(os.path.join(repo, ".claude", "skills", "ak-plan", "SKILL.md"), "w").close()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo)
        subprocess.run(["git", "config", "core.excludesFile", os.devnull], cwd=repo)
        if os.path.exists(log):
            os.remove(log)
        env = dict(base_env, STUB_PREFS=json.dumps(prefs), STUB_REFUSE=refuse)
        if resolve_fail:
            env["STUB_RESOLVE_FAIL"] = "1"
        r = subprocess.run([os.path.join(KIT_ROOT, "install.sh"), "--local", "--jira", "no", *args],
                           cwd=repo, capture_output=True, text=True, env=env)
        calls = open(log, encoding="utf-8").read().split() if os.path.exists(log) else []
        return r, calls

    r, calls = install({})
    ok(r.returncode == 0, "cài với prefs mặc định của AgentKit", r.stdout[-1500:])
    ok(calls == [], "giá trị mặc định đã đúng: không gọi set", calls)
    ok("AgentKit: paths.plans=plans (đã đúng)" in r.stdout and "AgentKit: privacy_block=true (đã đúng)" in r.stdout,
       "báo hai khóa đã đúng", r.stdout[-1500:])
    ok("không đặt được" not in r.stdout, "không còn cảnh báo khi giá trị đã đúng", r.stdout[-1500:])

    r, calls = install({}, "--agentkit-docs", "docs/_engineering",
                       refuse="paths.docs paths.plans privacy_block")
    ok(calls == ["paths.docs=docs/_engineering"], "--agentkit-docs: chỉ đặt paths.docs", calls)
    ok("không đặt được paths.docs=docs/_engineering (đang là docs)" in r.stdout
       and ".agentkit/config.yaml" in r.stdout and "      paths:\n        docs: docs/_engineering" in r.stdout,
       "ak từ chối: in đoạn YAML cần thêm", r.stdout[-1500:])

    r, calls = install({"paths": {"plans": "team-plans"}, "privacyBlock": False})
    ok(sorted(calls) == ["paths.plans=plans", "privacy_block=true"], "khóa đang sai: gọi set", calls)
    ok("AgentKit: paths.plans=plans (project)" in r.stdout and "AgentKit: privacy_block=true (project)" in r.stdout,
       "ak nhận set: báo đã đặt", r.stdout[-1500:])

    r, calls = install({}, resolve_fail=True)
    ok(sorted(calls) == ["paths.plans=plans", "privacy_block=true"], "ak không resolve được: giữ cách cũ, gọi set", calls)

    r, calls = install({}, "--dry-run")
    ok(calls == [] and "[dry] ak config prefs set" not in r.stdout, "dry-run với giá trị đã đúng: không in lệnh set",
       r.stdout[-1500:])

    r, _ = install({})
    repo = os.path.join(tmp, f"repo{count}")
    for skill in ("ba-srs", "ba-userstory", "ba-ac"):
        os.makedirs(os.path.join(repo, ".claude", "skills", skill))
        open(os.path.join(repo, ".claude", "skills", skill, "SKILL.md"), "w").close()
    def doctor(prefs, config_yaml=None, resolve_fail=False):
        path = os.path.join(repo, ".agentkit", "config.yaml")
        if config_yaml is None:
            if os.path.exists(path):
                os.remove(path)
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(config_yaml)
        env = dict(base_env, STUB_PREFS=json.dumps(prefs), STUB_REFUSE="")
        if resolve_fail:
            env["STUB_RESOLVE_FAIL"] = "1"
        return subprocess.run([os.path.join(KIT_ROOT, "doctor.sh")], cwd=repo, capture_output=True, text=True,
                               env=env).stdout

    shared_docs = "BA-Kit và AgentKit cùng dùng docs/"
    split_docs = "AgentKit ghi docs vào docs/_engineering"
    out = doctor({})
    ok(shared_docs in out and "      paths:\n        docs: docs/_engineering" in out
       and "prefs set paths.docs" not in out,
       "doctor: gợi ý đoạn YAML, không gợi ý `ak config prefs set paths.docs`", out[-1500:])
    out = doctor({"paths": {"docs": "docs/_engineering"}})
    ok(split_docs in out, "doctor: đọc paths.docs từ ak config prefs resolve", out[-1500:])
    out = doctor({"docs": {"maxLoc": 800}}, config_yaml="docs:\n  maxLoc: 800\n")
    ok(shared_docs in out, "doctor: khối docs.maxLoc không bị đọc nhầm thành paths.docs", out[-1500:])
    out = doctor({}, config_yaml="docs:\n  maxLoc: 800\npaths:\n  plans: plans\n", resolve_fail=True)
    ok(shared_docs in out, "doctor, ak không resolve được: khối docs.maxLoc trong file không bị đọc nhầm", out[-1500:])
    out = doctor({}, config_yaml="paths:\n  plans: plans\n  docs: docs/_engineering  # tách khỏi BA-Kit\n",
                 resolve_fail=True)
    ok(split_docs in out, "doctor, ak không resolve được: đọc paths.docs trong khối paths của file", out[-1500:])

    out = doctor({})
    ok("[info] " + shared_docs in out and "[warn] " + shared_docs not in out,
       "doctor: docs/ dùng chung chỉ là thông tin, không phải cảnh báo", out[-1500:])
    docs_dir = os.path.join(repo, "docs")
    os.makedirs(os.path.join(docs_dir, "feat", "srs"), exist_ok=True)
    for name in ("OVERVIEW.md", "knowledge-graph.json", os.path.join("feat", "srs", "spec.md")):
        open(os.path.join(docs_dir, name), "w").close()
    out = doctor({})
    ok("--agentkit-docs docs/_engineering" in out and "đã có" not in out,
       "doctor: docs/ chỉ có file của BA-Kit: vẫn gợi ý tách từ đầu", out[-1500:])
    for name in ("codebase-summary.md", "system-architecture.md"):
        open(os.path.join(docs_dir, name), "w").close()
    out = doctor({})
    ok("docs/ đã có 2 file tài liệu của repo (codebase-summary.md, system-architecture.md)" in out
       and "giữ AgentKit ở docs/" in out and "install.sh --agentkit-docs" not in out,
       "doctor: docs/ đã có tài liệu của repo: khuyên giữ AgentKit ở docs/, không gợi ý dời", out[-1500:])

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
