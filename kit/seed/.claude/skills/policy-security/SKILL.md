---
name: policy-security
description: Policy bảo mật của tổ chức cho spec và code - xác thực, phân quyền, kiểm tra input, secret, dữ liệu cá nhân, dependency. Dùng khi viết hoặc review spec, plan, code đụng tới auth, dữ liệu người dùng, API công khai, hoặc thêm thư viện mới.
---

# Policy: Bảo mật

- **Owner:** <security lead — tên/nhóm>
- **Nguồn gốc:** <link tài liệu policy chính thức>
- **Thay đổi file này:** cần policy owner ký duyệt trong PR.

> Skill chỉ là hướng dẫn. Quy tắc nào bắt buộc luôn đúng thì phải có hook hoặc kiểm tra CI đứng sau
> (ví dụ: chặn secret trong `.claude/hooks/sdlc_guard.py`, scan dependency trong CI).

## Quy tắc
1. **Xác thực & phân quyền**: mọi endpoint mới phải nói rõ ai được gọi; kiểm tra quyền ở server, không chỉ ở UI.
2. **Input**: kiểm tra và giới hạn mọi input từ ngoài; truy vấn DB dùng tham số hóa; không ghép chuỗi vào shell.
3. **Secret**: không bao giờ ghi vào code, log, test fixture; đọc từ secret manager/biến môi trường.
4. **Dữ liệu cá nhân**: liệt kê trường PII mới; không log PII; nêu thời gian lưu trữ và cách xóa.
5. **Dependency mới**: nêu lý do, license, mức độ duy trì; không thêm package bỏ hoang hoặc có CVE nghiêm trọng chưa vá.
6. **Lỗi**: không trả stack trace hay thông tin nội bộ cho người dùng.

## Khi viết spec
Thêm `security` vào `risk:` nếu đụng tới quy tắc 1, 3 hoặc 4.
