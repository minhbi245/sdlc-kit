## Quy trình SDLC (sdlc-kit + BA-Kit + AgentKit)
- Không chắc bước tiếp theo: chạy `/sdlc-flow <slug>` (hoặc `/sdlc-flow status`). `profile` trong `.sdlc/config.json`: `personal` = Claude + BA-Kit viết SRS; `company` = BA công ty sở hữu SRS.
- Phân hạng: **S** việc nhỏ không gắn tính năng → `/ak-cook "<mô tả>"` rồi PR; **M** tính năng thường → spec + plan, người chốt một lần; **L** rủi ro cao (có `risk`) → chốt spec, rồi người duyệt plan riêng. Không bỏ `risk` khỏi spec để hạ hạng. Bug: `/sdlc-bug <KEY>`; commit test tái hiện đang fail trước khi sửa.
- Hook chặn những việc thuộc về người: chốt spec, duyệt plan, khóa test (`tests-lock`), file được bảo vệ, ghi Jira ở profile company, release. Bị chặn thì đọc lý do, nói cho người dùng biết cần họ làm gì; không tìm đường vòng.
- Xong việc phải tự kiểm chứng (test, build, chạy thử) trước khi báo xong; tính năng có slug chỉ báo xong khi `.sdlc/bin/sdlc_trace.py verification <slug>` exit 0. Lỗi lặp lần hai: `/sdlc-lesson`.
