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

## Phương án đã cân nhắc
<!-- Hạng L bắt buộc: ít nhất 2 phương án thật sự khác nhau, hoặc thay bảng bằng một dòng "Chỉ một phương án: <lý do>". Hạng M ghi gọn. -->
| Phương án | Giả định nó dựa vào nhiều nhất | Điều kiện làm nó hỏng trước | Trường hợp xấu nhất | Chi phí bỏ hoặc đổi về sau | Chọn |
|---|---|---|---|---|---|
| <phương án A> | | | | | |
| <phương án B> | | | | | |

- Lý do chọn:
- Đánh đổi chấp nhận:
- Phần đang nối và hệ quả về sau:

## Thiết kế kỹ thuật
<!-- Module/file bị ảnh hưởng, luồng dữ liệu, component tái dùng/tạo mới. Interface, dữ liệu hay tập giá trị bị đổi: liệt kê nơi đang dùng. Ghi đường dẫn trong backtick; file sẽ tạo thì thêm (mới) vào dòng đó. `sdlc_trace.py refs <feature>` đối chiếu các đường dẫn này với repo. Mục này đúng tại lúc chốt; sau khi ship, code là nguồn sự thật cho cách làm, còn AC và "Phương án đã cân nhắc" vẫn là nguồn cho hành vi đúng và lý do chọn. -->

## Thay đổi dữ liệu / API
<!-- Schema, migration (đảo ngược được không), endpoint, tương thích ngược. -->

## Tiêu chí nghiệm thu
<!-- Lấy từ AC Given/When/Then đã xác nhận trong user story; mỗi dòng → một test. -->
| ID | AC nguồn | Kiểm chứng (unit / integration / e2e / ảnh chụp) | Test case BA-Kit |
|---|---|---|---|
| AC1 | US-…/AC-… | | {docs}/<feature>/test/testcases/… |

## Cách có thể sai
<!-- Hai góc nhìn: hỏng khi chạy (bước bị gián đoạn, phụ thuộc lỗi, dữ liệu biên) và giả định sai. Mỗi dòng gắn AC hoặc FR và có cách kiểm chứng. -->
| Tình huống | Góc nhìn (hỏng khi chạy / giả định sai) | AC, FR liên quan | Kiểm chứng |
|---|---|---|---|
| | | | |

## Triển khai & rollback
<!-- Feature flag, lệnh rollback, kiểm tra sau deploy. -->
- Thứ tự triển khai so với thành phần phụ thuộc:
- Tín hiệu theo dõi sau deploy (chỉ số trong `ops/bands.yaml` hoặc log):
- Điều kiện quyết định rollback:
- Rollback có mất dữ liệu không:

## Ghi chú từ SRS review còn mở (PASS-WITH-NOTES)
| ID review | Xử lý |
|---|---|

## Vấn đề cần policy owner xử lý
| Policy | Vấn đề | Owner | Trạng thái |
|---|---|---|---|
