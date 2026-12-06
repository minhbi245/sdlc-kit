---
name: sdlc-release
description: Chuẩn bị bản phát hành production để release manager duyệt. Dùng khi gõ /sdlc-release hoặc người dùng muốn phát hành.
---

# /sdlc-release — chuẩn bị release (không deploy)

Agent chuẩn bị; release manager cho phép. Hook `sdlc_guard.py pre-bash` chặn `git tag`, `gh release create`, `npm publish`, `terraform apply`, deploy production… nên đừng thử các lệnh đó. Không dùng `ak-deploy`: deploy thuộc về release manager trong CI.

- **Phase này giải quyết:** đưa thay đổi vào hệ thống đang chạy.
- **Câu hỏi cần trả lời:** thay đổi chạm thành phần nào khác, và phải triển khai theo thứ tự nào? Cần theo dõi tín hiệu gì sau deploy? Khi nào phải rollback, và rollback có mất dữ liệu không? Bước nào tưởng rút lại được nhưng thực ra không (migration, tin nhắn đã gửi)?
- **Đạt khi:** `releases/<version>.md` nêu thứ tự triển khai, tín hiệu theo dõi, điều kiện rollback và bước không rút lại được của mọi tính năng trong bản phát hành.

## Các bước
1. **Kiểm tra nền**: `git fetch`, đang ở nhánh chính mới nhất hoặc tạo branch `release/<version>`; `gh run list --branch main --limit 5` phải xanh. Nếu không xanh: dừng và báo.
2. **Xác định phiên bản**: tag gần nhất (`git describe --tags --abbrev=0`), đề xuất semver dựa trên thay đổi (breaking → major, tính năng → minor, sửa lỗi → patch). Hỏi người dùng xác nhận.
3. **Gom thay đổi**: `git log <last-tag>..HEAD --merges --oneline` và/hoặc `gh pr list --state merged --search "merged:>=<ngày tag>"`. Với mỗi PR, tìm intent/spec liên quan trong `intent/` để viết mô tả theo ngôn ngữ người dùng.
4. **Viết**:
   - `CHANGELOG.md`: thêm mục phiên bản mới ở đầu (Added / Changed / Fixed / Security).
   - `releases/<version>.md`: tóm tắt, thay đổi cần chú ý (migration, cờ tính năng, breaking), cách kiểm tra sau deploy. Gom "Triển khai & rollback" và "Cách có thể sai" từ spec của các tính năng trong bản phát hành; spec thiếu mục nào thì ghi "spec không nêu" thay vì tự viết. **Lệnh rollback** (lấy từ `ops/runbooks/rollback.md`; nếu file chưa có hoặc chưa được diễn tập ở staging trong 30 ngày qua, ghi rõ cảnh báo).
5. **Dọn plan đã xong**: với mỗi tính năng trong bản phát hành có `intent/<feature>/plan-ref.md`, khi có `ak` thì tìm id của plan bằng `ak plan list` (dạng `<project>/<thư mục plan>`) và chạy `ak plan archive <id>`. Lệnh này chỉ đánh dấu plan đã archive trong index của AgentKit, không xóa file. Không có `ak`, hoặc lệnh lỗi, thì ghi "không archive được". Thêm vào `releases/<version>.md` mục "Plan đề xuất xóa": mỗi thư mục plan một dòng kèm lệnh `git rm -r <thư mục>` để người tự chạy. Thư mục không được git theo dõi (ví dụ `plans/` bị gitignore) thì ghi rằng `git rm` không áp dụng và người tự quyết giữ hay xóa. Không tự xóa thư mục plan. Không sửa `plan-ref.md`: nó giữ đường dẫn, và plan vẫn còn trong lịch sử git. Không sửa spec đã chốt để đánh dấu đã ship, vì sửa spec gây DRIFT.
6. **Mở PR**: `gh pr create --title "release: v<version>" --body-file releases/<version>.md`.
7. **Bàn giao**: link PR và hướng dẫn cho release manager: merge PR → chạy workflow `sdlc-release` (workflow_dispatch, version `<version>`) → duyệt ở environment `production`. Rollback: cùng workflow với `action: rollback`.
