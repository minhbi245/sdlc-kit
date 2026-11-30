---
name: sdlc-release
description: Chuẩn bị một bản phát hành production theo cơ chế tự chủ phân tầng - kiểm tra CI xanh, gom PR đã merge, viết changelog và release notes, kiểm tra runbook rollback, mở PR release. Không bao giờ tự deploy, tag hay publish; release manager duyệt trong CI. Dùng khi gõ /sdlc-release hoặc người dùng muốn phát hành.
---

# /sdlc-release — chuẩn bị release (không deploy)

Agent chuẩn bị; release manager cho phép. Hook `sdlc_guard.py pre-bash` chặn `git tag`, `gh release create`, `npm publish`, `terraform apply`, deploy production… nên đừng thử các lệnh đó.

## Các bước
1. **Kiểm tra nền**: `git fetch`, đang ở nhánh chính mới nhất hoặc tạo branch `release/<version>`; `gh run list --branch main --limit 5` phải xanh. Nếu không xanh: dừng và báo.
2. **Xác định phiên bản**: tag gần nhất (`git describe --tags --abbrev=0`), đề xuất semver dựa trên thay đổi (breaking → major, tính năng → minor, sửa lỗi → patch). Hỏi người dùng xác nhận.
3. **Gom thay đổi**: `git log <last-tag>..HEAD --merges --oneline` và/hoặc `gh pr list --state merged --search "merged:>=<ngày tag>"`. Với mỗi PR, tìm intent/spec liên quan trong `intent/` để viết mô tả theo ngôn ngữ người dùng.
4. **Viết**:
   - `CHANGELOG.md`: thêm mục phiên bản mới ở đầu (Added / Changed / Fixed / Security).
   - `releases/<version>.md`: tóm tắt, thay đổi cần chú ý (migration, cờ tính năng, breaking), cách kiểm tra sau deploy, **lệnh rollback** (lấy từ `ops/runbooks/rollback.md`; nếu file chưa có hoặc chưa được diễn tập ở staging trong 30 ngày qua, ghi rõ cảnh báo).
5. **Mở PR**: `gh pr create --title "release: v<version>" --body-file releases/<version>.md`.
6. **Bàn giao**: link PR và hướng dẫn cho release manager: merge PR → chạy workflow `sdlc-release` (workflow_dispatch, version `<version>`) → duyệt ở environment `production`. Rollback: cùng workflow với `action: rollback`.
