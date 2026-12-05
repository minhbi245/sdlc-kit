---
name: sdlc-bug
description: Bắt đầu sửa một bug theo ticket. Dùng khi gõ /sdlc-bug <KEY>, khi người dùng báo lỗi, dán ticket bug, hoặc nói "fix bug".
---

# /sdlc-bug — phân làn và sửa bug
## 1. Đọc bug
- Từ Jira (Atlassian MCP): bước tái hiện, kết quả mong đợi, kết quả thực tế, môi trường, version, ảnh/log, ticket tính năng liên quan.
- Ghi tóm tắt vào `{docs}/_bugs/<KEY>.md` (bước tái hiện, mong đợi, thực tế, link). Không chép token, dữ liệu cá nhân trong log.

## 2. Tìm hành vi đúng
Tìm điều khoản mô tả hành vi đúng, theo thứ tự: spec đã chốt `intent/<feature>/spec.md` → SRS (`{docs}/<feature>/srs/ba/` nếu SRS của BA, hoặc `{docs}/<feature>/srs/`) → AC trong user story → ticket tính năng. Ghi rõ: file + mã FR/AC + trích ngắn. Tính năng đã ship: hành vi đúng lấy từ AC, SRS và ticket, cách đang chạy lấy từ code; phần thiết kế kỹ thuật của spec lệch code thì ghi là một phát hiện, không coi là bằng chứng của bug.

## 3. Chọn làn (theo thứ tự)

| Câu hỏi | Có → làn |
|---|---|
| Production đang lỗi, người dùng đang bị ảnh hưởng? | **Hotfix** |
| Không tìm được điều khoản, hoặc điều khoản mơ hồ/mâu thuẫn? | **Làm rõ trước** |
| Điều khoản nói hành vi hiện tại là đúng? | **Đúng thiết kế** (không sửa) |
| Dữ liệu hỏng, thanh toán, bảo mật, cách sửa đổi schema/API/kiến trúc, hoặc nguyên nhân nằm ở thiết kế đã chốt (sửa đúng thì phải đổi phần thiết kế của spec)? | **Hạng L** |
| Còn lại | **Hạng S** |

Báo người dùng làn đã chọn và lý do trong 2 dòng trước khi làm tiếp. Không chắc giữa hai làn: chọn làn chặt hơn.

## 4. Làm theo làn
**Hạng S**
1. `git switch -c fix/<KEY>-<slug>` (hoặc đề nghị chạy `claude --worktree fix-<KEY>`).
2. Viết test tái hiện theo bước tái hiện, đặt cạnh test hiện có; chạy, **xác nhận nó fail đúng lý do**; commit `test: reproduce <KEY>`.
3. Sửa code nhỏ nhất để test xanh; chạy cả bộ test liên quan. Không sửa test đã commit (hook chặn); nếu thấy chính test sai, dừng và báo.
4. Bài học: `/sdlc-lesson <KEY>` ghi bản ghi tri thức và `check.sh` chạy test tái hiện, rồi `.sdlc/bin/sdlc_trace.py knowledge-verify <id> --before <commit test: reproduce> --after <commit sửa>` kích hoạt bài học khi test fail trước và pass sau. Bug được giao trọn qua `/sdlc-atoz` (lock có `--autopilot`) làm bước này không hỏi.
5. Mô tả PR: `<KEY>`, điều khoản SRS/spec ("SRS v1.3 FR-05"), nguyên nhân gốc 1–2 dòng, cách kiểm chứng.

**Làm rõ trước**
- Profile company / SRS của BA: soạn comment cho BA (và QA nếu cần): mô tả ngắn, trích đúng đoạn SRS mơ hồ hoặc hai đoạn mâu thuẫn, 1–3 câu hỏi có đáp án lựa chọn. **Cho người dùng xem trước, chỉ đăng khi họ đồng ý.** Ghi lại vào `{docs}/_bugs/<KEY>.md`.
  - BA trả lời rõ → quay lại bước 3 (thường thành hạng S).
  - BA ra version SRS mới → `/sdlc-srs-import` → spec tính năng báo DRIFT → `/cr` → unlock → cập nhật → chốt lại.
- Profile personal: trình bày 2–3 lựa chọn hành vi kèm hệ quả; người dùng quyết; ghi quyết định 1 dòng vào spec (nếu spec đã chốt thì đi qua unlock) → hạng S.

**Đúng thiết kế**
- Không sửa code. Soạn comment trả lời trích điều khoản SRS làm căn cứ; người dùng duyệt rồi mới đăng. Nếu người dùng vẫn muốn đổi hành vi: đó là yêu cầu mới → `/sdlc-intake` hoặc `/sdlc-intent`.

**Hạng L**
- Test tái hiện vẫn viết trước tiên.

**Hotfix**
1. Nhánh từ đúng thứ đang chạy production: `git switch -c hotfix/<KEY> <tag production>`.
2. Test tái hiện fail → commit → sửa **tối thiểu** (không refactor, không kèm việc khác).
3. PR vào nhánh release/main theo quy định công ty; ghi rõ "HOTFIX" và rủi ro.
4. Không tự deploy (hook chặn): hướng dẫn release manager chạy workflow release.
5. Sau khi ổn: merge ngược về `main`; `/sdlc-lesson <KEY>` để thêm eval cố định; nếu nguyên nhân gốc cần sửa lớn, tạo intent hạng L.
