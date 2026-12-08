---
name: sdlc-spec
description: Viết spec kỹ thuật của một tính năng để người chốt. Dùng khi gõ /sdlc-spec <feature>, hoặc cần "chốt spec" trước khi lập plan và code.
---

# /sdlc-spec — spec kỹ thuật sẵn sàng chốt

Thư mục tài liệu BA của repo này: `{docs}/` (`docs_dir` trong `.ba-kit/config`, mặc định `docs`; installer điền lúc cài, đổi `docs_dir` thì chạy lại `install.sh`).

Spec là cầu nối giữa tài liệu BA và code: nó **trỏ tới** FR/US/AC/màn hình thay vì chép lại, và thêm thiết kế kỹ thuật, dữ liệu, kiểm chứng, rollback.

- **Phase này giải quyết:** chọn cách giải quyết có căn cứ, và biết trước nó có thể sai ở đâu.
- **Câu hỏi cần trả lời:** có những cách nào thật sự khác nhau, và cách nào rẻ nhất để bỏ nếu giả định sai? Chọn cách này thì chạm vào phần nào của hệ thống? Muốn tính năng này hỏng thì phải xảy ra điều gì?
- **Đạt khi:** hạng L có ít nhất 2 phương án hoặc lý do chỉ có một; mọi interface, dữ liệu hay tập giá trị bị đổi đều có danh sách nơi đang dùng; mỗi AC và mỗi dòng "Cách có thể sai" có cách kiểm chứng.

Phương pháp lấy từ AgentKit đang cài: tìm `.claude/skills/<skill>/` rồi `~/.claude/skills/<skill>/`, đọc đúng file và mục nêu ở từng bước mỗi lần chạy. Hướng dẫn của AgentKit mâu thuẫn với skill này (phỏng vấn lại, ghi report riêng) thì skill này thắng. Không thấy AgentKit thì dùng câu hỏi dự phòng của bước đó và ghi "không có AgentKit" vào mục tương ứng của spec.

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
   - **Thiết kế kỹ thuật**: dựa trên code thật; nêu component trong design inventory map vào component nào của repo (tái dùng hay tạo mới). Interface, dữ liệu hay tập giá trị bị đổi thì liệt kê nơi đang dùng.
   - **Tiêu chí nghiệm thu**: lấy từ AC đã xác nhận; mỗi AC có cách kiểm chứng tự động. Nếu BA-Kit đã có `/test-cases` hoặc `/playwright-gen`, liên kết tới chúng.
   - **Cách có thể sai**: đọc dòng Failure Mode Analyst và Assumption Destroyer trong `ak-plan/references/red-team-personas.md`, tự áp hai góc nhìn này lên spec trong một lượt; không chạy subagent hay `/ak-plan red-team` (hạng L chạy bước đó trên plan sau khi chốt). Mỗi tình huống gắn AC hoặc FR và có cách kiểm chứng. Dự phòng: bước nào bị gián đoạn giữa chừng? Giả định nào có thể không còn đúng? Kết quả nào trông hợp lệ mà sai nhu cầu?
   - **Triển khai & rollback**: điền các dòng của template (thứ tự triển khai, tín hiệu theo dõi, điều kiện rollback, mất dữ liệu khi rollback).
   - `jira:` và `risk:` trong front-matter.
   - **SRS của BA**: `srs_version:` = version trong bản chụp mới nhất (ví dụ `"Confluence v12 (SRS 1.3)"`; `lock` từ chối khi số này khác `confluence_version` của bản chụp mới nhất); "Phạm vi lần này" chỉ gồm FR/AC thuộc phần việc được giao (lấy từ readiness review), phần của người khác ghi ở "Phụ thuộc"; câu trả lời của BA cho từng câu hỏi được dẫn link comment.
   - **Hạng** (`tier:`): `L` nếu có `risk` hoặc tính năng chạm thanh toán, dữ liệu, bảo mật, API công khai, kiến trúc; còn lại `M`. Có `risk` thì công cụ luôn tính là L.
   - Ghi chú mở từ review `PASS-WITH-NOTES` và cách xử lý từng cái.
   - Hạng M ghi gọn các mục mới; việc nhỏ, rõ ràng thì một dòng `Chỉ một phương án: <lý do>` là đủ. `lock` chỉ chặn spec hạng L thiếu phương án; nội dung do người chốt đánh giá.
3. **Policy**: gọi subagent `sdlc-policy-reviewer`. Có vấn đề `open` → `status: needs-policy-review`; không có → để `status: draft`.
4. **Tự kiểm**: chạy `.sdlc/bin/sdlc_trace.py sources <feature>` để xem danh sách file sẽ được chốt; báo nếu thiếu nguồn quan trọng (ví dụ chưa có snapshot Jira hay design inventory mà intent có nhắc). Chạy `.sdlc/bin/sdlc_trace.py refs <feature>` và sửa đường dẫn sai trong spec nháp; file sẽ tạo thì thêm `(mới)` vào dòng đó.
5. **Bàn giao**: vẽ hình nhỏ nhất cho thấy thiết kế đổi gì, để người duyệt nhìn hình dạng thay đổi trước khi chốt: cây gọi hàm từ điểm vào tới tác dụng phụ, cây component kèm state, cây file, hoặc khối `diff` trên hình đang có; Mermaid chỉ khi cây không đủ. Có skill `show-me` (`.claude/skills/show-me/SKILL.md`, rồi `~/.claude/skills/show-me/SKILL.md`) thì đọc file đó để chọn kiểu hình. Hình nằm trong tin nhắn, không ghi vào spec, không viết file HTML. Sau đó tóm tắt số FR trong/ngoài phạm vi, số AC, risk, vấn đề policy, rồi hỏi người duyệt (tech lead / product owner) bằng hộp lựa chọn: **Chốt spec** / **Chưa**. Hỏi luôn tên ghi vào `--by` nếu chưa biết. Chọn Chốt thì Claude chạy đúng một lệnh, đứng riêng, không nối gì thêm:
   ```
   .sdlc/bin/sdlc_trace.py lock <feature> --by "<Tên>"
   ```
   Hook chuyển lệnh này thành hộp xác nhận của Claude Code (nêu hạng, kết quả review, trạng thái intent, plan được duyệt kèm); người duyệt bấm cho phép thì spec mới được chốt. Ở chế độ `bypassPermissions` hay `dontAsk`, hoặc khi hook chặn vì lệnh bị nối thêm, đưa lệnh cho người duyệt tự chạy trong terminal. Chốt xong (kit cài `--shared`): `git add intent/<feature> && git commit -m "spec-lock: <feature>"`.
   - **Hạng M, đường có plan:** nên chạy `/ak-plan --tdd intent/<feature>/spec.md` trước khi chốt (cổng cho phép), ghi `intent/<feature>/plan-ref.md`, để người đọc spec và plan một lần; lệnh `lock` khi đó duyệt luôn plan.
   - **Hạng M, đường không plan:** chỉ khi spec nêu chỗ sửa và nơi đang dùng mỗi interface hay dữ liệu bị đổi, việc làm xong trong một phiên mà không phải compact, và `refs` exit 0; thiếu một điều kiện thì đi đường có plan. Sau khi chốt: `/ak-test create` với phạm vi là bảng "Tiêu chí nghiệm thu" (mỗi AC ít nhất một test, tên hoặc nội dung test ghi ID như `AC1`, test fail trước khi có code). Người đọc test rồi chạy `.sdlc/bin/sdlc_trace.py tests-lock <feature> --by "<Tên>" <file test>...` (hook hiện hộp xác nhận nêu số file và số AC). Sau đó `/sdlc-atoz <feature>`, hoặc tay `/ak-cook intent/<feature>/spec.md --fast` rồi `/ak-code-review` ở phiên mới. Đi tay thì chép `intent/_template/verification.md` thành `intent/<feature>/verification.md` khi bắt đầu, ghi mục `Quyết định và giả định` ngay lúc xảy ra, và trước khi mở PR chạy `.sdlc/bin/sdlc_trace.py verification <feature>` tới khi exit 0. `unlock` hay chốt lại spec thì xóa khóa test.
   - **Hạng L:** chốt spec trước, rồi `/ak-plan --hard`, rồi vẽ hình của plan theo cách trên (mỗi phase chạm phần nào, theo thứ tự nào), rồi hỏi người duyệt như trên và chạy `.sdlc/bin/sdlc_trace.py approve-plan <feature> --by "<Tên>"` để hiện hộp xác nhận.

## Không được
- Không tự đặt `status: accepted` hay `locked:` trong spec; chỉ `sdlc_trace.py lock` làm việc đó. Chỉ chạy lock/unlock/approve-plan/tests-lock/allow-close sau khi người dùng chọn trong hộp lựa chọn, và để người bấm cho phép trong hộp xác nhận; không nối lệnh khác vào, không tự điền tên người duyệt.
- Không hạ `tier` từ L xuống M để bỏ bớt bước duyệt.
- Không chép nguyên văn SRS vào spec.
