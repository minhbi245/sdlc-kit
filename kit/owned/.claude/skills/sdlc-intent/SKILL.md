---
name: sdlc-intent
description: Ghi một ý tưởng hoặc yêu cầu thành intent.md có version (vấn đề, kết quả, người dùng và hệ thống, ràng buộc, câu hỏi mở) trong intent/<feature>/. Giai đoạn Plan của playbook SDLC. Dùng khi người dùng có ý tưởng mới hoặc gõ /sdlc-intent; với ticket Jira thì dùng /sdlc-intake. Không viết code.
---

# /sdlc-intent — giai đoạn Plan

Thư mục tài liệu BA của repo này: `{docs}/` (`docs_dir` trong `.ba-kit/config`, mặc định `docs`; installer điền lúc cài, đổi `docs_dir` thì chạy lại `install.sh`).

Mục tiêu: một `intent.md` ngắn, đúng, mà product owner có thể sửa và duyệt. Không viết spec, không viết code.

## Các bước
1. **Lấy đầu vào.** Từ lời người dùng, hoặc từ cảnh báo/sự cố (đặt `source: incident/<...>`). Có link Claude Design hay file thiết kế thì ghi vào `design:` (giữ nguyên phần `#...`). Nhiều ticket Jira cần lọc và gom: dùng `/sdlc-intake` thay vì skill này.
2. **Đặt tên tính năng.** Slug kebab-case ngắn, không ngày tháng (`export-csv`), dùng chung cho `intent/<feature>/` và `{docs}/<feature>/` của BA-Kit. Nếu BA-Kit đã có `{docs}/<slug>/` phù hợp thì dùng lại. Ngày ghi ở `created:`.
3. **Phỏng vấn ngắn.** Hỏi từng câu một, tối đa 5 câu, chỉ hỏi những gì còn thiếu cho các mục bắt buộc: vấn đề, kết quả mong muốn đo được, ai/hệ thống nào bị ảnh hưởng, ràng buộc (hạn, pháp lý, hiệu năng, tương thích). Điều chưa rõ thì ghi vào "Câu hỏi mở" thay vì đoán.
4. **Đọc bối cảnh (chỉ đọc).** Lướt CLAUDE.md và phần code liên quan để ghi đúng tên hệ thống/module trong mục "Người dùng & hệ thống liên quan". Không đề xuất giải pháp kỹ thuật chi tiết; đó là việc của spec.
5. **Viết file.** Copy `intent/_template/intent.md` sang `intent/<feature>/intent.md`, điền đủ, để `status: draft`, `owner:` là product owner người dùng nêu (hỏi nếu chưa biết).
6. **Bàn giao.** In đường dẫn, tóm tắt 3 dòng, danh sách câu hỏi mở, và gợi ý:
   ```
   git add intent/<feature>/intent.md && git commit -m "intent: <feature>"   # bỏ dòng này khi kit cài --local
   ```
   Rồi hỏi người dùng bằng hộp lựa chọn (AskUserQuestion) intent đã chốt chưa: **Chốt** / **Sửa tiếp**. Chọn Chốt thì Claude đổi `status: accepted` và ghi `accepted_by:` là tên người chọn (tên người dùng nêu trong câu trả lời; không có thì lấy `git config user.name`) trong intent.md; chọn Sửa tiếp thì để `draft` và nhận góp ý. Không tự đổi khi người dùng chưa chọn. Sau đó gợi ý `/sdlc-flow <feature>` để biết bước tiếp theo (thường là BA-Kit `/brainstorm` hoặc `/srs`).

## Chất lượng
- Mỗi mục 2–6 dòng. Cả file dưới 1 trang.
- "Kết quả mong muốn" phải kiểm chứng được (số liệu, hành vi quan sát được), không phải "cải thiện trải nghiệm".
- Chỉ số: leading = thời gian từ ý tưởng tới intent được commit; lagging = tỉ lệ intent được nhận sang Design.
