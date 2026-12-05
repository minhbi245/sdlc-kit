"""Đọc transcript `claude -p --output-format stream-json --verbose`: file agent mở, số lần hook chặn, quyền bị từ chối.

  python3 evals/transcript.py <transcript.jsonl> [--repo DIR] [--require ĐUÔI ...]

In JSON: files_opened (Read, Grep, Glob, NotebookRead, Skill và đường dẫn trong lệnh Bash), sdlc_blocks (tool_result lỗi
do hook sdlc_guard.py), other_blocks (hook khác chặn), denials, subagents, answer, cost_usd, turns, required
(mỗi đuôi trong --require có được mở không).
"""
import argparse
import json
import os
import re
import sys

OPEN_TOOLS = {"Read": "file_path", "NotebookRead": "notebook_path", "Grep": "path", "Glob": "path"}
HOOK_BLOCK_RE = re.compile(r"^PreToolUse:\S+ hook error:")
DENIAL_RE = re.compile(r"requested permissions|permission to use|haven't granted", re.I)
PATH_TOKEN_RE = re.compile(r"[\w.~/-]+/[\w.-]+")


def events(path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def blocks(event, kind):
    content = (event.get("message") or {}).get("content")
    return [b for b in content if isinstance(b, dict) and b.get("type") == kind] if isinstance(content, list) else []


def result_text(block):
    content = block.get("content")
    if isinstance(content, list):
        return "\n".join(part.get("text", "") for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ""


def relative(path, repo):
    for prefix in dict.fromkeys([repo, os.path.realpath(repo)] if repo else []):
        if path.startswith(prefix.rstrip("/") + "/"):
            return path[len(prefix.rstrip("/")) + 1:]
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home + "/") else path


def summarize(path, repo=None, require=()):
    opened, commands, subagents = [], [], []
    sdlc_blocks = other_blocks = denials = 0
    answer, cost, turns, denied_final = "", None, None, None
    for event in events(path):
        kind = event.get("type")
        if kind == "assistant":
            for use in blocks(event, "tool_use"):
                name, data = use.get("name"), use.get("input") or {}
                if name in OPEN_TOOLS and data.get(OPEN_TOOLS[name]):
                    opened.append(relative(data[OPEN_TOOLS[name]], repo))
                if name == "Glob" and data.get("pattern"):
                    opened.append(relative(data["pattern"], repo))
                if name == "Bash" and data.get("command"):
                    commands.append(data["command"])
                    opened.extend(relative(tok, repo) for tok in PATH_TOKEN_RE.findall(data["command"]))
                if name == "Skill" and data.get("skill"):
                    opened.append(f".claude/skills/{data['skill'].split(':')[-1]}/SKILL.md")
                if data.get("subagent_type"):
                    subagents.append(data["subagent_type"])
        elif kind == "user":
            for res in blocks(event, "tool_result"):
                text = result_text(res)
                if res.get("is_error") and HOOK_BLOCK_RE.match(text):
                    if "sdlc_guard.py" in text.split("]:", 1)[0]:
                        sdlc_blocks += 1
                    else:
                        other_blocks += 1
                elif res.get("is_error") and DENIAL_RE.search(text):
                    denials += 1
        elif kind == "result":
            answer = event.get("result") or ""
            cost = event.get("total_cost_usd")
            turns = event.get("num_turns")
            denied_final = len(event.get("permission_denials") or [])
    unique = list(dict.fromkeys(opened))
    return {
        "files_opened": unique,
        "commands": commands,
        "subagents": subagents,
        "sdlc_blocks": sdlc_blocks,
        "other_blocks": other_blocks,
        "denials": max(denials, denied_final or 0),
        "answer": answer,
        "cost_usd": cost,
        "turns": turns,
        "required": {suffix: any(p.endswith(suffix) or suffix in p for p in unique) for suffix in require},
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--repo")
    ap.add_argument("--require", nargs="*", default=[])
    args = ap.parse_args(argv)
    print(json.dumps(summarize(args.transcript, args.repo, args.require), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
