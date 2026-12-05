"""Kiểm thử cổng phương án của lock: spec hạng L phải có ít nhất 2 phương án hoặc lý do chỉ có một.

  python3 tests/test_design_gate.py
"""
import os
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
fails = 0
OPTIONS_HEADING = "## Phương án đã cân nhắc"


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def sh(cmd, cwd, env):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)


def options_section(text):
    start = text.index(OPTIONS_HEADING)
    end = text.index("\n## ", start + len(OPTIONS_HEADING))
    return start, end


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

    def trace(*args):
        res = sh([sys.executable, path(".sdlc/bin/sdlc_trace.py"), "--root", repo, *args], repo, env)
        return res.returncode, res.stdout + res.stderr

    template = read("intent/_template/spec.md")
    ok(OPTIONS_HEADING in template, "template spec đã cài có mục phương án")

    def with_options(body):
        start, end = options_section(template)
        return template[:start] + OPTIONS_HEADING + "\n" + body + "\n" + template[end:]

    def without_options():
        start, end = options_section(template)
        return template[:start] + template[end + 1:]

    def feature(slug, spec, risk=True):
        intent = read("intent/_template/intent.md")
        write(f"intent/{slug}/intent.md", intent.replace("id: feature-slug", f"id: {slug}").replace("status: draft ", "status: accepted "))
        write(f"docs/{slug}/srs/{slug}-spec.md", "# SRS\nFR-01 Do the thing\n")
        write(f"docs/{slug}/srs/{slug}-srs-review.md", "# SRS review\nVerdict: PASS\n")
        if risk:
            spec = spec.replace("risk: []  ", "risk: [payment]  ")
        write(f"intent/{slug}/spec.md", spec)

    table_head = ("| Phương án | Giả định nó dựa vào nhiều nhất | Điều kiện làm nó hỏng trước | Trường hợp xấu nhất "
                  "| Chi phí bỏ hoặc đổi về sau | Chọn |\n|---|---|---|---|---|---|\n")
    two_options = table_head + ("| Dùng lại job export | Job chịu được 10k dòng | Dữ liệu vượt 10k dòng | Timeout | Thấp | x |\n"
                                "| Viết job mới | Có người bảo trì | Thiếu người | Lỗi mới | Cao | |\n")
    placeholder_rows = table_head + "| … | | | | | |\n| <phương án B> | | | | | |\n"

    cases = [
        ("l-template", template, 1, "hạng L để nguyên mục như template: bị từ chối"),
        ("l-two", with_options(two_options), 0, "hạng L có 2 phương án: chốt được"),
        ("l-one", with_options("Chỉ một phương án: dùng lại job export hiện có"), 0, "hạng L với lý do chỉ một phương án: chốt được"),
        ("l-one-empty", with_options("Chỉ một phương án:"), 1, "hạng L với `Chỉ một phương án:` để trống: bị từ chối"),
        ("l-one-placeholder", with_options("Chỉ một phương án: <lý do>"), 1, "hạng L với lý do còn là chữ mẫu: bị từ chối"),
        ("l-placeholder", with_options(placeholder_rows), 1, "hạng L chỉ có dòng mẫu: bị từ chối"),
        ("l-one-row", with_options(table_head + "| Dùng lại job export | a | b | c | d | x |\n"), 1, "hạng L chỉ có 1 dòng phương án: bị từ chối"),
        ("l-no-heading", without_options(), 1, "hạng L không có tiêu đề mục: bị từ chối"),
    ]
    for slug, spec, want, label in cases:
        feature(slug, spec)
        code, out = trace("lock", slug, "--by", "Tester")
        ok(code == want, label, out)
        if want:
            ok(OPTIONS_HEADING.lstrip("# ") in out and "Chỉ một phương án" in out, f"{slug}: câu lỗi nêu tiêu đề và cách sửa", out)

    feature("l-override", template)
    code, out = trace("lock", "l-override", "--by", "Tester", "--override", "đã bàn trong buổi review kiến trúc")
    ok(code == 0, "hạng L thiếu phương án nhưng có --override: chốt được", out)

    feature("m-empty", template, risk=False)
    code, out = trace("lock", "m-empty", "--by", "Tester")
    ok(code == 0, "hạng M với mục phương án rỗng: chốt được", out)

    feature("m-no-heading", without_options(), risk=False)
    code, out = trace("lock", "m-no-heading", "--by", "Tester")
    ok(code == 0, "hạng M không có tiêu đề mục: chốt được", out)

    code, out = trace("check", "l-two")
    ok(code == 0 and "DRIFT" not in out, "spec hạng L đã chốt: check không DRIFT", out)

print(f"\n{'OK' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
