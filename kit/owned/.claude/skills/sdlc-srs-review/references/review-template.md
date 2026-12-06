# Mẫu file review SRS

Ghi vào `{docs}/<feature>/srs/<feature>-srs-review.md`. Dòng `Verdict:` giữ đúng chữ: `sdlc_trace.py lock` đọc dòng này.

```markdown
# SRS review: <feature>
Ngày: YYYY-MM-DD · Chế độ: review | readiness · SRS: <đường dẫn> (<version hoặc git sha>)
Verdict: PASS | PASS-WITH-NOTES | BLOCKED
Phạm vi (readiness): FR-.. , AC-.. · Phụ thuộc: ...
Tóm tắt: <2–3 dòng>

## Hiểu phạm vi
<bản nêu lại bằng lời thường, tối đa 6 dòng>
Xác nhận: <tên> · YYYY-MM-DD

## Đã tự trả lời
| Câu hỏi | Trả lời | Bằng chứng (file:dòng, lệnh và kết quả) |
|---|---|---|

## Phát hiện
| ID | Mức | Nhóm | Vị trí | Vấn đề | Đề xuất / câu hỏi / lệnh |
|---|---|---|---|---|---|

## Ma trận truy vết
| Jira | FR | US / AC | Màn hình | Kiểm chứng dự kiến |
|---|---|---|---|---|
```
