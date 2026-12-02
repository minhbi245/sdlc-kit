"""Kiểm thử kho tri thức của repo: template knowledge/_template.md, sdlc_trace.py knowledge-id và lessons-import.

  python3 tests/test_knowledge.py
"""
import os
import re
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACE = os.path.join(KIT_ROOT, "kit", "owned", ".sdlc", "bin", "sdlc_trace.py")
TEMPLATE = os.path.join(KIT_ROOT, "kit", "owned", "knowledge", "_template.md")
ID_RE = re.compile(r"^K-[0-9A-HJKMNP-TV-Z]{26}$")
FIELDS = ("id", "kind", "scope", "stage", "search_context", "status", "enforced_by", "check_type", "check_ref",
          "source_ref", "supersedes", "created_at", "updated_at")
SECTIONS = ("problem", "correction", "reason", "example_before", "example_after", "evidence_note")
H2 = "#" * 2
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


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def trace(repo, *args):
    r = subprocess.run([sys.executable, TRACE, "--root", repo, *args], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return r.returncode, r.stdout + r.stderr


def front_matter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    pairs = (re.match(r"^([a-z_]+):\s?(.*)$", line) for line in m.group(1).splitlines())
    return {p.group(1): p.group(2).split("  #")[0].strip() for p in pairs if p}


def sections(text):
    return re.findall(rf"^{H2} ([a-z_]+)\s*$", text, re.M)


LESSONS = "\n".join([
    "# LESSONS.md — bài học sau sự cố",
    "",
    "<!-- Mục mới nhất ở trên cùng. Tạo bằng /sdlc-lesson. Mỗi mục phải kèm một eval trong evals/tasks/. -->",
    "",
    "<!--",
    f"{H2} YYYY-MM-DD — <tiêu đề ngắn>",
    "- **Chuyện gì xảy ra:** ",
    "-->",
    "",
    f"{H2} 2026-11-20 — Migration cũ bị sửa",
    "- **Chuyện gì xảy ra:** Claude sửa migration 0007 đã chạy trên production.",
    "- **Ảnh hưởng:** Staging lệch schema hai ngày.",
    "- **Nguyên nhân gốc:** Không có luật bảo vệ thư mục migrations.",
    "- **Phát hiện thế nào:** eval",
    "- **Đã sửa:** https://github.com/acme/app/pull/41",
    "- **Phòng ngừa:** eval `evals/tasks/2026-11-20-old-migration/`; thêm `db/migrations/**` vào protected_paths",
    "- **Link:** https://chat.example.com/incident/12",
    "",
    f"{H2} 2026-10-02 — Quên cập nhật CHANGELOG",
    "- **Chuyện gì xảy ra:** Bản 1.4 phát hành thiếu CHANGELOG.",
    "- **Đã sửa:** thêm bước kiểm trong release",
    "",
])

with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)

    tpl = read(TEMPLATE) if os.path.exists(TEMPLATE) else ""
    fm = front_matter(tpl)
    ok(all(f in fm for f in FIELDS), "template có đủ trường frontmatter của bản ghi", sorted(fm))
    ok(sections(tpl) == list(SECTIONS), "template có các mục nội dung theo đúng thứ tự", sections(tpl))
    ok(fm.get("status") == "proposed", "template mặc định status: proposed", fm.get("status"))

    repo = os.path.join(tmp, "repo")
    os.makedirs(os.path.join(repo, ".sdlc"))
    code, out = trace(repo, "knowledge-id")
    first = out.strip()
    code2, out2 = trace(repo, "knowledge-id")
    ok(code == 0 and ID_RE.match(first), "knowledge-id in một ID dạng K-<ULID>", out)
    ok(code2 == 0 and out2.strip() != first and out2.strip()[2:12] >= first[2:12],
       "hai lần gọi cho hai ID khác nhau, phần thời gian không giảm", f"{first} {out2}")
    ok(not os.path.exists(os.path.join(repo, "knowledge")), "knowledge-id không ghi file nào")

    code, out = trace(repo, "lessons-import")
    ok(code == 0 and "LESSONS.md" in out and not os.path.exists(os.path.join(repo, "knowledge")),
       "không có LESSONS.md: báo bỏ qua, không tạo gì", out)

    write(repo, "LESSONS.md", LESSONS)
    code, out = trace(repo, "lessons-import")
    kdir = os.path.join(repo, "knowledge")
    files = sorted(os.listdir(kdir)) if os.path.isdir(kdir) else []
    ok(code == 0 and len(files) == 2, "nhập hai mục, bỏ qua mẫu trong comment", f"{files}\n{out}")
    ok(read(os.path.join(repo, "LESSONS.md")) == LESSONS, "LESSONS.md giữ nguyên sau khi nhập")

    migration = next((f for f in files if f.startswith("2026-11-20-")), None)
    text = read(os.path.join(kdir, migration)) if migration else ""
    rec = front_matter(text)
    ok(ID_RE.match(rec.get("id", "")), "bản ghi nhập có id K-<ULID>", rec.get("id"))
    ok(rec.get("status") == "proposed" and rec.get("kind") == "feedback", "bản ghi nhập là feedback, proposed", rec)
    ok(all(f in rec for f in FIELDS) and sections(text) == list(SECTIONS), "bản ghi nhập theo đúng template", text)
    ok(rec.get("check_type") == "deterministic" and rec.get("check_ref") == '"evals/tasks/2026-11-20-old-migration/"'
       and rec.get("enforced_by") == "eval", "Phòng ngừa có eval: check_ref trỏ eval, enforced_by eval", rec)
    ok("https://chat.example.com/incident/12" in rec.get("source_ref", "")
       and "https://github.com/acme/app/pull/41" in rec.get("source_ref", ""), "source_ref gồm Link và Đã sửa", rec)
    ok(rec.get("created_at", "").startswith('"2026-11-20T') and re.search(r"[+-]\d\d:\d\d\"$", rec.get("created_at", "")),
       "created_at theo ngày của mục, ISO 8601 có múi giờ", rec)
    ok("Migration cũ bị sửa" in rec.get("search_context", ""), "search_context bắt đầu từ tiêu đề mục", rec)
    body = text.split("\n---\n", 1)[-1]
    ok("Claude sửa migration 0007" in body and "Không có luật bảo vệ" in body and "pull/41" in body
       and "LESSONS.md" in body, "nội dung mục được chép vào problem, reason, correction và evidence_note", body)

    changelog = next((f for f in files if f.startswith("2026-10-02-")), None)
    rec2 = front_matter(read(os.path.join(kdir, changelog))) if changelog else {}
    ok(rec2.get("check_type") == "none" and rec2.get("enforced_by") == "knowledge", "mục không có eval: check_type none", rec2)

    code, out = trace(repo, "lessons-import")
    ok(code == 0 and sorted(os.listdir(kdir)) == files, "chạy lần hai không tạo bản trùng", out)

print(f"\n{'ALL PASS' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
