#!/usr/bin/env python3
"""sdlc_trace — chốt spec (spec lock) và phát hiện drift giữa spec và tài liệu nguồn.

Nguồn của một tính năng <feature> (cấu hình bằng `trace_sources` trong .sdlc/config.json):
  intent/<feature>/intent.md, intent/<feature>/spec.md      (sdlc-kit)
  {docs}/<feature>/srs/**, userstories/**, usecases/**, ... (BA-Kit)
  {docs}/<feature>/jira/**                                  (snapshot ticket Jira từ /sdlc-intake)
  {docs}/<feature>/design/**, design/<feature>/**           (inventory + handoff bundle Claude Design)
{docs} là thư mục tài liệu BA: `docs_dir` trong .ba-kit/config của repo, mặc định docs.

Lệnh:
  sdlc_trace.py status [--json]                bảng trạng thái mọi tính năng (--json: cho sdlc-pilot và script)
  sdlc_trace.py sources <feature>              liệt kê file nguồn sẽ được chốt
  sdlc_trace.py check [--json] [<feature>]     0 = đã chốt và khớp, 1 = drift, 2 = chưa chốt
  sdlc_trace.py lock <feature> --by "Tên"      CHỈ NGƯỜI chạy (hook chặn Claude): chốt spec
  sdlc_trace.py unlock <feature> --by "Tên" --reason "CR-12 ..."   mở khóa để sửa (sau /cr)
  sdlc_trace.py approve-plan <feature> --by "Tên"   CHỈ NGƯỜI chạy: duyệt plan (bắt buộc với hạng L)
  sdlc_trace.py knowledge-id                   in một id mới (K-<ULID>) cho bản ghi trong knowledge/
  sdlc_trace.py lessons-import                 người chạy một lần: chép các mục LESSONS.md thành bản ghi knowledge/

Hạng: M (mặc định) = chốt spec và duyệt plan trong một lần; L (spec có `risk`, hoặc `tier: L`) = chốt spec,
rồi duyệt plan riêng. Việc nhỏ không gắn tính năng (hạng S) không đi qua cổng nào.
Profile company (hoặc intent `srs_owner: ba`): SRS là của BA, bản chụp nằm ở {docs}/<feature>/srs/ba/,
và spec phải ghi `srs_version`.

Lock ghi intent/<feature>/spec.lock.json và nhật ký intent/<feature>/lock-log.md.
"""
import datetime
import fnmatch
import glob
import json
import os
import re
import sys
import time
import unicodedata

DEFAULT_SOURCES = [
    "intent/{feature}/intent.md",
    "intent/{feature}/spec.md",
    "{docs}/{feature}/srs/**",
    "{docs}/{feature}/userstories/**",
    "{docs}/{feature}/usecases/**",
    "{docs}/{feature}/integration/**",
    "{docs}/{feature}/jira/**",
    "{docs}/{feature}/analysis/**",
    "{docs}/{feature}/design/**",
    "design/{feature}/**",
]
DEFAULT_EXCLUDE = ["*-preview.html", "*-srs-review.md", ".DS_Store", "*.pyc"]
DEFAULT_REVIEW = "{docs}/{feature}/srs/{feature}-srs-review.md"
BA_KIT_CONFIG = ".ba-kit/config"
DEFAULT_DOCS_DIR = "docs"
DOCS_DIR_LINE = re.compile(r"^\s*docs_dir\s*=\s*(.*?)\s*$")
DRIVE_LETTER = re.compile(r"^[A-Za-z]:")
VERDICT_RE = re.compile(r"^\s*(?:\*\*)?Verdict(?:\*\*)?\s*:\s*(?:\*\*)?\s*(PASS-WITH-NOTES|PASS|BLOCKED)", re.M | re.I)
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
KNOWLEDGE_DIR = "knowledge"
LESSONS_FILE = "LESSONS.md"
H2 = "#" * 2
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
LESSON_HEAD_RE = re.compile(r"^#{2} (\d{4}-\d{2}-\d{2})\s*[—-]\s*(.+?)\s*$")
LESSON_ITEM_RE = re.compile(r"^- \*\*(.+?):\*\*\s*(.*)$")
LESSON_LABELS = {"Chuyện gì xảy ra": "what", "Ảnh hưởng": "impact", "Nguyên nhân gốc": "cause",
                 "Phát hiện thế nào": "detected", "Đã sửa": "fixed", "Phòng ngừa": "prevention", "Link": "link"}
EVAL_REF_RE = re.compile(r"evals/tasks/[^\s`;,]+")
URL_RE = re.compile(r"https?://[^\s`;,)]+")


def find_root(start=None):
    # Current directory first: in a worktree (desktop sub-session, claude --worktree) the lock belongs
    # to the worktree's branch, while CLAUDE_PROJECT_DIR may still point at the main checkout.
    d = os.path.realpath(start or os.getcwd())
    while True:
        # In a git worktree `.git` is a file, not a directory.
        if os.path.isdir(os.path.join(d, ".sdlc")) or os.path.exists(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return os.path.realpath(start or os.getcwd())
        d = parent


def load_cfg(root):
    try:
        with open(os.path.join(root, ".sdlc", "config.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def sha(path):
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def installed_local(root):
    try:
        with open(os.path.join(root, ".sdlc", "manifest.json"), encoding="utf-8") as fh:
            return json.load(fh).get("mode") == "local"
    except (OSError, ValueError):
        return False


def lock_path(root, feature):
    return os.path.join(root, "intent", feature, "spec.lock.json")


class BadDocsDir(ValueError):
    pass


def valid_docs_dir(value):
    parts = value.split("/")
    return (bool(value) and "\\" not in value and not value.startswith("~") and not DRIVE_LETTER.match(value)
            and all(part not in ("", ".", "..") for part in parts))


def ba_docs_dir(root):
    try:
        with open(os.path.join(root, BA_KIT_CONFIG), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return DEFAULT_DOCS_DIR
    values = [m.group(1) for m in map(DOCS_DIR_LINE.match, lines) if m]
    if not values:
        return DEFAULT_DOCS_DIR
    if not valid_docs_dir(values[-1]):
        raise BadDocsDir(f"{BA_KIT_CONFIG}: docs_dir={values[-1]!r} không hợp lệ (cần đường dẫn tương đối, "
                         "không có `..`, không có `/` ở đầu hay cuối)")
    return values[-1]


def expand(pattern, root, feature):
    return pattern.replace("{docs}", ba_docs_dir(root)).replace("{feature}", feature)


def sources(root, feature, cfg=None):
    cfg = cfg if cfg is not None else load_cfg(root)
    patterns = cfg.get("trace_sources") or DEFAULT_SOURCES
    exclude = cfg.get("trace_exclude") or DEFAULT_EXCLUDE
    found = set()
    for pat in patterns:
        full = os.path.join(root, expand(pat, root, feature))
        for path in glob.glob(full, recursive=True):
            if not os.path.isfile(path):
                continue
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            name = os.path.basename(rel)
            if any(fnmatch.fnmatch(name, ex) or fnmatch.fnmatch(rel, ex) for ex in exclude):
                continue
            found.add(rel)
    return sorted(found)


def fingerprint(root, feature, cfg=None):
    return {rel: sha(os.path.join(root, rel)) for rel in sources(root, feature, cfg)}


def read_lock(root, feature):
    try:
        with open(lock_path(root, feature), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def check(root, feature, cfg=None):
    """Return (state, details). state: unlocked | locked | drift."""
    lock = read_lock(root, feature)
    if not lock:
        return "unlocked", {}
    now = fingerprint(root, feature, cfg)
    old = lock.get("files", {})
    changed = sorted(r for r in now if r in old and now[r] != old[r])
    added = sorted(r for r in now if r not in old)
    removed = sorted(r for r in old if r not in now)
    if changed or added or removed:
        return "drift", {"changed": changed, "added": added, "removed": removed, "lock": lock}
    return "locked", {"lock": lock}


def features(root):
    base = os.path.join(root, "intent")
    if not os.path.isdir(base):
        return []
    return sorted(d for d in os.listdir(base) if not d.startswith(("_", ".")) and os.path.isdir(os.path.join(base, d)))


def front_matter_value(path, key):
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return None
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return None
    v = re.search(rf"^{re.escape(key)}:\s*([^#\n]*)", m.group(1), re.M)
    return v.group(1).strip() if v else None


def set_front_matter(path, updates):
    text = open(path, encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        raise SystemExit(f"[err] {path} không có front-matter")
    fm = m.group(1)
    for key, value in updates.items():
        line = f"{key}: {value}"
        if re.search(rf"^{re.escape(key)}:.*$", fm, re.M):
            fm = re.sub(rf"^{re.escape(key)}:.*$", line, fm, count=1, flags=re.M)
        else:
            fm += "\n" + line
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("---\n" + fm + "\n---" + text[m.end():])


RISK_RE = re.compile(r"[a-z]")


def feature_tier(root, feature, cfg=None):
    """M or L. A spec with any `risk:` entry is L whatever `tier:` says."""
    cfg = cfg if cfg is not None else load_cfg(root)
    spec = os.path.join(root, "intent", feature, "spec.md")
    risk = (front_matter_value(spec, "risk") or "").strip("[] ")
    if RISK_RE.search(risk):
        return "L"
    tier = (front_matter_value(spec, "tier") or front_matter_value(os.path.join(root, "intent", feature, "intent.md"), "tier")
            or cfg.get("default_tier") or "M").strip().upper()
    return "L" if tier == "L" else "M"


def srs_owner(root, feature, cfg=None):
    cfg = cfg if cfg is not None else load_cfg(root)
    own = (front_matter_value(os.path.join(root, "intent", feature, "intent.md"), "srs_owner") or "").strip().lower()
    if own in ("ba", "self"):
        return own
    return "ba" if cfg.get("profile") == "company" else "self"


def ba_snapshot_files(root, feature):
    base = os.path.join(root, ba_docs_dir(root), feature, "srs", "ba")
    if not os.path.isdir(base):
        return []
    return sorted(f for f in os.listdir(base) if not f.startswith("."))


def plan_ref(root, feature):
    try:
        line = open(os.path.join(root, "intent", feature, "plan-ref.md"), encoding="utf-8").read().strip().splitlines()
    except OSError:
        return None
    return line[0].strip() if line and line[0].strip() else None


def review_verdict(root, feature, cfg):
    path = os.path.join(root, expand(cfg.get("srs_review_path") or DEFAULT_REVIEW, root, feature))
    if not os.path.exists(path):
        return None, path
    m = VERDICT_RE.search(open(path, encoding="utf-8").read())
    return (m.group(1).upper() if m else None), path


def knowledge_id(ms=None):
    ms = int(time.time() * 1000) if ms is None else ms
    value = (ms << 80) | int.from_bytes(os.urandom(10), "big")
    return "K-" + "".join(CROCKFORD[(value >> (5 * i)) & 31] for i in reversed(range(26)))


def ascii_slug(text):
    plain = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    plain = "".join(c for c in plain if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60] or "lesson"


def parse_lessons(text):
    entries = []
    for line in HTML_COMMENT_RE.sub("", text).splitlines():
        head = LESSON_HEAD_RE.match(line)
        item = LESSON_ITEM_RE.match(line)
        if head:
            entries.append({"date": head.group(1), "title": head.group(2), "items": {}, "extra": []})
        elif entries and item:
            key = LESSON_LABELS.get(item.group(1).strip())
            if key:
                entries[-1]["items"][key] = item.group(2).strip()
            else:
                entries[-1]["extra"].append(f"{item.group(1).strip()}: {item.group(2).strip()}")
        elif entries and line.strip() and entries[-1]["items"]:
            last = list(entries[-1]["items"])[-1]
            entries[-1]["items"][last] += " " + line.strip()
    return entries


def lesson_record(entry):
    get = entry["items"].get
    check_ref = next(iter(EVAL_REF_RE.findall(get("prevention", ""))), "")
    urls = URL_RE.findall(get("link", "")) + URL_RE.findall(get("fixed", ""))
    created = datetime.datetime.strptime(entry["date"], "%Y-%m-%d").astimezone().isoformat(timespec="seconds")
    problem = " ".join(filter(None, [get("what"), f"Ảnh hưởng: {get('impact')}" if get("impact") else ""]))
    evidence = " ".join(filter(None, [
        f"Nhập từ {LESSONS_FILE}, mục {entry['date']} — {entry['title']}; chưa ai duyệt lại sau khi nhập.",
        f"Phát hiện: {get('detected')}." if get("detected") else "", *entry["extra"]]))
    fields = {
        "id": knowledge_id(), "kind": "feedback", "scope": "repo", "stage": "any",
        "search_context": json.dumps(f"{entry['title']}. {get('what', '')}".strip()[:300], ensure_ascii=False),
        "status": "proposed", "enforced_by": "eval" if check_ref else "knowledge",
        "check_type": "deterministic" if check_ref else "none", "check_ref": json.dumps(check_ref),
        "source_ref": json.dumps("; ".join(dict.fromkeys(urls)) or LESSONS_FILE, ensure_ascii=False),
        "supersedes": '""', "created_at": json.dumps(created), "updated_at": json.dumps(now_str()),
    }
    sections = {"problem": problem, "correction": " ".join(filter(None, [get("fixed"), get("prevention")])),
                "reason": get("cause", ""), "example_before": "", "example_after": "", "evidence_note": evidence}
    head = "\n".join(f"{k}: {v}" for k, v in fields.items())
    body = "\n".join(f"{H2} {k}\n\n{v}\n" if v else f"{H2} {k}\n" for k, v in sections.items())
    return f"---\n{head}\n---\n\n{body}"


def log_event(root, feature, line):
    path = os.path.join(root, "intent", feature, "lock-log.md")
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as fh:
        if new:
            fh.write(f"# Nhật ký chốt spec: {feature}\n\n")
        fh.write(line + "\n")


def now_str():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def front_matter_list(path, key):
    """List value `key: [a, b]`; `#` starts a comment only after whitespace, so URL fragments survive."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return []
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    v = re.search(rf"^{re.escape(key)}:[ \t]*(.*)$", m.group(1), re.M) if m else None
    if not v:
        return []
    raw = re.sub(r"\s+#.*$", "", v.group(1)).strip().strip("[]")
    items = (item.strip().strip("'\"") for item in raw.split(","))
    return [item for item in items if item]


def jira_keys(root, feature):
    return front_matter_list(os.path.join(root, "intent", feature, "intent.md"), "source")


def design_record(root, feature):
    inventory = os.path.join(root, ba_docs_dir(root), feature, "design", "design-inventory.md")
    return {
        "links": front_matter_list(os.path.join(root, "intent", feature, "intent.md"), "design"),
        "handoff": os.path.isdir(os.path.join(root, "design", feature, "handoff")),
        "inventory": os.path.relpath(inventory, root).replace(os.sep, "/") if os.path.exists(inventory) else None,
    }


def lock_record(root, feature, cfg=None):
    state, det = check(root, feature, cfg)
    lock = det.get("lock") or {}
    return {
        "state": state, "sha256": sha(lock_path(root, feature)) if lock else None,
        "locked_by": lock.get("locked_by"), "locked_at": lock.get("locked_at"),
        "changed": det.get("changed", []), "added": det.get("added", []), "removed": det.get("removed", []),
    }


def feature_record(root, feature, cfg):
    intent = os.path.join(root, "intent", feature, "intent.md")
    verdict, review = review_verdict(root, feature, cfg)
    return {
        "feature": feature,
        "tier": feature_tier(root, feature, cfg),
        "srs_owner": srs_owner(root, feature, cfg),
        "intent": {"status": front_matter_value(intent, "status") or None,
                   "accepted_by": front_matter_value(intent, "accepted_by") or None},
        "srs_review": {"verdict": verdict, "path": os.path.relpath(review, root).replace(os.sep, "/")},
        "spec": {"status": front_matter_value(os.path.join(root, "intent", feature, "spec.md"), "status") or None},
        "lock": lock_record(root, feature, cfg),
        "plan": {"plan_ref": plan_ref(root, feature), "plan_approved": (read_lock(root, feature) or {}).get("plan_approved")},
        "source": jira_keys(root, feature),
        "design": design_record(root, feature),
        "docs_dir": ba_docs_dir(root),
        "sources": sources(root, feature, cfg),
    }


def print_json(data):
    print(json.dumps(data, indent=2, ensure_ascii=False))


def status_row(rec):
    lock = rec["lock"]
    state = lock["state"]
    if state == "drift":
        state = f"DRIFT ({len(lock['changed']) + len(lock['added']) + len(lock['removed'])} file)"
    plan = "approved" if rec["plan"]["plan_approved"] else ("ref" if rec["plan"]["plan_ref"] else "-")
    return (rec["feature"], rec["tier"], rec["srs_owner"], rec["intent"]["status"] or "-",
            rec["srs_review"]["verdict"] or "-", rec["spec"]["status"] or "-", state, plan)


# ---------------------------------------------------------------- commands
def cmd_knowledge_id(_root, _args):
    print(knowledge_id())
    return 0


def cmd_lessons_import(root, _args):
    path = os.path.join(root, LESSONS_FILE)
    if not os.path.exists(path):
        print(f"[skip] Không có {LESSONS_FILE}; không có gì để nhập.")
        return 0
    with open(path, encoding="utf-8") as fh:
        entries = parse_lessons(fh.read())
    created = 0
    for entry in entries:
        rel = f"{KNOWLEDGE_DIR}/{entry['date']}-{ascii_slug(entry['title'])}.md"
        target = os.path.join(root, rel)
        if os.path.exists(target):
            print(f"[skip] {rel} đã có (đã nhập trước đó)")
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "x", encoding="utf-8") as fh:
            fh.write(lesson_record(entry))
        created += 1
        print(f"[ok] {rel}")
    print(f"Đã nhập {created}/{len(entries)} mục từ {LESSONS_FILE} thành bản ghi `proposed`. {LESSONS_FILE} giữ nguyên; "
          "đọc lại từng bản ghi (scope, stage, search_context) trước khi kích hoạt.")
    return 0


def cmd_status(root, args):
    cfg = load_cfg(root)
    records = [feature_record(root, f, cfg) for f in features(root)]
    if args.json:
        print_json({"features": records})
        return 0
    rows = [status_row(rec) for rec in records]
    if not rows:
        print("Chưa có tính năng nào trong intent/.")
        return 0
    head = ("feature", "tier", "srs", "intent", "srs-review", "spec", "lock", "plan")
    widths = [max(len(str(r[i])) for r in rows + [head]) for i in range(len(head))]
    for r in [head] + rows:
        print("  ".join(str(c).ljust(widths[i]) for i, c in enumerate(r)))
    return 0


def cmd_sources(root, args):
    for rel in sources(root, args.feature):
        print(rel)
    return 0


def check_exit(state, named):
    return {"locked": 0, "drift": 1, "unlocked": 2 if named else 0}[state]


def cmd_check(root, args):
    targets = [args.feature] if args.feature else features(root)
    if args.json:
        rows = [dict(feature=f, **lock_record(root, f)) for f in targets]
        print_json({"features": rows})
        return max((check_exit(row["state"], bool(args.feature)) for row in rows), default=0)
    worst = 0
    for f in targets:
        state, det = check(root, f)
        if state == "locked":
            lk = det["lock"]
            print(f"[ok] {f}: đã chốt bởi {lk.get('locked_by')} lúc {lk.get('locked_at')}, khớp {len(lk.get('files', {}))} file")
        elif state == "unlocked":
            print(f"[--] {f}: chưa chốt spec")
            if args.feature:
                worst = 2
        else:
            print(f"[DRIFT] {f}: tài liệu nguồn đã đổi sau khi chốt ({det['lock'].get('locked_at')})")
            for k, label in (("changed", "đổi"), ("added", "thêm"), ("removed", "xóa")):
                for rel in det[k]:
                    print(f"    {label}: {rel}")
            print("    → BA chạy /cr cho thay đổi này, rồi người chạy: sdlc_trace.py unlock "
                  f"{f} --by <tên> --reason <CR-id>, cập nhật spec, chốt lại.")
            worst = 1
    return worst


def cmd_lock(root, args):
    f = args.feature
    cfg = load_cfg(root)
    if not SLUG_RE.match(f):
        raise SystemExit(f"[err] tên tính năng không hợp lệ: {f}")
    spec = os.path.join(root, "intent", f, "spec.md")
    intent = os.path.join(root, "intent", f, "intent.md")
    if not os.path.exists(spec):
        raise SystemExit(f"[err] chưa có {os.path.relpath(spec, root)} (chạy /sdlc-spec {f})")
    problems = []
    if (front_matter_value(intent, "status") or "") != "accepted":
        problems.append("intent.md chưa `status: accepted`")
    verdict, review = review_verdict(root, f, cfg)
    if verdict not in ("PASS", "PASS-WITH-NOTES"):
        problems.append(f"SRS review chưa PASS ({os.path.relpath(review, root)}: {verdict or 'không có'})")
    if (front_matter_value(spec, "status") or "") == "needs-policy-review":
        problems.append("spec còn `needs-policy-review`")
    owner = srs_owner(root, f, cfg)
    if owner == "ba":
        version = (front_matter_value(spec, "srs_version") or "").strip()
        if version in ("", "-"):
            problems.append("SRS của BA: spec chưa ghi `srs_version` (version SRS đã chốt trên Confluence/Jira)")
        if not ba_snapshot_files(root, f):
            problems.append(f"SRS của BA: chưa có bản chụp trong {ba_docs_dir(root)}/{f}/srs/ba/ (chạy /sdlc-srs-import)")
    tier = feature_tier(root, f, cfg)
    if problems and not args.override:
        print("[err] Chưa chốt được:")
        for p in problems:
            print("   - " + p)
        print("   Sửa các điểm trên, hoặc chốt có chủ đích: --override \"lý do\"")
        return 1
    if read_lock(root, f):
        print(f"[warn] {f} đã chốt trước đó; chốt lại với nguồn hiện tại.")
    stamp = now_str()
    set_front_matter(spec, {"status": "accepted", "locked": f"{stamp[:10]} by {args.by}"})
    files = fingerprint(root, f, cfg)
    data = {
        "feature": f, "locked_at": stamp, "locked_by": args.by, "note": args.note or "",
        "override": args.override or "", "srs_review": verdict, "tier": tier, "srs_owner": owner,
        "srs_version": (front_matter_value(spec, "srs_version") or "").strip(), "files": files,
    }
    ref = plan_ref(root, f)
    if tier == "M" and ref:
        # Tier M: the human reads spec and plan in one sitting; locking approves the plan too.
        data["plan_approved"] = {"plan": ref, "by": args.by, "at": stamp, "with_lock": True}
    with open(lock_path(root, f), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    extra = f" — override: {args.override}" if args.override else ""
    log_event(root, f, f"- {stamp} **LOCK** bởi {args.by}: {len(files)} file, SRS review {verdict or '-'}{extra}"
                       + (f" — {args.note}" if args.note else ""))
    print(f"[ok] Đã chốt spec {f} (hạng {tier}, SRS: {'BA ' + data['srs_version'] if owner == 'ba' else 'tự viết'}): "
          f"{len(files)} file nguồn. "
          + ("Kit cài --local: intent/ chỉ nằm trên máy này, không commit." if installed_local(root)
             else f"Commit: git add intent/{f} && git commit -m \"spec-lock: {f}\""))
    if data.get("plan_approved"):
        print(f"     Plan {ref} được duyệt cùng lần chốt (hạng M). Bước tiếp theo: /ak-cook {ref} --tdd")
    elif tier == "L":
        print(f"     Hạng L: /ak-plan --hard intent/{f}/spec.md → đọc plan → approve-plan {f} --by \"<Tên>\" → /ak-cook")
    else:
        print(f"     Bước tiếp theo: /ak-plan --tdd intent/{f}/spec.md")
    return 0


def cmd_approve_plan(root, args):
    f = args.feature
    state, det = check(root, f)
    if state != "locked":
        print(f"[err] {f}: spec {'chưa chốt' if state == 'unlocked' else 'đang DRIFT'}; chốt spec trước khi duyệt plan.")
        return 1
    ref = args.plan or plan_ref(root, f)
    if not ref or not os.path.exists(os.path.join(root, ref)):
        print(f"[err] Không thấy plan ({ref or 'chưa có intent/' + f + '/plan-ref.md'}). Chạy /ak-plan trước.")
        return 1
    lock = det["lock"]
    stamp = now_str()
    lock["plan_approved"] = {"plan": ref, "by": args.by, "at": stamp, "sha256": sha(os.path.join(root, ref))}
    with open(lock_path(root, f), "w", encoding="utf-8") as fh:
        json.dump(lock, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    log_event(root, f, f"- {stamp} **PLAN APPROVED** bởi {args.by}: {ref}")
    print(f"[ok] Đã duyệt plan {ref} cho {f}. Bước tiếp theo: /ak-cook {ref} --tdd")
    return 0


def cmd_unlock(root, args):
    f = args.feature
    if not read_lock(root, f):
        print(f"[skip] {f} chưa chốt.")
        return 0
    os.remove(lock_path(root, f))
    spec = os.path.join(root, "intent", f, "spec.md")
    if os.path.exists(spec):
        set_front_matter(spec, {"status": "draft", "locked": "-"})
    log_event(root, f, f"- {now_str()} **UNLOCK** bởi {args.by}: {args.reason}")
    print(f"[ok] Đã mở khóa {f}. Cập nhật spec theo {args.reason}, chạy lại /sdlc-srs-review rồi chốt lại.")
    return 0


def cmd_allow_close(root, args):
    path = os.path.join(root, ".sdlc", "jira-close.json")
    try:
        with open(path, encoding="utf-8") as fh:
            records = json.load(fh)
    except (OSError, ValueError):
        records = {}
    key = args.key.upper()
    records[key] = {"to": args.to, "evidence": args.evidence, "by": args.by, "at": now_str()}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(records, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    rule = "QA đã xác nhận OK" if args.to == "done" else "đã chốt Cancel"
    print(f"[ok] {key}: cho phép Claude đề xuất chuyển {args.to} ({rule}; bằng chứng: {args.evidence}). "
          "Claude Code vẫn hỏi anh trước khi chuyển.")
    return 0


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(prog="sdlc_trace", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", help="gốc repo (mặc định: tự tìm)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true", help="in JSON cho sdlc-pilot và script")
    s = sub.add_parser("sources")
    s.add_argument("feature")
    c = sub.add_parser("check")
    c.add_argument("feature", nargs="?")
    c.add_argument("--json", action="store_true", help="in JSON cho sdlc-pilot và script")
    lk = sub.add_parser("lock"); lk.add_argument("feature"); lk.add_argument("--by", required=True)
    lk.add_argument("--note"); lk.add_argument("--override", help="chốt dù chưa đủ điều kiện, ghi lý do")
    ap_ = sub.add_parser("approve-plan")
    ap_.add_argument("feature")
    ap_.add_argument("--by", required=True)
    ap_.add_argument("--plan", help="đường dẫn plan (mặc định: intent/<feature>/plan-ref.md)")
    u = sub.add_parser("unlock"); u.add_argument("feature"); u.add_argument("--by", required=True)
    u.add_argument("--reason", required=True, help="ví dụ: CR-12 đổi rule giảm giá")
    ac = sub.add_parser("allow-close", help="profile company: mở Done/Cancel của một ticket Jira cho Claude (vẫn hỏi người)")
    ac.add_argument("key", help="ví dụ ZT-123")
    ac.add_argument("--to", required=True, choices=["done", "cancel"])
    ac.add_argument("--evidence", required=True, help="link comment QA xác nhận OK hoặc quyết định Cancel")
    ac.add_argument("--by", required=True)
    sub.add_parser("knowledge-id", help="in một id mới cho bản ghi tri thức")
    sub.add_parser("lessons-import", help="chép các mục LESSONS.md thành bản ghi proposed trong knowledge/")
    args = ap.parse_args(argv)
    root = find_root(args.root)
    command = {"status": cmd_status, "sources": cmd_sources, "check": cmd_check, "lock": cmd_lock,
               "unlock": cmd_unlock, "approve-plan": cmd_approve_plan, "allow-close": cmd_allow_close,
               "knowledge-id": cmd_knowledge_id, "lessons-import": cmd_lessons_import}[args.cmd]
    try:
        return command(root, args)
    except BadDocsDir as exc:
        if getattr(args, "json", False):
            print_json({"error": str(exc)})
        else:
            print(f"[err] {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
