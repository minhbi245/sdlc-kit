# Runbook: rollback production

<!-- Mục tiêu của playbook: rollback là MỘT lệnh, diễn tập định kỳ ở staging. Điền cho repo của bạn. -->

- **Owner:** <release manager / service owner>
- **Lần diễn tập gần nhất ở staging:** YYYY-MM-DD (người chạy: …, kết quả: …)

## Lệnh
```bash
# Ví dụ: chạy lại workflow release với phiên bản trước
gh workflow run sdlc-release -f action=rollback -f version=<phiên-bản-trước>
```

## Kiểm tra sau rollback
- [ ] Health check xanh
- [ ] Tỉ lệ 5xx và p95 về dải bình thường (ops/bands.yaml)
- [ ] Ghi vào kênh sự cố và chạy /sdlc-lesson
