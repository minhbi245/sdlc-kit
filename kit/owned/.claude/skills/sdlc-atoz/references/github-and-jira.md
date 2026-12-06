# GitHub và Jira cho /sdlc-atoz

## Issue
- Có `intent/<feature>/issue-ref.md` thì theo dõi việc trên đúng issue đó, không mở issue mới.
- Chưa có thì tạo theo quy ước của `/sdlc-intake` (tiêu đề `<KEY>: <summary>`, body chỉ link ticket) rồi ghi vào `issue-ref.md`.
- Mỗi lúc một nhãn trạng thái: `in progress` khi bắt đầu, `in review` khi review cô lập, `done` khi PR mở và review sạch, `shipped` khi merge.

## Push và PR
- Chế độ tự chạy có `push` thì push nhánh của tính năng, không bao giờ main; có `pr` thì mở PR, không hỏi. Thiếu quyền thì hỏi như chế độ thường.
- PR ghi `Refs <KEY>` và `Refs #<số>`. Profile company không dùng `Closes`: issue đóng khi QA xác nhận và ticket Done.

## `mode: local`
Issue và PR chỉ ghi key, slug tính năng và mã AC, không dán nội dung intent, spec hay SRS. Không commit file của kit.

## Jira, profile company
- Chỉ comment người dùng đã duyệt.
- Tạo ticket Bug/Task/Sub-task cho việc phát sinh, gắn `parent` hoặc link tới ticket gốc, không đưa vào sprint.
- Link và transition qua hộp xác nhận. Done/Cancel cần người chạy `allow-close`.
