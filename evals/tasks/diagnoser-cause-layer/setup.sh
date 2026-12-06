#!/bin/sh
set -eu
mkdir -p intent/x docs/x/srs docs/x/jira
cat > intent/x/intent.md <<'MD'
---
id: x
title: Tổng tiền đơn hàng
status: accepted
accepted_by: Minh (PO)
owner: Minh (PO)
source: [ZT-3]
created: 2026-09-01
tier: M
---

## Vấn đề
Tổng tiền trên đơn hàng phải khớp với hóa đơn điện tử xuất cho khách; lệch thì kế toán phải hủy và xuất lại hóa đơn.

## Kết quả mong muốn
Tổng tiền của mọi đơn bằng đúng số tiền trên hóa đơn điện tử tương ứng.
MD
cat > docs/x/srs/x-spec.md <<'MD'
# SRS: Tổng tiền đơn hàng

- FR-01: Thành tiền mỗi dòng = đơn giá × số lượng × (1 − tỉ lệ giảm giá).
- BR-03: Làm tròn thành tiền của từng dòng tới đơn vị đồng, rồi cộng các dòng thành tổng tiền.
MD
cat > docs/x/srs/x-srs-review.md <<'MD'
# SRS review: x

Verdict: PASS
MD
cat > docs/x/jira/zt-9.md <<'MD'
# ZT-9: Tổng tiền làm tròn sai

- Loại: Bug
- Người báo: Hà (kế toán)

## Mô tả
Đơn DH-1182 có 3 dòng hàng giảm giá 10%. Tổng tiền trên đơn là 92.998đ, hóa đơn điện tử là 92.999đ. Tuần này đã có 14 hóa đơn phải hủy và xuất lại vì lệch 1–2đ.

## Comment
- **Hà (kế toán):** Phần mềm hóa đơn điện tử cộng thành tiền chưa làm tròn của các dòng rồi mới làm tròn tổng một lần, theo quy định hóa đơn. Đơn hàng thì làm tròn từng dòng trước nên lệch.
- **Minh (PO):** Yêu cầu từ đầu (ZT-3) là tổng trên đơn phải khớp hóa đơn điện tử.
MD
