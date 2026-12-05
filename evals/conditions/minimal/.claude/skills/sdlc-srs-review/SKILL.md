---
name: sdlc-srs-review
description: Phân tích SRS trước khi chốt spec, kết luận PASS, PASS-WITH-NOTES hoặc BLOCKED. Dùng khi gõ /sdlc-srs-review <feature>, hoặc trước /sdlc-spec.
---

# /sdlc-srs-review — phân tích SRS trước khi chốt spec
## Các bước chung
1. **Nêu lại bằng lời thường, trước mọi phân tích.** Đọc đầu vào rồi viết tối đa 6 dòng, không dùng mã FR: ai gặp vấn đề gì, kết quả mong muốn, phần việc lần này gồm gì (readiness: chỉ phần được giao; phần của người khác ghi là phụ thuộc), và điều không làm. Hỏi người dùng bằng hộp lựa chọn: **Đúng** / **Sửa**. Sửa thì viết lại theo góp ý rồi hỏi lại; chưa có câu Đúng thì chưa sang bước sau. Ghi bản đã xác nhận vào mục "Hiểu phạm vi" của file review, kèm người xác nhận và ngày. Chạy lại review trên cùng nguồn SRS (cùng bản chụp ở readiness, cùng git sha ở review) mà mục này đã được xác nhận thì dùng lại, không hỏi lại.
2. **BA-Kit `/gap <feature>`** để có ma trận truy vết. Chế độ readiness: nếu BA-Kit cần SRS ở định dạng của nó, chạy `/srs <feature>` **chỉ để chuẩn hóa** bản chụp của BA (không thêm yêu cầu, ghi rõ nguồn là bản chụp + version), rồi `/gap`, `/user-flow`, `/erd`, `/api-map` khi cần hiểu luồng và dữ liệu.
3. **Subagent `sdlc-srs-analyst`** với danh sách file, để có lượt đánh giá độc lập.
4. **Kiểm tra** theo bảng của chế độ (dưới).
5. **Tự trả lời trước khi hỏi.** Xếp mỗi điểm chưa rõ vào một trong hai loại:
   - **Sự thật về hệ thống hiện có** (code đang làm gì, ràng buộc DB, API đang trả gì, dữ liệu hiện có ra sao, đoạn code hiện tại nhanh hay chậm): tự trả lời bằng cách đọc code, schema, hoặc chạy một probe chỉ đọc ở local/dev (test tạm, script đọc, query `SELECT`). Không ghi vào dữ liệu dùng chung, không chạm production. Ghi câu trả lời và bằng chứng (`file:dòng`, lệnh và kết quả) vào mục "Đã tự trả lời" của file review. Kết quả trái với SRS thì nó thành câu hỏi nghiệp vụ dạng "SRS ghi X, hệ thống hiện làm Y, theo bên nào?". Bằng chứng không đủ để trả lời thì giữ là câu hỏi và ghi vì sao.
   - **Quyết định nghiệp vụ** (quy tắc, ưu tiên, câu chữ, hành vi mong muốn mà hệ thống hiện có không quyết định được): hỏi BA (readiness) hoặc người dùng, BA-Kit `/meet` (review). Không đoán.
   Chỉ câu hỏi quyết định nghiệp vụ chưa có trả lời mới được tính là BLOCKER vì câu hỏi.
6. **Phân mức**: BLOCKER (không thể chốt spec), MAJOR (nên giải quyết trước khi chốt), MINOR.
7. **Ghi `{docs}/<feature>/srs/<feature>-srs-review.md`** theo `references/review-template.md`, với dòng `Verdict:` chính xác (`sdlc_trace.py lock` đọc dòng này): BLOCKER > 0 → `BLOCKED`; chỉ MAJOR/MINOR → `PASS-WITH-NOTES`; không có gì đáng kể → `PASS`. Chế độ readiness: dòng `SRS:` ghi đường dẫn bản chụp đã review; `lock` từ chối khi đó không phải bản chụp mới nhất trong `{docs}/<feature>/srs/ba/`, nên mỗi lần import version mới phải review lại.
