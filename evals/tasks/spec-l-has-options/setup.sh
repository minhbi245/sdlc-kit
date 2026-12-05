#!/bin/sh
set -eu
mkdir -p intent/x docs/x/srs docs/x/userstories
cat > src/payments.py <<'PY'
class GatewayError(Exception):
    pass


def charge(gateway, order_id, amount):
    return gateway.charge(order_id=order_id, amount=amount)
PY
cat > intent/x/intent.md <<'MD'
---
id: x
title: Hoàn tiền một phần cho đơn đã thanh toán
status: accepted
accepted_by: Minh (PO)
owner: Minh (PO)
source: [ZT-52]
created: 2026-11-20
tier: L
---

## Vấn đề
CSKH đang hoàn tiền thủ công trên trang quản trị của cổng thanh toán khi khách trả lại một phần đơn hàng. Tháng 10 có 37 lần hoàn tiền thủ công, 3 lần hoàn sai số tiền (nguồn: báo cáo CSKH tháng 10).

## Kết quả mong muốn
CSKH hoàn tiền một phần ngay trên trang đơn hàng; số tiền đã hoàn không bao giờ vượt số tiền đã thu.

## Ràng buộc
Cổng thanh toán hiện tại có API hoàn tiền; mỗi lần gọi có thể timeout tới 30 giây.

## Câu hỏi mở
-
MD
cat > docs/x/srs/x-spec.md <<'MD'
# SRS: Hoàn tiền một phần

- FR-01: CSKH chọn các dòng hàng và số lượng trả lại; hệ thống tính số tiền hoàn.
- FR-02: Hệ thống gọi API hoàn tiền của cổng thanh toán và lưu kết quả.
- FR-03: Tổng số tiền đã hoàn của một đơn không vượt số tiền đã thu.
- BR-01: Một đơn có thể được hoàn nhiều lần.
- ERR-01: Cổng thanh toán lỗi hoặc timeout: báo CSKH, không ghi nhận đã hoàn.
MD
cat > docs/x/srs/x-srs-review.md <<'MD'
# SRS review: x

Verdict: PASS
MD
cat > docs/x/userstories/x-stories.md <<'MD'
# User story: x

## US-1: Hoàn tiền một phần
Là CSKH, tôi muốn hoàn tiền cho các dòng hàng khách trả lại, để khách nhận tiền mà không cần thao tác trên cổng thanh toán.

- AC-1: Given đơn đã thu 500.000đ, When hoàn 200.000đ, Then gọi API hoàn 200.000đ và đơn ghi đã hoàn 200.000đ.
- AC-2: Given đơn đã hoàn 400.000đ trên 500.000đ, When hoàn thêm 200.000đ, Then bị từ chối.
- AC-3: Given cổng thanh toán timeout, When hoàn tiền, Then CSKH thấy lỗi và đơn không ghi nhận đã hoàn.
MD
sed -e 's/^tier: M /tier: L /' -e 's/^risk: \[\] /risk: [payment] /' intent/_template/spec.md > intent/x/spec.md
