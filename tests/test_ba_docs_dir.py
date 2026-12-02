"""Kiểm thử thư mục tài liệu BA theo repo (docs_dir trong .ba-kit/config): installer, exclude local, trace, hook, doctor.

  python3 tests/test_ba_docs_dir.py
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


def read(repo, rel):
    try:
        with open(os.path.join(repo, rel), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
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

    def new_repo(name):
        repo = os.path.join(tmp, name)
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, env=env)
        subprocess.run(["git", "config", "core.excludesFile", os.devnull], cwd=repo, env=env)
        return repo

    def kit(cmd, repo, *args):
        return subprocess.run([os.path.join(KIT_ROOT, cmd), *args], cwd=repo, capture_output=True, text=True, env=env)

    def install(repo, *args):
        return kit("install.sh", repo, "--local", "--jira", "no", "--agentkit", "no", *args)

    def trace(repo, *args):
        return subprocess.run([sys.executable, os.path.join(repo, ".sdlc", "bin", "sdlc_trace.py"), *args],
                              cwd=repo, capture_output=True, text=True, env=env)

    def hook(repo, mode, payload):
        payload = dict(payload, cwd=repo, permission_mode="default")
        res = subprocess.run([sys.executable, os.path.join(repo, ".claude", "hooks", "sdlc_guard.py"), mode],
                             input=json.dumps(payload), capture_output=True, text=True,
                             env=dict(env, CLAUDE_PROJECT_DIR=repo))
        return res.returncode, res.stderr + res.stdout

    def edit(repo, rel):
        return hook(repo, "pre-edit", {"tool_name": "Edit", "tool_input": {
            "file_path": os.path.join(repo, rel), "old_string": "a", "new_string": "b"}})

    def bash(repo, cmd):
        return hook(repo, "pre-bash", {"tool_name": "Bash", "tool_input": {"command": cmd}})

    def prompt(repo, text):
        return hook(repo, "prompt", {"prompt": text})

    def exclude_block(repo):
        text = read(repo, ".git/info/exclude") or ""
        start, end = text.find("# sdlc-kit:start"), text.find("# sdlc-kit:end")
        return text[start:end].splitlines() if start >= 0 else []

    def untracked(repo):
        out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=repo,
                             capture_output=True, text=True, env=env).stdout
        return [line[3:] for line in out.splitlines() if line.startswith("?? ")]

    print("-- không có .ba-kit/config: giữ hành vi cũ")
    plain = new_repo("plain")
    r = install(plain)
    ok(r.returncode == 0, "cài --local", r.stdout[-1500:])
    lines = exclude_block(plain)
    ok("/docs/" in lines and "/.ba-kit/" not in lines, "exclude vẫn ẩn /docs/, không thêm /.ba-kit/", lines)
    ok(not os.path.exists(os.path.join(plain, ".ba-kit")), "không tạo .ba-kit/")
    cfg = json.loads(read(plain, ".sdlc/config.json"))
    ok("{docs}/{feature}/srs/**" in cfg["trace_sources"] and cfg["srs_review_path"].startswith("{docs}/"),
       "seed ghi {docs}/ trong trace_sources và srs_review_path", cfg)
    write(plain, "docs/f/srs/a.md", "srs\n")
    ok(trace(plain, "sources", "f").stdout.split() == ["docs/f/srs/a.md"], "sources đọc docs/f/",
       trace(plain, "sources", "f").stdout)
    write(plain, "docs/f/srs/ba/v1.md", "a\n")
    ok(edit(plain, "docs/f/srs/ba/v1.md")[0] == 2, "hook chặn sửa docs/f/srs/ba/v1.md")
    ok(bash(plain, "rm docs/f/srs/ba/v1.md")[0] == 2, "hook chặn rm docs/f/srs/ba/v1.md")
    r = kit("doctor.sh", plain)
    ok("Tài liệu BA: docs/ (mặc định)" in r.stdout and "self-test: bản chụp SRS" in r.stdout,
       "doctor: thư mục BA mặc định, self-test pass", r.stdout[-2000:])
    skill = read(plain, ".claude/skills/sdlc-intake/SKILL.md") or ""
    ok("`docs/<feature>/`" in skill and "{docs}" not in skill, "skill cài sẵn đường dẫn docs/", skill[:400])
    ok("Skill và template sdlc-kit đã cài theo thư mục tài liệu BA hiện tại" in r.stdout,
       "doctor: skill cài đúng thư mục BA", r.stdout[-2000:])

    print("-- --dry-run --ba-docs: không ghi gì")
    dry = new_repo("dry")
    r = install(dry, "--dry-run", "--ba-docs", "requirements")
    ok(r.returncode == 0, "dry-run rc 0", r.stdout[-1500:])
    ok(not os.path.exists(os.path.join(dry, ".ba-kit")) and not os.path.exists(os.path.join(dry, ".sdlc")),
       "dry-run không tạo .ba-kit/ hay .sdlc/", os.listdir(dry))

    print("-- --ba-docs requirements trên repo có docs/ của repo")
    req = new_repo("req")
    write(req, "docs/codebase-summary.md", "# AgentKit\n")
    r = install(req, "--ba-docs", "requirements")
    ok(r.returncode == 0, "cài --local --ba-docs requirements", r.stdout[-1500:])
    ok(read(req, ".ba-kit/config") == "docs_dir=requirements\n", ".ba-kit/config có docs_dir=requirements",
       read(req, ".ba-kit/config"))
    lines = exclude_block(req)
    ok("/requirements/" in lines and "/.ba-kit/" in lines and "/docs/" not in lines,
       "exclude có /requirements/, /.ba-kit/, không có /docs/", lines)
    write(req, "docs/x.md", "x\n")
    write(req, "requirements/f/srs/srs.md", "srs\n")
    seen = untracked(req)
    ok("docs/x.md" in seen and "docs/codebase-summary.md" in seen, "git status thấy file trong docs/", seen)
    ok(not any(p.startswith(("requirements/", ".ba-kit/")) for p in seen),
       "git status không thấy requirements/ và .ba-kit/", seen)
    ok("`requirements/`" in (read(req, "CLAUDE.local.md") or ""), "CLAUDE.local.md nêu requirements/ là file của kit")
    ok("{docs}" not in (read(req, "CLAUDE.local.md") or ""), "CLAUDE.local.md không còn {docs}")
    rendered = {rel: read(req, rel) or "" for rel in (
        ".claude/skills/sdlc-intake/SKILL.md", ".claude/skills/sdlc-srs-review/SKILL.md",
        "intent/_template/intent.md", "intent/_template/spec.md")}
    ok(all("{docs}" not in text and "requirements/" in text for text in rendered.values()),
       "skill và template cài sẵn requirements/, không còn {docs}",
       [rel for rel, text in rendered.items() if "{docs}" in text or "requirements/" not in text])
    ok("`requirements/<feature>/`" in rendered[".claude/skills/sdlc-intake/SKILL.md"],
       "sdlc-intake ghi requirements/<feature>/")
    ok("{docs}" in (read(req, ".claude/hooks/sdlc_guard.py") or "") and
       "{docs}" in (read(req, ".sdlc/config.json") or ""),
       "hook và config.json giữ {docs} để đọc lúc chạy")
    manifest = json.loads(read(req, ".sdlc/manifest.json") or "{}")
    ok(manifest.get("ba_docs") == "requirements", "manifest ghi ba_docs=requirements", manifest.get("ba_docs"))
    r = install(req, "--ba-docs", "requirements")
    ok(r.returncode == 0 and "đã đúng" in r.stdout and read(req, ".ba-kit/config") == "docs_dir=requirements\n",
       "chạy lại --ba-docs requirements: không đổi gì", r.stdout[-1500:])
    write(req, ".ba-kit/config", "language=vi\ndocs_dir=requirements\n")
    r = install(req, "--ba-docs", "requirements")
    ok(read(req, ".ba-kit/config") == "language=vi\ndocs_dir=requirements\n", "giữ các khóa khác của .ba-kit/config",
       read(req, ".ba-kit/config"))

    write(req, "docs/f/srs/ba/v1.md", "a\n")
    write(req, "docs/f/srs/other.md", "docs\n")
    out = trace(req, "sources", "f").stdout.split()
    ok(out == ["requirements/f/srs/srs.md"], "sources đọc requirements/f/, bỏ qua docs/f/", out)
    write(req, "intent/f/intent.md", "---\nid: f\nstatus: accepted\n---\n# Intent\n")
    write(req, "intent/f/spec.md", "---\nstatus: draft\ntier: M\n---\n# Spec\n")
    write(req, "docs/f/srs/f-srs-review.md", "Verdict: PASS\n")
    r = trace(req, "lock", "f", "--by", "Lan")
    ok(r.returncode == 1 and "requirements/f/srs/f-srs-review.md" in r.stdout,
       "lock không đọc review ở docs/f/ khi thư mục BA là requirements", r.stdout)
    write(req, "requirements/f/srs/f-srs-review.md", "Verdict: PASS\n")
    r = trace(req, "lock", "f", "--by", "Lan")
    ok(r.returncode == 0, "lock đọc verdict ở requirements/f/srs/", r.stdout)
    lock = json.loads(read(req, "intent/f/spec.lock.json") or "{}")
    ok("requirements/f/srs/srs.md" in lock.get("files", {}), "lock ghi requirements/f/srs/srs.md", lock.get("files"))
    ok(trace(req, "check", "f").returncode == 0, "check khớp sau lock")
    write(req, "docs/f/srs/other.md", "changed\n")
    ok(trace(req, "check", "f").returncode == 0, "sửa docs/f/ không làm drift")
    write(req, "requirements/f/srs/srs.md", "changed\n")
    r = trace(req, "check", "f")
    ok(r.returncode == 1 and "requirements/f/srs/srs.md" in r.stdout, "sửa requirements/f/ báo DRIFT", r.stdout)
    write(req, "requirements/f/srs/srs.md", "srs\n")

    write(req, "requirements/f/srs/ba/v1.md", "a\n")
    code, err = edit(req, "requirements/f/srs/ba/v1.md")
    ok(code == 2 and "SRS snapshot" in err, "hook chặn sửa requirements/f/srs/ba/v1.md", err)
    ok(edit(req, "docs/f/srs/ba/v1.md")[0] == 0, "hook cho sửa docs/f/srs/ba/v1.md (không còn là bản chụp)")
    ok(bash(req, "rm requirements/f/srs/ba/v1.md")[0] == 2, "hook chặn rm requirements/f/srs/ba/v1.md")
    ok(bash(req, "echo x >> requirements/f/srs/ba/v2.md")[0] == 2, "hook chặn ghi bằng shell vào requirements/f/srs/ba/")
    ok(bash(req, "rm docs/f/srs/ba/v1.md")[0] == 0, "hook cho rm docs/f/srs/ba/v1.md")
    write(req, "intent/g/intent.md", "---\nid: g\nstatus: draft\n---\n# Intent\n")
    code, err = prompt(req, "/ak-plan requirements/g/srs/spec.md")
    ok(code == 2 and "`g`" in err, "/ak-plan requirements/g/... nhận ra tính năng g chưa chốt", err)
    ok(prompt(req, "/ak-plan docs/g/srs/spec.md")[0] == 0, "/ak-plan docs/g/... không còn gắn với tính năng")

    r = kit("doctor.sh", req)
    ok("Tài liệu BA: requirements/ (docs_dir trong .ba-kit/config)" in r.stdout,
       "doctor in thư mục BA từ .ba-kit/config", r.stdout[-2000:])
    ok("self-test: bản chụp SRS" in r.stdout and "self-test LỖI" not in r.stdout,
       "doctor self-test bản chụp ở requirements/", r.stdout[-2000:])
    ok("còn ghi cứng docs/" not in r.stdout, "doctor không cảnh báo nguồn chốt", r.stdout[-2000:])
    ok("Skill và template sdlc-kit đã cài theo thư mục tài liệu BA hiện tại" in r.stdout,
       "doctor: skill cài đúng requirements/", r.stdout[-2000:])

    print("-- đổi docs_dir sau khi cài: doctor nhắc cài lại, cài lại điền thư mục mới")
    moved = new_repo("moved")
    install(moved)
    write(moved, ".ba-kit/config", "docs_dir=product/req\n")
    r = kit("doctor.sh", moved)
    ok("được cài cho docs/ nhưng docs_dir giờ là product/req" in r.stdout, "doctor cảnh báo skill cài cho docs/",
       r.stdout[-2000:])
    r = install(moved)
    skill = read(moved, ".claude/skills/sdlc-intake/SKILL.md") or ""
    ok(r.returncode == 0 and "`product/req/<feature>/`" in skill and "`docs/<feature>/`" not in skill,
       "cài lại điền product/req/ vào skill", r.stdout[-1500:])
    ok("bỏ qua .claude/skills/sdlc-intake/SKILL.md" not in r.stdout, "cài lại không coi skill là file sửa tay",
       r.stdout[-1500:])
    r = kit("doctor.sh", moved)
    ok("Skill và template sdlc-kit đã cài theo thư mục tài liệu BA hiện tại" in r.stdout,
       "doctor hết cảnh báo sau khi cài lại", r.stdout[-2000:])

    print("-- docs_dir sai: chặn ghi, báo lỗi, không lặng lẽ dùng docs")
    bad = new_repo("bad")
    r = install(bad)
    for value in ("../x", "/abs", "req/", "a/../b", "", "~/x", "C:/x", "a\\b"):
        write(bad, ".ba-kit/config", f"docs_dir={value}\n")
        r = trace(bad, "sources", "f")
        ok(r.returncode == 2 and "[err]" in r.stdout and ".ba-kit/config" in r.stdout,
           f"trace báo lỗi với docs_dir={value!r}", r.stdout + r.stderr)
    write(bad, ".ba-kit/config", "docs_dir=../x\n")
    code, err = edit(bad, "src/app.py")
    ok(code == 2 and ".ba-kit/config" in err, "hook chặn mọi lần sửa file", err)
    code, err = bash(bad, "echo x > notes.txt")
    ok(code == 2 and ".ba-kit/config" in err, "hook chặn lệnh shell có ghi", err)
    ok(bash(bad, "cat .ba-kit/config")[0] == 0, "hook cho lệnh chỉ đọc")
    code, err = prompt(bad, "/ak-plan docs/f/srs/spec.md")
    ok(code == 2 and ".ba-kit/config" in err, "hook chặn lệnh có cổng", err)
    r = kit("doctor.sh", bad)
    ok(r.returncode != 0 and ".ba-kit/config" in r.stdout, "doctor báo lỗi", r.stdout[-2000:])
    r = install(bad)
    ok(r.returncode == 1 and ".ba-kit/config" in r.stdout, "install dừng với rc 1", r.stdout[-1500:])
    r = install(bad, "--ba-docs", "../y")
    ok(r.returncode == 1 and read(bad, ".ba-kit/config") == "docs_dir=../x\n", "--ba-docs sai: rc 1, không ghi",
       r.stdout[-1500:])

    def lock_feature(repo, f, docs="docs"):
        write(repo, f"intent/{f}/intent.md", f"---\nid: {f}\nstatus: accepted\n---\n# Intent\n")
        write(repo, f"intent/{f}/spec.md", "---\nstatus: draft\ntier: M\n---\n# Spec\n")
        write(repo, f"{docs}/{f}/srs/{f}-spec.md", f"srs {f}\n")
        write(repo, f"{docs}/{f}/srs/{f}-srs-review.md", "Verdict: PASS\n")
        return trace(repo, "lock", f, "--by", "Lan")

    def snapshot(repo):
        return sorted(os.path.relpath(os.path.join(d, n), repo) for top in ("docs", "requirements", "intent")
                      for d, _, names in os.walk(os.path.join(repo, top)) for n in names)

    print("-- docs/ đã có tài liệu BA: --ba-docs chuyển sang thư mục mới")
    mig = new_repo("mig")
    install(mig)
    write(mig, "docs/codebase-summary.md", "# AgentKit\n")
    write(mig, "docs/OVERVIEW.md", "overview\n")
    write(mig, "docs/_shared/jira-map.md", "map\n")
    write(mig, "docs/f/srs/ba/v1.md", "ba v1\n")
    write(mig, "docs/f/userstories/us.md", "us\n")
    ok(lock_feature(mig, "f").returncode == 0, "chốt f trước khi chuyển")
    ok(lock_feature(mig, "g").returncode == 0, "chốt g trước khi chuyển")
    write(mig, "docs/g/srs/g-spec.md", "sửa sau khi chốt\n")
    write(mig, "intent/h/intent.md", "---\nid: h\nstatus: draft\n---\n# Intent\n")
    write(mig, "docs/h/notes.md", "notes\n")
    lock_g_before = read(mig, "intent/g/spec.lock.json")

    before = snapshot(mig)
    r = install(mig, "--dry-run", "--ba-docs", "requirements")
    ok(r.returncode == 0 and "chuyển docs/f/ → requirements/f/" in r.stdout and "chuyển docs/h/ → requirements/h/" in r.stdout
       and "chuyển docs/OVERVIEW.md → requirements/OVERVIEW.md" in r.stdout, "dry-run in từng cặp nguồn → đích",
       r.stdout[-2500:])
    ok("intent/f/spec.lock.json: đổi" in r.stdout and "intent/g/spec.lock.json: giữ nguyên" in r.stdout,
       "dry-run in lock sẽ đổi và lock sẽ DRIFT", r.stdout[-2500:])
    ok(snapshot(mig) == before and not os.path.exists(os.path.join(mig, ".ba-kit")), "dry-run không chuyển gì")

    r = install(mig, "--ba-docs", "requirements")
    ok(r.returncode == 0, "--ba-docs requirements chuyển xong, rc 0", r.stdout[-2500:])
    ok(read(mig, ".ba-kit/config") == "docs_dir=requirements\n", "ghi docs_dir=requirements")
    ok(all(read(mig, rel) is not None for rel in ("requirements/f/srs/f-spec.md", "requirements/f/srs/ba/v1.md",
                                                     "requirements/f/userstories/us.md", "requirements/_shared/jira-map.md",
                                                     "requirements/OVERVIEW.md", "requirements/h/notes.md",
                                                     "requirements/g/srs/g-spec.md")),
       "tài liệu BA nằm ở requirements/", snapshot(mig))
    ok([p for p in snapshot(mig) if p.startswith("docs")] == ["docs/codebase-summary.md"],
       "docs/ chỉ còn codebase-summary.md của AgentKit", snapshot(mig))
    lock_f = json.loads(read(mig, "intent/f/spec.lock.json"))
    ok("requirements/f/srs/f-spec.md" in lock_f["files"] and "requirements/f/srs/ba/v1.md" in lock_f["files"]
       and not [k for k in lock_f["files"] if k.startswith("docs/")] and lock_f["locked_by"] == "Lan",
       "lock f đổi mọi khóa docs/ sang requirements/, giữ người chốt", lock_f)
    ok(trace(mig, "check", "f").returncode == 0, "check f khớp sau khi chuyển", trace(mig, "check", "f").stdout)
    ok("**MOVE**" in (read(mig, "intent/f/lock-log.md") or "") and "docs/ → requirements/" in read(mig, "intent/f/lock-log.md"),
       "lock-log.md của f có dòng MOVE", read(mig, "intent/f/lock-log.md"))
    ok(read(mig, "intent/g/spec.lock.json") == lock_g_before and "**MOVE**" not in (read(mig, "intent/g/lock-log.md") or ""),
       "lock g không khớp hash: giữ nguyên, không ghi MOVE")
    ok(trace(mig, "check", "g").returncode == 1, "check g báo DRIFT")
    ok("check f: khớp" in r.stdout and "check g: DRIFT" in r.stdout, "install in kết quả check từng tính năng",
       r.stdout[-2500:])
    ok(edit(mig, "requirements/f/srs/ba/v1.md")[0] == 2, "hook bảo vệ bản chụp ở chỗ mới")

    before = snapshot(mig)
    lock_f_text = read(mig, "intent/f/spec.lock.json")
    r = install(mig, "--ba-docs", "requirements")
    ok(r.returncode == 0 and "đã đúng" in r.stdout and snapshot(mig) == before
       and read(mig, "intent/f/spec.lock.json") == lock_f_text, "chạy lại lần hai: không đổi gì", r.stdout[-1500:])

    r = install(mig, "--ba-docs", "docs")
    ok(r.returncode == 0 and read(mig, "docs/f/srs/f-spec.md") is not None
       and not os.path.exists(os.path.join(mig, "requirements")), "--ba-docs docs chuyển ngược về docs/", r.stdout[-2000:])
    ok(trace(mig, "check", "f").returncode == 0 and read(mig, "intent/f/lock-log.md").count("**MOVE**") == 2,
       "chuyển ngược: check f khớp, thêm một dòng MOVE")

    print("-- chuyển: dừng khi đích có file trùng tên")
    clash = new_repo("clash")
    install(clash)
    write(clash, "docs/f/srs/a.md", "docs\n")
    write(clash, "requirements/f/srs/a.md", "đã có\n")
    before = snapshot(clash)
    r = install(clash, "--ba-docs", "requirements")
    ok(r.returncode == 1 and "trùng tên" in r.stdout and "requirements/f/srs/a.md" in r.stdout,
       "đích có file trùng tên: rc 1, nêu file", r.stdout[-1500:])
    ok(snapshot(clash) == before and not os.path.exists(os.path.join(clash, ".ba-kit")), "không chuyển, không ghi config")

    print("-- chuyển: file BA đang nằm trong git")
    tracked = new_repo("tracked")
    install(tracked)
    ok(lock_feature(tracked, "f").returncode == 0, "chốt f")
    subprocess.run(["git", "add", "-f", "docs"], cwd=tracked, env=env)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "docs"], cwd=tracked, env=env)
    before = snapshot(tracked)
    r = install(tracked, "--ba-docs", "requirements")
    ok(r.returncode == 1 and "nằm trong git" in r.stdout and "mkdir -p requirements" in r.stdout
       and "git mv docs/f requirements/f" in r.stdout,
       "file BA trong git: rc 1, gợi ý git mv", r.stdout[-1500:])
    ok(snapshot(tracked) == before and not os.path.exists(os.path.join(tracked, ".ba-kit")), "không chuyển, không ghi config")
    os.makedirs(os.path.join(tracked, "requirements"))
    subprocess.run(["git", "mv", "docs/f", "requirements/f"], cwd=tracked, env=env)
    r = install(tracked, "--ba-docs", "requirements")
    lock_f = json.loads(read(tracked, "intent/f/spec.lock.json"))
    ok(r.returncode == 0 and "requirements/f/srs/f-spec.md" in lock_f["files"]
       and not [k for k in lock_f["files"] if k.startswith("docs/")],
       "sau git mv, chạy lại: đổi khóa lock theo hash", r.stdout[-1500:])
    ok(trace(tracked, "check", "f").returncode == 0 and "**MOVE**" in read(tracked, "intent/f/lock-log.md"),
       "sau git mv: check khớp, có MOVE")

    print("-- config cũ ghi cứng docs/")
    old = new_repo("old")
    r = install(old)
    cfg = json.loads(read(old, ".sdlc/config.json"))
    cfg["trace_sources"] = [s.replace("{docs}/", "docs/") for s in cfg["trace_sources"]]
    cfg["srs_review_path"] = cfg["srs_review_path"].replace("{docs}/", "docs/")
    write(old, ".sdlc/config.json", json.dumps(cfg, indent=2) + "\n")
    write(old, ".ba-kit/config", "docs_dir=requirements\n")
    r = kit("doctor.sh", old)
    ok("còn ghi cứng docs/" in r.stdout, "doctor cảnh báo nguồn chốt ghi cứng docs/", r.stdout[-2000:])
    r = install(old)
    cfg = json.loads(read(old, ".sdlc/config.json"))
    ok(r.returncode == 0 and "thành {docs}/" in r.stdout, "cài lại đổi docs/ thành {docs}/", r.stdout[-1500:])
    ok(not [s for s in cfg["trace_sources"] + [cfg["srs_review_path"]] if s.startswith("docs/")],
       "không còn docs/ cứng trong config", cfg)
    ok("còn ghi cứng docs/" not in kit("doctor.sh", old).stdout, "doctor hết cảnh báo sau khi cài lại")

    for repo in (plain, req, bad, old, mig):
        bin_dir = os.path.join(repo, ".sdlc", "bin")
        ok(not os.path.exists(os.path.join(bin_dir, "__pycache__")),
           f"{os.path.basename(repo)}: không có bytecode trong .sdlc/bin",
           os.listdir(bin_dir) if os.path.isdir(bin_dir) else "không có .sdlc/bin")

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
