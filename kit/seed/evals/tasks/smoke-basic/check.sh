#!/usr/bin/env bash
# Đạt khi EVAL_SMOKE.md chứa đúng một dòng "ok".
set -e
[ "$(cat EVAL_SMOKE.md)" = "ok" ]
