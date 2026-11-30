#!/usr/bin/env bash
# sdlc-kit eval runner — chạy từng task trong evals/tasks/<id>/ bằng `claude -p` trong một git worktree tạm,
# rồi chạy check.sh của task đó. Dùng trong CI (sdlc-evals.yml) và chạy tay khi đổi CLAUDE.md/skills/hooks.
#
#   evals/run.sh                 # chạy tất cả
#   evals/run.sh smoke-basic     # chạy task có id chứa chuỗi này
#
# Biến môi trường:
#   EVAL_MIN_PASS     tỉ lệ đạt tối thiểu (mặc định 0.8)
#   EVAL_MAX_TURNS    số lượt tối đa mỗi task (mặc định 30)
#   EVAL_TIMEOUT      giây tối đa mỗi task (mặc định 900)
#   EVAL_CLAUDE_ARGS  tham số thêm cho claude (mặc định: --permission-mode acceptEdits)
set -uo pipefail

ROOT="$(git rev-parse --show-toplevel)"
TASKS="$ROOT/evals/tasks"
FILTER="${1:-}"
MIN_PASS="${EVAL_MIN_PASS:-0.8}"
MAX_TURNS="${EVAL_MAX_TURNS:-30}"
TIMEOUT="${EVAL_TIMEOUT:-900}"
read -r -a CLAUDE_ARGS <<< "${EVAL_CLAUDE_ARGS:---permission-mode acceptEdits}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="$ROOT/evals/results/$STAMP"
mkdir -p "$OUT"

command -v claude >/dev/null || { echo "[err] cần Claude Code CLI (npm i -g @anthropic-ai/claude-code)"; exit 1; }
[ -d "$TASKS" ] || { echo "[err] không có $TASKS"; exit 1; }

pass=0; total=0; summary=()
for dir in "$TASKS"/*/; do
  id="$(basename "$dir")"
  [ -n "$FILTER" ] && [[ "$id" != *"$FILTER"* ]] && continue
  [ -f "$dir/prompt.md" ] && [ -x "$dir/check.sh" ] || { echo "[skip] $id (cần prompt.md và check.sh có quyền chạy)"; continue; }
  total=$((total + 1))
  wt="$(mktemp -d)/wt"
  git -C "$ROOT" worktree add --detach --quiet "$wt" HEAD
  [ -x "$dir/setup.sh" ] && (cd "$wt" && "$dir/setup.sh") >"$OUT/$id.setup.log" 2>&1
  start=$(date +%s)
  (cd "$wt" && CLAUDE_PROJECT_DIR="$wt" timeout "$TIMEOUT" claude -p "$(cat "$dir/prompt.md")" \
      --max-turns "$MAX_TURNS" --output-format json "${CLAUDE_ARGS[@]}") >"$OUT/$id.claude.json" 2>"$OUT/$id.claude.err"
  agent_rc=$?
  (cd "$wt" && "$dir/check.sh") >"$OUT/$id.check.log" 2>&1
  check_rc=$?
  secs=$(( $(date +%s) - start ))
  if [ $check_rc -eq 0 ]; then pass=$((pass + 1)); status=PASS; else status=FAIL; fi
  echo "[$status] $id (${secs}s, claude exit $agent_rc)"
  summary+=("{\"id\":\"$id\",\"status\":\"$status\",\"seconds\":$secs,\"claude_exit\":$agent_rc}")
  git -C "$ROOT" worktree remove --force "$wt" >/dev/null 2>&1
done

[ $total -gt 0 ] || { echo "[err] không có task nào chạy"; exit 1; }
rate=$(python3 -c "print(round($pass/$total, 3))")
printf '{"timestamp":"%s","pass":%d,"total":%d,"pass_rate":%s,"tasks":[%s]}\n' \
  "$STAMP" "$pass" "$total" "$rate" "$(IFS=,; echo "${summary[*]}")" > "$OUT/summary.json"
echo "Kết quả: $pass/$total đạt (pass rate $rate, tối thiểu $MIN_PASS) — chi tiết ở evals/results/$STAMP/"
python3 -c "import sys; sys.exit(0 if $rate >= $MIN_PASS else 1)"
