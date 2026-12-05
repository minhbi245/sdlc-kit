# Worktree và plan cho /sdlc-atoz

## Plan
- **Hạng L, plan đã duyệt:** dùng đúng plan trong `intent/<feature>/plan-ref.md`, không lập plan mới. Plan cần đổi thì dừng để người duyệt lại bằng `approve-plan`.
- **Hạng L, lock cấp `plan-review`, chưa có `approve-plan`:** chạy `/ak-plan red-team <plan>` và reviewer theo `risk:` ở Gạt 2 trên plan. Gộp kết quả thành một report có dòng `Verdict: PASS`, `PASS-WITH-NOTES` hoặc `BLOCKED`, rồi chạy `.sdlc/bin/sdlc_trace.py plan-review <feature> --report <report>` như một lệnh đơn. Report `BLOCKED`, hoặc reviewer nêu quyết định sản phẩm: dừng và hỏi người. Sửa plan sau khi review thì review lại.
- **Hạng M, có `plan-ref.md`:** dùng plan đó.
- **Hạng M, không có `plan-ref.md`, `.sdlc/bin/sdlc_trace.py tests-verify <feature>` và `refs <feature>` cùng exit 0:** đi đường không plan. Test của mỗi AC là các file trong `intent/<feature>/tests-lock.json`, đã được người đọc và khóa; không viết lại, không sửa (hook chặn). Cần thêm test phụ thì tạo file mới. Implement bằng `/ak-cook intent/<feature>/spec.md --fast`, không `--tdd` vì test đã có.
- **Hạng M, không có cả hai:** `/ak-plan --tdd intent/<feature>/spec.md` rồi ghi đường dẫn plan vào `plan-ref.md`.
- **Chế độ tự chạy:** đường không plan chỉ mở khi người đã chạy `tests-lock` trước khi giao. Agent không tự khóa test.

## Worktree
Chỉ tạo qua Claude Code: `claude --worktree`, subagent `isolation: worktree`, phiên song song của app desktop. Với `mode: local`, không dùng `git worktree add` hay công cụ worktree khác: chúng không nhận file kit qua `.worktreeinclude`, nên mất cổng, lock và intent.
