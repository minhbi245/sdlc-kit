---
name: sdlc-srs-review
description: Phân tích SRS trước khi chốt spec. SRS tự viết (profile personal) - review đầy đủ, nhất quán, mơ hồ, kiểm chứng được. SRS của BA (profile company) - readiness review cho đúng phần việc được giao - cắt phạm vi, kiểm tra đủ để code và test, dùng BA-Kit /gap, soạn câu hỏi gửi BA. Kết luận PASS / PASS-WITH-NOTES / BLOCKED. Dùng khi gõ /sdlc-srs-review <feature> hoặc trước /sdlc-spec.
---

# /sdlc-srs-review — phân tích SRS trước khi chốt spec

Thư mục tài liệu BA của repo này: `{docs}/` (`docs_dir` trong `.ba-kit/config`, mặc định `docs`; installer điền lúc cài, đổi `docs_dir` thì chạy lại `install.sh`).

## Chọn chế độ
Chạy `.sdlc/bin/sdlc_trace.py status` và xem cột `srs` của tính năng (hoặc `srs_owner` trong intent, mặc định theo `profile` trong `.sdlc/config.json`):
- `self` → **chế độ review**: SRS do Claude + BA-Kit viết; mình được sửa SRS.
- `ba` → **chế độ readiness**: SRS là của BA; mình **không sửa SRS**, chỉ đánh giá phần mình nhận đã đủ để code chưa, và hỏi BA.

## Đầu vào
- SRS: chế độ review → `{docs}/<feature>/srs/<feature>-spec.md`; chế độ readiness → bản chụp mới nhất trong `{docs}/<feature>/srs/ba/` (chưa có → `/sdlc-srs-import`).
- `intent/<feature>/intent.md`, `{docs}/<feature>/jira/snapshot.md`, `{docs}/<feature>/design/design-inventory.md`.
- Các file BA-Kit đã sinh trong `{docs}/<feature>/` (user flow, user story + AC, ERD, api-map, test case), `{docs}/_shared/traceability.md`.
- `.claude/skills/policy-*/SKILL.md`. Chế độ readiness: thêm **code hiện có** liên quan (chỉ đọc) — thứ BA không nhìn thấy.

## Các bước chung
1. **BA-Kit `/gap <feature>`** để có ma trận truy vết. Chế độ readiness: nếu BA-Kit cần SRS ở định dạng của nó, chạy `/srs <feature>` **chỉ để chuẩn hóa** bản chụp của BA (không thêm yêu cầu, ghi rõ nguồn là bản chụp + version), rồi `/gap`, `/user-flow`, `/erd`, `/api-map` khi cần hiểu luồng và dữ liệu.
2. **Subagent `sdlc-srs-analyst`** với danh sách file, để có lượt đánh giá độc lập.
3. **Kiểm tra** theo bảng của chế độ (dưới).
4. **Phân mức**: BLOCKER (không thể chốt spec), MAJOR (nên giải quyết trước khi chốt), MINOR.
5. **Ghi `{docs}/<feature>/srs/<feature>-srs-review.md`** với dòng `Verdict:` chính xác (`sdlc_trace.py lock` đọc dòng này): BLOCKER > 0 → `BLOCKED`; chỉ MAJOR/MINOR → `PASS-WITH-NOTES`; không có gì đáng kể → `PASS`. Chế độ readiness: dòng `SRS:` ghi đường dẫn bản chụp đã review; `lock` từ chối khi đó không phải bản chụp mới nhất trong `{docs}/<feature>/srs/ba/`, nên mỗi lần import version mới phải review lại.

## Chế độ review (SRS tự viết)
| Nhóm | Câu hỏi |
|---|---|
| Đầy đủ | Mỗi ticket và mỗi kết quả trong intent có FR? Mỗi FR có nguồn? |
| Nhất quán | FR, business rule, mã lỗi mâu thuẫn nhau, hoặc khác ticket/thiết kế? |
| Thiết kế | Mỗi màn hình/trạng thái có FR; mỗi FR có UI có màn hình; đủ trạng thái lỗi/rỗng/loading/không quyền? |
| Mơ hồ | Từ không đo được ("nhanh", "phù hợp", "v.v.", "TBD")? Đề xuất cách viết đo được |
| Kiểm chứng | Mỗi FR có AC Given/When/Then; NFR có số đo? |
| Luồng | Happy, lỗi, biên; hết phiên, mất mạng, gửi trùng, đồng thời? |
| Dữ liệu, NFR, policy, phụ thuộc | Trường khớp ERD; bảo mật, PII, a11y, i18n; quy tắc `policy-*`; hệ thống/team ngoài |
Sửa: gợi ý lệnh BA-Kit (`/srs`, `/ac`, `/user-flow`, `/erd`, `/meet`).

## Chế độ readiness (SRS của BA)
Mục tiêu: **phần mình nhận đã đủ rõ để code và test chưa** — không đánh giá nghiệp vụ của BA.
| Nhóm | Câu hỏi |
|---|---|
| Phạm vi | FR/AC/màn hình nào thuộc phần việc được giao (theo ticket, subtask, assignee, component)? Phần nào của người khác mà mình phụ thuộc? Ghi danh sách mã FR trong phạm vi |
| Trung thực | Nếu đã chuẩn hóa bằng `/srs`: mọi FR trong bản chuẩn hóa có trong bản chụp của BA, không thêm, không đổi nghĩa? |
| Đủ để code | Mỗi FR trong phạm vi có AC kiểm chứng được; trường dữ liệu, validation, mã lỗi, phân quyền rõ? |
| Luồng lỗi, biên | Rỗng, trùng, quá giới hạn, đồng thời, hết phiên, không quyền — SRS nói gì? |
| Mâu thuẫn | SRS ↔ ticket, SRS ↔ thiết kế, SRS ↔ **code hiện có** (hành vi hiện tại, ràng buộc DB, API đang dùng) |
| Ảnh hưởng kỹ thuật | Migration dữ liệu cũ, tương thích ngược, hiệu năng, phụ thuộc team khác |
Đầu ra thêm:
- **`{docs}/<feature>/analysis/questions-for-ba.md`**: mỗi câu hỏi trích đúng đoạn SRS (mã + version), nêu vì sao cần, đưa 2–3 phương án nếu có thể, đánh dấu câu nào chặn việc code.
- **AC đề xuất** cho chỗ thiếu (có thể dùng `/ac`) ghi trong file câu hỏi, gắn nhãn "đề xuất, chờ BA duyệt".
- Comment Jira gửi BA: soạn sẵn từ file câu hỏi; **chỉ đăng khi người dùng đồng ý**. Đăng bằng `contentFormat: "html"`, mở đầu bằng mention BA: `<p><span data-type="mention" data-user-id="<accountId>">@<Tên></span> ...</p>`. Lấy `accountId` theo thứ tự: `ba_contact.account_id` trong `.sdlc/config.json`; người chốt SRS ghi trong intent hoặc `{docs}/<feature>/jira/snapshot.md`; cuối cùng tra `lookupJiraAccountId` theo `ba_contact.name` (hoặc tên người dùng nêu) và **hỏi người dùng xác nhận đúng người** (tra theo tên có thể ra nhiều người). Không tự đặt `accountId`; chưa xác định được thì viết `@<Tên>` dạng chữ thường và báo người dùng. Bản nháp trình người dùng hiện tên và `accountId` sẽ được tag. Không sửa story/AC/trạng thái trên Jira hay trang Confluence (profile company: hook chặn).
- Câu hỏi chặn chưa được BA trả lời → `BLOCKED`. BA trả lời trong comment → ghi câu trả lời (link comment) vào file câu hỏi, chạy lại. BA sửa trang → `/sdlc-srs-import` version mới, chạy lại.

## Mẫu file review
```markdown
# SRS review: <feature>
Ngày: YYYY-MM-DD · Chế độ: review | readiness · SRS: <đường dẫn> (<version hoặc git sha>)
Verdict: PASS | PASS-WITH-NOTES | BLOCKED
Phạm vi (readiness): FR-.. , AC-.. · Phụ thuộc: ...
Tóm tắt: <2–3 dòng>

## Phát hiện
| ID | Mức | Nhóm | Vị trí | Vấn đề | Đề xuất / câu hỏi / lệnh |
|---|---|---|---|---|---|

## Ma trận truy vết
| Jira | FR | US / AC | Màn hình | Kiểm chứng dự kiến |
|---|---|---|---|---|
```
Bàn giao: kết luận, số phát hiện theo mức, câu hỏi chặn (nếu có), và bước tiếp theo (`/sdlc-spec <feature>` khi PASS/PASS-WITH-NOTES).
