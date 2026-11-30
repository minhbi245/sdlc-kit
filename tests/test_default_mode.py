"""Kiểm thử chế độ cài mặc định cấp user (~/.config/sdlc-kit/config.json) và cảnh báo của doctor.

  python3 tests/test_default_mode.py
"""
import json
import os
import subprocess
import sys
import tempfile

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(KIT_ROOT, "install.sh")
DOCTOR = os.path.join(KIT_ROOT, "doctor.sh")
sys.dont_write_bytecode = True
fails = 0


def ok(cond, label, extra=""):
    global fails
    fails += not cond
    print(f"{'PASS' if cond else 'FAIL'} :: {label}" + (f"\n      {extra}" if not cond and extra else ""))


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)


def new_repo(base, name):
    repo = os.path.join(base, name)
    os.makedirs(os.path.join(repo, "src"))
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "core.excludesFile", os.devnull)
    git(repo, "remote", "add", "origin", "git@github.com:acme-corp/payments.git")
    with open(os.path.join(repo, "src", "a.py"), "w", encoding="utf-8") as fh:
        fh.write("x = 1\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def mode_of(repo):
    with open(os.path.join(repo, ".sdlc", "manifest.json"), encoding="utf-8") as fh:
        return json.load(fh).get("mode")


def set_default(home, value):
    path = os.path.join(home, ".config", "sdlc-kit", "config.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(value)


def run(cmd, repo, env):
    return subprocess.run(cmd, cwd=repo, capture_output=True, text=True, env=env)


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

    repo = new_repo(tmp, "no-config")
    r = run([INSTALL], repo, env)
    ok(r.returncode == 0 and mode_of(repo) == "shared", "không có config user: mặc định shared như cũ", r.stdout[-800:])
    ok("mặc định của bạn là local" not in r.stdout, "không có config user: doctor không cảnh báo")

    set_default(home, json.dumps({"default_mode": "local"}))
    repo = new_repo(tmp, "default-local")
    r = run([INSTALL], repo, env)
    ok(r.returncode == 0 and mode_of(repo) == "local", "config default_mode=local: cài không cờ ra local", r.stdout[-800:])
    ok(".config/sdlc-kit/config.json" in r.stdout, "installer nói chế độ lấy từ config user", r.stdout[:800])
    ok(git(repo, "status", "--porcelain").stdout.strip() == "", "cài local từ config: git status sạch")

    repo = new_repo(tmp, "explicit-shared")
    r = run([INSTALL, "--shared"], repo, env)
    ok(r.returncode == 0 and mode_of(repo) == "shared", "cờ --shared thắng config user", r.stdout[-800:])
    ok("mặc định của bạn là local" in r.stdout and "acme-corp/payments" in r.stdout,
       "doctor cảnh báo shared lệch mặc định local, nêu remote", r.stdout[-1500:])
    r = run([INSTALL], repo, env)
    ok(mode_of(repo) == "shared", "cài lại không cờ: giữ shared đã chọn cho repo này (manifest thắng config user)")
    r = run([DOCTOR], repo, env)
    ok(r.returncode == 0 and "mặc định của bạn là local" in r.stdout, "doctor: cảnh báo là warn, không làm doctor fail",
       r.stdout[-800:])

    set_default(home, json.dumps({"default_mode": "remote"}))
    repo = new_repo(tmp, "bad-value")
    r = run([INSTALL], repo, env)
    ok(r.returncode == 0 and mode_of(repo) == "shared" and "default_mode" in r.stdout,
       "default_mode không hợp lệ: cảnh báo và dùng shared", r.stdout[:1200])

    set_default(home, "{not json")
    repo = new_repo(tmp, "bad-json")
    r = run([INSTALL], repo, env)
    ok(r.returncode == 0 and mode_of(repo) == "shared" and "không phải JSON hợp lệ" in r.stdout,
       "config hỏng: cảnh báo và dùng shared", r.stdout[:1200])

    set_default(home, json.dumps({"default_mode": "local"}))
    env_xdg = dict(env, XDG_CONFIG_HOME=os.path.join(tmp, "xdg"))
    repo = new_repo(tmp, "xdg")
    r = run([INSTALL], repo, env_xdg)
    ok(mode_of(repo) == "shared", "XDG_CONFIG_HOME được tôn trọng (không đọc ~/.config khi XDG trỏ nơi khác)")

print(f"\n{'OK' if fails == 0 else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
