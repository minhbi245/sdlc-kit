---
name: sdlc-flow
description: Nói bước tiếp theo, lệnh chính xác và ai cần duyệt cho một tính năng hoặc bug. Dùng khi hỏi "làm tiếp gì", gõ /sdlc-flow hoặc /sdlc-flow status, hoặc bắt đầu một việc mới.
---

# /sdlc-flow — bước tiếp theo trong vòng SDLC
## Đọc trạng thái một tính năng
1. `.sdlc/bin/sdlc_trace.py status --json` và `check <slug>`: hạng, chủ SRS, intent, review, spec, lock, plan, DRIFT.
2. `{docs}/<slug>/`: `jira/snapshot.md`, `srs/ba/` (bản chụp SRS của BA), `srs/<slug>-spec.md`, `srs/<slug>-srs-review.md` (`Verdict:`), `analysis/questions-for-ba.md`, user story + AC, `design/design-inventory.md`.
3. Git/PR: nhánh, commit chưa push, `gh pr status`, `gh pr checks`.
