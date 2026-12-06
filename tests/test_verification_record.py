"""Kiểm thử bản ghi kiểm chứng intent/<f>/verification.md (lệnh verification) và đối chiếu đường dẫn của spec (lệnh refs).

  python3 tests/test_verification_record.py
"""
import json
import os
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
fails = 0
EVIDENCE = "## Bằng chứng theo AC"
UNVERIFIED = "## Chưa xác minh được"
DECISIONS = "## Quyết định và giả định"


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def sh(cmd, cwd, env):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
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

    def trace(*args):
        res = sh([sys.executable, path(".sdlc/bin/sdlc_trace.py"), "--root", repo, *args], repo, env)
        return res.returncode, res.stdout + res.stderr

    def bash(cmd):
        payload = {"tool_name": "Bash", "tool_input": {"command": cmd}, "permission_mode": "default", "cwd": repo}
        res = subprocess.run([sys.executable, path(".claude/hooks/sdlc_guard.py"), "pre-bash"], input=json.dumps(payload),
                             capture_output=True, text=True, env=dict(env, CLAUDE_PROJECT_DIR=repo))
        if res.returncode == 2:
            return "block", res.stderr
        return ("ask" if res.stdout.strip() else "allow"), res.stdout + res.stderr

    template = read("intent/_template/verification.md") if os.path.exists(path("intent/_template/verification.md")) else ""
    ok(all(h in template for h in (EVIDENCE, UNVERIFIED, DECISIONS)), "kit cài template verification.md có ba mục", template)
    ok("| AC | Test (file::tên) | Lệnh và kết quả | Bằng chứng app | Trạng thái |" in template,
       "template có bảng bằng chứng đúng cột", template)

    F = "export-csv"
    tmpl = read("intent/_template/intent.md")
    write(f"intent/{F}/intent.md", tmpl.replace("id: feature-slug", f"id: {F}").replace("status: draft ", "status: accepted "))
    write(f"docs/{F}/srs/{F}-spec.md", "# SRS\nFR-01 Export\n")
    write(f"docs/{F}/srs/{F}-srs-review.md", "# SRS review\nVerdict: PASS\n")
    spec = read("intent/_template/spec.md")
    row = next(line for line in spec.splitlines() if line.startswith("| AC1 |"))
    spec = spec.replace(row, "| AC1 | US-1/AC-1 | unit | |\n| AC2 | US-1/AC-2 | integration | |")
    write(f"intent/{F}/spec.md", spec)
    record = f"intent/{F}/verification.md"

    head = "| AC | Test (file::tên) | Lệnh và kết quả | Bằng chứng app | Trạng thái |\n|---|---|---|---|---|\n"
    ac1 = "| AC1 | tests/test_export.py::test_ac1 | `pytest tests/test_export.py` 1 passed | chỉ test | đạt |\n"
    ac2 = "| AC2 | tests/test_filter.py::test_ac2 | `pytest tests/test_filter.py` 1 passed | chỉ test | đạt |\n"
    ac2_open = "| AC2 | | | | chưa xác minh |\n"

    def doc(rows, unverified="Không có", decisions="- Dùng csv của thư viện chuẩn (src/a.py)"):
        return f"# Kiểm chứng: {F}\n\n{EVIDENCE}\n{head}{rows}\n{UNVERIFIED}\n{unverified}\n\n{DECISIONS}\n{decisions}\n"

    code, out = trace("verification", F)
    ok(code == 1 and "verification.md" in out, "verification khi chưa có file: exit 1", out)

    write(record, template)
    code, out = trace("verification", F)
    ok(code == 1, "verification với template để nguyên: exit 1", out)

    cases = [
        (doc(ac1), 1, ("AC2",), "thiếu dòng cho AC2: exit 1, nêu AC2"),
        (doc(ac1 + ac2, unverified="<!-- chưa điền -->\n"), 1, ("Chưa xác minh được",), "mục chưa xác minh rỗng: exit 1, nêu mục"),
        (doc(ac1 + ac2_open), 1, ("AC2",), "AC2 chưa xác minh mà mục chưa xác minh không nhắc AC2: exit 1"),
        (doc(ac1 + ac2_open, unverified="- AC2: chưa có môi trường staging để chạy e2e"), 0, (), "AC2 chưa xác minh, có lý do: exit 0"),
        (doc(ac1 + ac2), 0, (), "đủ dòng, mọi AC đạt, `Không có`: exit 0"),
        (doc(ac1 + ac1 + ac2), 1, ("AC1",), "AC1 có hai dòng: exit 1, nêu AC1"),
        (doc(ac1 + ac2.replace("| đạt |", "| ok |")), 1, ("AC2",), "trạng thái không hợp lệ: exit 1, nêu AC2"),
        (doc(ac1 + ac2).replace(EVIDENCE + "\n", ""), 1, ("Bằng chứng theo AC",), "thiếu mục bằng chứng: exit 1, nêu mục"),
    ]
    for text, want, needles, label in cases:
        write(record, text)
        code, out = trace("verification", F)
        ok(code == want and all(n in out for n in needles), label, out)

    write(record, doc(ac1 + ac2))
    code, out = trace("lock", F, "--by", "Lan")
    ok(code == 0, "chốt spec khi đã có verification.md", out)
    code, out = trace("check", F)
    ok(code == 0 and "DRIFT" not in out, "verification.md không làm spec DRIFT", out)

    G = "refs-feature"
    os.makedirs(path("src/export"))
    write("src/export/csv.py", "def export():\n    pass\n")
    design = ("## Thiết kế kỹ thuật\n"
              "<!-- ví dụ `src/khong-co/vi-du.py` trong comment không bị kiểm -->\n"
              "- Sửa `src/a.py:1` và `src/export/csv.py::export`, thư mục `src/export/`.\n"
              "- Thêm `src/export/xlsx.py` (mới).\n"
              "- Gọi `src/khong-co.py` từ `src/export/csv.py`.\n"
              "- Tài liệu tại `https://example.com/a/b`, lệnh `make test`, tên `export_rows`.\n")
    g_spec = spec
    start = g_spec.index("## Thiết kế kỹ thuật")
    end = g_spec.index("\n## ", start + 1) + 1
    write(f"intent/{G}/spec.md", g_spec[:start] + design + "\n" + g_spec[end:])
    code, out = trace("refs", G)
    ok(code == 1 and "src/khong-co.py" in out, "refs báo đường dẫn không có: exit 1, nêu đường dẫn", out)
    ok("xlsx.py" not in out, "refs bỏ qua dòng có (mới)", out)
    ok("vi-du.py" not in out and "example.com" not in out and "make test" not in out,
       "refs bỏ qua comment, URL và token không phải đường dẫn", out)
    ok("src/a.py" not in out and "csv.py" not in out and "src/export/" not in out,
       "refs nhận `src/a.py:1`, `::export` và thư mục là đường dẫn có thật, không báo", out)

    write(f"intent/{G}/spec.md", g_spec[:start] + design.replace("`src/khong-co.py`", "`src/a.py`") + "\n" + g_spec[end:])
    code, out = trace("refs", G)
    ok(code == 0, "refs khi mọi đường dẫn có thật: exit 0", out)

    for cmd in (f".sdlc/bin/sdlc_trace.py verification {F}", f".sdlc/bin/sdlc_trace.py refs {G}"):
        got, text = bash(cmd)
        ok(got == "allow", f"hook cho chạy `{cmd}` không hỏi", text)

print(f"\n{'OK' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
