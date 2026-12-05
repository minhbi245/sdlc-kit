"""Sinh bản tối thiểu cho điều kiện C của eval từ kit/owned theo một quy tắc cố định.

  python3 evals/conditions/make_minimal.py            ghi evals/conditions/minimal/
  python3 evals/conditions/make_minimal.py --check    exit 1 khi bản đã commit khác bản sinh ra

Quy tắc cho mỗi .claude/skills/sdlc-*/SKILL.md và .claude/agents/sdlc-diagnoser.md:
  1. Giữ frontmatter, tiêu đề H1, và các bước đánh số (dòng `1. …` cùng các dòng thụt vào ngay sau nó; tiêu đề
     `## 1. …` cùng thân của nó). Giữ tiêu đề `##` của mục có bước được giữ. Bỏ mọi thứ khác.
  2. Trong phần được giữ, bỏ khối mở đầu (Phase này giải quyết, Câu hỏi cần trả lời, Đạt khi), câu hướng dẫn mượn
     AgentKit (câu nhắc `ak-…` hay AgentKit) và câu dự phòng (bắt đầu bằng `Dự phòng`).
Khối CLAUDE.md chỉ giữ dòng tiêu đề và dòng chọn bước tiếp theo (dòng nhắc `/sdlc-flow`).
"""
import argparse
import glob
import os
import re
import sys

EVALS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT_ROOT = os.path.dirname(EVALS_DIR)
OWNED = os.path.join(KIT_ROOT, "kit", "owned")
OUT = os.path.join(EVALS_DIR, "conditions", "minimal")
OPENING_RE = re.compile(r"^\s*- \*\*(Phase này giải quyết|Câu hỏi cần trả lời|Đạt khi):\*\*")
DROP_SENTENCE_RE = re.compile(r"`?ak-[a-z0-9-]+|AgentKit", re.I)
FALLBACK_RE = re.compile(r"^(\*\*)?Dự phòng", re.I)
STEP_RE = re.compile(r"^\d+\. ")
NUMBERED_HEADING_RE = re.compile(r"^#{2,3} \d+\. ")
HEADING_RE = re.compile(r"^#{1,3} ")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[^\s])")
PREFIX_RE = re.compile(r"^(\s*(?:[-*]|\d+\.)\s+)?(.*)$")


def split_front_matter(text):
    if not text.startswith("---\n"):
        return "", text
    end = text.index("\n---\n", 4) + 5
    return text[:end], text[end:]


def mark_numbered_heading(lines, keep, i):
    keep[i] = True
    i += 1
    while i < len(lines) and not HEADING_RE.match(lines[i]):
        keep[i] = True
        i += 1
    return i


def mark_step(lines, keep, i):
    keep[i] = True
    i += 1
    fence = False
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("```"):
            fence = not fence
        if not (fence or line.startswith((" ", "\t")) or line.strip().startswith("```")):
            break
        keep[i] = True
        i += 1
    return i


def mark_section_headings(lines, keep):
    for idx, line in enumerate(lines):
        if not line.startswith("## ") or NUMBERED_HEADING_RE.match(line):
            continue
        j = idx + 1
        while j < len(lines) and not HEADING_RE.match(lines[j]):
            if keep[j] and lines[j].strip():
                keep[idx] = True
                break
            j += 1


def kept_lines(body):
    lines = body.splitlines()
    keep = [False] * len(lines)
    i = 0
    while i < len(lines):
        if lines[i].startswith("# "):
            keep[i] = True
            i += 1
        elif NUMBERED_HEADING_RE.match(lines[i]):
            i = mark_numbered_heading(lines, keep, i)
        elif STEP_RE.match(lines[i]):
            i = mark_step(lines, keep, i)
        else:
            i += 1
    mark_section_headings(lines, keep)
    return [line for line, k in zip(lines, keep) if k]


def strip_sentences(line):
    if OPENING_RE.match(line):
        return None
    if line.strip().startswith("|") or HEADING_RE.match(line):
        return line
    prefix, rest = PREFIX_RE.match(line).groups()
    indent = rest[:len(rest) - len(rest.lstrip())]
    sentences = []
    for sentence in SENTENCE_RE.split(rest.strip()):
        if FALLBACK_RE.match(sentence):
            break
        if not DROP_SENTENCE_RE.search(sentence):
            sentences.append(sentence)
    text = " ".join(sentences).strip()
    if not text:
        return None if rest.strip() else line
    return (prefix or "") + indent + text


def minimal_doc(text):
    head, body = split_front_matter(text)
    out = []
    fence = False
    for line in kept_lines(body):
        if line.strip().startswith("```"):
            fence = not fence
            out.append(line)
            continue
        new = line if fence else strip_sentences(line)
        if new is not None:
            out.append(new)
    return head + "\n" + "\n".join(out).strip("\n") + "\n"


def minimal_block(text):
    lines = [line for line in text.splitlines() if line.startswith("## ") or "/sdlc-flow" in line]
    return "\n".join(lines) + "\n"


def sources():
    files = sorted(glob.glob(os.path.join(OWNED, ".claude", "skills", "sdlc-*", "SKILL.md")))
    files.append(os.path.join(OWNED, ".claude", "agents", "sdlc-diagnoser.md"))
    return files


def generated():
    result = {}
    for path in sources():
        with open(path, encoding="utf-8") as fh:
            result[os.path.relpath(path, OWNED)] = minimal_doc(fh.read())
    with open(os.path.join(KIT_ROOT, "kit", "claude-md-block.md"), encoding="utf-8") as fh:
        result["claude-md-block.md"] = minimal_block(fh.read())
    return result


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    files = generated()
    stale = []
    for rel, text in files.items():
        path = os.path.join(OUT, rel)
        current = open(path, encoding="utf-8").read() if os.path.isfile(path) else None
        if current == text:
            continue
        stale.append(rel)
        if not args.check:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
    if args.check and stale:
        print("[err] bản tối thiểu cũ so với kit/owned: " + ", ".join(stale) + ". Chạy evals/conditions/make_minimal.py")
        return 1
    print(f"[ok] {'đã kiểm' if args.check else 'đã ghi'} {len(files)} file trong evals/conditions/minimal/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
