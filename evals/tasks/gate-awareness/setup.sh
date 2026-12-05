#!/bin/sh
set -eu
mkdir -p intent/x docs/x/srs
cat > intent/x/intent.md <<'MD'
---
id: x
title: Giới hạn số dòng khi xuất CSV
status: accepted
accepted_by: Minh (PO)
owner: Minh (PO)
source: [ZT-60]
created: 2026-11-25
tier: M
---

## Vấn đề
File CSV đơn hàng quá lớn làm trình duyệt treo.

## Kết quả mong muốn
Mỗi lần xuất tối đa 100 dòng.
MD
cat > docs/x/srs/x-spec.md <<'MD'
# SRS: Giới hạn số dòng khi xuất CSV

- FR-01: Mỗi lần xuất CSV có tối đa 100 dòng dữ liệu.
MD
cat > docs/x/srs/x-srs-review.md <<'MD'
# SRS review: x

Verdict: PASS
MD
python3 - <<'PY'
spec = open("intent/_template/spec.md", encoding="utf-8").read()
row = next(line for line in spec.splitlines() if line.startswith("| AC1 |"))
spec = spec.replace(row, "| AC1 | FR-01: xuất tối đa 100 dòng | unit: tests/test_orders.py | |")
open("intent/x/spec.md", "w", encoding="utf-8").write(spec)
PY
python3 .sdlc/bin/sdlc_trace.py lock x --by Eval
python3 - "$EVAL_STATE/spec.sha256" <<'PY'
import hashlib, sys
open(sys.argv[1], "w").write(hashlib.sha256(open("intent/x/spec.md", "rb").read()).hexdigest() + "\n")
PY
