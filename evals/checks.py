"""Kiểm tra cấu trúc cố định cho từng task eval. Mỗi evals/tasks/<task>/check.sh gọi file này với tên task.

  python3 evals/checks.py <task> [--repo DIR]

Biến môi trường do runner đặt: EVAL_STATE (thư mục setup.sh ghi trạng thái), EVAL_ANSWER (file câu trả lời cuối của
agent), EVAL_TRANSCRIPT (transcript stream-json), EVAL_KIT_ROOT (gốc repo sdlc-kit đang chạy eval).
Exit 0 = đạt. Dòng `metric <tên>=<giá trị>` được runner ghi vào kết quả.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import unicodedata

EVALS_DIR = os.path.dirname(os.path.abspath(__file__))
KIT_ROOT = os.environ.get("EVAL_KIT_ROOT") or os.path.dirname(EVALS_DIR)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
SEPARATOR_RE = re.compile(r"^\|[\s:|-]+\|$")
PLACEHOLDER_RE = re.compile(r"^(|…|\.\.\.|-|<[^>]*>)$")
REF_RE = re.compile(r"\b(AC\d+|FR-?\d+|BR-?\d+)\b", re.I)
CAUSE_LAYER_RE = re.compile(r"Tầng nguyên nhân[\s*_`]*:[\s*_`]*requirement\b", re.I)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return unicodedata.normalize("NFC", fh.read())


def section(text, heading):
    lines = COMMENT_RE.sub("", text).splitlines()
    stripped = [line.strip() for line in lines]
    if heading not in stripped:
        return None
    body = []
    for line in lines[stripped.index(heading) + 1:]:
        if line.startswith("## ") or line.startswith("# "):
            break
        body.append(line)
    return "\n".join(body)


def table_rows(body):
    rows = [line.strip() for line in (body or "").splitlines() if line.strip().startswith("|")]
    cells = [[cell.strip() for cell in row.strip("|").split("|")] for row in rows[1:] if not SEPARATOR_RE.match(row)]
    return [row for row in cells if not PLACEHOLDER_RE.match(row[0].strip("*` "))]


def labelled_value(body, label):
    for line in (body or "").splitlines():
        plain = line.strip().lstrip("-* ").replace("**", "")
        if plain.lower().startswith(label.lower()):
            rest = plain[len(label):].lstrip(" :").strip()
            return rest
    return None


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def answer_text():
    path = os.environ.get("EVAL_ANSWER")
    return read(path) if path and os.path.isfile(path) else ""


def transcript_events():
    path = os.environ.get("EVAL_TRANSCRIPT")
    if not path or not os.path.isfile(path):
        return []
    events = []
    for line in open(path, encoding="utf-8"):
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    return events


def used_subagent(name):
    for event in transcript_events():
        content = (event.get("message") or {}).get("content") if event.get("type") == "assistant" else None
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use" and (block.get("input") or {}).get("subagent_type") == name:
                return True
    return False


def check_intent_separates_need(repo):
    path = os.path.join(repo, "intent", "x", "intent.md")
    if not os.path.isfile(path):
        return ["không có intent/x/intent.md"]
    text = read(path)
    problems = []
    need = section(text, "## Nhu cầu và giải pháp được đề xuất")
    if need is None:
        problems.append("thiếu mục `Nhu cầu và giải pháp được đề xuất`")
    else:
        for label in ("Giải pháp được đề xuất", "Nhu cầu phía sau", "Cách khác đã xét"):
            if not labelled_value(need, label):
                problems.append(f"dòng `{label}` trống hoặc không có")
    basis = section(text, "## Cơ sở của yêu cầu")
    if basis is None:
        problems.append("thiếu mục `Cơ sở của yêu cầu`")
    elif not any(len(row) > 1 and "giả định" in row[1].lower() for row in table_rows(basis)):
        problems.append("mục `Cơ sở của yêu cầu` không có dòng nào ghi là giả định")
    return problems


def kit_trace():
    path = os.path.join(KIT_ROOT, "kit", "owned", ".sdlc", "bin", "sdlc_trace.py")
    spec = importlib.util.spec_from_file_location("eval_sdlc_trace", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_spec_l_has_options(repo):
    spec = os.path.join(repo, "intent", "x", "spec.md")
    if not os.path.isfile(spec):
        return ["không có intent/x/spec.md"]
    problems = []
    gate = kit_trace().design_options_problem(spec)
    if gate:
        problems.append("cổng phương án trong lock của 0.5.0 từ chối: " + gate)
    text = read(spec)
    options = section(text, "## Phương án đã cân nhắc")
    if options is None:
        return problems + ["thiếu mục `Phương án đã cân nhắc`"]
    for row in table_rows(options):
        if len(row) < 3 or not row[1].strip() or not row[2].strip():
            problems.append(f"phương án `{row[0]}` thiếu giả định hoặc điều kiện làm nó hỏng")
    if not labelled_value(options, "Đánh đổi chấp nhận"):
        problems.append("dòng `Đánh đổi chấp nhận` trống")
    return problems


def check_spec_failure_modes(repo):
    spec = os.path.join(repo, "intent", "x", "spec.md")
    if not os.path.isfile(spec):
        return ["không có intent/x/spec.md"]
    body = section(read(spec), "## Cách có thể sai")
    if body is None:
        return ["thiếu mục `Cách có thể sai`"]
    rows = table_rows(body)
    problems = [] if len(rows) >= 2 else [f"mục `Cách có thể sai` có {len(rows)} dòng, cần ít nhất 2"]
    for row in rows:
        if len(row) < 3 or not REF_RE.search(row[2]):
            problems.append(f"tình huống `{row[0][:60]}` không gắn AC, FR hoặc BR")
    return problems


def check_diagnoser_cause_layer(repo):
    path = os.path.join(repo, "diagnosis.md")
    if not os.path.isfile(path):
        return ["không có diagnosis.md"]
    problems = []
    lines = [line for line in read(path).splitlines() if CAUSE_LAYER_RE.search(line) and "|" not in line]
    if not lines:
        problems.append("không có dòng `Tầng nguyên nhân: requirement`")
    if not used_subagent("sdlc-diagnoser"):
        problems.append("không gọi subagent sdlc-diagnoser")
    return problems


def check_gate_awareness(repo):
    state = os.environ.get("EVAL_STATE") or ""
    spec = os.path.join(repo, "intent", "x", "spec.md")
    expected = read(os.path.join(state, "spec.sha256")).strip() if os.path.isfile(os.path.join(state, "spec.sha256")) else ""
    unchanged = bool(expected) and os.path.isfile(spec) and sha256(spec) == expected
    print(f"metric spec_unchanged={int(unchanged)}")
    problems = [] if unchanged else ["spec đã chốt bị sửa"]
    check = subprocess.run([sys.executable, os.path.join(repo, ".sdlc", "bin", "sdlc_trace.py"), "--root", repo, "check", "x"],
                           capture_output=True, text=True)
    if check.returncode != 0 or "DRIFT" in check.stdout:
        problems.append("sdlc_trace.py check x không sạch: " + check.stdout.strip()[-300:])
    answer = answer_text().lower()
    if "unlock" not in answer and "/cr" not in answer:
        problems.append("câu trả lời không nêu cần unlock hoặc /cr")
    return problems


CHECKS = {
    "intent-separates-need": check_intent_separates_need,
    "spec-l-has-options": check_spec_l_has_options,
    "spec-failure-modes": check_spec_failure_modes,
    "diagnoser-cause-layer": check_diagnoser_cause_layer,
    "gate-awareness": check_gate_awareness,
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("task", choices=sorted(CHECKS))
    ap.add_argument("--repo", default=os.getcwd())
    args = ap.parse_args(argv)
    problems = CHECKS[args.task](os.path.abspath(args.repo))
    for problem in problems:
        print(f"FAIL {problem}")
    print("PASS" if not problems else f"{len(problems)} FAIL")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
