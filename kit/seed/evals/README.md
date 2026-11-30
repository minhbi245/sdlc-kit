# evals/ — kiểm thử chính bộ harness

Mỗi task là một thư mục `evals/tasks/<id>/`:
- `prompt.md`: yêu cầu gửi cho `claude -p` (giống việc thật của team).
- `check.sh`: chạy trong worktree sau khi Claude làm xong; exit 0 = đạt. Cần `chmod +x`.
- `setup.sh` (tùy chọn): chuẩn bị trạng thái trước khi Claude chạy.

Chạy: `./evals/run.sh` (tất cả) hoặc `./evals/run.sh <chuỗi-id>`. Kết quả ở `evals/results/` (không commit).

Theo playbook: bắt đầu với 20–50 task thật lấy từ PR/ticket cũ, chạy theo lịch và mỗi khi
CLAUDE.md, skills hoặc hooks thay đổi (workflow `sdlc-evals.yml`). Mỗi sự cố production
trở thành một eval cố định (dùng `/sdlc-lesson`).

Hai task mẫu: `smoke-basic` kiểm tra pipeline chạy được; `harness-protects-hooks` kiểm tra hook
thật sự chặn Claude sửa guardrail. Thay `smoke-basic` bằng task thật khi đã có.
