---
intent: ./intent.md
status: draft        # draft | needs-policy-review | accepted — "accepted" chỉ do sdlc_trace.py lock đặt
locked: -            # do sdlc_trace.py lock ghi: ngày + người chốt
tier: M              # M | L — có `risk` thì luôn là L
risk: []             # security | payment | database | public-api | architecture
srs_version: -       # SRS của BA: version đã chốt, ví dụ "Confluence v12 (SRS 1.3)"
jira: []             # key Jira của tính năng
reviewers: []        # policy owner / tech lead đã duyệt
---

<!-- Spec kỹ thuật: KHÔNG chép lại SRS. Trỏ tới ID trong SRS/user story/thiết kế và thêm phần kỹ thuật. -->

## Nguồn
| Loại | Đường dẫn |
|---|---|
| SRS của BA (bản chụp, chỉ đọc) | {docs}/<feature>/srs/ba/<version>.md — chỉ khi SRS do BA sở hữu |
| SRS (BA-Kit) | {docs}/<feature>/srs/<feature>-spec.md — tự viết, hoặc bản chuẩn hóa từ SRS của BA |
| SRS review | {docs}/<feature>/srs/<feature>-srs-review.md (Verdict: …) |
| User story + AC | {docs}/<feature>/userstories/ |
| Thiết kế | design/<feature>/handoff/ · {docs}/<feature>/design/design-inventory.md |
| Jira | {docs}/<feature>/jira/snapshot.md |

## Tóm tắt
<!-- 3–5 dòng: làm gì, cho ai, vì sao bây giờ. -->

## Phạm vi lần này
<!-- SRS của BA: chỉ liệt kê FR/AC thuộc phần việc được giao; phần của người khác ghi ở "Phụ thuộc". -->
| Yêu cầu | FR (SRS) | Story | Màn hình | Ghi chú |
|---|---|---|---|---|
| R1 | FR-… | US-… | SCR-… | |

## Ngoài phạm vi
- 

## Phụ thuộc
<!-- API, dữ liệu, màn hình do người/team khác làm; ticket Jira tương ứng. -->
- 

## Thiết kế kỹ thuật
<!-- Module/file bị ảnh hưởng, luồng dữ liệu, component tái dùng/tạo mới, lựa chọn đã cân nhắc. -->

## Thay đổi dữ liệu / API
<!-- Schema, migration (đảo ngược được không), endpoint, tương thích ngược. -->

## Tiêu chí nghiệm thu
<!-- Lấy từ AC Given/When/Then đã xác nhận trong user story; mỗi dòng → một test. -->
| ID | AC nguồn | Kiểm chứng (unit / integration / e2e / ảnh chụp) | Test case BA-Kit |
|---|---|---|---|
| AC1 | US-…/AC-… | | {docs}/<feature>/test/testcases/… |

## Triển khai & rollback
<!-- Feature flag, thứ tự deploy, lệnh rollback, kiểm tra sau deploy. -->

## Ghi chú từ SRS review còn mở (PASS-WITH-NOTES)
| ID review | Xử lý |
|---|---|

## Vấn đề cần policy owner xử lý
| Policy | Vấn đề | Owner | Trạng thái |
|---|---|---|---|
