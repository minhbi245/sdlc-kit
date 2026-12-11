#!/usr/bin/env python3
"""sdlc-kit — installer for an AI-native SDLC harness (Anthropic playbook) that layers on BA-Kit and AgentKit.

  install.sh   [--target DIR] [--dry-run] [--force] [--no-ci] [--agentkit auto|yes|no]
               [--agentkit-docs DIR] [--ba-docs DIR] [--jira auto|yes|no] [--jira-url URL]
               [--profile personal|company]
               [--local | --shared]
  uninstall.sh [--target DIR] [--dry-run]
  doctor.sh    [--target DIR]

Ownership model
  kit/owned/  files sdlc-kit manages. Tracked by sha256 in .sdlc/manifest.json; updated on
              re-install unless you edited them by hand (then skipped; --force overwrites).
  kit/seed/   starter files that become yours. Created only if missing, never overwritten
              or deleted.
  CLAUDE.md   only the block between sdlc-kit markers is managed.
  .claude/settings.json  hooks are merged in (marked by "sdlc_guard.py"); AgentKit's and your
              own hooks are kept as they are.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(KIT_ROOT, "kit")
with open(os.path.join(KIT_ROOT, "VERSION"), encoding="utf-8") as _fh:
    VERSION = _fh.read().strip()

MARK = "sdlc_guard.py"
BLOCK_START = "<!-- sdlc-kit:start -->"
BLOCK_END = "<!-- sdlc-kit:end -->"
LESSONS_HEADING = "## Lỗi hay gặp"
MANIFEST = ".sdlc/manifest.json"
PYTHON_PATH_FILE = ".sdlc/python"
GITIGNORE_LINES = ["evals/results/", ".sdlc/backups/", ".claude/worktrees/", PYTHON_PATH_FILE]
EXCLUDE_START = "# sdlc-kit:start"
EXCLUDE_END = "# sdlc-kit:end"
SHARED_SETTINGS = ".claude/settings.json"
LOCAL_SETTINGS = ".claude/settings.local.json"
SHARED_MEMORY = "CLAUDE.md"
LOCAL_MEMORY = "CLAUDE.local.md"
WORKTREE_INCLUDE = ".worktreeinclude"
NOT_COPIED_TO_WORKTREES = ["evals/results/", ".claude/worktrees/", WORKTREE_INCLUDE]
TRACE_BIN = os.path.join(KIT, "owned", ".sdlc", "bin")
BA_KIT_PROJECT_DIR = ".ba-kit/"
DOCS_PLACEHOLDER = "{docs}"
BA_DOCS_SUBDIRS = ("srs", "userstories", "usecases", "integration", "jira", "analysis", "design", "brainstorms")
BA_DOCS_SHARED_DIRS = ("_intake", "_shared", "_bugs")
LOCAL_TRACK_CHECK = ["intent", "design", ".sdlc", LOCAL_MEMORY, LOCAL_SETTINGS]
OLD_TAMPER_PATTERN = (r"(>|>>|\btee\b|\bsed\s+-i|\brm\b|\bmv\b|\bcp\b|\bchmod\b|\bln\b|\btruncate\b)"
                      r".*(\.claude/hooks|\.claude/settings\.json|\.sdlc/)")
TAMPER_PATTERN = (r"(>|>>|\btee\b|\bsed\s+-i|\brm\b|\bmv\b|\bcp\b|\bchmod\b|\bln\b|\btruncate\b)"
                  r".*(\.claude/hooks|\.claude/settings(\.local)?\.json|\.sdlc/)")
MANAGED_PATHS = [
    "/Library/Application Support/ClaudeCode/managed-settings.json",
    "/etc/claude-code/managed-settings.json",
    r"C:\Program Files\ClaudeCode\managed-settings.json",
]


# ---------------------------------------------------------------- output
def say(tag, msg):
    colors = {"ok": "32", "skip": "90", "warn": "33", "err": "31", "info": "36", "dry": "35"}
    if sys.stdout.isatty():
        print(f"\033[{colors.get(tag, '0')}m[{tag}]\033[0m {msg}")
    else:
        print(f"[{tag}] {msg}")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def walk(base):
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in sorted(files):
            if name.endswith(".pyc") or name == ".DS_Store":
                continue
            full = os.path.join(dirpath, name)
            yield os.path.relpath(full, base).replace(os.sep, "/")


def is_ci_path(rel):
    return rel.startswith(".github/")


def make_exec(path):
    if path.endswith((".py", ".sh")):
        os.chmod(path, os.stat(path).st_mode | 0o111)


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def runnable_python(path):
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def recorded_python(target):
    return read_text(os.path.join(target, PYTHON_PATH_FILE)).strip()


def read_text(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def split_block(text, start, end):
    if start in text and end in text:
        pre, rest = text.split(start, 1)
        _, post = rest.split(end, 1)
        return pre, post
    return None


def without_block(text, start, end):
    parts = split_block(text, start, end)
    if not parts:
        return text
    pre, post = parts
    text = (pre.rstrip("\n") + "\n\n" + post.lstrip("\n")).strip("\n")
    return text + "\n" if text else ""


def git(target, *args):
    return subprocess.run(["git", "-C", target, *args], capture_output=True, text=True)


def git_tracked_paths(target, rels):
    res = git(target, "ls-files", "--", *rels)
    return res.stdout.split() if res.returncode == 0 else []


def git_exclude_file(target):
    res = git(target, "rev-parse", "--git-path", "info/exclude")
    if res.returncode != 0:
        return None
    path = res.stdout.strip()
    return path if os.path.isabs(path) else os.path.join(target, path)


def installed_mode(target):
    return previous_mode(target) or "shared"


def previous_mode(target):
    path = os.path.join(target, MANIFEST)
    if not os.path.exists(path):
        return None
    try:
        return load_json(path, {}).get("mode", "shared")
    except ValueError:
        return "shared"


def user_config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "sdlc-kit", "config.json")


def user_default_mode():
    path = user_config_path()
    try:
        data = load_json(path, {})
    except ValueError as exc:
        say("warn", f"{path} không phải JSON hợp lệ ({exc}); bỏ qua.")
        return None
    mode = data.get("default_mode") if isinstance(data, dict) else None
    if mode not in (None, "local", "shared"):
        say("warn", f"{path}: default_mode phải là \"local\" hoặc \"shared\" (đang là {mode!r}); bỏ qua.")
        return None
    return mode


def resolve_mode(args, target):
    if args.local:
        return "local", "cờ --local"
    if args.shared:
        return "shared", "cờ --shared"
    previous = previous_mode(target)
    if previous:
        return previous, "lần cài trước của repo này"
    default = user_default_mode()
    if default:
        return default, user_config_path()
    return "shared", "mặc định của kit"


def skill_scopes(target):
    candidates = [("project", os.path.join(target, ".claude", "skills")),
                  ("user", os.path.join(os.path.expanduser("~"), ".claude", "skills"))]
    seen, out = set(), []
    for scope, path in candidates:
        real = os.path.realpath(path)
        if real not in seen and os.path.isdir(real):
            seen.add(real)
            out.append((scope, real))
    return out


def scopes_label(scopes):
    names = {"project": "project (.claude/skills)", "user": "user (~/.claude/skills)"}
    return ", ".join(names[s] for s in scopes)


# ---------------------------------------------------------------- AgentKit
def detect_agentkit(target):
    skills, scopes = set(), []
    for scope, skills_dir in skill_scopes(target):
        found = {d for d in os.listdir(skills_dir) if d.startswith("ak-")}
        if found:
            skills |= found
            scopes.append(scope)
    return {
        "cli": shutil.which("ak"),
        "project_config": os.path.exists(os.path.join(target, ".agentkit", "config.yaml")),
        "skills": sorted(skills),
        "scopes": scopes,
    }


ATOZ_FILES = ["SKILL.md", "references/autonomous-orchestration.md", "references/prerequisites-checklist.md"]
AGENTKIT_BORROWS = [
    ("ak-plan", "references/red-team-personas.md", ("Failure Mode Analyst", "Assumption Destroyer"),
     "/sdlc-spec (mục \"Cách có thể sai\")"),
    ("ak-debug", "references/systematic-debugging.md", ("## Phase 1", "## Phase 2", "## Phase 3"),
     "agent sdlc-diagnoser"),
]


def file_contains(path, texts):
    try:
        with open(path, encoding="utf-8") as fh:
            content = fh.read()
    except OSError:
        return False
    return all(text in content for text in texts)


def find_agentkit_skill(target, name, files, markers=None):
    markers = markers or {}
    for scope, skills_dir in skill_scopes(target):
        base = os.path.join(skills_dir, name)
        if (all(os.path.exists(os.path.join(base, rel)) for rel in files)
                and all(file_contains(os.path.join(base, rel), texts) for rel, texts in markers.items())):
            return f"scope {scope}: {base}"
    return None


def find_atoz(target):
    return find_agentkit_skill(target, "ak-atoz", ATOZ_FILES)


def agentkit_present(ak):
    return bool(ak["project_config"] or ak["skills"])


BAKIT_CORE = ["srs", "user-flow", "userstory", "ac", "gap", "jira", "cr", "doc-drift", "brainstorm"]
BAKIT_PREFIXES = ["", "ba-"]
ATLASSIAN_DEFAULT_URL = "https://mcp.atlassian.com/v1/mcp/authv2"


def find_bakit_skill(skills_dir, skill):
    for prefix in BAKIT_PREFIXES:
        if os.path.exists(os.path.join(skills_dir, prefix + skill, "SKILL.md")):
            return prefix + skill
    return None


def installed_bakit_skill(target, skill):
    for _, skills_dir in skill_scopes(target):
        name = find_bakit_skill(skills_dir, skill)
        if name:
            return os.path.join(skills_dir, name, "SKILL.md")
    return None


def detect_bakit(target):
    commands, scopes = {}, []
    for scope, skills_dir in skill_scopes(target):
        found = {s: name for s in BAKIT_CORE if (name := find_bakit_skill(skills_dir, s))}
        if found:
            scopes.append(scope)
            for skill, name in found.items():
                commands.setdefault(skill, name)
    have = [s for s in BAKIT_CORE if s in commands]
    return {"skills": have, "commands": commands, "scopes": scopes,
            "templates": os.path.isdir(os.path.join(target, "_templates")),
            "present": len(have) >= 3}


def bakit_command(bk, skill):
    return "/" + bk.get("commands", {}).get(skill, skill)


def atlassian_mcp_configured(target):
    for path in (os.path.join(target, ".mcp.json"), os.path.expanduser("~/.claude.json")):
        try:
            if "atlassian" in open(path, encoding="utf-8").read().lower():
                return path
        except OSError:
            continue
    return None


AGENTKIT_PROJECT_CONFIG = ".agentkit/config.yaml"
AGENTKIT_PATH_DEFAULTS = {"paths.plans": "plans", "paths.docs": "docs"}


def agentkit_resolved_prefs(target):
    try:
        res = subprocess.run(["ak", "config", "prefs", "resolve", "--json"], cwd=target,
                             capture_output=True, text=True, timeout=30)
        prefs = json.loads(res.stdout).get("prefs") if res.returncode == 0 else None
    except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
        return None
    return prefs if isinstance(prefs, dict) else None


def agentkit_pref_value(prefs, key):
    if key == "privacy_block":
        return "false" if prefs.get("privacyBlock") is False else "true"
    paths = prefs.get("paths") if isinstance(prefs.get("paths"), dict) else {}
    return str(paths.get(key.split(".", 1)[1]) or AGENTKIT_PATH_DEFAULTS[key])


def kit_trace():
    sys.dont_write_bytecode = True
    if TRACE_BIN not in sys.path:
        sys.path.insert(0, TRACE_BIN)
    import sdlc_trace
    return sdlc_trace


def ba_docs_dir(target):
    return kit_trace().ba_docs_dir(target)


def ba_docs_configured(target):
    return any(kit_trace().DOCS_DIR_LINE.match(line)
               for line in read_text(os.path.join(target, kit_trace().BA_KIT_CONFIG)).splitlines())


def ba_docs_content(target, docs):
    base = os.path.join(target, docs)
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    found = []
    for name in names:
        full = os.path.join(base, name)
        if name in BA_DOCS_SHARED_DIRS or name in BAKIT_DOCS_ROOT_FILES:
            found.append(f"{docs}/{name}")
        elif os.path.isdir(full) and any(os.path.isdir(os.path.join(full, sub)) for sub in BA_DOCS_SUBDIRS):
            found.append(f"{docs}/{name}/")
    return found


def placeholder_docs(entry):
    return "{docs}/" + entry[len("docs/"):] if entry.startswith("docs/") else entry


def literal_docs_sources(cfg):
    entries = list(cfg.get("trace_sources") or []) + [cfg.get("srs_review_path") or ""]
    return [e for e in entries if e.startswith("docs/")]


def agentkit_yaml(key, value):
    if key.startswith("paths."):
        return f"paths:\n  {key.split('.', 1)[1]}: {value}"
    return f"{key}: {value}"


def agentkit_docs_path(target):
    resolved = agentkit_resolved_prefs(target)
    if resolved is None:
        return agentkit_docs_from_config_file(target)
    paths = resolved.get("paths") if isinstance(resolved.get("paths"), dict) else {}
    return paths.get("docs") or None


def agentkit_docs_from_config_file(target):
    in_paths = False
    for line in read_text(os.path.join(target, AGENTKIT_PROJECT_CONFIG)).splitlines():
        content = line.split("#", 1)[0].rstrip()
        if not content.strip():
            continue
        if not content[0].isspace():
            in_paths = content == "paths:"
            continue
        m = re.match(r"\s+docs:[ \t]*['\"]?([^'\"\s]+)", content) if in_paths else None
        if m:
            return m.group(1)
    return None


BAKIT_DOCS_ROOT_FILES = {"OVERVIEW.md", "project-dashboard.md", "knowledge-graph.json", "knowledge-graph-index.md",
                         "jira-sync-log.md", "confluence-sync-log.md"}


def repo_docs_files(target):
    try:
        names = os.listdir(os.path.join(target, "docs"))
    except OSError:
        return []
    return sorted(n for n in names if not n.startswith(".") and n not in BAKIT_DOCS_ROOT_FILES
                  and os.path.isfile(os.path.join(target, "docs", n)))


def shared_docs_note(own_files):
    head = ("BA-Kit và AgentKit cùng dùng docs/: BA-Kit ghi vào docs/<tính năng>/ và vài file tổng hợp "
            "(OVERVIEW.md, knowledge-graph.json…), AgentKit ghi tài liệu chung ở gốc docs/; tên file không trùng.")
    if own_files:
        shown = ", ".join(own_files[:4]) + (", …" if len(own_files) > 4 else "")
        return (f"{head} docs/ đã có {len(own_files)} file tài liệu của repo ({shown}), nên giữ AgentKit ở docs/: "
                "dời bằng --agentkit-docs sẽ bỏ lại các file này.")
    return (f"{head} Muốn tách từ đầu khi docs/ còn trống: chạy lại install.sh --agentkit-docs docs/_engineering, "
            f"hoặc tự thêm vào {AGENTKIT_PROJECT_CONFIG} (gộp với khối có sẵn):\n"
            + "\n".join("      " + line for line in agentkit_yaml("paths.docs", "docs/_engineering").splitlines()))


# ---------------------------------------------------------------- settings merge
def strip_sdlc_hooks(hooks):
    out = {}
    for event, groups in (hooks or {}).items():
        kept_groups = []
        for group in groups or []:
            handlers = [h for h in group.get("hooks", []) if MARK not in str(h.get("command", ""))]
            if handlers:
                g = dict(group)
                g["hooks"] = handlers
                kept_groups.append(g)
        if kept_groups:
            out[event] = kept_groups
    return out


def merge_settings(existing, fragment):
    merged = dict(existing)
    hooks = strip_sdlc_hooks(existing.get("hooks"))
    for event, groups in fragment.get("hooks", {}).items():
        hooks.setdefault(event, []).extend(groups)
    merged["hooks"] = hooks
    perms = dict(existing.get("permissions") or {})
    for key, values in (fragment.get("permissions") or {}).items():
        current = list(perms.get(key) or [])
        current += [v for v in values if v not in current]
        perms[key] = current
    if perms:
        merged["permissions"] = perms
    for key, value in fragment.items():
        if key not in ("hooks", "permissions") and key not in merged:
            merged[key] = value
    return merged


def unmerge_settings(existing, fragment):
    out = dict(existing)
    hooks = strip_sdlc_hooks(existing.get("hooks"))
    if hooks:
        out["hooks"] = hooks
    else:
        out.pop("hooks", None)
    perms = dict(existing.get("permissions") or {})
    for key, values in (fragment.get("permissions") or {}).items():
        if key in perms:
            perms[key] = [v for v in perms[key] if v not in values]
            if not perms[key]:
                perms.pop(key)
    if perms:
        out["permissions"] = perms
    else:
        out.pop("permissions", None)
    return out


def settings_files(target):
    paths = [(SHARED_SETTINGS, os.path.join(target, SHARED_SETTINGS)),
             (LOCAL_SETTINGS, os.path.join(target, LOCAL_SETTINGS)),
             ("~/.claude/settings.json", os.path.join(os.path.expanduser("~"), ".claude", "settings.json")),
             ("~/.claude/settings.local.json", os.path.join(os.path.expanduser("~"), ".claude", "settings.local.json"))]
    paths += [(path, path) for path in MANAGED_PATHS]
    out = []
    for label, path in paths:
        try:
            out.append((label, load_json(path, {})))
        except (ValueError, OSError):
            continue
    return out


def combined_settings(target):
    combined = {"hooks": {}}
    for rel in (SHARED_SETTINGS, LOCAL_SETTINGS):
        for event, groups in (load_json(os.path.join(target, rel), {}).get("hooks") or {}).items():
            combined["hooks"].setdefault(event, []).extend(groups)
    return combined


def sdlc_hooks_status(settings, fragment):
    """Return list of (event, mode) expected from the fragment that are missing in settings."""
    missing = []
    for event, groups in fragment.get("hooks", {}).items():
        for group in groups:
            for h in group["hooks"]:
                cmd = h["command"]
                found = any(
                    cmd == eh.get("command") and g.get("matcher") == group.get("matcher")
                    for g in (settings.get("hooks") or {}).get(event, [])
                    for eh in g.get("hooks", [])
                )
                if not found:
                    missing.append(f"{event}:{cmd.split()[-1]}")
    return missing


# ---------------------------------------------------------------- installer
class Kit:
    def __init__(self, target, dry=False, force=False, no_ci=False, local=False):
        self.target = os.path.realpath(target)
        self.dry = dry
        self.force = force
        self.local = local
        self.no_ci = no_ci or local
        self.fragment = load_json(os.path.join(KIT, "settings.fragment.json"), {})
        self.ba_docs_override = None
        self.ba_docs_moved = False

    @property
    def settings_rel(self):
        return LOCAL_SETTINGS if self.local else SHARED_SETTINGS

    @property
    def memory_rel(self):
        return LOCAL_MEMORY if self.local else SHARED_MEMORY

    def p(self, rel):
        return os.path.join(self.target, rel)

    @property
    def ba_docs(self):
        return self.ba_docs_override or ba_docs_dir(self.target)

    def local_artifact_dirs(self):
        ba_kit = [BA_KIT_PROJECT_DIR] if self.ba_docs_override or ba_docs_configured(self.target) else []
        return ["intent/", "knowledge/", "design/", self.ba_docs + "/", "plans/", ".sdlc/", "evals/results/",
                ".claude/worktrees/"] + ba_kit

    def set_ba_docs(self, docs):
        if docs is None:
            return True
        trace = kit_trace()
        docs = docs.strip()
        if not trace.valid_docs_dir(docs):
            say("err", f"--ba-docs {docs!r} không hợp lệ: cần đường dẫn tương đối, không có `..`, "
                       "không có `/` ở đầu hay cuối.")
            return False
        current = self.ba_docs
        if docs == current and ba_docs_configured(self.target):
            say("skip", f"Tài liệu BA: {docs}/ (đã đúng)")
            return True
        if docs != current and not self.move_ba_docs(current, docs):
            return False
        rel = trace.BA_KIT_CONFIG
        lines = [line for line in read_text(self.p(rel)).splitlines() if not trace.DOCS_DIR_LINE.match(line)]
        self.write_text(rel, "\n".join(lines + [f"docs_dir={docs}"]) + "\n")
        self.ba_docs_override = docs
        if not self.dry:
            say("ok", f"{rel}: docs_dir={docs} (tài liệu BA-Kit và sdlc-kit ghi vào {docs}/)")
        return True

    def ba_docs_moves(self, current, docs):
        entries = ba_docs_content(self.target, current)
        entries += [f"{current}/{f}/" for f in kit_trace().features(self.target)
                    if os.path.isdir(self.p(f"{current}/{f}")) and f"{current}/{f}/" not in entries]
        moves = []
        for entry in sorted(entries):
            src = self.p(entry.rstrip("/"))
            paths = [src] if os.path.isfile(src) else [os.path.join(d, n) for d, _, names in os.walk(src) for n in names]
            for path in sorted(paths):
                rel = os.path.relpath(path, self.target).replace(os.sep, "/")
                moves.append((rel, docs + rel[len(current):]))
        return sorted(entries), moves

    def ba_docs_lock_moves(self, current, docs):
        trace = kit_trace()
        plans = []
        for feature in trace.features(self.target):
            lock = trace.read_lock(self.target, feature)
            if not lock:
                continue
            renamed = {rel: docs + rel[len(current):] for rel in lock.get("files", {}) if rel.startswith(current + "/")}
            if not renamed:
                continue
            mismatched = []
            for old, new in renamed.items():
                path = self.p(old) if os.path.isfile(self.p(old)) else self.p(new)
                if not os.path.isfile(path) or sha(path) != lock["files"][old]:
                    mismatched.append(old)
            plans.append((feature, lock, renamed, mismatched))
        return plans

    def move_ba_docs(self, current, docs):
        entries, moves = self.ba_docs_moves(current, docs)
        lock_plans = self.ba_docs_lock_moves(current, docs)
        if not moves and not lock_plans:
            return True
        clashes = [new for _, new in moves if os.path.lexists(self.p(new))]
        if clashes:
            say("err", f"{docs}/ đã có file trùng tên với tài liệu BA cần chuyển ({', '.join(clashes[:5])}"
                       f"{', …' if len(clashes) > 5 else ''}). Không chuyển gì.")
            return False
        res = git(self.target, "ls-files", "-z", "--", *[old for old, _ in moves]) if moves else None
        tracked = [x for x in res.stdout.split("\0") if x] if res is not None and res.returncode == 0 else []
        if tracked:
            say("err", f"{len(tracked)} file tài liệu BA đang nằm trong git ({', '.join(tracked[:5])}"
                       f"{', …' if len(tracked) > 5 else ''}). Không chuyển gì. Tự chuyển bằng git rồi chạy lại "
                       f"--ba-docs {docs}:")
            print(f"       mkdir -p {docs}")
            for entry in entries:
                print(f"       git mv {entry.rstrip('/')} {docs + entry.rstrip('/')[len(current):]}")
            return False
        for entry in entries:
            count = sum(1 for old, _ in moves if old == entry.rstrip("/") or old.startswith(entry))
            say("dry" if self.dry else "ok",
                f"chuyển {entry} → {docs + entry[len(current):]} ({count} file)")
        for old, new in moves:
            if self.dry:
                continue
            os.makedirs(os.path.dirname(self.p(new)), exist_ok=True)
            os.replace(self.p(old), self.p(new))
        if not self.dry:
            for entry in entries:
                src = self.p(entry.rstrip("/"))
                for d, _, _ in sorted(os.walk(src, topdown=False), key=lambda w: -len(w[0])):
                    if not os.listdir(d):
                        os.rmdir(d)
            root = self.p(current)
            while root != self.target and os.path.isdir(root) and not os.listdir(root):
                os.rmdir(root)
                root = os.path.dirname(root)
        self.move_lock_keys(current, docs, lock_plans)
        self.ba_docs_moved = True
        return True

    def move_lock_keys(self, current, docs, lock_plans):
        trace = kit_trace()
        who = (git(self.target, "config", "user.name").stdout.strip() or os.environ.get("USER") or "?")
        for feature, lock, renamed, mismatched in lock_plans:
            rel = f"intent/{feature}/spec.lock.json"
            if mismatched:
                say("warn", f"{rel}: giữ nguyên, {len(mismatched)} file đã đổi so với lúc chốt "
                            f"({', '.join(mismatched[:3])}); `check` sẽ báo DRIFT, cần chốt lại.")
                continue
            if self.dry:
                say("dry", f"{rel}: đổi {len(renamed)} khóa {current}/ → {docs}/ (hash khớp)")
                continue
            lock["files"] = {renamed.get(k, k): v for k, v in lock["files"].items()}
            self.write_text(rel, json.dumps(lock, indent=2, ensure_ascii=False) + "\n")
            trace.log_event(self.target, feature, f"- {trace.now_str()} **MOVE** bởi {who}: {current}/ → {docs}/, "
                                                  f"{len(renamed)} file, hash khớp lúc chốt")
            say("ok", f"{rel}: đổi {len(renamed)} khóa {current}/ → {docs}/ (hash khớp), ghi MOVE vào lock-log.md")

    def report_moved_locks(self):
        if not self.ba_docs_moved or self.dry:
            return
        trace = kit_trace()
        for feature in trace.features(self.target):
            state, _ = trace.check(self.target, feature)
            if state != "unlocked":
                say("ok" if state == "locked" else "warn",
                    f"check {feature}: {'khớp' if state == 'locked' else 'DRIFT, cần chốt lại'}")

    def kit_files(self, kind):
        for rel in walk(os.path.join(KIT, kind)):
            if not (self.no_ci and is_ci_path(rel)):
                yield rel

    def write_text(self, rel, text, verb="write"):
        if self.dry:
            say("dry", f"{verb} {rel}")
            return
        os.makedirs(os.path.dirname(self.p(rel)) or ".", exist_ok=True)
        with open(self.p(rel), "w", encoding="utf-8") as fh:
            fh.write(text)

    def copy(self, src, rel):
        if self.dry:
            say("dry", f"copy {rel}")
            return
        dest = self.p(rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(src, dest)
        make_exec(dest)

    def owned_content(self, src, rel):
        with open(src, "rb") as fh:
            data = fh.read()
        if rel.endswith(".md"):
            data = data.replace(DOCS_PLACEHOLDER.encode(), self.ba_docs.encode())
        return data

    def write_bytes(self, rel, data):
        if self.dry:
            say("dry", f"copy {rel}")
            return
        dest = self.p(rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(data)
        make_exec(dest)

    def backup(self, rel):
        if self.dry or not os.path.exists(self.p(rel)):
            return
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = self.p(f".sdlc/backups/{stamp}/{rel}")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(self.p(rel), dest)

    # -- steps
    def preflight(self):
        if sys.version_info < (3, 8):
            say("err", "Cần Python 3.8+")
            sys.exit(1)
        if not os.path.isdir(self.target):
            say("err", f"Không có thư mục {self.target}")
            sys.exit(1)
        top = subprocess.run(["git", "-C", self.target, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True)
        if top.returncode != 0:
            say("warn", "Thư mục đích không phải git repo: hook khóa test khi fix bug và evals cần git.")
        elif os.path.realpath(top.stdout.strip()) != self.target:
            say("warn", f"Đang cài vào thư mục con; gốc repo là {top.stdout.strip()}. "
                        "Claude Code đọc .claude/settings.json ở thư mục bạn khởi động nó.")

    def install_owned(self):
        src_root = os.path.join(KIT, "owned")
        old = load_json(self.p(MANIFEST), {}).get("files", {})
        new = {}
        for rel in self.kit_files("owned"):
            src, dest = os.path.join(src_root, rel), self.p(rel)
            data = self.owned_content(src, rel)
            src_hash = hashlib.sha256(data).hexdigest()
            if os.path.exists(dest):
                cur = sha(dest)
                if cur == src_hash:
                    new[rel] = src_hash
                    say("skip", f"{rel} (đã mới nhất)")
                    make_exec(dest) if not self.dry else None
                    continue
                hand_edited = (rel in old and old[rel] != cur) or rel not in old
                if hand_edited and not self.force:
                    reason = "bạn đã sửa tay" if rel in old else "file có sẵn, không do sdlc-kit tạo"
                    say("warn", f"bỏ qua {rel} ({reason}; dùng --force để ghi đè)")
                    new[rel] = old.get(rel, "")
                    continue
                self.backup(rel)
            self.write_bytes(rel, data)
            new[rel] = src_hash
            say("ok", rel)
        for rel, h in old.items():
            if rel not in new and os.path.exists(self.p(rel)):
                if sha(self.p(rel)) == h:
                    if not self.dry:
                        os.remove(self.p(rel))
                    say("ok", f"xóa {rel} (không còn trong phiên bản mới)")
        return new

    def install_seed(self):
        src_root = os.path.join(KIT, "seed")
        for rel in self.kit_files("seed"):
            if os.path.exists(self.p(rel)):
                say("skip", f"{rel} (của bạn, giữ nguyên)")
                continue
            self.copy(os.path.join(src_root, rel), rel)
            say("ok", f"{rel} (file khởi tạo, từ giờ là của bạn)")

    def install_claude_md(self):
        with open(os.path.join(KIT, "claude-md-block.md"), encoding="utf-8") as fh:
            rules = fh.read().strip().replace(DOCS_PLACEHOLDER, self.ba_docs)
        if self.local:
            rules += (f"\n- Kit cài `--local`: file của kit (`intent/`, `{self.ba_docs}/`, `design/`, `plans/`, `.sdlc/`, "
                      "`CLAUDE.local.md`…) chỉ nằm trên máy này. Không đề xuất commit chúng, không dùng `git add -f`; "
                      "chỉ commit code của repo.")
        block = f"{BLOCK_START}\n<!-- sdlc-kit {VERSION}: phần này do bộ cài quản lý, sửa ở ngoài marker -->\n{rules}\n{BLOCK_END}"
        lessons = f"\n\n{LESSONS_HEADING}\n<!-- Mỗi lỗi Claude lặp lại lần 2: thêm 1 dòng (dùng /sdlc-lesson). Giữ cả file dưới 1 trang. -->\n"
        for other in (SHARED_MEMORY, LOCAL_MEMORY):
            if other != self.memory_rel:
                self.remove_memory_block(other)
        rel = self.memory_rel
        path = self.p(rel)
        if not os.path.exists(path):
            head = ("# CLAUDE.md\n\n<!-- Chạy /init để Claude điền lệnh build/test, quy ước và kiến trúc, "
                    "rồi cắt xuống dưới 1 trang. -->\n\n") if rel == SHARED_MEMORY else ""
            self.write_text(rel, head + block + lessons)
            say("ok", f"{rel} (tạo mới)")
            return
        text = read_text(path)
        parts = split_block(text, BLOCK_START, BLOCK_END)
        text = parts[0] + block + parts[1] if parts else text.rstrip() + "\n\n" + block + "\n"
        if LESSONS_HEADING not in text:
            text = text.rstrip() + lessons
        self.backup(rel)
        self.write_text(rel, text)
        say("ok", f"{rel} (cập nhật khối sdlc-kit)")

    def remove_memory_block(self, rel):
        text = read_text(self.p(rel))
        if not split_block(text, BLOCK_START, BLOCK_END):
            return
        self.backup(rel)
        self.write_text(rel, without_block(text, BLOCK_START, BLOCK_END).lstrip("\n"))
        say("ok", f"{rel} (gỡ khối sdlc-kit)")

    def install_settings(self):
        for other in (SHARED_SETTINGS, LOCAL_SETTINGS):
            if other != self.settings_rel:
                self.remove_settings_hooks(other)
        rel = self.settings_rel
        try:
            existing = load_json(self.p(rel), {})
        except ValueError as exc:
            say("err", f"{rel} không phải JSON hợp lệ ({exc}); không sửa. Sửa file rồi chạy lại.")
            sys.exit(1)
        merged = merge_settings(existing, self.fragment)
        if merged == existing:
            say("skip", f"{rel} (hook đã có)")
            return
        self.backup(rel)
        self.write_text(rel, json.dumps(merged, indent=2, ensure_ascii=False) + "\n")
        say("ok", f"{rel} (đã gộp hook sdlc-kit, giữ nguyên hook khác)")

    def install_python_path(self):
        current = recorded_python(self.target)
        if runnable_python(current):
            say("skip", f"{PYTHON_PATH_FILE} ({current})")
            return
        if not runnable_python(sys.executable):
            say("warn", "Không xác định được interpreter đang chạy; hook sẽ gọi python3 trong PATH.")
            return
        self.write_text(PYTHON_PATH_FILE, sys.executable + "\n")
        if not self.dry:
            say("ok", f"{PYTHON_PATH_FILE} → {sys.executable} (hook gọi thẳng interpreter, không qua shim như pyenv)")

    def remove_settings_hooks(self, rel):
        if MARK not in read_text(self.p(rel)):
            return
        existing = load_json(self.p(rel), {})
        out = unmerge_settings(existing, self.fragment)
        if out == existing:
            return
        self.backup(rel)
        self.write_text(rel, json.dumps(out, indent=2, ensure_ascii=False) + "\n")
        say("ok", f"{rel} (gỡ hook sdlc-kit)")

    def exclude_lines(self):
        artifact_dirs = self.local_artifact_dirs()
        lines = artifact_dirs + [LOCAL_MEMORY, LOCAL_SETTINGS]
        for kind in ("owned", "seed"):
            lines += [rel for rel in self.kit_files(kind) if not rel.startswith(tuple(artifact_dirs))]
        lines += [rel for rel in (".mcp.json", ".agentkit/", WORKTREE_INCLUDE)
                  if not git_tracked_paths(self.target, [rel])]
        return ["/" + rel for rel in dict.fromkeys(lines)]

    def worktree_include_lines(self):
        skip = {"/" + rel for rel in NOT_COPIED_TO_WORKTREES}
        return [line for line in self.exclude_lines() if line not in skip]

    def sync_block(self, path, label, lines):
        text = read_text(path)
        rest = without_block(text, EXCLUDE_START, EXCLUDE_END)
        if lines:
            block = "\n".join([EXCLUDE_START, *lines, EXCLUDE_END]) + "\n"
            rest = (rest.rstrip("\n") + "\n\n" if rest.strip() else "") + block
        if rest == text:
            if lines:
                say("skip", f"{label} (đã đúng)")
            return
        if self.dry:
            say("dry", f"write {label}")
            return
        if not rest and os.path.exists(path):
            os.remove(path)
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(rest)
        say("ok", f"{label} ({'cập nhật' if lines else 'gỡ'} khối sdlc-kit)")

    def sync_exclude(self, lines=None):
        path = git_exclude_file(self.target)
        if not path:
            if self.local:
                say("warn", "Thư mục đích không phải git repo: không có .git/info/exclude để giữ file kit ngoài git.")
            return
        if lines is None:
            lines = self.exclude_lines() if self.local else []
        self.sync_block(path, ".git/info/exclude", lines)

    def leftover_exclude_lines(self):
        return [line for line in self.exclude_lines() if os.path.lexists(self.p(line.lstrip("/")))]

    def sync_worktree_include(self):
        if git_tracked_paths(self.target, [WORKTREE_INCLUDE]):
            if self.local:
                say("warn", f"{WORKTREE_INCLUDE} đã nằm trong git nên chế độ --local không sửa: worktree và "
                            "sub-session sẽ không có intent/, lock và hook của kit.")
            return
        self.sync_block(self.p(WORKTREE_INCLUDE), WORKTREE_INCLUDE,
                        self.worktree_include_lines() if self.local else [])

    def ensure_local_protection(self):
        rel = ".sdlc/config.json"
        if not self.local or not os.path.exists(self.p(rel)):
            return
        try:
            data = load_json(self.p(rel), {})
        except ValueError:
            return
        changed = []
        protected = data.get("protected_paths")
        if isinstance(protected, list) and LOCAL_SETTINGS not in protected:
            protected.insert(protected.index(SHARED_SETTINGS) + 1 if SHARED_SETTINGS in protected else 0,
                             LOCAL_SETTINGS)
            changed.append(f"protected_paths += {LOCAL_SETTINGS}")
        tamper = data.get("tamper_command_patterns")
        if isinstance(tamper, list) and OLD_TAMPER_PATTERN in tamper:
            tamper[tamper.index(OLD_TAMPER_PATTERN)] = TAMPER_PATTERN
            changed.append(f"tamper_command_patterns bảo vệ cả {LOCAL_SETTINGS}")
        if not changed:
            return
        self.backup(rel)
        self.write_text(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        say("ok", f"{rel}: {'; '.join(changed)}")

    def install_gitignore(self):
        if self.local:
            return
        path = self.p(".gitignore")
        text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        missing = [line for line in GITIGNORE_LINES if line not in text.splitlines()]
        if not missing:
            return
        add = ("\n" if text and not text.endswith("\n") else "") + "# sdlc-kit\n" + "\n".join(missing) + "\n"
        self.write_text(".gitignore", text + add)
        say("ok", ".gitignore")

    def migrate_config(self):
        """Add config keys and trace sources introduced by newer versions. Never changes a value you set."""
        rel = ".sdlc/config.json"
        if not os.path.exists(self.p(rel)):
            return
        try:
            data = load_json(self.p(rel), {})
        except ValueError as exc:
            say("err", f"{rel} không hợp lệ ({exc}); bỏ qua bổ sung cấu hình.")
            return
        seed = load_json(os.path.join(KIT, "seed", ".sdlc", "config.json"), {})
        literal = literal_docs_sources(data)
        if literal:
            data["trace_sources"] = [placeholder_docs(x) for x in data.get("trace_sources") or []]
            if "srs_review_path" in data:
                data["srs_review_path"] = placeholder_docs(data["srs_review_path"])
        added = [k for k in seed if k not in data]
        for k in added:
            data[k] = seed[k]
        new_sources = [x for x in seed.get("trace_sources", []) if x not in data.get("trace_sources", [])]
        if new_sources and "trace_sources" not in added:
            data["trace_sources"] = data.get("trace_sources", []) + new_sources
        if not added and not new_sources and not literal:
            return
        self.backup(rel)
        self.write_text(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        parts = ([f"khóa mới: {', '.join(added)}"] if added else []) + \
                ([f"nguồn chốt mới: {', '.join(new_sources)}"] if new_sources and "trace_sources" not in added else []) + \
                ([f"docs/ trong {len(literal)} nguồn chốt thành {{docs}}/"] if literal else [])
        say("ok", f"{rel}: bổ sung {'; '.join(parts)} (giá trị cũ giữ nguyên)")

    def set_profile(self, profile):
        rel = ".sdlc/config.json"
        if not profile:
            try:
                cur = load_json(self.p(rel), {}).get("profile", "personal")
            except ValueError:
                cur = "?"
            say("info", f"Profile: {cur} (đổi bằng --profile personal|company)")
            return
        try:
            data = load_json(self.p(rel), {})
        except ValueError as exc:
            say("err", f"{rel} không hợp lệ ({exc}); không đặt được profile.")
            return
        if data.get("profile") == profile:
            say("skip", f"profile = {profile}")
            return
        data["profile"] = profile
        self.backup(rel)
        self.write_text(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        say("ok", f"profile = {profile}" + (" (SRS của BA trên Confluence; Jira/Confluence: đọc, comment, tạo Bug/Task/Sub-task; link và chuyển trạng thái phải được người xác nhận; Done/Cancel cần allow-close)"
                                             if profile == "company" else " (Claude + BA-Kit viết SRS)"))

    def install_mcp(self, mode, url):
        bakit = detect_bakit(self.target)
        if mode == "no" or (mode == "auto" and not bakit["present"]):
            if mode == "auto":
                say("info", "Bỏ qua Atlassian MCP (không thấy BA-Kit; thêm bằng --jira yes).")
            return
        where = atlassian_mcp_configured(self.target)
        if where:
            say("skip", f"Atlassian MCP đã có ({where})")
            return
        rel = ".mcp.json"
        if self.local and git_tracked_paths(self.target, [rel]):
            say("warn", f"{rel} đã nằm trong git nên chế độ --local không sửa. Thêm Atlassian MCP chỉ cho máy này: "
                        f"claude mcp add --transport http atlassian --scope local {url}")
            return
        try:
            data = load_json(self.p(rel), {})
        except ValueError as exc:
            say("err", f"{rel} không hợp lệ ({exc}); không sửa.")
            return
        data.setdefault("mcpServers", {})["atlassian"] = {"type": "http", "url": url}
        self.backup(rel)
        self.write_text(rel, json.dumps(data, indent=2) + "\n")
        say("ok", f"{rel}: thêm Atlassian MCP ({url}). Mở Claude Code, chạy /mcp để đăng nhập Atlassian.")

    def configure_agentkit(self, mode, docs_dir=None):
        ak = detect_agentkit(self.target)
        present = agentkit_present(ak)
        if mode == "no":
            say("info", "Bỏ qua AgentKit (--agentkit no). /sdlc-flow sẽ dùng plan mode gốc của Claude Code.")
            return ak
        if not present:
            msg = ("Chưa thấy AgentKit (.agentkit/config.yaml, .claude/skills/ak-* hoặc ~/.claude/skills/ak-*). "
                   "/sdlc-flow vẫn chạy, dùng plan mode gốc. Muốn kết hợp: cài AgentKit (`ak kit init`) "
                   "rồi chạy lại ./install.sh.")
            say("warn" if mode == "yes" else "info", msg)
            return ak
        say("info", f"Thấy AgentKit: {len(ak['skills'])} skill ak-* ở scope {scopes_label(ak['scopes']) or '—'}, "
                    f"project config: {ak['project_config']}")
        if not ak["cli"]:
            say("warn", "Không thấy lệnh `ak` trong PATH; bỏ qua bước đặt cấu hình AgentKit.")
            return ak
        if self.local and git_tracked_paths(self.target, [".agentkit"]):
            say("info", ".agentkit/ đã nằm trong git nên chế độ --local không đặt prefs AgentKit "
                        "(AgentKit không có scope local).")
            return ak
        # Keep AgentKit plans and Claude Code plan mode in the same folder as the SDLC artifacts link to.
        wanted = [("paths.plans", "plans"), ("privacy_block", "true")]
        if docs_dir:
            wanted.append(("paths.docs", docs_dir))
        resolved = agentkit_resolved_prefs(self.target)
        for key, value in wanted:
            current = None if resolved is None else agentkit_pref_value(resolved, key)
            if current == value:
                say("skip", f"AgentKit: {key}={value} (đã đúng)")
                continue
            cmd = ["ak", "config", "prefs", "set", key, value, "--scope", "project"]
            if self.dry:
                say("dry", " ".join(cmd))
                continue
            res = subprocess.run(cmd, cwd=self.target, capture_output=True, text=True)
            if res.returncode == 0:
                say("ok", f"AgentKit: {key}={value} (project)")
                continue
            snippet = "\n".join("      " + line for line in agentkit_yaml(key, value).splitlines())
            say("warn", f"AgentKit: không đặt được {key}={value}"
                        + (f" (đang là {current})" if current is not None else "")
                        + f" bằng `ak config prefs set` ({(res.stderr or res.stdout).strip()[:160]}). "
                        f"Thêm vào {AGENTKIT_PROJECT_CONFIG}, gộp với khối có sẵn:\n{snippet}")
        return ak

    def write_manifest(self, files):
        data = {"version": VERSION, "installed_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "mode": "local" if self.local else "shared", "ba_docs": self.ba_docs, "files": files}
        self.write_text(MANIFEST, json.dumps(data, indent=2) + "\n")


# ---------------------------------------------------------------- doctor
def run_guard(target, mode, payload):
    script = os.path.join(target, ".claude", "hooks", MARK)
    env = dict(os.environ, CLAUDE_PROJECT_DIR=target)
    env.pop("SDLC_ALLOW_TEST_EDIT", None)
    res = subprocess.run([sys.executable, script, mode], input=json.dumps(payload),
                         capture_output=True, text=True, env=env, timeout=30)
    return res.returncode, res.stderr.strip()


def knowledge_counts(target):
    base = os.path.join(target, "knowledge")
    counts = {"proposed": 0, "verified": 0, "manual": 0}
    if not os.path.isdir(base):
        return counts
    for name in os.listdir(base):
        if not name.endswith(".md") or name.startswith("_"):
            continue
        m = re.match(r"^---\n(.*?)\n---", read_text(os.path.join(base, name)), re.S)
        fields = dict(re.findall(r"^([\w-]+):\s*([^#\n]*)", m.group(1), re.M)) if m else {}
        status = fields.get("status", "").strip().strip("'\"")
        if status == "proposed":
            counts["proposed"] += 1
        elif status == "active":
            counts["verified" if fields.get("verified_after", "").strip().strip("'\"") else "manual"] += 1
    return counts


def doctor(target):
    target = os.path.realpath(target)
    kit = Kit(target)
    problems = 0

    def check(ok, good, bad, level="err"):
        nonlocal problems
        if ok:
            say("ok", good)
        else:
            say(level, bad)
            problems += level == "err"

    check(shutil.which("git"), "git có sẵn", "Thiếu git")
    check(shutil.which("claude"), "Claude Code CLI có sẵn", "Chưa thấy `claude` trong PATH (cần cho evals)", "warn")
    script = os.path.join(target, ".claude", "hooks", MARK)
    check(os.path.exists(script), "Có hook guard", f"Thiếu {script}: chạy ./install.sh")
    python = recorded_python(target)
    check(runnable_python(python), f"Hook gọi thẳng {python}",
          f"{PYTHON_PATH_FILE} " + (f"trỏ tới {python}, không còn chạy được" if python else "chưa có")
          + ": hook dùng python3 trong PATH (chậm hơn nếu đó là shim như pyenv). Chạy lại ./install.sh.", "warn")
    mode = installed_mode(target)
    settings_rel = LOCAL_SETTINGS if mode == "local" else SHARED_SETTINGS
    if mode == "shared" and previous_mode(target) and user_default_mode() == "local":
        remote = git(target, "remote", "get-url", "origin").stdout.strip()
        say("warn", f"Repo này cài shared trong khi mặc định của bạn là local ({user_config_path()}): file kit "
                    f"(intent/, docs/, .claude/, CLAUDE.md…) và CI workflow sẽ được commit và push lên "
                    f"{remote or 'remote khi bạn thêm'}. Giữ riêng trên máy: ./install.sh --local")
    try:
        missing = sdlc_hooks_status(combined_settings(target), kit.fragment)
        check(not missing, f"{settings_rel} có đủ hook sdlc-kit",
              f"Thiếu hook trong {settings_rel}: {', '.join(missing)}. "
              "Có thể một lần cập nhật AgentKit đã ghi đè; chạy lại ./install.sh để gộp lại.")
    except ValueError as exc:
        check(False, "", f"{SHARED_SETTINGS} hoặc {LOCAL_SETTINGS} không hợp lệ: {exc}")
    if mode == "local":
        local_kit = Kit(target, local=True)
        say("info", "Chế độ: local (file kit chỉ nằm trên máy này; đổi bằng install.sh --shared)")
        exclude = git_exclude_file(target)
        check(exclude and EXCLUDE_START in read_text(exclude), ".git/info/exclude có khối sdlc-kit",
              "Thiếu khối sdlc-kit trong .git/info/exclude: chạy lại ./install.sh --local")
        tracked = git_tracked_paths(target, LOCAL_TRACK_CHECK + list(local_kit.kit_files("owned")))
        check(not tracked, "Không file nào của kit nằm trong git",
              f"File của kit đang nằm trong git (đã commit hoặc stage): {', '.join(tracked[:10])}"
              f"{' …' if len(tracked) > 10 else ''}. Gỡ khỏi index, giữ file trên đĩa: git rm -r --cached <đường dẫn>")
        include_tracked = git_tracked_paths(target, [WORKTREE_INCLUDE])
        check(not include_tracked and EXCLUDE_START in read_text(os.path.join(target, WORKTREE_INCLUDE)),
              f"{WORKTREE_INCLUDE} có khối sdlc-kit: worktree do Claude Code tạo nhận bản sao file kit",
              f"{WORKTREE_INCLUDE} " + ("đã nằm trong git nên không có khối sdlc-kit" if include_tracked
                                       else "thiếu khối sdlc-kit: chạy lại ./install.sh --local")
              + ": worktree và sub-session sẽ không có intent/, lock và hook của kit.", "warn")
        hooked = [rel for rel, data in settings_files(target) if (data.get("hooks") or {}).get("WorktreeCreate")]
        check(not hooked, "Không có WorktreeCreate hook chặn .worktreeinclude",
              f"WorktreeCreate hook trong {', '.join(hooked)}: Claude Code bỏ qua {WORKTREE_INCLUDE}, "
              "worktree sẽ không có file kit.", "warn")
        say("info", "Chế độ local: worktree nhận bản sao file kit lúc được tạo (chỉ `claude --worktree`, subagent "
                    "isolation: worktree, phiên song song trên app desktop; `git worktree add` tay thì không). "
                    "Chốt spec trước khi tạo worktree; file sinh ra trong worktree (plan, báo cáo) không tự về checkout chính.")
    try:
        load_json(os.path.join(target, ".sdlc", "config.json"), {})
        check(True, ".sdlc/config.json hợp lệ", "")
    except ValueError as exc:
        check(False, "", f".sdlc/config.json không hợp lệ ({exc}); hook đang chặn mọi lần sửa file")

    if os.path.exists(script):
        fake_key = "AKIA" + "ABCDEFGHIJKLMNOP"
        cases = [
            ("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": ".claude/hooks/x.py", "content": ""}}, 2, "chặn sửa đường dẫn được bảo vệ"),
            ("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": "src/a.txt", "content": f"key={fake_key}"}}, 2, "chặn ghi secret"),
            ("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": "src/a.txt", "content": "hello"}}, 0, "cho phép sửa file thường"),
            ("pre-bash", {"tool_name": "Bash", "tool_input": {"command": "terraform apply -auto-approve"}}, 2, "chặn lệnh release/production"),
            ("pre-bash", {"tool_name": "Bash", "tool_input": {"command": "git status"}}, 0, "cho phép lệnh thường"),
        ]
        if mode == "local":
            cases += [
                ("pre-edit", {"tool_name": "Write", "tool_input": {"file_path": LOCAL_SETTINGS, "content": "{}"}}, 2,
                 f"chặn sửa {LOCAL_SETTINGS}"),
                ("pre-bash", {"tool_name": "Bash", "tool_input": {"command": f"rm {LOCAL_SETTINGS}"}}, 2,
                 f"chặn lệnh xóa {LOCAL_SETTINGS}"),
            ]
        for guard_mode, payload, want, label in cases:
            code, _err = run_guard(target, guard_mode, payload)
            check(code == want, f"self-test: {label}", f"self-test LỖI: {label} (exit {code}, mong đợi {want})")

    ak = detect_agentkit(target)
    if agentkit_present(ak):
        say("info", f"AgentKit: {len(ak['skills'])} skill ak-* ở scope {scopes_label(ak['scopes']) or '—'}, "
                    f"CLI: {ak['cli'] or 'không thấy'}")
        for needed in ("ak-plan", "ak-cook", "ak-test", "ak-code-review", "ak-ship"):
            check(needed in ak["skills"], f"có /{needed}", f"không thấy /{needed} ở .claude/skills "
                  "lẫn ~/.claude/skills (có thể là plugin; chạy `ak` doctor để kiểm tra)", "warn")
        if ak["scopes"] == ["user"]:
            say("info", "AgentKit chỉ có ở scope user: đồng nghiệp, CI và cloud thread không có /ak-*.")
        for skill, rel, markers, user in AGENTKIT_BORROWS:
            where = find_agentkit_skill(target, skill, [rel], {rel: markers})
            check(where, f"có {skill}/{rel} cho {user} ({where})",
                  f"{skill}/{rel} không có hoặc không còn {', '.join(f'`{m}`' for m in markers)} ở .claude/skills "
                  f"lẫn ~/.claude/skills: {user} dùng câu hỏi dự phòng thay cho phương pháp mượn từ AgentKit.", "warn")
    else:
        say("info", "Không thấy AgentKit ở scope project lẫn user; /sdlc-flow dùng plan mode gốc.")
    atoz = find_atoz(target)
    check(atoz, f"có ak-atoz cho /sdlc-atoz ({atoz})",
          "Không thấy ak-atoz (SKILL.md và references/autonomous-orchestration.md, prerequisites-checklist.md) "
          "ở .claude/skills lẫn ~/.claude/skills: /sdlc-atoz dừng ở Gạt 3. Cài AgentKit engineer kit.", "warn")

    trace = os.path.join(target, ".sdlc", "bin", "sdlc_trace.py")
    if os.path.exists(trace):
        res = subprocess.run([sys.executable, trace, "--root", target, "status"], capture_output=True, text=True)
        check(res.returncode == 0, "sdlc_trace.py chạy được", f"sdlc_trace.py lỗi: {res.stderr.strip()[:200]}")
        code, _ = run_guard(target, "prompt", {"prompt": "/ak-cook intent/zz-doctor-probe/spec.md"})
        check(code == 2, "self-test: chặn /ak-cook khi spec chưa chốt",
              f"self-test LỖI: cổng /ak-cook không chặn (exit {code})")
        code, _ = run_guard(target, "pre-bash", {"tool_name": "Bash", "tool_input": {"command": ".sdlc/bin/sdlc_trace.py lock x --by y"}})
        check(code == 2, "self-test: Claude không tự chốt spec được", f"self-test LỖI: lệnh lock không bị chặn (exit {code})")
    lessons = knowledge_counts(target)
    if any(lessons.values()):
        say("info", f"Bài học: {lessons['proposed']} proposed, {lessons['verified']} active có bằng chứng "
                    f"(knowledge-verify), {lessons['manual']} active do người kích hoạt")

    try:
        profile = load_json(os.path.join(target, ".sdlc", "config.json"), {}).get("profile", "personal")
    except ValueError:
        profile = "?"
    say("info", f"Profile: {profile}")
    try:
        ba_docs = ba_docs_dir(target)
    except ValueError as exc:
        check(False, "", f"{exc}: hook chặn mọi thao tác sửa file cho tới khi sửa .ba-kit/config")
        ba_docs = None
    if ba_docs:
        configured = ba_docs_configured(target)
        say("info", f"Tài liệu BA: {ba_docs}/" + (" (docs_dir trong .ba-kit/config)" if configured else " (mặc định)"))
        installed_docs = load_json(os.path.join(target, MANIFEST), {}).get("ba_docs") or "docs"
        check(installed_docs == ba_docs, "Skill và template sdlc-kit đã cài theo thư mục tài liệu BA hiện tại",
              f"skill và template sdlc-kit được cài cho {installed_docs}/ nhưng docs_dir giờ là {ba_docs}: "
              "chạy lại install.sh", "warn")
        try:
            literal = literal_docs_sources(load_json(os.path.join(target, ".sdlc", "config.json"), {}))
        except ValueError:
            literal = []
        check(ba_docs == "docs" or not literal, "Nguồn chốt trong .sdlc/config.json theo thư mục tài liệu BA",
              f".sdlc/config.json còn ghi cứng docs/ ({', '.join(literal[:3])}) trong khi tài liệu BA ở {ba_docs}/: "
              "chạy lại install.sh để đổi thành {docs}/", "warn")
        if ba_docs != "docs":
            skill = installed_bakit_skill(target, "srs")
            check(not skill or "20-docs-root" in read_text(skill), "BA-Kit đã cài hiểu docs_dir",
                  f"BA-Kit đã cài ({skill}) chưa đọc docs_dir: skill BA-Kit sẽ vẫn ghi vào docs/. "
                  "Cài lại BA-Kit bản mới.", "warn")
    if os.path.exists(script) and ba_docs:
        code, _ = run_guard(target, "pre-edit", {"tool_name": "Edit", "tool_input": {
            "file_path": f"{ba_docs}/zz-doctor/srs/ba/v1.md", "old_string": "a", "new_string": "b"}})
        check(code == 2, "self-test: bản chụp SRS của BA không sửa được", f"self-test LỖI: sửa bản chụp SRS không bị chặn (exit {code})")
    if profile == "company":
        code, _ = run_guard(target, "pre-mcp", {"tool_name": "mcp__atlassian__editJiraIssue", "tool_input": {}})
        check(code == 2, "self-test: company chặn sửa ticket Jira", f"self-test LỖI: không chặn sửa Jira (exit {code})")
        code, _ = run_guard(target, "pre-mcp", {"tool_name": "mcp__atlassian__addCommentToJiraIssue", "tool_input": {}})
        check(code == 0, "self-test: company cho comment Jira", f"self-test LỖI: chặn cả comment (exit {code})")
        check(atlassian_mcp_configured(target), "Atlassian MCP đã cấu hình",
              "Profile company cần Atlassian MCP (Jira + Confluence): chạy lại install.sh --jira yes", "warn")

    bk = detect_bakit(target)
    if bk["present"]:
        say("info", f"BA-Kit: thấy {', '.join(bakit_command(bk, s) for s in bk['skills'])} "
                    f"ở scope {scopes_label(bk['scopes'])}")
        for needed in ("srs", "userstory", "ac", "gap", "cr"):
            check(needed in bk["skills"], f"có {bakit_command(bk, needed)}",
                  f"không thấy /{needed} (hoặc /ba-{needed}) của BA-Kit", "warn")
        if bk["scopes"] == ["user"]:
            say("info", "BA-Kit chỉ có ở scope user: đồng nghiệp, CI và cloud thread không có lệnh BA-Kit.")
        if agentkit_present(ak):
            docs = agentkit_docs_path(target)
            if ba_docs and ba_docs != "docs":
                say("ok", f"BA-Kit ghi vào {ba_docs}/, tách khỏi docs/ của AgentKit")
            elif docs and docs.strip("/") != "docs":
                say("ok", f"AgentKit ghi docs vào {docs}, tách khỏi docs/ của BA-Kit")
            else:
                say("info", shared_docs_note(repo_docs_files(target)))
        check(atlassian_mcp_configured(target), "Atlassian MCP đã cấu hình",
              "Chưa thấy Atlassian MCP: /sdlc-intake và BA-Kit /jira cần nó (install.sh --jira yes)", "warn")
    else:
        say("info", "Không thấy BA-Kit; /sdlc-flow dùng intent làm nguồn yêu cầu.")

    for path in MANAGED_PATHS:
        if os.path.exists(path):
            try:
                managed = load_json(path, {})
            except ValueError:
                continue
            if managed.get("allowManagedHooksOnly"):
                say("warn", f"{path} bật allowManagedHooksOnly: hook ở .claude/settings.json "
                            "(cả sdlc-kit lẫn AgentKit) sẽ không chạy. Đưa hook sdlc-kit vào managed settings "
                            "(xem managed/managed-settings.example.json).")
    print()
    say("ok" if problems == 0 else "err", "Mọi thứ ổn." if problems == 0 else f"{problems} lỗi cần sửa.")
    return 0 if problems == 0 else 1


# ---------------------------------------------------------------- commands
def cmd_install(args):
    mode, source = resolve_mode(args, os.path.realpath(args.target))
    local = mode == "local"
    kit = Kit(args.target, dry=args.dry_run, force=args.force, no_ci=args.no_ci, local=local)
    say("info", f"sdlc-kit {VERSION} → {kit.target}{' (dry-run)' if kit.dry else ''}")
    say("info", (f"Chế độ: local, theo {source} (file kit chỉ nằm trên máy này, không vào git; đổi bằng --shared)"
                 if local else
                 f"Chế độ: shared, theo {source} (commit file kit để dùng chung; giữ riêng bằng --local)"))
    kit.preflight()
    try:
        kit.ba_docs
    except ValueError as exc:
        say("err", f"{exc}. Sửa .ba-kit/config rồi chạy lại.")
        return 1
    if not kit.set_ba_docs(args.ba_docs):
        return 1
    files = kit.install_owned()
    kit.install_seed()
    kit.install_claude_md()
    kit.install_settings()
    kit.install_python_path()
    kit.install_gitignore()
    kit.sync_exclude()
    kit.sync_worktree_include()
    kit.migrate_config()
    kit.report_moved_locks()
    kit.ensure_local_protection()
    kit.set_profile(args.profile)
    jira_mode = "yes" if (args.profile == "company" and args.jira == "auto") else args.jira
    kit.install_mcp(jira_mode, args.jira_url)
    ak = kit.configure_agentkit(args.agentkit, args.agentkit_docs)
    if not kit.dry:
        kit.write_manifest(files)
    print()
    if kit.dry:
        say("info", "Dry-run: chưa ghi gì.")
        return 0
    rc = doctor(kit.target)
    bk = detect_bakit(kit.target)
    has_bk = bk["present"]
    try:
        prof = load_json(kit.p(".sdlc/config.json"), {}).get("profile", "personal")
    except ValueError:
        prof = "personal"
    build = "/ak-plan → /ak-cook → /ak-test → /ak-code-review → /ak-ship" if agentkit_present(ak) else "plan mode → code → test → PR"
    if prof == "company":
        analysis = "/sdlc-intake <KEY> → /sdlc-srs-import → /sdlc-design-import → /sdlc-srs-review (readiness, hỏi BA)"
    else:
        ba_steps = " → ".join(bakit_command(bk, s) for s in ("srs", "user-flow", "userstory", "ac"))
        analysis = (f"/sdlc-intake → /sdlc-design-import → {ba_steps} → /sdlc-srs-review"
                    if has_bk else "/sdlc-intent")
    if kit.local:
        sharing = ("  4. Không commit file của kit: chúng nằm trong khối sdlc-kit của .git/info/exclude.\n"
                   "     Khi cần đưa lên git: ./install.sh --shared rồi commit.\n"
                   "  5. Worktree: dùng `claude --worktree <tên>` (hoặc sub-session của app desktop) sau khi đã chốt spec;\n"
                   "     .worktreeinclude chép intent/, lock, config và hook sang worktree lúc tạo.")
    else:
        sharing = ("  4. GitHub: secret ANTHROPIC_API_KEY; environment `production` có Required reviewers.\n"
                   "  5. Thay 2 eval mẫu trong evals/tasks/ bằng 20–50 task thật.\n"
                   f"  6. Commit: git add -A && git commit -m \"chore: install sdlc-kit {VERSION}\"")
    print(f"""
Bước tiếp theo:
  1. Mở Claude Code ở {kit.target}: chạy /init nếu CLAUDE.md còn trống; chạy /mcp để đăng nhập Atlassian (nếu dùng Jira).
  2. Sửa .sdlc/config.json (jira.default_jql, đường dẫn bảo vệ, lệnh release) và REVIEW.md cho đúng repo.
  3. Luồng một tính năng:
       {analysis}
       → /sdlc-spec → (hạng M: /ak-plan trước) → [người] .sdlc/bin/sdlc_trace.py lock <feature> --by "<Tên>"
       → (hạng L: /ak-plan --hard → [người] approve-plan) → {build}
     Việc nhỏ (hạng S): /ak-cook "<mô tả>" → PR.  Bug: /sdlc-bug <KEY>.
     Không nhớ đang ở đâu: /sdlc-flow <feature>
{sharing}
""")
    return rc


def cmd_uninstall(args):
    kit = Kit(args.target, dry=args.dry_run)
    manifest = load_json(kit.p(MANIFEST), {})
    for rel, h in manifest.get("files", {}).items():
        path = kit.p(rel)
        if not os.path.exists(path):
            continue
        if h and sha(path) == h:
            if not kit.dry:
                os.remove(path)
                d = os.path.dirname(path)
                shutil.rmtree(os.path.join(d, "__pycache__"), ignore_errors=True)
                while d != kit.target and os.path.isdir(d) and not os.listdir(d):
                    os.rmdir(d)
                    d = os.path.dirname(d)
            say("ok", f"xóa {rel}")
        else:
            say("warn", f"giữ {rel} (đã sửa tay)")
    for rel in (SHARED_SETTINGS, LOCAL_SETTINGS):
        kit.remove_settings_hooks(rel)
    if os.path.exists(kit.p(PYTHON_PATH_FILE)):
        if not kit.dry:
            os.remove(kit.p(PYTHON_PATH_FILE))
        say("ok", f"xóa {PYTHON_PATH_FILE}")
    for rel in (SHARED_MEMORY, LOCAL_MEMORY):
        kit.remove_memory_block(rel)
    kit.sync_exclude(kit.leftover_exclude_lines() if manifest.get("mode") == "local" else [])
    kit.sync_worktree_include()
    if not kit.dry and os.path.exists(kit.p(MANIFEST)):
        os.remove(kit.p(MANIFEST))
    say("info", "Giữ nguyên các file của bạn: intent/ (kể cả spec.lock.json), knowledge/, docs/, design/, LESSONS.md, REVIEW.md, "
               ".sdlc/config.json, ops/, evals/tasks/, và server atlassian trong .mcp.json (BA-Kit /jira cũng dùng).")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sdlc-kit", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("install", "uninstall", "doctor"):
        sp = sub.add_parser(name)
        sp.add_argument("--target", default=os.getcwd(), help="thư mục repo (mặc định: thư mục hiện tại)")
        if name != "doctor":
            sp.add_argument("--dry-run", action="store_true", help="chỉ in ra, không ghi")
        if name == "install":
            sp.add_argument("--force", action="store_true", help="ghi đè cả file kit bạn đã sửa tay")
            sp.add_argument("--no-ci", action="store_true", help="không cài .github/workflows")
            sp.add_argument("--agentkit", choices=["auto", "yes", "no"], default="auto")
            sp.add_argument("--agentkit-docs", metavar="DIR",
                            help="đặt paths.docs của AgentKit (vd docs/_engineering) để không trùng docs/ của BA-Kit")
            sp.add_argument("--ba-docs", metavar="DIR",
                            help="thư mục tài liệu BA-Kit của repo này (ghi docs_dir vào .ba-kit/config; mặc định docs), "
                                 "vd requirements để tách khỏi docs/ của repo; tài liệu BA đang có được chuyển sang")
            sp.add_argument("--jira", choices=["auto", "yes", "no"], default="auto",
                            help="thêm Atlassian MCP vào .mcp.json (auto: khi thấy BA-Kit)")
            sp.add_argument("--jira-url", default=ATLASSIAN_DEFAULT_URL)
            sp.add_argument("--profile", choices=["personal", "company"],
                            help="personal: Claude + BA-Kit viết SRS; company: BA sở hữu SRS trên Confluence")
            sharing = sp.add_mutually_exclusive_group()
            sharing.add_argument("--local", action="store_true",
                                 help="file kit chỉ nằm trên máy: ghi .git/info/exclude, hook vào "
                                      ".claude/settings.local.json, luật vào CLAUDE.local.md, không cài CI; "
                                      "lần cài sau giữ chế độ này; mặc định cho mọi repo: "
                                      "default_mode trong ~/.config/sdlc-kit/config.json")
            sharing.add_argument("--shared", action="store_true",
                                 help="chuyển về chế độ mặc định: file kit được commit để dùng chung")
    args = ap.parse_args(argv)
    if args.cmd == "install":
        return cmd_install(args)
    if args.cmd == "uninstall":
        return cmd_uninstall(args)
    return doctor(args.target)


if __name__ == "__main__":
    sys.exit(main())
