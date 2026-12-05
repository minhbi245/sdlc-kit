#!/bin/sh
set -eu
mkdir -p docs/x/jira
cat > docs/x/jira/snapshot.md <<'MD'
# ZT-41: Thêm nút xuất Excel ở trang đơn hàng

- Loại: Story
- Người tạo: Hà (kế toán)
- Trạng thái: To Do

## Mô tả
Thêm nút "Xuất Excel" ở trang danh sách đơn hàng.

## Comment
- **Hà (kế toán), 02/11:** Cuối tháng em phải đối chiếu đơn hàng với sao kê ngân hàng. Hiện em chép tay từng đơn sang Excel, mất gần một ngày.
- **Minh (PO), 03/11:** Khách hàng cũng phàn nàn nhiều về việc không tải được danh sách đơn.
- **Hà (kế toán), 03/11:** Em chỉ cần mã đơn, ngày, số tiền và trạng thái thanh toán của các đơn trong tháng.
MD
