#!/usr/bin/env python3
"""sdlc-kit guard — deterministic hooks for the AI-native SDLC playbook.

Registered in .claude/settings.json by the sdlc-kit installer. Each command runs the interpreter
recorded in .sdlc/python (falling back to python3 on PATH) on this script:
  <python> "${CLAUDE_PROJECT_DIR}/.claude/hooks/sdlc_guard.py" pre-edit   (PreToolUse: Edit|Write|MultiEdit|NotebookEdit)
  <python> "${CLAUDE_PROJECT_DIR}/.claude/hooks/sdlc_guard.py" pre-bash   (PreToolUse: Bash — lock, unlock, approve-plan, allow-close ask the user; other commands naming the lock records or sdlc_trace must be read-only)
  <python> "${CLAUDE_PROJECT_DIR}/.claude/hooks/sdlc_guard.py" post-edit  (PostToolUse: Edit|Write|MultiEdit)
  <python> "${CLAUDE_PROJECT_DIR}/.claude/hooks/sdlc_guard.py" prompt     (UserPromptSubmit: gate /ak-plan, /ak-cook)
  <python> "${CLAUDE_PROJECT_DIR}/.claude/hooks/sdlc_guard.py" pre-skill  (PreToolUse: Skill — same gate when Claude calls it)
  <python> "${CLAUDE_PROJECT_DIR}/.claude/hooks/sdlc_guard.py" pre-mcp    (PreToolUse: mcp__.* — company profile: read, comment and Bug/Task/Sub-task creation pass, transitions and issue links ask the user, Done/Cancel need allow-close, other writes blocked)

Exit 2 blocks the tool call (PreToolUse) or sends feedback to Claude (PostToolUse).
Config: .sdlc/config.json (protected path; only humans edit it).

Note: hooks are a guardrail, not a complete security boundary. Pair them with the
sandbox, managed settings, branch protection and CI environment approvals.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

DEFAULTS = {
    "base_branch": "main",
    "fix_branch_patterns": ["fix/*", "bugfix/*", "hotfix/*"],
    "test_globs": [
        "**/test/**", "**/tests/**", "**/__tests__/**", "**/spec/**",
        "**/*_test.*", "**/*.test.*", "**/*.spec.*", "**/test_*.py",
    ],
    "protected_paths": [
        ".claude/hooks/**", ".claude/settings.json", ".claude/settings.local.json", ".sdlc/**", ".agentkit/**",
        "ops/bands.yaml", ".github/workflows/**", "REVIEW.md",
        ".env", ".env.*", "!.env.example",
    ],
    "release_command_patterns": [
        r"\bterraform\s+(apply|destroy)\b",
        r"\bkubectl\b.*\b(apply|delete|rollout|scale|set)\b.*prod",
        r"\bhelm\s+(upgrade|install|uninstall|rollback)\b.*prod",
        r"\bgit\s+push\b.*\s(--force|-f)(\s|$)",
        r"\bgit\s+push\b.*[\s:](main|master|production)(\s|$)",
        r"\bgit\s+tag\s+(?!-l\b|--list\b|-n\d*\b|--contains\b|--points-at\b|--sort\b|--merged\b)\S",
        r"\bgh\s+release\s+create\b",
        r"\b(npm|pnpm|yarn)\s+publish\b",
        r"\bdeploy\b.*\bprod(uction)?\b",
    ],
    "tamper_command_patterns": [
        r"(>|>>|\btee\b|\bsed\s+-i|\brm\b|\bmv\b|\bcp\b|\bchmod\b|\bln\b|\btruncate\b).*(\.claude/hooks|\.claude/settings(\.local)?\.json|\.sdlc/)",
        r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*\s+(/|~|\$HOME)(\s|$)",
    ],
    "secret_allow_patterns": [],
    "formatters": {
        ".py": ["ruff format {file}"],
        ".js,.jsx,.ts,.tsx,.mjs,.cjs,.json,.css,.scss,.html,.vue,.svelte": ["npx --no-install prettier --write {file}"],
        ".go": ["gofmt -w {file}"],
        ".rs": ["rustfmt {file}"],
    },
    "linters": {
        ".py": ["ruff check {file}"],
        ".js,.jsx,.ts,.tsx,.mjs,.cjs,.vue,.svelte": ["npx --no-install eslint {file}"],
        ".go": ["go vet ./..."],
    },
    "lint_timeout_sec": 30,
    "profile": "personal",
    "default_tier": "M",
    "mcp_guard": {
        "servers": ["atlassian"],
        "allow": "(?i)comment",
        "block": "(?i)^(create|edit|update|transition|delete|move|archive|assign|add|link|set|post|put|remove|upload)",
        "closing_transitions": "(?i)\\b(done|cancel\\w*|close\\w*|resolve\\w*|reject\\w*)\\b",
        "create_issue_types": "(?i)^(bug|task|sub-?task|sub-?bug)$",
        "ask": "(?i)^create(jira)?issue_?link$",
    },
}
CLOSE_FILE = ".sdlc/jira-close.json"
TRANSITION_ACTION = re.compile(r"(?i)^transition")
CREATE_ISSUE_ACTION = re.compile(r"(?i)^create(jira)?issue$")

SECRET_PATTERNS = [
    ("AWS access key", r"AKIA[0-9A-Z]{16}"),
    ("private key", r"-----BEGIN (RSA |EC |OPENSSH |DSA |PGP |ENCRYPTED )?PRIVATE KEY-----"),
    ("GitHub token", r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    ("GitHub fine-grained token", r"\bgithub_pat_[A-Za-z0-9_]{50,}\b"),
    ("Anthropic API key", r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    ("OpenAI API key", r"\bsk-(proj-)?[A-Za-z0-9_\-]{32,}"),
    ("Slack token", r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
    ("Google API key", r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    ("Stripe live key", r"\b(sk|rk)_live_[0-9A-Za-z]{20,}"),
    ("hard-coded credential",
     r"(?i)\b(api[_-]?key|secret|passwd|password|access[_-]?token|auth[_-]?token)\b\s*[:=]\s*['\"]([^'\"\s]{12,})['\"]"),
]
# Spec-lock rules are always enforced (not overridable from .sdlc/config.json).
LOCK_FILE_RE = re.compile(r"^intent/([^/]+)/(spec\.lock\.json|lock-log\.md)$")
LOCKED_SPEC_RE = re.compile(r"^intent/([^/]+)/spec\.md$")
KNOWLEDGE_FILE_RE = re.compile(r"^knowledge/[^/]+\.md$")
PLAN_REVIEW_RE = re.compile(r"^intent/([^/]+)/plan-review\.json$")
TESTS_LOCK_RE = re.compile(r"^intent/([^/]+)/tests-lock\.json$")
COPY_COMMANDS = {"cp", "mv", "ln", "install", "rsync", "ditto"}
VERIFIED_KEYS = ("verified_before", "verified_after", "verified_at")
HUMAN_ACTION_RE = re.compile(r"sdlc_trace\.py\s+(--root\s+\S+\s+)?(lock|unlock|approve-plan|allow-close|tests-lock)\b")
HUMAN_RECORD_RE = re.compile(r"sdlc_trace|spec[.?*\[\]]+lock|lock-log[.?*\[\]]|jira-close[.?*\[\]]|plan-review[.?*\[\]]|tests-lock[.?*\[\]]")
READ_ONLY_COMMANDS = {
    "cat", "head", "tail", "ls", "wc", "grep", "egrep", "fgrep", "rg", "jq", "diff", "cmp", "stat", "file",
    "test", "[", "echo", "printf", "cd", "pwd", "true", "shasum", "sha256sum", "md5", "md5sum", "readlink",
    "realpath", "basename", "dirname",
}
GIT_READ_ONLY = {"add", "blame", "cat-file", "commit", "diff", "grep", "log", "ls-files", "ls-tree", "rev-parse",
                 "show", "status"}
TRACE_READ_ACTIONS = {"check", "status", "sources", "knowledge-id", "tests-verify", "verification", "refs"}
AGENT_TRACE_ACTIONS = {"plan-review", "knowledge-verify", "checks"}
FLAG_OPTIONS = {"json"}
GRANT_PHRASES = {
    "push": "push the branch of feature `{feature}` (never main)",
    "pr": "open the PR (Refs, not Closes)",
    "qa-comment": "post the QA build note on {tickets} from the template",
    "qa-transition": "move {tickets} to the waiting-for-test status (never Done or Cancel)",
    "plan-review": "accept an automated plan review in place of approve-plan",
}
SHELL_SEPARATORS = {";", "&&", "||", "|", "&", "(", ")"}
HUMAN_MANUAL = ("Ask the user to run `.sdlc/bin/sdlc_trace.py lock|unlock|approve-plan <feature> --by <name>` "
                "(`tests-lock <feature> --by <name> <file>...` to lock tests, or `allow-close <KEY>` for a Jira "
                "Done/Cancel) in their own terminal.")
CONFIRM_MODES = {"default", "acceptEdits", "plan", "auto"}
UNSAFE_SHELL_RE = re.compile(r"[$`\\\n\r]")
BARE_PYTHON_RE = re.compile(r"^python3?(\.\d+)*$")
WRITE_COMMAND = r"(>|>>|\btee\b|\bsed\s+-i|\brm\b|\bmv\b|\bcp\b|\btruncate\b|\bln\b)"
COMMAND_SEPARATOR_RE = re.compile(r"[;&|\n]+")
GIT_OPTION_VALUE = r"(?:\"[^\"]*\"|'[^']*'|\S+)"
GIT_GLOBAL_OPTIONS_RE = re.compile(
    r"\bgit(?:\s+(?:-[Cc]|--(?:git-dir|work-tree|namespace|exec-path|config-env|super-prefix))\s+" + GIT_OPTION_VALUE
    + r"|\s+--(?:git-dir|work-tree|namespace|exec-path|config-env|super-prefix|list-cmds)=" + GIT_OPTION_VALUE
    + r"|\s+(?:-p|-P|--paginate|--no-pager|--bare|--no-replace-objects|--no-lazy-fetch|--no-optional-locks"
    r"|--no-advice|--literal-pathspecs|--glob-pathspecs|--noglob-pathspecs|--icase-pathspecs))+(?=\s)")
HARMLESS_REDIRECT_RE = re.compile(r"[0-9&]?>>?\s*/dev/null(?=[\s;|&)]|$)|[0-9]?>&[0-9]")
GATED_DEFAULT = ["ak-plan", "ak-cook"]
ALWAYS_GATED = {"sdlc-atoz"}
BUILDS_CODE = {"ak-cook"} | ALWAYS_GATED
FEATURE_RE = r"[a-z0-9][a-z0-9._-]*"
PLACEHOLDER = re.compile(r"(?i)(example|changeme|dummy|placeholder|your[_-]|xxx|<|\$\{|\{\{|process\.env|os\.environ|getenv|fake|test|sample)")


# ---------------------------------------------------------------- helpers
def block(msg):
    sys.stderr.write("[sdlc-kit] " + msg.strip() + "\n")
    sys.exit(2)


def ask(msg):
    json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                      "permissionDecisionReason": "[sdlc-kit] " + msg.strip()}}, sys.stdout)
    sys.exit(0)


def git_toplevel(path):
    try:
        res = subprocess.run(["git", "-C", path, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return os.path.realpath(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip() else None


def candidate_roots(payload):
    """Session roots, most specific first.

    In a worktree session (desktop sub-sessions, `claude --worktree`, EnterWorktree) Claude Code keeps
    ${CLAUDE_PROJECT_DIR} at the main checkout but passes the worktree in the hook's `cwd`. Rules must
    apply to the worktree's own files, so the git top-level of `cwd` comes first.
    """
    roots = []
    cwd = payload.get("cwd")
    if cwd and os.path.isdir(cwd):
        top = git_toplevel(cwd)
        if top:
            roots.append(top)
    env_root = os.environ.get("CLAUDE_PROJECT_DIR")
    if env_root:
        roots.append(os.path.realpath(env_root))
    if not roots:
        roots.append(os.path.realpath(cwd or os.getcwd()))
    out = []
    for r in roots:
        if r not in out:
            out.append(r)
    return out


def project_root(payload):
    return candidate_roots(payload)[0]


def roots_for_path(payload, path):
    """Every session root that contains `path`, innermost first, as (root, rel) pairs.

    Rules are checked against each, so a file is protected whether it is reached from its own
    worktree, from the main checkout (.claude/worktrees/<name>/...), or by absolute path.
    """
    if not path:
        return []
    base = candidate_roots(payload)[0]
    full = os.path.realpath(path if os.path.isabs(path) else os.path.join(base, path))
    roots = []
    parent = os.path.dirname(full)
    while parent and not os.path.isdir(parent):
        parent = os.path.dirname(parent)
    own = git_toplevel(parent) if parent else None
    for r in ([own] if own else []) + candidate_roots(payload):
        if r not in roots:
            roots.append(r)
    out = []
    for root in roots:
        rel = os.path.relpath(full, root)
        if not rel.startswith(".."):
            out.append((root, rel.replace(os.sep, "/")))
    return out


def load_config(root, strict=True):
    path = os.path.join(root, ".sdlc", "config.json")
    cfg = dict(DEFAULTS)
    if not os.path.exists(path):
        return cfg
    try:
        with open(path, encoding="utf-8") as fh:
            user = json.load(fh)
    except (OSError, ValueError) as exc:
        if not strict:  # never lock the user out of the prompt box
            return cfg
        # Fail closed: a broken policy file must not silently disable the policy.
        block(f".sdlc/config.json cannot be read ({exc}). Ask a human to fix it; edits are blocked until then.")
    cfg.update(user)
    return cfg


def glob_to_regex(pattern):
    pat = pattern.strip()
    if pat.endswith("/"):
        pat += "**"
    anchored = "/" in pat.rstrip("/")
    i, out = 0, ""
    while i < len(pat):
        c = pat[i]
        if pat.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pat.startswith("**", i):
            out += ".*"
            i += 2
        elif c == "*":
            out += "[^/]*"
            i += 1
        elif c == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(c)
            i += 1
    if not anchored:
        out = "(?:.*/)?" + out  # no slash: match at any depth, like .gitignore
    return re.compile("^" + out + "$")


def match_paths(rel, patterns):
    """Last matching pattern wins; '!pattern' un-matches. Returns the matching pattern or None."""
    hit = None
    for raw in patterns:
        neg = raw.startswith("!")
        pat = raw[1:] if neg else raw
        if glob_to_regex(pat).match(rel):
            hit = None if neg else raw
    return hit


def git(root, *args):
    try:
        res = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return res.stdout.strip() if res.returncode == 0 else None


def new_content(tool, ti):
    if tool == "Write":
        return ti.get("content") or ""
    if tool == "Edit":
        return ti.get("new_string") or ""
    if tool == "MultiEdit":
        return "\n".join(e.get("new_string") or "" for e in ti.get("edits") or [])
    if tool == "NotebookEdit":
        return ti.get("new_source") or ""
    return ""


# ---------------------------------------------------------------- checks
def check_protected(rel, cfg):
    pat = match_paths(rel, cfg["protected_paths"])
    if pat:
        block(f"`{rel}` is a protected path (matches `{pat}` in .sdlc/config.json). "
              "Only a human may change it. Explain the change you need and ask the user to make it.")


def check_spec_lock(root, rel):
    m = LOCK_FILE_RE.match(rel)
    if m:
        block(f"`{rel}` is the spec-lock record for `{m.group(1)}`. Only a human changes it, "
              "via `.sdlc/bin/sdlc_trace.py lock|unlock` in their own terminal.")
    m = LOCKED_SPEC_RE.match(rel)
    if m and os.path.exists(os.path.join(root, "intent", m.group(1), "spec.lock.json")):
        block(f"Spec `{m.group(1)}` is locked. Requirement changes go through BA-Kit `/cr`; then a human runs "
              f"`.sdlc/bin/sdlc_trace.py unlock {m.group(1)} --by <name> --reason <CR-id>` before the spec is edited.")


def front_matter_lines(text):
    lines = (text or "").splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    found = []
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^\s*([A-Za-z_][\w-]*)\s*:\s*([^#]*)", line)
        if m:
            found.append((m.group(1), m.group(2).strip().strip("'\"")))
    return found


def front_matter(text):
    fields = {}
    for key, value in front_matter_lines(text):
        fields.setdefault(key, value)
    return fields


def edited_text(path, tool, ti):
    if tool == "Write":
        return ti.get("content") or ""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        text = ""
    edits = [ti] if tool == "Edit" else ti.get("edits") or []
    for e in edits:
        old, new = e.get("old_string") or "", e.get("new_string") or ""
        if old:
            text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


def check_knowledge_status(root, rel, tool, ti):
    if tool not in ("Edit", "Write", "MultiEdit") or not KNOWLEDGE_FILE_RE.match(rel):
        return
    path = os.path.join(root, rel)
    try:
        with open(path, encoding="utf-8") as fh:
            before = front_matter(fh.read())
    except OSError:
        before = {}
    new_text = edited_text(path, tool, ti)
    after = front_matter(new_text)
    keys = [k for k, _ in front_matter_lines(new_text)]
    duplicated = [k for k in ("status",) + VERIFIED_KEYS if keys.count(k) > 1]
    activates = after.get("status") == "active" and before.get("status") != "active"
    changed = [k for k in VERIFIED_KEYS if (before.get(k) or "") != (after.get(k) or "")]
    if activates or changed or duplicated:
        what = ("sets `status: active`" if activates else
                f"changes `{'`, `'.join(changed)}`" if changed else
                f"repeats `{'`, `'.join(duplicated)}` in the front matter")
        block(f"This edit {what} in `{rel}`. A lesson becomes active only through "
              "`.sdlc/bin/sdlc_trace.py knowledge-verify <id> --before <commit> --after <commit>`, which proves its "
              "check fails before the fix and passes after it. Without that evidence, leave it `proposed` and ask "
              "the user to activate it by hand.")


def check_plan_review_record(rel):
    m = PLAN_REVIEW_RE.match(rel)
    if m:
        block(f"`{rel}` is the automated plan review record for `{m.group(1)}`. Only "
              f"`.sdlc/bin/sdlc_trace.py plan-review {m.group(1)} --report <report>` writes it, after the report "
              "says `Verdict: PASS` or `PASS-WITH-NOTES`.")


def knowledge_sources_only(seg):
    args = [t for t in seg[1:] if not t.startswith("-")]
    return len(args) >= 2 and all(a.startswith("knowledge/") for a in args[:-1])


def check_knowledge_bash(payload, cmd):
    if "knowledge/" not in cmd:
        return
    marks = re.search(r"\bactive\b|verified_", cmd)
    segments = shell_segments(cmd)
    if segments is None:
        unsafe = marks or re.search(r">\s*['\"]?\S*knowledge/", cmd)
    else:
        unsafe = False
        for seg in segments:
            if not any("knowledge/" in t for t in seg) or read_only_segment(payload, seg):
                continue
            copies = seg[0] in COPY_COMMANDS and not knowledge_sources_only(seg)
            if marks or copies or seg[0] in ("git", "tee", "dd"):
                unsafe = True
    if unsafe:
        block("This command would write into a knowledge record in a way that can set `status: active` or "
              "`verified_*`. Lessons become active only through "
              "`.sdlc/bin/sdlc_trace.py knowledge-verify <id> --before <commit> --after <commit>`. Edit records with "
              "the Edit or Write tool, leave them `proposed`, and ask the user to activate them by hand otherwise.")


def ba_docs_dir(root):
    if not os.path.exists(os.path.join(root, ".ba-kit", "config")):
        return "docs"
    reader = getattr(load_trace(root), "ba_docs_dir", None)
    if not reader:
        return "docs"
    try:
        return reader(root)
    except ValueError as exc:
        block(f"{exc}. Ask a human to fix .ba-kit/config; edits are blocked until then.")


def check_ba_snapshot(root, rel, tool):
    """The BA's SRS snapshot ({docs}/<f>/srs/ba/) is append-only: a new version is a new file."""
    m = re.match(rf"^{re.escape(ba_docs_dir(root))}/([^/]+)/srs/ba/", rel)
    if not m:
        return
    if tool == "Write" and not os.path.exists(os.path.join(root, rel)):
        return
    block(f"`{rel}` is part of the BA's SRS snapshot for `{m.group(1)}` and is never edited. "
          "The BA owns the SRS: import a new version as a new file with /sdlc-srs-import, and send questions "
          "or corrections to the BA as a Jira comment.")


def close_approval(root, key, kind):
    try:
        with open(os.path.join(root, CLOSE_FILE), encoding="utf-8") as fh:
            record = json.load(fh).get(key.upper()) or {}
    except (OSError, ValueError):
        return None
    return record if record.get("to") == kind else None


def granted_qa_transition(root, cfg, key, name):
    pattern = (cfg.get("autopilot") or {}).get("qa_transition")
    trace = load_trace(root)
    try:
        if not pattern or not trace or not re.search(pattern, name):
            return False
        for feature in trace.features(root):
            state, det = trace.check(root, feature)
            auto = (det.get("lock") or {}).get("autopilot") or {}
            if state == "locked" and "qa-transition" in auto.get("grants", []) \
                    and key in [k.upper() for k in auto.get("tickets") or []]:
                return True
    except Exception:
        return False
    return False


def check_transition(root, guard, ti, cfg):
    key = str(ti.get("issueIdOrKey") or "?").upper()
    if ti.get("sprintId") is not None or ti.get("assignToBacklog"):
        block(f"Company profile: moving `{key}` into a sprint or the backlog is sprint planning, which belongs "
              "to the PO. Ask the user to do it in Jira.")
    name = str(ti.get("transitionName") or "").strip()
    if not name:
        block("Company profile: pass `transitionName` (from listJiraIssueTransitions), not only the id, "
              "so the guard can tell which status the transition leads to.")
    extra = f" It also sets {', '.join(sorted(k for k in ('fields', 'update') if ti.get(k)))}." \
        if ti.get("fields") or ti.get("update") else ""
    closing = re.search(guard.get("closing_transitions") or "(?!)", name)
    if not closing and not extra and granted_qa_transition(root, cfg, key, name):
        return
    if not closing:
        ask(f"Move Jira `{key}` through transition `{name}`.{extra} Approve only for a ticket you own.")
    kind = "cancel" if re.search(r"(?i)cancel|reject", name) else "done"
    record = close_approval(root, key, kind)
    if not record:
        block(f"Company profile: `{name}` closes `{key}` ({kind}), which stays blocked until a human records "
              f"the evidence: Done only after QA confirms OK, Cancel only after the cancellation is decided. "
              f"The user runs `.sdlc/bin/sdlc_trace.py allow-close {key} --to {kind} --evidence <link> --by <name>`.")
    ask(f"Close Jira `{key}` through `{name}` ({kind}).{extra} Evidence recorded by {record.get('by')} "
        f"at {record.get('at')}: {record.get('evidence')}")


def issue_type_name(ti):
    raw = ti.get("issueType") or ti.get("issueTypeName") or (ti.get("fields") or {}).get("issuetype")
    name = raw.get("name") if isinstance(raw, dict) else raw
    return str(name or "").strip()


def check_create_issue(guard, ti):
    kind = issue_type_name(ti)
    if not kind:
        block("Company profile: pass `issueType` when creating a Jira issue, so the guard can tell "
              "whether it is a type Claude may create.")
    if not re.search(guard.get("create_issue_types") or "(?!)", kind):
        block(f"Company profile: `{kind}` tickets belong to the BA/PO. Claude may create only types matching "
              f"`mcp_guard.create_issue_types` ({guard.get('create_issue_types')}); draft the {kind} as a comment.")
    if ti.get("assignToSprint") or ti.get("sprintId") is not None:
        block("Company profile: putting a new ticket into a sprint is sprint planning, which belongs to the PO. "
              "Create it without `assignToSprint` and ask the user to plan it in Jira.")


def check_mcp(root, tool, ti, cfg):
    if not tool.startswith("mcp__") or cfg.get("profile") != "company":
        return
    guard = dict(DEFAULTS["mcp_guard"], **(cfg.get("mcp_guard") or {}))
    parts = tool.split("__", 2)
    if len(parts) < 3:
        return
    server, action = parts[1], parts[2]
    if not any(s.lower() in server.lower() for s in guard.get("servers") or []):
        return
    inputs = ti
    if action == "executeDestructive":
        block("Company profile: destructive Jira/Confluence operations are not allowed for Claude. "
              "Ask the user to do it.")
    if action == "executeWrite":
        action = str(ti.get("name") or "")
        inputs = ti.get("inputs") if isinstance(ti.get("inputs"), dict) else {}
        if not action:
            block("Company profile: executeWrite without an operation name.")
    if guard.get("allow") and re.search(guard["allow"], action):
        return
    if TRANSITION_ACTION.search(action):
        check_transition(root, guard, inputs, cfg)
        return
    if CREATE_ISSUE_ACTION.search(action):
        check_create_issue(guard, inputs)
        return
    if guard.get("ask") and re.search(guard["ask"], action):
        ask(f"Jira write `{action}` with inputs {json.dumps(inputs, ensure_ascii=False)[:300]}.")
    if guard.get("block") and re.search(guard["block"], action):
        block(f"Company profile: `{action}` would change Jira/Confluence. Claude may read, comment (the user "
              "approves the text), create Bug/Task/Sub-task tickets, link issues and move status (the user "
              "confirms). Stories, AC, edits, sprint and pages belong to the BA/PO; draft the change as a comment.")
    if tool.endswith("__executeWrite"):
        ask(f"Jira/Confluence write `{action}` with inputs {json.dumps(inputs, ensure_ascii=False)[:300]}. "
            "Approve only if it changes nothing the BA/PO owns.")


def load_trace(root):
    path = os.path.join(root, ".sdlc", "bin")
    if not os.path.exists(os.path.join(path, "sdlc_trace.py")):
        return None
    sys.path.insert(0, path)
    sys.dont_write_bytecode = True  # keep the repo clean: no __pycache__ under .sdlc/bin
    try:
        import sdlc_trace  # noqa: E402
    except Exception:  # pragma: no cover - broken trace script must not crash the guard
        return None
    return sdlc_trace


def resolve_feature(root, args, trace):
    for pattern in (rf"intent/({FEATURE_RE})/", rf"{re.escape(ba_docs_dir(root))}/({FEATURE_RE})/"):
        m = re.search(pattern, args)
        if m and not m.group(1).startswith("_"):
            return m.group(1)
    for f in trace.features(root):
        ref = os.path.join(root, "intent", f, "plan-ref.md")
        if os.path.exists(ref):
            target = open(ref, encoding="utf-8").read().strip().splitlines()[:1]
            if target and target[0] and (target[0] in args or os.path.dirname(target[0]) in args.split()):
                return f
    return None


def feature_from_slug(root, args, trace):
    first = (args.split() or [""])[0]
    return first if first in trace.features(root) else None


def gate(root, cfg, name, args, who):
    name = (name or "").lstrip("/").split(":")[-1]
    always = name in ALWAYS_GATED
    if not always and name not in (cfg.get("gated_commands") or GATED_DEFAULT):
        return
    if who == "human" and "--sdlc-skip-gate" in args and not always:
        return
    trace = load_trace(root)
    if trace is None:
        if always:
            block(f"/{name} needs sdlc-kit's .sdlc/bin/sdlc_trace.py in this repo. Run sdlc-kit's install.sh first.")
        return
    feature = resolve_feature(root, args, trace) or (feature_from_slug(root, args, trace) if always else None)
    if feature is None:
        if always:
            block(f"/{name} runs one feature whose spec is locked: `/{name} <feature>` "
                  f"(known features: {', '.join(trace.features(root)) or 'none'}).")
        if cfg.get("gate_require_feature"):
            block(f"/{name} must reference a feature spec, e.g. `/{name} intent/<feature>/spec.md` "
                  "(gate_require_feature is on in .sdlc/config.json).")
        return
    tier = trace.feature_tier(root, feature, cfg)
    state, det = trace.check(root, feature)
    if state == "drift":
        files = det["changed"] + det["added"] + det["removed"]
        listing = "\n".join("  - " + f for f in files[:15])
        block(f"/{name} blocked: sources of `{feature}` changed after the spec was locked "
              f"({det['lock'].get('locked_at')}):\n{listing}\n"
              "Run BA-Kit /cr for the change (company: ask the BA / import the new SRS version), "
              "then unlock, update the spec and lock again.")
    if state == "unlocked":
        if name == "ak-plan" and tier == "M":
            if os.path.exists(os.path.join(root, "intent", feature, "spec.md")):
                return  # tier M: plan may be drafted before the lock; spec + plan are approved together at lock
            block(f"/{name} blocked: `{feature}` has no spec yet. Run /sdlc-spec {feature} first.")
        block(f"/{name} blocked: the spec for `{feature}` (tier {tier}) is not locked yet. Finish the SRS review "
              f"and /sdlc-spec, then a human runs `.sdlc/bin/sdlc_trace.py lock {feature} --by <name>`. "
              "Check with `/sdlc-flow " + feature + "`.")
    approval = det["lock"].get("plan_approved")
    if name in BUILDS_CODE and tier == "L" and not approval and hasattr(trace, "auto_plan_review") \
            and trace.auto_plan_review(root, feature, det["lock"]):
        return
    if name in BUILDS_CODE and tier == "L" and not approval and "plan-review" in \
            ((det["lock"].get("autopilot") or {}).get("grants") or []):
        block(f"/{name} blocked: `{feature}` is tier L and its lock delegates plan approval to an automated review, "
              "but no passing review matches the current plan. Run `/ak-plan red-team` and the risk reviewers on "
              f"the plan, write a report with `Verdict: PASS`, then `.sdlc/bin/sdlc_trace.py plan-review {feature} "
              "--report <file>`. If the review blocks, stop and ask the user.")
    if name in BUILDS_CODE and tier == "L" and not approval:
        block(f"/{name} blocked: `{feature}` is tier L, so its plan needs its own approval. After reading the plan, "
              f"a human runs `.sdlc/bin/sdlc_trace.py approve-plan {feature} --by <name>`.")
    if always and tier == "L" and approval.get("sha256"):
        plan = os.path.join(root, approval["plan"])
        if not os.path.exists(plan) or trace.sha(plan) != approval["sha256"]:
            block(f"/{name} blocked: the approved plan `{approval['plan']}` changed after it was approved "
                  f"({approval.get('at')}). A human reads it again and runs "
                  f"`.sdlc/bin/sdlc_trace.py approve-plan {feature} --by <name>`.")


def check_locked_tests(root, rel):
    m = TESTS_LOCK_RE.match(rel)
    if m:
        block(f"`{rel}` records the test files a human locked for `{m.group(1)}`. Only "
              f"`.sdlc/bin/sdlc_trace.py tests-lock {m.group(1)} --by <name> <file>...`, run by a human, writes it.")
    if os.environ.get("SDLC_ALLOW_TEST_EDIT") == "1":
        return
    intent_dir = os.path.join(root, "intent")
    names = sorted(os.listdir(intent_dir)) if os.path.isdir(intent_dir) else []
    for feature in names:
        try:
            with open(os.path.join(intent_dir, feature, "tests-lock.json"), encoding="utf-8") as fh:
                files = json.load(fh).get("files") or {}
        except (OSError, ValueError, AttributeError):
            continue
        if rel in files:
            block(f"Test file `{rel}` is locked for `{feature}` by `intent/{feature}/tests-lock.json`: a human "
                  "checked that these tests cover every AC of the locked spec. Fix the code so the tests pass; do not "
                  "change the tests. If a test itself is wrong, stop and tell the user: they unlock the spec, or "
                  "relaunch with SDLC_ALLOW_TEST_EDIT=1.")


def check_test_lock(root, rel, cfg):
    if os.environ.get("SDLC_ALLOW_TEST_EDIT") == "1":
        return
    if not match_paths(rel, cfg["test_globs"]):
        return
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if not branch or not match_paths(branch, cfg["fix_branch_patterns"]):
        return
    if git(root, "cat-file", "-e", f"HEAD:{rel}") is None:
        return  # new, untracked test file: allowed
    # Phase = commits made since this branch was created. The branch reflog's oldest entry is the
    # creation point, which works when a fix/* branch starts from a feature branch (worktree
    # baseRef "head"); fall back to the merge-base with the base branch if the reflog is gone.
    start = None
    reflog = git(root, "reflog", "show", "--format=%H", f"refs/heads/{branch}")
    if reflog:
        start = reflog.splitlines()[-1]
    if not start:
        base = cfg.get("base_branch", "main")
        start = git(root, "merge-base", "HEAD", base) or git(root, "merge-base", "HEAD", f"origin/{base}")
    if not start:
        return  # cannot tell the phase; do not guess
    count = git(root, "rev-list", "--count", f"{start}..HEAD")
    if count and int(count) >= 1:
        block(f"Bug-fix branch `{branch}`: test file `{rel}` is already committed, so it is locked. "
              "Fix the code so the committed failing test passes; do not change the test. "
              "If the test itself is wrong, stop and tell the user (they can relaunch with SDLC_ALLOW_TEST_EDIT=1).")


def check_secrets(rel, text, cfg):
    if not text:
        return
    allow = [re.compile(p) for p in cfg.get("secret_allow_patterns") or []]
    for name, pattern in SECRET_PATTERNS:
        for m in re.finditer(pattern, text):
            found = m.group(0)
            if name == "hard-coded credential" and PLACEHOLDER.search(m.group(2)):
                continue
            if any(a.search(found) for a in allow):
                continue
            block(f"Possible {name} in the content for `{rel}`. Never write credentials into files; "
                  "read them from environment variables or the secret manager instead. "
                  "If this is a false positive, ask a human to add an allow pattern in .sdlc/config.json.")


def check_bash(root, cmd, cfg):
    writes = HARMLESS_REDIRECT_RE.sub(" ", cmd)
    if re.search(WRITE_COMMAND, writes) and re.search(rf"{WRITE_COMMAND}.*{re.escape(ba_docs_dir(root))}/\S*/srs/ba/", writes):
        block("The BA's SRS snapshot is human-owned and never edited; new SRS versions come in as new files via "
              "/sdlc-srs-import.")
    for pattern in cfg.get("tamper_command_patterns") or []:
        if re.search(pattern, writes):
            block("This command would modify sdlc-kit's guardrails or delete broadly "
                  f"(matched `{pattern}`). Ask a human to do it.")
    commands = COMMAND_SEPARATOR_RE.split(cmd)
    commands += [GIT_GLOBAL_OPTIONS_RE.sub("git", command) for command in commands]
    for pattern in cfg.get("release_command_patterns") or []:
        if any(re.search(pattern, command) for command in commands):
            block("Release/production action blocked (tiered autonomy). The agent prepares releases; "
                  "the release manager authorizes them in CI (GitHub environment `production`). "
                  f"Matched `{pattern}`. Use /sdlc-release to prepare the release PR and notes instead.")


def human_action_tokens(cmd):
    if UNSAFE_SHELL_RE.search(cmd):
        return None
    lexer = shlex.shlex(cmd, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    if not tokens or any(t and set(t) <= set("();<>|&") for t in tokens):
        return None
    return tokens


def recorded_python(root):
    try:
        with open(os.path.join(root, ".sdlc", "python"), encoding="utf-8") as fh:
            return fh.readline().strip()
    except OSError:
        return ""


def parse_human_action(payload, cmd):
    tokens = human_action_tokens(cmd)
    return parse_trace_call(payload, tokens) if tokens else None


def parse_trace_call(payload, tokens):
    cwd = payload.get("cwd") or project_root(payload)
    roots = candidate_roots(payload)
    head = tokens.pop(0)
    if not head.endswith("sdlc_trace.py"):
        allowed = BARE_PYTHON_RE.match(head) or any(head and head == recorded_python(r) for r in roots)
        if not allowed or not tokens:
            return None
        head = tokens.pop(0)
    script = os.path.realpath(os.path.join(cwd, head))
    root = next((r for r in roots if script == os.path.realpath(os.path.join(r, ".sdlc", "bin", "sdlc_trace.py"))), None)
    if not root:
        return None
    if tokens[:1] == ["--root"]:
        if len(tokens) < 2 or os.path.realpath(os.path.join(cwd, tokens[1])) != root:
            return None
        tokens = tokens[2:]
    if not tokens:
        return None
    action, positional, options = tokens[0], [], {}
    rest = tokens[1:]
    i = 0
    while i < len(rest):
        tok = rest[i]
        i += 1
        if not tok.startswith("--"):
            positional.append(tok)
            continue
        name, eq, value = tok[2:].partition("=")
        if not eq and name not in FLAG_OPTIONS and i < len(rest) and not rest[i].startswith("-"):
            value = rest[i]
            i += 1
        options[name] = value
    return root, action, positional, options


def describe_feature(trace, root, feature):
    if not trace or not re.fullmatch(FEATURE_RE, feature):
        return ""
    try:
        cfg = trace.load_cfg(root)
        verdict, _ = trace.review_verdict(root, feature, cfg)
        intent = trace.front_matter_value(os.path.join(root, "intent", feature, "intent.md"), "status")
        return (f" Tier {trace.feature_tier(root, feature, cfg)}; SRS review {verdict or 'missing'}; "
                f"intent status {intent or 'missing'}.")
    except Exception:
        return ""


def autopilot_summary(trace, root, feature, options):
    if "autopilot" not in options:
        return ""
    if not trace or not hasattr(trace, "autopilot_grants"):
        return " Autopilot was requested, but this sdlc_trace.py cannot record it."
    try:
        cfg = trace.load_cfg(root)
        grants, notes = trace.autopilot_grants(options["autopilot"], cfg, trace.feature_tier(root, feature, cfg))
        keys = ", ".join(f"`{k}`" for k in trace.jira_keys(root, feature)) or "the feature's ticket"
    except getattr(trace, "BadGrant", ValueError):
        allowed = ", ".join(getattr(trace, "AUTOPILOT_GRANTS", ()))
        return f" Autopilot: `{options['autopilot']}` is not a valid grant list (allowed: {allowed}); the lock will refuse it."
    except Exception:
        return " Autopilot was requested, but its grants could not be read."
    dropped = " plan-review is dropped: a tier M lock approves the plan itself." if notes else ""
    if not grants:
        return f" Autopilot: no grant left.{dropped}"
    phrases = "; ".join(GRANT_PHRASES[g].format(tickets=keys, feature=feature) for g in grants)
    return f" Autopilot: /sdlc-atoz then runs without asking again, and may {phrases}.{dropped}"


def human_action_summary(root, action, positional, options):
    target = positional[0] if positional else "?"
    by = options.get("by") or "?"
    trace = load_trace(root)
    if action == "lock":
        extra = f" Override: {options['override']}." if options.get("override") else ""
        plan = ""
        if trace:
            try:
                ref = trace.plan_ref(root, target)
                if ref and trace.feature_tier(root, target) == "M":
                    plan = f" Locking also approves plan `{ref}` (tier M)."
            except Exception:
                pass
        return (f"Lock the spec of `{target}` as {by}.{describe_feature(trace, root, target)}{extra}{plan}"
                f"{autopilot_summary(trace, root, target, options)} Approve only after you have read the spec.")
    if action == "approve-plan":
        plan = options.get("plan") or ""
        if not plan and trace:
            try:
                plan = trace.plan_ref(root, target) or ""
            except Exception:
                plan = ""
        return (f"Approve plan `{plan or 'intent/' + target + '/plan-ref.md'}` for `{target}` as {by}."
                f"{describe_feature(trace, root, target)} Approve only after you have read the plan.")
    if action == "tests-lock":
        files = positional[1:]
        ids = []
        if trace and re.fullmatch(FEATURE_RE, target):
            try:
                ids = trace.acceptance_ids(os.path.join(root, "intent", target, "spec.md"))
            except Exception:
                ids = []
        return (f"Lock {len(files)} test files for `{target}` as {by}: {', '.join(files) or '?'}. "
                f"The spec lists {len(ids)} AC ({', '.join(ids) or '?'}). Claude cannot edit these files until the "
                "spec is unlocked or locked again. Approve only after you have read the tests and checked that each "
                "AC is tested.")
    if action == "unlock":
        return (f"Unlock the spec of `{target}` as {by}, reason: {options.get('reason') or '?'}. "
                "The spec returns to draft and must be reviewed and locked again.")
    return (f"Let Claude propose moving Jira `{target.upper()}` to {options.get('to') or '?'} as {by}, "
            f"evidence: {options.get('evidence') or '?'}. Claude Code still asks before the transition itself.")


def check_human_action(payload, cmd):
    if not HUMAN_ACTION_RE.search(cmd):
        return
    mode = payload.get("permission_mode")
    if mode not in CONFIRM_MODES:
        block(f"Locking or unlocking a spec, approving a plan, locking tests and allowing a Jira close are human decisions. "
              f"Permission mode `{mode or 'unknown'}` may not show a confirmation dialog, so the command is blocked. "
              + HUMAN_MANUAL)
    parsed = parse_human_action(payload, cmd)
    if not parsed or parsed[1] not in ("lock", "unlock", "approve-plan", "allow-close", "tests-lock"):
        block("Locking or unlocking a spec, approving a plan, locking tests and allowing a Jira close are human decisions. "
              "Only one plain call of this project's `.sdlc/bin/sdlc_trace.py` can go to the user for confirmation: "
              "run it on its own, without `;`, `&&`, pipes, redirection, `$` or backslashes. " + HUMAN_MANUAL)
    root, action, positional, options = parsed
    ask(human_action_summary(root, action, positional, options))


def shell_segments(cmd):
    if UNSAFE_SHELL_RE.search(cmd):
        return None
    lexer = shlex.shlex(HARMLESS_REDIRECT_RE.sub(" ", cmd), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    segments = [[]]
    for tok in tokens:
        if tok in SHELL_SEPARATORS:
            segments.append([])
        elif tok and set(tok) <= set("();<>|&"):
            return None
        else:
            segments[-1].append(tok)
    return [s for s in segments if s]


def git_read_only(args):
    while args and args[0] in ("--no-pager", "-C"):
        args = args[2:] if args[0] == "-C" else args[1:]
    if args[:2] == ["worktree", "list"]:
        return True
    return bool(args) and args[0] in GIT_READ_ONLY and not any(a.startswith("--output") for a in args)


def read_only_segment(payload, tokens):
    if tokens[0] == "git":
        return git_read_only(tokens[1:])
    if tokens[0] in READ_ONLY_COMMANDS:
        return not any(t.startswith("--pre") for t in tokens)
    call = parse_trace_call(payload, list(tokens))
    return bool(call) and call[1] in TRACE_READ_ACTIONS


def check_human_records(payload, cmd):
    if not HUMAN_RECORD_RE.search(cmd):
        return
    segments = shell_segments(cmd)
    if segments and all(read_only_segment(payload, s) for s in segments):
        return
    if segments and len(segments) == 1:
        call = parse_trace_call(payload, list(segments[0]))
        if call and call[1] in AGENT_TRACE_ACTIONS:
            return
    block("This command names a human-owned record (`intent/<f>/spec.lock.json`, `intent/<f>/lock-log.md`, "
          "`.sdlc/jira-close.json`, `intent/<f>/plan-review.json`, `intent/<f>/tests-lock.json`) or `sdlc_trace`, and it is not read-only. Read the records with cat, head, jq, "
          "grep or git diff/log/show, and run `.sdlc/bin/sdlc_trace.py check|status|sources` as a plain call. "
          "A `$`, a backtick, a backslash or a redirect to anything but /dev/null also makes a command count as a "
          "write: for regex alternation use `grep -e A -e B`, not `\\|`. "
          "Interpreters, git checkout/restore and other writes on these names are blocked, so locks stay a human "
          "decision. " + HUMAN_MANUAL)


FORCE_ADD_RE = re.compile(r"\bgit\b[^;&|]*\badd\b[^;&|]*\s(--force|-[a-zA-Z]*f[a-zA-Z]*)(\s|$)")


def installed_local(root):
    try:
        with open(os.path.join(root, ".sdlc", "manifest.json"), encoding="utf-8") as fh:
            return json.load(fh).get("mode") == "local"
    except (OSError, ValueError):
        return False


def check_local_force_add(roots, cmd):
    if FORCE_ADD_RE.search(cmd) and any(installed_local(r) for r in roots):
        block(f"sdlc-kit is installed with --local: its files (intent/, {ba_docs_dir(roots[0])}/, design/, .sdlc/, "
              "CLAUDE.local.md, …) "
              "stay out of git, and `git add -f` would commit them. Stage paths without -f; if the user wants the "
              "kit files in git, they run `install.sh --shared` themselves.")


def tool_available(root, tokens):
    if not tokens:
        return False
    if tokens[0] == "npx":
        name = next((t for t in tokens[1:] if not t.startswith("-")), None)
        return bool(name) and os.path.exists(os.path.join(root, "node_modules", ".bin", name))
    return shutil.which(tokens[0]) is not None


def commands_for(table, ext):
    for keys, cmds in (table or {}).items():
        if ext in [k.strip() for k in keys.split(",")]:
            return cmds
    return []


def post_edit(root, rel, cfg):
    full = os.path.join(root, rel)
    if not os.path.isfile(full):
        return
    ext = os.path.splitext(rel)[1].lower()
    timeout = int(cfg.get("lint_timeout_sec", 30))
    for cmd in commands_for(cfg.get("formatters"), ext):
        tokens = [t.replace("{file}", full) for t in shlex.split(cmd)]
        if tool_available(root, tokens):
            try:
                subprocess.run(tokens, cwd=root, capture_output=True, timeout=timeout)
            except (OSError, subprocess.TimeoutExpired):
                pass
    problems = []
    for cmd in commands_for(cfg.get("linters"), ext):
        tokens = [t.replace("{file}", full) for t in shlex.split(cmd)]
        if not tool_available(root, tokens):
            continue
        try:
            res = subprocess.run(tokens, cwd=root, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if res.returncode != 0:
            out = (res.stdout + res.stderr).strip()
            problems.append(f"$ {cmd.replace('{file}', rel)}\n{out[:3000]}")
    if problems:
        block(f"Lint failed after editing `{rel}`. Fix these before moving on:\n\n" + "\n\n".join(problems))


# ---------------------------------------------------------------- main
def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    root = project_root(payload)
    cfg = load_config(root, strict=mode != "prompt")
    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input") or {}

    if mode == "pre-edit":
        if tool not in EDIT_TOOLS:
            return
        pairs = roots_for_path(payload, ti.get("file_path") or ti.get("notebook_path"))
        for r, rel in pairs:
            rcfg = cfg if r == root else load_config(r)
            check_spec_lock(r, rel)
            check_ba_snapshot(r, rel, tool)
            check_knowledge_status(r, rel, tool, ti)
            check_plan_review_record(rel)
            check_locked_tests(r, rel)
            check_protected(rel, rcfg)
            check_test_lock(r, rel, rcfg)
        if pairs:
            r, rel = pairs[0]
            check_secrets(rel, new_content(tool, ti), cfg if r == root else load_config(r))
    elif mode == "pre-bash":
        if tool == "Bash":
            check_bash(root, ti.get("command") or "", cfg)
            check_local_force_add(candidate_roots(payload), ti.get("command") or "")
            check_human_action(payload, ti.get("command") or "")
            check_human_records(payload, ti.get("command") or "")
            check_knowledge_bash(payload, ti.get("command") or "")
    elif mode == "post-edit":
        if tool not in EDIT_TOOLS:
            return
        pairs = roots_for_path(payload, ti.get("file_path") or ti.get("notebook_path"))
        if pairs:
            r, rel = pairs[0]
            post_edit(r, rel, cfg if r == root else load_config(r))
    elif mode == "pre-mcp":
        check_mcp(root, tool, ti, cfg)
    elif mode == "prompt":
        m = re.match(r"^\s*/([\w:.-]+)(.*)$", payload.get("prompt") or "", re.S)
        if m:
            gate(root, cfg, m.group(1), m.group(2), "human")
    elif mode == "pre-skill":
        name = ti.get("skill") or ti.get("name") or ti.get("command") or ""
        args = ti.get("args") or ti.get("arguments") or ti.get("input") or ""
        if not isinstance(args, str):
            args = json.dumps(args)
        gate(root, cfg, name, args, "agent")
    else:
        sys.stderr.write("usage: sdlc_guard.py pre-edit|pre-bash|post-edit|prompt|pre-skill|pre-mcp < hook-json\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
