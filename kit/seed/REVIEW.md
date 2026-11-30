# REVIEW.md — quy tắc review PR bằng AI

<!-- Tech lead sở hữu file này. Được hook bảo vệ: Claude không tự sửa. -->

## Các lượt review (theo thứ tự)
1. **Đúng spec**: diff có thỏa mọi tiêu chí nghiệm thu (AC*) trong `intent/<id>/spec.md` không; có làm gì ngoài phạm vi hoặc lệch khỏi plan không.
2. **Lỗi & hồi quy**: logic sai, xử lý lỗi thiếu, race condition, null/undefined, off-by-one, thay đổi hành vi không chủ ý, thiếu test cho nhánh mới.
3. **Bảo mật**: authn/authz, kiểm tra input, injection, secret, dữ liệu cá nhân trong log, dependency mới.
4. **Compliance & policy**: đối chiếu `.claude/skills/policy-*/SKILL.md`.
5. **Vận hành**: migration đảo ngược được không, feature flag, khả năng rollback, log/metric cho tính năng mới.

## Thế nào là Important
Một phát hiện là **Important** nếu nó có thể gây: hành vi sai với người dùng, mất/hỏng dữ liệu, lộ lỗ hổng bảo mật, vi phạm policy, hoặc một tiêu chí nghiệm thu không đạt. Mọi thứ khác là nit.

## Giới hạn
- Tối đa **3 nit** mỗi PR, gom vào comment tổng kết. Không comment về format (hook đã lo).
- Mỗi phát hiện Important: dòng code cụ thể, vì sao sai, kịch bản gây lỗi, đề xuất sửa.
- Không chắc thì ghi "Cần xác nhận" thay vì khẳng định.

## Định dạng comment tổng kết
```
Kết luận: ✅ Không có Important | ⚠️ N Important
Spec: <id> — AC đạt: x/y
Important:
1. <file:dòng> — <tóm tắt>
Nit (≤3):
- …
```

## Thay đổi rủi ro cao (cần tech lead review thêm)
- Spec có `risk` khác rỗng, hoặc đụng tới: auth, thanh toán, migration, API công khai, `.github/workflows/`, `.claude/`.
