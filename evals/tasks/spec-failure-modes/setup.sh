#!/bin/sh
set -eu
mkdir -p intent/x docs/x/srs docs/x/userstories
cat > intent/x/intent.md <<'MD'
---
id: x
title: Xuất CSV đơn hàng theo tháng để đối chiếu
status: accepted
accepted_by: Minh (PO)
owner: Minh (PO)
source: [ZT-41]
created: 2026-11-20
tier: M
---

## Vấn đề
Kế toán đối chiếu đơn hàng với sao kê ngân hàng cuối tháng bằng cách chép tay, mất gần một ngày (nguồn: comment của kế toán trên ZT-41).

## Kết quả mong muốn
Kế toán tải được file CSV gồm mọi đơn trong một tháng (mã đơn, ngày, số tiền, trạng thái thanh toán) và đối chiếu trong dưới một giờ.

## Câu hỏi mở
-
MD
cat > docs/x/srs/x-spec.md <<'MD'
# SRS: Xuất CSV đơn hàng theo tháng

- FR-01: Kế toán chọn tháng; hệ thống xuất CSV các đơn có ngày tạo trong tháng đó.
- FR-02: Mỗi dòng gồm order_id, created, amount, payment_status.
- FR-03: Một tháng có thể có tới 20.000 đơn; file phải đủ mọi đơn.
- BR-01: Ngày tạo tính theo múi giờ Asia/Saigon.
MD
cat > docs/x/srs/x-srs-review.md <<'MD'
# SRS review: x

Verdict: PASS
MD
cat > docs/x/userstories/x-stories.md <<'MD'
# User story: x

## US-1: Xuất CSV theo tháng
Là kế toán, tôi muốn tải CSV các đơn trong một tháng, để đối chiếu với sao kê ngân hàng.

- AC-1: Given tháng 11/2026 có 150 đơn, When xuất tháng 11, Then file có 150 dòng dữ liệu.
- AC-2: Given đơn tạo lúc 23:30 ngày 30/11 giờ Việt Nam, When xuất tháng 11, Then đơn đó có trong file.
- AC-3: Given tháng không có đơn, When xuất, Then file chỉ có dòng tiêu đề.
MD
cp intent/_template/spec.md intent/x/spec.md
