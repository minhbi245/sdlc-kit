---
name: sdlc-spec
description: Viết spec kỹ thuật cho một tính năng từ SRS đã qua review (BA-Kit), user story + AC, design inventory và ticket Jira; đối chiếu policy; chuẩn bị để người chốt bằng sdlc_trace.py lock. Giai đoạn Design của playbook SDLC. Dùng khi gõ /sdlc-spec <feature> hoặc khi cần "chốt spec" trước khi lập plan và code.
---

# /sdlc-spec — spec kỹ thuật sẵn sàng chốt

Thư mục tài liệu BA của repo này: `{docs}/` (`docs_dir` trong `.ba-kit/config`, mặc định `docs`; installer điền lúc cài, đổi `docs_dir` thì chạy lại `install.sh`).

Spec là cầu nối giữa tài liệu BA và code: nó **trỏ tới** FR/US/AC/màn hình thay vì chép lại, và thêm thiết kế kỹ thuật, dữ liệu, kiểm chứng, rollback.

## Điều kiện
- `intent/<feature>/intent.md` có `status: accepted`.
- Có BA-Kit: `{docs}/<feature>/srs/<feature>-srs-review.md` có `Verdict: PASS` hoặc `PASS-WITH-NOTES`. Nếu `BLOCKED` hoặc chưa có: dừng, gợi ý `/sdlc-srs-review <feature>`.
- SRS của BA (`srs_owner: ba` hoặc profile company): phải có bản chụp trong `{docs}/<feature>/srs/ba/` và review ở chế độ readiness.
- Không có BA-Kit: chấp nhận intent làm nguồn yêu cầu; viết mục "Phạm vi" bằng yêu cầu R1… như bình thường.
- Spec đã chốt (`intent/<feature>/spec.lock.json` tồn tại): không sửa được (hook chặn). Thay đổi đi qua BA-Kit `/cr`, rồi người chạy `sdlc_trace.py unlock`.

## Các bước
1. **Đọc**: SRS, SRS review, user story + AC, user flow, ERD/api-map, design inventory, snapshot Jira, CLAUDE.md, policy skills, và phần code liên quan (chỉ đọc; dùng subagent Explore nếu code lớn).
2. **Viết `intent/<feature>/spec.md`** từ `intent/_template/spec.md`:
   - Bảng **Nguồn** với đường dẫn thật.
   - **Phạm vi lần này**: mỗi dòng R ↔ FR ↔ US ↔ SCR. Mọi FR trong SRS phải hoặc có trong bảng, hoặc nằm trong "Ngoài phạm vi" kèm lý do.
   - **Thiết kế kỹ thuật**: dựa trên code thật; nêu component trong design inventory map vào component nào của repo (tái dùng hay tạo mới).
   - **Tiêu chí nghiệm thu**: lấy từ AC đã xác nhận; mỗi AC có cách kiểm chứng tự động. Nếu BA-Kit đã có `/test-cases` hoặc `/playwright-gen`, liên kết tới chúng.
   - `jira:` và `risk:` trong front-matter.
   - **SRS của BA**: `srs_version:` = version trong bản chụp mới nhất (ví dụ `"Confluence v12 (SRS 1.3)"`; `lock` từ chối khi số này khác `confluence_version` của bản chụp mới nhất); "Phạm vi lần này" chỉ gồm FR/AC thuộc phần việc được giao (lấy từ readiness review), phần của người khác ghi ở "Phụ thuộc"; câu trả lời của BA cho từng câu hỏi được dẫn link comment.
   - **Hạng** (`tier:`): `L` nếu có `risk` hoặc tính năng chạm thanh toán, dữ liệu, bảo mật, API công khai, kiến trúc; còn lại `M`. Có `risk` thì công cụ luôn tính là L.
   - Ghi chú mở từ review `PASS-WITH-NOTES` và cách xử lý từng cái.
3. **Policy**: gọi subagent `sdlc-policy-reviewer`. Có vấn đề `open` → `status: needs-policy-review`; không có → để `status: draft`.
4. **Tự kiểm**: chạy `.sdlc/bin/sdlc_trace.py sources <feature>` để xem danh sách file sẽ được chốt; báo nếu thiếu nguồn quan trọng (ví dụ chưa có snapshot Jira hay design inventory mà intent có nhắc).
5. **Bàn giao**: tóm tắt số FR trong/ngoài phạm vi, số AC, risk, vấn đề policy, rồi hỏi người duyệt (tech lead / product owner) bằng hộp lựa chọn: **Chốt spec** / **Chưa**. Hỏi luôn tên ghi vào `--by` nếu chưa biết. Chọn Chốt thì Claude chạy đúng một lệnh, đứng riêng, không nối gì thêm:
   ```
   .sdlc/bin/sdlc_trace.py lock <feature> --by "<Tên>"
   ```
   Hook chuyển lệnh này thành hộp xác nhận của Claude Code (nêu hạng, kết quả review, trạng thái intent, plan được duyệt kèm); người duyệt bấm cho phép thì spec mới được chốt. Ở chế độ `bypassPermissions` hay `dontAsk`, hoặc khi hook chặn vì lệnh bị nối thêm, đưa lệnh cho người duyệt tự chạy trong terminal. Chốt xong (kit cài `--shared`): `git add intent/<feature> && git commit -m "spec-lock: <feature>"`.
   - **Hạng M:** nên chạy `/ak-plan --tdd intent/<feature>/spec.md` trước khi chốt (cổng cho phép), ghi `intent/<feature>/plan-ref.md`, để người đọc spec và plan một lần; lệnh `lock` khi đó duyệt luôn plan.
   - **Hạng L:** chốt spec trước, rồi `/ak-plan --hard`, rồi hỏi người duyệt như trên và chạy `.sdlc/bin/sdlc_trace.py approve-plan <feature> --by "<Tên>"` để hiện hộp xác nhận.

## Không được
- Không tự đặt `status: accepted` hay `locked:` trong spec; chỉ `sdlc_trace.py lock` làm việc đó. Chỉ chạy lock/unlock/approve-plan/allow-close sau khi người dùng chọn trong hộp lựa chọn, và để người bấm cho phép trong hộp xác nhận; không nối lệnh khác vào, không tự điền tên người duyệt.
- Không hạ `tier` từ L xuống M để bỏ bớt bước duyệt.
- Không chép nguyên văn SRS vào spec.
