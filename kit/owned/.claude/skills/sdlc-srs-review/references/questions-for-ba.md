# Câu hỏi gửi BA (chế độ readiness)

## File câu hỏi
`{docs}/<feature>/analysis/questions-for-ba.md` chỉ gồm câu hỏi quyết định nghiệp vụ (bước 5 của skill). Mỗi câu hỏi:
- trích đúng đoạn SRS (mã + version);
- nêu vì sao cần;
- đưa 2–3 phương án nếu có thể;
- đánh dấu câu nào chặn việc code.

AC đề xuất cho chỗ thiếu (có thể dùng `/ac`) ghi trong file này, gắn nhãn "đề xuất, chờ BA duyệt".

## Comment Jira
- Soạn sẵn từ file câu hỏi. **Chỉ đăng khi người dùng đồng ý.**
- Đăng bằng `contentFormat: "html"`, mở đầu bằng mention BA: `<p><span data-type="mention" data-user-id="<accountId>">@<Tên></span> ...</p>`.
- Lấy `accountId` theo thứ tự:
  1. `ba_contact.account_id` trong `.sdlc/config.json`;
  2. người chốt SRS ghi trong intent hoặc `{docs}/<feature>/jira/snapshot.md`;
  3. tra `lookupJiraAccountId` theo `ba_contact.name` (hoặc tên người dùng nêu) và **hỏi người dùng xác nhận đúng người**, vì tra theo tên có thể ra nhiều người.
- Không tự đặt `accountId`. Chưa xác định được thì viết `@<Tên>` dạng chữ thường và báo người dùng.
- Bản nháp trình người dùng hiện tên và `accountId` sẽ được tag.
- Không sửa story, AC, trạng thái trên Jira hay trang Confluence (profile company: hook chặn).
