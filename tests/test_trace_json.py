"""Kiểm thử output máy đọc của sdlc_trace: status --json, check --json, --root, output chữ giữ nguyên.

  python3 tests/test_trace_json.py
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACE = os.path.join(KIT_ROOT, "kit", "owned", ".sdlc", "bin", "sdlc_trace.py")
TEMPLATE = os.path.join(KIT_ROOT, "kit", "owned", "intent", "_template")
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


def template(name):
    with open(os.path.join(TEMPLATE, name), encoding="utf-8") as fh:
        return fh.read()


def trace(repo, *args):
    r = subprocess.run([sys.executable, TRACE, "--root", repo, *args], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return r.returncode, r.stdout, r.stderr


def trace_json(repo, *args):
    code, out, err = trace(repo, *args)
    try:
        return code, json.loads(out), out + err
    except ValueError:
        return code, None, out + err


def add_feature(repo, f, docs="docs", intent_status="draft", accepted_by="", source="[]", tier="M", review=None):
    intent = (template("intent.md").replace("id: feature-slug", f"id: {f}").replace("status: draft", f"status: {intent_status}")
              .replace("source: []", f"source: {source}").replace("tier: M ", f"tier: {tier} "))
    if accepted_by:
        intent = intent.replace("accepted_by: ", f"accepted_by: {accepted_by} ", 1)
    write(repo, f"intent/{f}/intent.md", intent)
    write(repo, f"intent/{f}/spec.md", template("spec.md").replace("tier: M ", f"tier: {tier} ")
          .replace("| <phương án A> |", "| Dùng lại luồng hiện có |").replace("| <phương án B> |", "| Viết luồng mới |"))
    write(repo, f"{docs}/{f}/srs/{f}-spec.md", f"# SRS {f}\nFR-01\n")
    if review:
        write(repo, f"{docs}/{f}/srs/{f}-srs-review.md", f"# Review\n\nVerdict: {review}\n")


def by_feature(data):
    return {row["feature"]: row for row in (data or {}).get("features", [])}


def sha_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)

    empty = os.path.join(tmp, "empty")
    os.makedirs(empty)
    code, data, raw = trace_json(empty, "status", "--json")
    ok(code == 0 and data == {"features": []}, "status --json trên repo chưa có tính năng trả danh sách rỗng", raw)

    repo = os.path.join(tmp, "repo")
    os.makedirs(os.path.join(repo, ".sdlc"))
    add_feature(repo, "draft-one", source="[PROJ-12, PROJ-15]")
    add_feature(repo, "locked-one", intent_status="accepted", accepted_by="Miles", review="PASS")
    add_feature(repo, "drift-one", intent_status="accepted", accepted_by="Miles", review="PASS-WITH-NOTES")
    add_feature(repo, "big-one", intent_status="accepted", accepted_by="Miles", tier="L", review="PASS")
    for f in ("locked-one", "drift-one", "big-one"):
        code, out, err = trace(repo, "lock", f, "--by", "Miles")
        ok(code == 0, f"dựng mẫu: chốt {f}", out + err)
    write(repo, "plans/big-one/plan.md", "# Plan\n")
    write(repo, "intent/big-one/plan-ref.md", "plans/big-one/plan.md\n")
    code, out, err = trace(repo, "approve-plan", "big-one", "--by", "Miles")
    ok(code == 0, "dựng mẫu: duyệt plan big-one", out + err)
    write(repo, "docs/drift-one/srs/drift-one-spec.md", "# SRS drift-one\nFR-01 đổi\n")
    write(repo, "docs/drift-one/srs/extra.md", "thêm\n")

    code, text_out, _ = trace(repo, "status")
    head = text_out.splitlines()[0].split() if text_out else []
    ok(code == 0 and head == ["feature", "tier", "srs", "intent", "srs-review", "spec", "lock", "plan"]
       and "DRIFT (2 file)" in text_out, "status dạng chữ giữ nguyên cột và nhãn DRIFT", text_out)

    code, data, raw = trace_json(repo, "status", "--json")
    rows = by_feature(data)
    ok(code == 0 and sorted(rows) == ["big-one", "draft-one", "drift-one", "locked-one"],
       "status --json liệt kê đủ bốn tính năng", raw)

    d = rows.get("draft-one", {})
    ok(d.get("tier") == "M" and d.get("srs_owner") == "self", "tính năng nháp: hạng M, SRS tự viết", d)
    ok(d.get("intent") == {"status": "draft", "accepted_by": None}, "tính năng nháp: intent draft, chưa có người duyệt", d)
    ok(d.get("source") == ["PROJ-12", "PROJ-15"], "source là danh sách key Jira trong intent.md", d)
    ok(d.get("srs_review") == {"verdict": None, "path": "docs/draft-one/srs/draft-one-srs-review.md"},
       "chưa review: verdict rỗng, path theo srs_review_path", d)
    ok((d.get("lock") or {}).get("state") == "unlocked" and (d.get("lock") or {}).get("sha256") is None,
       "chưa chốt: lock unlocked, không có sha256", d)
    ok(d.get("plan") == {"plan_ref": None, "plan_approved": None}, "chưa có plan", d)
    ok(d.get("docs_dir") == "docs", "docs_dir mặc định là docs", d)
    ok(d.get("design") == {"links": [], "handoff": False, "inventory": None},
       "intent theo mẫu: không có thiết kế, chưa có bundle hay inventory", d)
    ok(d.get("sources") == ["docs/draft-one/srs/draft-one-spec.md", "intent/draft-one/intent.md",
                            "intent/draft-one/spec.md"], "sources trùng với lệnh sources", d)

    lk = rows.get("locked-one", {})
    lock = lk.get("lock") or {}
    ok(lk.get("intent") == {"status": "accepted", "accepted_by": "Miles"}, "intent accepted kèm accepted_by", lk)
    ok(lk.get("srs_review", {}).get("verdict") == "PASS", "verdict PASS đọc từ file review", lk)
    ok(lock.get("state") == "locked" and lock.get("locked_by") == "Miles" and lock.get("locked_at")
       and lock.get("changed") == [] and lock.get("added") == [] and lock.get("removed") == [],
       "đã chốt: state locked, người chốt, không có file đổi", lk)
    ok(lock.get("sha256") == sha_file(os.path.join(repo, "intent/locked-one/spec.lock.json")),
       "sha256 là hash của spec.lock.json", lk)
    ok((lk.get("spec") or {}).get("status") == "accepted", "spec.status sau khi chốt là accepted", lk)

    dr = (rows.get("drift-one") or {}).get("lock") or {}
    ok(dr.get("state") == "drift" and dr.get("changed") == ["docs/drift-one/srs/drift-one-spec.md"]
       and dr.get("added") == ["docs/drift-one/srs/extra.md"] and dr.get("removed") == [],
       "DRIFT: liệt kê file đổi và file thêm", dr)
    ok(rows.get("drift-one", {}).get("srs_review", {}).get("verdict") == "PASS-WITH-NOTES",
       "verdict PASS-WITH-NOTES giữ nguyên", rows.get("drift-one"))

    big = rows.get("big-one", {})
    approved = (big.get("plan") or {}).get("plan_approved") or {}
    ok(big.get("tier") == "L" and big.get("plan", {}).get("plan_ref") == "plans/big-one/plan.md"
       and approved.get("by") == "Miles" and approved.get("plan") == "plans/big-one/plan.md",
       "hạng L: plan_ref và plan_approved lấy từ lock", big)

    for f, want in (("locked-one", 0), ("drift-one", 1), ("draft-one", 2)):
        code, data, raw = trace_json(repo, "check", "--json", f)
        row = by_feature(data).get(f, {})
        ok(code == want and len((data or {}).get("features", [])) == 1 and row.get("state") in ("locked", "drift", "unlocked"),
           f"check --json {f}: exit {want}, một dòng", raw)
    code, data, raw = trace_json(repo, "check", "--json", "drift-one")
    row = by_feature(data).get("drift-one", {})
    ok(row.get("state") == "drift" and row.get("changed") == ["docs/drift-one/srs/drift-one-spec.md"]
       and row.get("sha256") == sha_file(os.path.join(repo, "intent/drift-one/spec.lock.json")),
       "check --json DRIFT có file đổi và sha256 của lock", raw)
    code, data, raw = trace_json(repo, "check", "--json")
    ok(code == 1 and sorted(by_feature(data)) == ["big-one", "draft-one", "drift-one", "locked-one"],
       "check --json không tên: mọi tính năng, exit theo trạng thái xấu nhất như bản chữ", raw)
    code, out, _ = trace(repo, "check", "locked-one")
    ok(code == 0 and out.startswith("[ok] locked-one: đã chốt bởi Miles"), "check dạng chữ giữ nguyên", out)

    other = os.path.join(tmp, "other-docs")
    os.makedirs(other)
    write(other, ".ba-kit/config", "docs_dir = ba/docs\n")
    add_feature(other, "pay", docs="ba/docs", review="PASS")
    code, data, raw = trace_json(other, "status", "--json")
    p = by_feature(data).get("pay", {})
    ok(code == 0 and p.get("docs_dir") == "ba/docs" and "ba/docs/pay/srs/pay-spec.md" in p.get("sources", [])
       and p.get("srs_review", {}).get("path") == "ba/docs/pay/srs/pay-srs-review.md"
       and p.get("srs_review", {}).get("verdict") == "PASS", "docs_dir khác docs: sources và review theo .ba-kit/config", raw)

    bad = os.path.join(tmp, "bad-docs")
    os.makedirs(bad)
    write(bad, ".ba-kit/config", "docs_dir = ../escape\n")
    add_feature(bad, "x")
    code, data, raw = trace_json(bad, "status", "--json")
    ok(code == 2 and isinstance(data, dict) and "docs_dir" in (data.get("error") or ""),
       "docs_dir hỏng: --json trả {error} và exit 2", raw)

    designed = os.path.join(tmp, "designed")
    os.makedirs(designed)
    add_feature(designed, "upd")
    intent_path = os.path.join(designed, "intent/upd/intent.md")
    with open(intent_path, encoding="utf-8") as fh:
        text = fh.read()
    with open(intent_path, "w", encoding="utf-8") as fh:
        fh.write(text.replace("design: []", "design: [https://claude.ai/artifact/Q9m#android, 'design/upd/mock.html']", 1))
    code, data, raw = trace_json(designed, "status", "--json")
    u = by_feature(data).get("upd", {})
    ok(code == 0 and u.get("design") == {"links": ["https://claude.ai/artifact/Q9m#android", "design/upd/mock.html"],
                                         "handoff": False, "inventory": None},
       "design: link giữ phần #..., comment sau khoảng trắng bị bỏ, chưa có bundle hay inventory", raw)
    write(designed, "design/upd/handoff/index.html", "<html></html>\n")
    write(designed, "docs/upd/design/design-inventory.md", "# Inventory\n")
    code, data, raw = trace_json(designed, "status", "--json")
    u = by_feature(data).get("upd", {})
    ok((u.get("design") or {}).get("handoff") is True
       and (u.get("design") or {}).get("inventory") == "docs/upd/design/design-inventory.md",
       "design: thấy bundle handoff và đường dẫn inventory", raw)

    nested = os.path.join(repo, "intent", "locked-one")
    r = subprocess.run([sys.executable, TRACE, "status", "--json"], cwd=nested, capture_output=True, text=True)
    try:
        nested_rows = by_feature(json.loads(r.stdout))
    except ValueError:
        nested_rows = {}
    ok(r.returncode == 0 and "locked-one" in nested_rows, "không có --root: tự tìm gốc repo từ thư mục con", r.stdout + r.stderr)

print(f"\n{'ALL PASS' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
