# GitHub và Jira cho /sdlc-atoz

## Issue
- Có `intent/<feature>/issue-ref.md` thì theo dõi việc trên đúng issue đó, không mở issue mới.
- Chưa có thì tạo theo quy ước của `/sdlc-intake` (tiêu đề `<KEY>: <summary>`, body chỉ link ticket) rồi ghi vào `issue-ref.md`.
- Mỗi lúc một nhãn trạng thái: `in progress` khi bắt đầu, `in review` khi review cô lập, `done` khi PR mở và review sạch, `shipped` khi merge.

## Push và PR
- Không bao giờ push main. Chế độ tự chạy có `push` thì push nhánh của tính năng, có `pr` thì mở PR, không hỏi. Thiếu quyền thì hỏi như chế độ thường.
- Commit, push và PR đi qua `/ak-ship`, để PR có `Change outline` và `Merge risk`. Chỉ gọi khi được cả push lẫn mở PR, vì `/ak-ship` làm cả hai trong một lượt. Chỉ được push thì tự commit và push nhánh, không mở PR. Không bao giờ dùng `--merge`: PR cần người approve.
- Dặn `/ak-ship` các điểm sau. Chúng thắng hướng dẫn mặc định của nó:
  - Bước Link Issues: dùng đúng issue trong `issue-ref.md`, không tìm hay tạo issue mới.
  - PR ghi `Refs <KEY>` và `Refs #<số>`. Profile company không dùng `Closes`, vì GitHub sẽ đóng issue lúc merge: issue chỉ đóng khi QA xác nhận và ticket Done.
  - Không bump version, không sửa `CHANGELOG.md`: `/sdlc-release` làm việc đó cho cả bản phát hành.
  - Thêm `--skip-review` khi review cô lập đã xem đúng diff sắp ship. Code đổi sau review thì để `/ak-ship` review lại. `--skip-review` không bỏ bước Merge risk.
  - `mode: local`: thêm `--skip-docs`; `Change outline` và `Merge risk` chỉ nêu đường dẫn code và mã AC, không dán nội dung intent, spec hay SRS.
- Mô tả PR giữ các mục của `/ak-ship`, thêm bảng bằng chứng và mục chưa xác minh của `verification.md` như mục Xong của skill. Merge risk `high` là thông tin cho người merge, không chặn: ghi lý do vào báo cáo cuối.

## `mode: local`
Issue và PR chỉ ghi key, slug tính năng và mã AC, không dán nội dung intent, spec hay SRS. Không commit file của kit.

## Jira, profile company
- Chỉ comment người dùng đã duyệt.
- Tạo ticket Bug/Task/Sub-task cho việc phát sinh, gắn `parent` hoặc link tới ticket gốc, không đưa vào sprint.
- Link và transition qua hộp xác nhận. Done/Cancel cần người chạy `allow-close`.
