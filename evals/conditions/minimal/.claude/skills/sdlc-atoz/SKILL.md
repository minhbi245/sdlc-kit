---
name: sdlc-atoz
description: Giao trọn một tính năng đã chốt spec để agent tự làm tới PR, mỗi AC có bằng chứng. Dùng khi gõ /sdlc-atoz <feature>, hoặc người dùng muốn giao một tính năng đã chốt cho agent tự chạy.
argument-hint: "<feature> [--yagni]"
---

# /sdlc-atoz — giao trọn một tính năng đã chốt
## 0. Nạp luật của ak-atoz
Đọc `SKILL.md`, `references/prerequisites-checklist.md` và `references/autonomous-orchestration.md` của bản đang cài mỗi lần chạy; không chép chúng vào đây. Khi chúng mâu thuẫn với skill này, skill này thắng ở các điểm nêu bên dưới.

## 1. Hợp đồng từ spec (thay cho phỏng vấn ak-advise)
1. Chạy `.sdlc/bin/sdlc_trace.py check <feature>`: phải báo đã chốt, không DRIFT. Đọc khối `autopilot` của lock (`.sdlc/bin/sdlc_trace.py status --json`, khóa `lock.autopilot`): có khối này là **chế độ tự chạy**, với các quyền trong `grants` và ticket trong `tickets`; `null` là chế độ thường. Đọc `intent/<feature>/intent.md`, `spec.md`, SRS, user story và AC mà spec trỏ tới, `plan-ref.md` nếu có, `.sdlc/config.json` (profile, `verification`) và `.sdlc/manifest.json` (`mode`).
2. Lập brief: **Objective** từ intent; **Done means** là mỗi AC một dòng (`AC-x: <hành vi quan sát được>`); **Out of scope** từ spec; **Constraints**: profile, hạng, mode, policy; **Refs**: kết quả `.sdlc/bin/sdlc_trace.py refs <feature>` (đường dẫn trong spec không có trong repo). Không thêm, bớt hay diễn giải lại phạm vi. AC mơ hồ hoặc mâu thuẫn thì dừng và đề nghị BA-Kit `/cr` (đổi yêu cầu đi qua unlock), không tự sửa.
3. Bảng kiểm chứng, mỗi AC một dòng, gồm test và bằng chứng app:
   - Đường không plan của hạng M: test của AC là các file đã khóa trong `tests-lock.json`.
   - `verification.app: off`: chỉ test.
   - `auto`: repo có skill `verify-<app>` (`.claude/skills/verify-*/` hoặc `.cursor/skills/verify-*/`) thì AC người dùng nhìn thấy cần bằng chứng từ skill đó; không có thì ghi "chỉ test" và gợi ý tạo `verify-<app>` thành việc riêng, không tạo trong lượt này.
   - `required`, hoặc hạng L: AC người dùng nhìn thấy bắt buộc có bằng chứng `verify-<app>`; thiếu skill là điều kiện thiếu ở Gạt 2.
   - Mỗi dòng của "Cách có thể sai" trong spec có thêm một dòng kiểm chứng. Spec chưa có mục này (template cũ): tự lập theo hai góc nhìn ở bước "Cách có thể sai" của `/sdlc-spec`, ghi vào báo cáo, không sửa spec đã chốt.
   - Hạng L: finding red-team trên plan (theo `plan-review` hoặc trước `approve-plan`) chạm tới hành vi thì thêm dòng kiểm chứng.
4. **Chế độ tự chạy:** không hỏi. Người đã chốt phạm vi và cấp quyền lúc lock; in brief và bảng kiểm chứng vào báo cáo, rồi sang Gạt 2. **Chế độ thường:** đóng gạt bằng một câu hỏi **Confirm / Edit / Abort** hiển thị brief, bảng kiểm chứng, plan sẽ dùng, mức song song và model dự kiến. Edit chỉ đổi cách chạy và cách kiểm chứng; muốn đổi phạm vi thì Abort và đi `/cr`. Chỉ Confirm rõ ràng mới mở Gạt 2. Truyền `--yagni` vào brief khi người dùng đưa.

## 2. Điều kiện cần
- Skill kiểm chứng mà bước 1.3 cần.
- Hạng L: reviewer theo `risk:` của spec. `lab-security-review` cho security, public-api; `lab-backend-reliability-review` cho payment, database.

## 3. Thực thi tự động
- **Plan và worktree.** Đọc `references/worktree-and-plan.md` trước khi lập hay dùng plan và trước khi tạo worktree. Hạng L dùng đúng plan đã duyệt, không lập plan mới; review plan tự động báo `BLOCKED` thì dừng hỏi người. Worktree chỉ tạo qua Claude Code.
- **Bản ghi kiểm chứng.** Khi bắt đầu, chép `intent/_template/verification.md` thành `intent/<feature>/verification.md`. Ghi mục `Quyết định và giả định` ngay lúc quyết định một điều spec không nói, lệch spec hay gặp điều bất ngờ, không viết dồn ở cuối. Điền bảng bằng chứng khi mỗi AC có kết quả; điều chưa kiểm được ghi vào `Chưa xác minh được` kèm lý do.
- **GitHub và Jira.** Đọc `references/github-and-jira.md` trước khi tạo issue, gắn nhãn, push, mở PR hay ghi Jira. Không bao giờ push main; thiếu quyền trong lock thì hỏi. `mode: local`: issue và PR không chứa nội dung intent, spec hay SRS. Profile company: Jira chỉ comment người dùng đã duyệt.
- Lỗi tìm được trả về agent implement, reviewer không tự sửa.
- **Lỗi gặp trong lúc chạy.** Finding trong phạm vi spec thì tự sửa. Mỗi lỗi thật (test tái hiện fail đúng lý do, hoặc finding review là lỗi của code) thì sửa theo cách của `/sdlc-bug`: commit test tái hiện trước, rồi commit sửa. Sau đó chạy `/sdlc-lesson` không hỏi người: ghi bản ghi tri thức và `check.sh`, rồi `knowledge-verify <id> --before <commit test> --after <commit sửa>`. Bài học không kiểm chứng được thì để `proposed` và ghi vào báo cáo.
- **Dừng thêm khi:** `sdlc_trace.py check` báo DRIFT giữa chừng; một AC không thể làm đúng nếu không đổi phạm vi; hạng L cần đổi plan. Ở chế độ tự chạy, chỉ dừng hỏi người khi gặp một trong các điều trên, hoặc: cần quyết định sản phẩm; review plan hạng L báo `BLOCKED`; cần thao tác phá hủy hay ghi ra ngoài mà lock không cấp; bị chặn không tự gỡ được.
