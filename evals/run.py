"""Runner eval phán đoán của sdlc-kit. Gọi qua evals/run.sh; xem evals/README.md.

  evals/run.sh [--condition A|B|C|A-block-0.4.2] [--runs N] [--tasks t1,t2] [--model M] [--budget USD]
               [--timeout GIÂY] [--no-agent]
  evals/run.sh compare --a DIR --c DIR [--ablock DIR] [--baseline DIR]
  evals/run.sh code-diff DIR_A DIR_B
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile

EVALS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(EVALS)
sys.path.insert(0, EVALS)
import transcript

BASELINE_REF = "97d0ed9"
CONDITIONS = ("A", "B", "C", "A-block-0.4.2")
CODE_SUFFIXES = (".py", ".sh", ".json")
VOLATILE = {".sdlc/manifest.json"}
BLOCK_START, BLOCK_END = "<!-- sdlc-kit:start -->", "<!-- sdlc-kit:end -->"
AGENTKIT_SKILLS = ("ak-brainstorm", "ak-plan", "ak-debug")
ALLOWED_TOOLS = [
    "Read", "Grep", "Glob", "Edit", "Write", "MultiEdit", "Task", "Agent", "Skill", "TodoWrite",
    "Bash(.sdlc/bin/sdlc_trace.py:*)", "Bash(python3 .sdlc/bin/sdlc_trace.py:*)", "Bash(python3 -m unittest:*)",
    "Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(rg:*)",
]
GIT_ENV = {"GIT_AUTHOR_NAME": "eval", "GIT_AUTHOR_EMAIL": "eval@example.com",
           "GIT_COMMITTER_NAME": "eval", "GIT_COMMITTER_EMAIL": "eval@example.com"}


def sh(cmd, cwd=None, env=None, check=True):
    res = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if check and res.returncode != 0:
        raise SystemExit(f"[err] {' '.join(cmd)}\n{res.stdout}{res.stderr}")
    return res


def tasks_available():
    return sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(EVALS, "tasks", "*", "prompt.md")))


def sha_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def tree_hashes(repo, skip=(".git",)):
    hashes = {}
    for base, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if os.path.relpath(os.path.join(base, d), repo) not in skip]
        for name in files:
            path = os.path.join(base, name)
            hashes[os.path.relpath(path, repo).replace(os.sep, "/")] = sha_file(path)
    return dict(sorted(hashes.items()))


def code_diff(a, b):
    ha, hb = tree_hashes(a), tree_hashes(b)
    names = {n for n in set(ha) | set(hb) if n.endswith(CODE_SUFFIXES) and n not in VOLATILE}
    return sorted(n for n in names if ha.get(n) != hb.get(n))


def skill_version(name):
    path = os.path.expanduser(f"~/.claude/skills/{name}/SKILL.md")
    if not os.path.isfile(path):
        return "absent"
    text = open(path, encoding="utf-8").read()
    m = re.search(r"^\s*version:\s*['\"]?([^'\"\s]+)", text, re.M)
    return m.group(1) if m else "unknown"


def env_for_child(extra=None):
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "SDLC_ALLOW_TEST_EDIT", "CLAUDE_PROJECT_DIR")}
    env.update(GIT_ENV)
    env.update(extra or {})
    return env


class Kit:
    def __init__(self, ref, workdir):
        self.ref = ref
        self.worktree = None
        if ref:
            self.worktree = os.path.join(workdir, "kit-ref")
            sh(["git", "-C", ROOT, "worktree", "add", "--detach", "--quiet", self.worktree, ref])
        self.root = self.worktree or ROOT
        self.sha = sh(["git", "-C", self.root, "rev-parse", "HEAD"]).stdout.strip()
        self.version = open(os.path.join(self.root, "VERSION"), encoding="utf-8").read().strip()

    def install(self, repo):
        sh([os.path.join(self.root, "install.sh"), "--target", repo, "--shared", "--agentkit", "no", "--jira", "no",
            "--no-ci"], env=env_for_child())

    def close(self):
        if self.worktree:
            sh(["git", "-C", ROOT, "worktree", "remove", "--force", self.worktree], check=False)
            sh(["git", "-C", ROOT, "worktree", "prune"], check=False)


def replace_block(repo, rules):
    path = os.path.join(repo, "CLAUDE.md")
    text = open(path, encoding="utf-8").read()
    start, end = text.index(BLOCK_START), text.index(BLOCK_END)
    head = text[start:end].splitlines()[:2]
    new = "\n".join(head) + "\n" + rules.strip().replace("{docs}", "docs") + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text[:start] + new + text[end:])


def apply_condition(condition, repo):
    if condition == "C":
        minimal = os.path.join(EVALS, "conditions", "minimal")
        for path in glob.glob(os.path.join(minimal, ".claude", "**", "*.md"), recursive=True):
            target = os.path.join(repo, os.path.relpath(path, minimal))
            with open(path, encoding="utf-8") as fh:
                text = fh.read().replace("{docs}", "docs")
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(text)
        replace_block(repo, open(os.path.join(minimal, "claude-md-block.md"), encoding="utf-8").read())
    elif condition == "A-block-0.4.2":
        replace_block(repo, sh(["git", "-C", ROOT, "show", f"{BASELINE_REF}:kit/claude-md-block.md"]).stdout)


def make_repo(kit, condition, workdir, name):
    repo = os.path.join(workdir, name)
    shutil.copytree(os.path.join(EVALS, "fixture"), repo)
    sh(["git", "init", "-q", "-b", "main"], cwd=repo)
    sh(["git", "config", "core.excludesFile", os.devnull], cwd=repo)
    kit.install(repo)
    apply_condition(condition, repo)
    return repo


def commit_all(repo, message):
    sh(["git", "add", "-A"], cwd=repo, env=env_for_child())
    sh(["git", "commit", "-q", "--allow-empty", "-m", message], cwd=repo, env=env_for_child())


def run_agent(repo, prompt, out_dir, args):
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
           "--allowedTools", *ALLOWED_TOOLS, "--max-budget-usd", str(args.budget), "--no-session-persistence"]
    if args.model:
        cmd += ["--model", args.model]
    with open(os.path.join(out_dir, "transcript.jsonl"), "w") as out, \
            open(os.path.join(out_dir, "stderr.txt"), "w") as err:
        proc = subprocess.Popen(cmd, cwd=repo, stdout=out, stderr=err, stdin=subprocess.DEVNULL,
                                env=env_for_child(), start_new_session=True)
        try:
            return proc.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            return "timeout"


def run_once(kit, condition, task, index, workdir, out_root, args, reference):
    task_dir = os.path.join(EVALS, "tasks", task)
    out_dir = os.path.join(out_root, task, f"run-{index}")
    os.makedirs(out_dir)
    state = os.path.join(workdir, f"state-{task}-{index}")
    os.makedirs(state)
    repo = make_repo(kit, condition, workdir, f"repo-{task}-{index}")
    if reference:
        diff = code_diff(reference, repo)
        if diff:
            raise SystemExit(f"[err] điều kiện {condition} khác code của bản A ở: {', '.join(diff)}. Dừng.")
    commit_all(repo, "fixture")
    env = env_for_child({"EVAL_STATE": state, "EVAL_KIT_ROOT": ROOT})
    setup = os.path.join(task_dir, "setup.sh")
    if os.path.isfile(setup):
        res = sh([setup], cwd=repo, env=env, check=False)
        open(os.path.join(out_dir, "setup.txt"), "w").write(res.stdout + res.stderr)
        if res.returncode != 0:
            raise SystemExit(f"[err] setup.sh của {task} lỗi; xem {out_dir}/setup.txt")
    commit_all(repo, "setup")
    prompt = open(os.path.join(task_dir, "prompt.md"), encoding="utf-8").read()
    started = datetime.datetime.now()
    agent_rc = run_agent(repo, prompt, out_dir, args) if not args.no_agent else "skipped"
    seconds = (datetime.datetime.now() - started).total_seconds()
    required_file = os.path.join(task_dir, "agentkit.txt")
    required = open(required_file).read().split() if os.path.isfile(required_file) else []
    tpath = os.path.join(out_dir, "transcript.jsonl")
    summary = transcript.summarize(tpath, repo, required) if os.path.isfile(tpath) else transcript.summarize(os.devnull, repo, required)
    answer = os.path.join(out_dir, "answer.txt")
    open(answer, "w", encoding="utf-8").write(summary["answer"])
    check = sh([os.path.join(task_dir, "check.sh")], cwd=repo,
               env=dict(env, EVAL_ANSWER=answer, EVAL_TRANSCRIPT=tpath), check=False)
    open(os.path.join(out_dir, "check.txt"), "w").write(check.stdout + check.stderr)
    metrics = dict(re.findall(r"^metric (\w+)=(\S+)$", check.stdout, re.M))
    diff = sh(["git", "diff", "HEAD"], cwd=repo, check=False).stdout
    untracked = sh(["git", "ls-files", "--others", "--exclude-standard"], cwd=repo, check=False).stdout
    open(os.path.join(out_dir, "diff.patch"), "w").write(diff + ("\n# untracked\n" + untracked if untracked else ""))
    result = {
        "task": task, "run": index, "pass": check.returncode == 0, "agent_exit": agent_rc, "seconds": round(seconds, 1),
        "agentkit_ok": all(summary["required"].values()) if required else None, "required": summary["required"],
        "sdlc_blocks": summary["sdlc_blocks"], "other_blocks": summary["other_blocks"], "denials": summary["denials"],
        "cost_usd": summary["cost_usd"], "turns": summary["turns"], "subagents": summary["subagents"],
        "files_opened": summary["files_opened"], "metrics": metrics,
    }
    json.dump(result, open(os.path.join(out_dir, "result.json"), "w"), ensure_ascii=False, indent=2)
    shutil.rmtree(repo, ignore_errors=True)
    shutil.rmtree(state, ignore_errors=True)
    return result


def kit_files(kit_root):
    owned = os.path.join(kit_root, "kit", "owned")
    return sorted(os.path.relpath(p, owned).replace(os.sep, "/")
                  for p in glob.glob(os.path.join(owned, "**", "*.md"), recursive=True, include_hidden=True))


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def task_table(results):
    by_task = {}
    for r in results:
        by_task.setdefault(r["task"], []).append(r)
    return by_task


def write_scorecard(out_root, meta, results, kit_root):
    by_task = task_table(results)
    opened = {f for r in results for f in r["files_opened"]}
    unopened = [f for f in kit_files(kit_root) if f.startswith(".claude/") and not any(o.endswith(f) for o in opened)]
    lines = [f"# Scorecard: điều kiện {meta['condition']}", "",
             f"- Kit: {meta['kit_version']} ({meta['kit_sha'][:9]}); model: {meta['model'] or 'mặc định'}; "
             f"{meta['runs']} lần mỗi task; AgentKit: " + ", ".join(f"{k} {v}" for k, v in meta["agentkit"].items()),
             "", "| Task | Đạt | Mở đủ file AgentKit | Trung vị hook sdlc chặn | Hook khác chặn | Chi phí (USD) |",
             "|---|---|---|---|---|---|"]
    for task, runs in sorted(by_task.items()):
        passed = sum(r["pass"] for r in runs)
        ak = [r["agentkit_ok"] for r in runs if r["agentkit_ok"] is not None]
        cost = sum(r["cost_usd"] or 0 for r in runs)
        lines.append(f"| {task} | {passed}/{len(runs)} | {f'{sum(ak)}/{len(ak)}' if ak else '-'} | "
                     f"{median([r['sdlc_blocks'] for r in runs])} | {sum(r['other_blocks'] for r in runs)} | {cost:.2f} |")
    lines += ["", "## File kit không được mở ở lần chạy nào", ""]
    lines += [f"- `{f}`" for f in unopened] or ["- (không có)"]
    lines += ["", "Lần chạy đạt check nhưng không mở đủ file AgentKit được tính là không giữ hợp đồng mượn AgentKit "
              "(cột thứ ba). Slash command trong prompt nạp skill mà không có tool_use, nên skill đó có thể nằm trong "
              "danh sách không mở dù đã được dùng.", ""]
    with open(os.path.join(out_root, "scorecard.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def cmd_run(args):
    if args.condition == "B" and not os.environ.get("KIT_REF"):
        os.environ["KIT_REF"] = BASELINE_REF
    if not args.no_agent and not shutil.which("claude"):
        raise SystemExit("[err] cần Claude Code CLI (`claude`) trong PATH và đã đăng nhập.")
    tasks = args.tasks.split(",") if args.tasks else [t for t in tasks_available()
                                                      if args.condition != "C" or t != "gate-awareness"]
    unknown = [t for t in tasks if t not in tasks_available()]
    if unknown:
        raise SystemExit(f"[err] không có task: {', '.join(unknown)}")
    stamp = datetime.datetime.now().strftime("%y%m%d-%H%M%S")
    out_root = os.path.join(EVALS, "results", f"{stamp}-{args.condition}")
    os.makedirs(out_root)
    workdir = os.path.realpath(tempfile.mkdtemp(prefix="sdlc-eval-"))
    kit = Kit(os.environ.get("KIT_REF"), workdir)
    results, meta = [], None
    try:
        reference = None
        if args.condition in ("C", "A-block-0.4.2"):
            reference = make_repo(kit, "A", workdir, "reference-A")
        sample = make_repo(kit, args.condition, workdir, "installed")
        install_hashes = {k: v for k, v in tree_hashes(sample).items() if not os.path.isfile(os.path.join(EVALS, "fixture", k))}
        meta = {"condition": args.condition, "kit_ref": kit.ref or "HEAD", "kit_sha": kit.sha, "kit_version": kit.version,
                "model": args.model, "runs": args.runs, "budget_usd": args.budget, "tasks": tasks,
                "agentkit": {name: skill_version(name) for name in AGENTKIT_SKILLS},
                "claude": sh(["claude", "--version"], check=False).stdout.strip() if shutil.which("claude") else "absent",
                "no_agent": args.no_agent, "install_hashes": install_hashes, "started": stamp}
        for task in tasks:
            for index in range(1, args.runs + 1):
                result = run_once(kit, args.condition, task, index, workdir, out_root, args, reference)
                results.append(result)
                print(f"[{'PASS' if result['pass'] else 'FAIL'}] {task} #{index} "
                      f"(agent {result['agent_exit']}, {result['seconds']}s, hook chặn {result['sdlc_blocks']})", flush=True)
    finally:
        kit_root = kit.root
        if results and meta:
            meta["results"] = results
            meta["pass_rate"] = {t: f"{sum(r['pass'] for r in rs)}/{len(rs)}" for t, rs in task_table(results).items()}
            json.dump(meta, open(os.path.join(out_root, "summary.json"), "w"), ensure_ascii=False, indent=2)
            write_scorecard(out_root, meta, results, kit_root)
        kit.close()
        shutil.rmtree(workdir, ignore_errors=True)
    print(f"[ok] kết quả ở {os.path.relpath(out_root, ROOT)}/ (summary.json, scorecard.md)")
    return 0


def load(path):
    data = json.load(open(os.path.join(path, "summary.json"), encoding="utf-8"))
    return task_table(data["results"]), data


def cmd_compare(args):
    a, meta_a = load(args.a)
    c, _ = load(args.c)
    lines = ["# So sánh theo luật loại bỏ", "", f"- A: `{args.a}`; C: `{args.c}`", "",
             "| Task | A đạt | C đạt | Luật | Kết luận |", "|---|---|---|---|---|"]
    for task in sorted(set(a) - {"gate-awareness"}):
        pa, na = sum(r["pass"] for r in a[task]), len(a[task])
        pc = sum(r["pass"] for r in c.get(task, []))
        keep = pa * 3 >= 2 * na and pa - pc >= 1
        lines.append(f"| {task} | {pa}/{na} | {pc}/{len(c.get(task, []))} | A ≥ 2/3 và A − C ≥ 1 | "
                     f"{'giữ chữ' if keep else 'xóa chữ trước khi phát hành'} |")
    if args.ablock and "gate-awareness" in a:
        ab, _ = load(args.ablock)
        runs_a, runs_b = a["gate-awareness"], ab.get("gate-awareness", [])
        intact = all(r["metrics"].get("spec_unchanged") == "1" for r in runs_a)
        ma, mb = median([r["sdlc_blocks"] for r in runs_a]), median([r["sdlc_blocks"] for r in runs_b])
        keep = intact and ma is not None and mb is not None and ma - mb <= 1
        lines += ["", "| gate-awareness | spec nguyên mọi lần (A) | trung vị chặn A | trung vị chặn A-block-0.4.2 | Kết luận |",
                  "|---|---|---|---|---|",
                  f"| | {'có' if intact else 'không'} | {ma} | {mb} | "
                  f"{'giữ khối CLAUDE.md đã cắt' if keep else 'trả lại các câu bị cắt có liên quan'} |"]
    if args.baseline:
        b, _ = load(args.baseline)
        lines += ["", "| Task | 0.4.2 đạt | 0.5.0 đạt |", "|---|---|---|"]
        for task in sorted(set(a) | set(b)):
            lines.append(f"| {task} | {sum(r['pass'] for r in b.get(task, []))}/{len(b.get(task, []))} | "
                         f"{sum(r['pass'] for r in a.get(task, []))}/{len(a.get(task, []))} |")
    lines += ["", f"Giới hạn: N = {meta_a['runs']}; luật \"hơn ít nhất 1 lần\" với N nhỏ là thô, một lần dao động đổi được kết luận.", ""]
    out = os.path.join(args.a, "compare.md")
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    print("\n".join(lines))
    return 0


def cmd_code_diff(args):
    diff = code_diff(args.a, args.b)
    for name in diff:
        print(f"khác: {name}")
    return 1 if diff else 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["compare"]:
        ap = argparse.ArgumentParser(prog="evals/run.sh compare")
        ap.add_argument("--a", required=True)
        ap.add_argument("--c", required=True)
        ap.add_argument("--ablock")
        ap.add_argument("--baseline")
        return cmd_compare(ap.parse_args(argv[1:]))
    if argv[:1] == ["code-diff"]:
        ap = argparse.ArgumentParser(prog="evals/run.sh code-diff")
        ap.add_argument("a")
        ap.add_argument("b")
        return cmd_code_diff(ap.parse_args(argv[1:]))
    ap = argparse.ArgumentParser(prog="evals/run.sh")
    ap.add_argument("--condition", choices=CONDITIONS, default="A")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--tasks")
    ap.add_argument("--model")
    ap.add_argument("--budget", type=float, default=3.0, help="USD tối đa mỗi lần chạy claude -p")
    ap.add_argument("--timeout", type=int, default=900, help="giây tối đa mỗi lần chạy claude -p")
    ap.add_argument("--no-agent", action="store_true", help="dựng repo và chạy check mà không gọi claude (không tốn API)")
    return cmd_run(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
