# Best practices: sdlc-kit và sprint-tasks

Hướng dẫn dùng sdlc-kit (cùng BA-Kit và AgentKit) cho việc hằng ngày, và skill `sprint-tasks` để chọn việc trong dự án ZT. Chi tiết tùy chọn và hook nằm trong [README](../README.md); tài liệu này nói nên làm gì, theo thứ tự nào, và tránh gì.

Diagram có nguồn Mermaid trong [`diagrams/`](diagrams/); cách vẽ lại ở cuối tài liệu.

## 1. Bức tranh chung

![Kiến trúc: người, ba kit, artifact và hệ thống bên ngoài](diagrams/01-architecture.webp)

- **BA-Kit** viết và phân tích yêu cầu (`/srs`, `/gap`, `/ac`, `/doc-drift`).
- **AgentKit** lập plan, code, test, review, ship (`/ak-plan`, `/ak-cook`, `/ak-test`, `/ak-code-review`, `/ak-ship`, `ak-atoz`).
- **sdlc-kit** nối hai kit bằng artifact trong repo (`intent/`, `{docs}/<f>/`, trong đó `{docs}` là `docs_dir` của `.ba-kit/config`, mặc định `docs`), cổng hook và các bước người duyệt. Các việc chỉ người quyết: `sdlc_trace.py lock`, `approve-plan`, `allow-close`, `tests-lock` (và `unlock`). Claude chạy chúng chỉ khi người chọn đồng ý; hook hiện hộp xác nhận để người bấm cho phép, và chặn khi chế độ quyền không hiện được hộp thoại hoặc lệnh bị nối thêm.

Nguyên tắc xuyên suốt: Claude chuẩn bị, người chốt. Mọi thứ đi ra ngoài (comment Jira, transition, GitHub issue, push) đều qua người duyệt.

### Từng giai đoạn: vấn đề, tiêu chuẩn đạt, phương pháp mượn

Mỗi skill mở đầu bằng vấn đề nó giải quyết và điều kiện đạt. Phương pháp suy nghĩ lấy từ AgentKit đang cài, không chép vào kit; `doctor.sh` cảnh báo khi file được mượn thiếu, và skill dùng câu hỏi dự phòng thay thế.

| Giai đoạn | Vấn đề | Đạt khi | Phương pháp AgentKit |
|---|---|---|---|
| Plan (`/sdlc-intent`) | Đang giải quyết vấn đề nào, cho ai, thế nào là thành công | Mỗi nhận định có nguồn hoặc ghi là giả định; giải pháp đặt sẵn tách khỏi nhu cầu; kết quả mong muốn kiểm chứng được | — |
| Phân tích (`/sdlc-srs-review`) | SRS đã đủ rõ và đúng để chốt spec chưa | Có `Verdict:`; người đã xác nhận "Hiểu phạm vi"; câu hỏi về hệ thống có bằng chứng | — |
| Design (`/sdlc-spec`) | Chọn cách làm có căn cứ và biết trước nó có thể sai ở đâu | Hạng L có ít nhất 2 phương án hoặc lý do chỉ có một; interface hay dữ liệu bị đổi có danh sách nơi đang dùng; mỗi AC và mỗi dòng "Cách có thể sai" có cách kiểm chứng | Failure Mode Analyst và Assumption Destroyer trong `ak-plan/references/red-team-personas.md` |
| Build và test (`/sdlc-atoz`) | Biến spec đã chốt thành code đã kiểm chứng tới PR | `checks` và `verification <feature>` exit 0; mỗi AC có bằng chứng | luật chạy tự động của `ak-atoz`, `/ak-test`, `/ak-code-review` |
| Deploy (`/sdlc-release`) | Đưa thay đổi vào hệ thống đang chạy | `releases/<version>.md` nêu thứ tự triển khai, tín hiệu theo dõi, điều kiện rollback và bước không rút lại được | `ak plan archive` cho plan đã xong |
| Maintain (`sdlc-diagnoser`) | Tìm nguyên nhân sự cố và tầng sai (implementation, design, requirement) | Mỗi giả thuyết có bằng chứng và cách xác nhận; tầng nguyên nhân có căn cứ trích từ code, spec, SRS hoặc ticket | Phase 1–3 của `ak-debug/references/systematic-debugging.md` |

## 2. Cài đặt

| Nên | Tránh |
|---|---|
| Cài BA-Kit và AgentKit trước, sdlc-kit sau cùng để hook gộp đúng | Cài sdlc-kit rồi mới cài kit khác (hook bị ghi đè) |
| Chạy `install.sh --dry-run` trước, rồi `install.sh` | Sửa tay `.claude/hooks/`, `.sdlc/` (hook chặn Claude; người sửa thì mất bảo vệ) |
| Repo công ty hoặc chưa muốn đẩy spec lên git: `--local`. Đặt mặc định cho mọi repo trong `~/.config/sdlc-kit/config.json` (`{"default_mode": "local"}`) | Dùng `git add -f` cho file kit ở chế độ local (hook chặn; doctor báo lỗi) |
| Profile `company` khi BA sở hữu SRS trên Confluence; `personal` khi Claude cùng BA-Kit viết SRS | Để profile `personal` ở repo công ty: Claude sẽ được phép viết SRS thay BA |
| Chạy `doctor.sh` sau khi cài, sau khi nâng kit, và khi hook có vẻ không chạy | Dời AgentKit bằng `--agentkit-docs` khi `docs/` đã có tài liệu của repo: các file đó bị bỏ lại; dùng chung `docs/` được vì tên file hai kit không trùng |
| Repo có `docs/` là tài liệu của repo (nhất là cài `--local`): đặt tài liệu BA riêng bằng `install.sh --ba-docs requirements` (chạy `--dry-run` trước nếu repo đã có tài liệu BA, vì lệnh sẽ chuyển chúng), sau khi đã cài BA-Kit và sdlc-kit bản đọc `docs_dir` | Đặt `docs_dir` khi một trong hai kit còn bản cũ, hoặc sửa tay `docs_dir` mà không chạy lại `install.sh`: hai kit ghi vào hai nơi (`doctor.sh` cảnh báo) |

Ở chế độ local, worktree chỉ tạo qua Claude Code (`claude --worktree`, subagent `isolation: worktree`, phiên song song của app desktop). `git worktree add` không chép file kit qua `.worktreeinclude`, nên mất cổng, lock và intent.

## 3. Phân hạng và cổng

![Ba hạng S, M, L và các bước người duyệt](diagrams/02-tiers.webp)

- **Chọn hạng sớm, chọn cao khi phân vân.** Không chắc S hay M: chọn M. Không chắc M hay L: chọn L. Spec có `risk:` luôn là L, kể cả khi ghi `tier: M`.
- **Hạng S** chỉ cho việc nhỏ, không đổi hành vi đã mô tả, không chạm vùng rủi ro. Việc không gắn tính năng thì không bị cổng, nên đừng dùng hạng S để né cổng.
- **Hạng M:** cho `/ak-plan` chạy trên spec nháp, rồi người đọc spec cùng plan và chốt một lần bằng `lock`. Khi spec đã nêu chỗ sửa và nơi đang dùng, việc gọn trong một phiên và `refs` exit 0, có thể bỏ plan: người chốt spec, đọc test theo AC rồi khóa bằng `tests-lock`.
- **Hạng L:** spec cần ít nhất 2 phương án (hoặc lý do chỉ có một) thì `lock` mới nhận. Chốt spec trước, rồi `/ak-plan --hard` → red-team → validate, rồi người `approve-plan`. Sửa plan sau khi duyệt thì duyệt lại.

![Hook quyết định cho chạy hay chặn /ak-plan, /ak-cook, /sdlc-atoz](diagrams/03-gate.webp)

- **DRIFT là tín hiệu, không phải lỗi cần lách.** Nguồn đổi sau khi chốt (SRS mới, ticket sửa) thì đi `/cr` → người `unlock` → cập nhật spec → review → chốt lại.
- `--sdlc-skip-gate` chỉ người dùng được và chỉ cho `/ak-plan`, `/ak-cook`; `/sdlc-atoz` không bỏ qua được.
- File agent được ghi sau khi chốt mà không gây DRIFT: `plan-ref.md`, `issue-ref.md`. Đừng ghi số issue hay đường dẫn plan vào `intent.md`, vì file này nằm trong nguồn bị băm.

## 4. Giao trọn bằng `/sdlc-atoz`

Dùng khi spec đã chốt và muốn agent tự chạy tới PR với một lần Confirm, hoặc không hỏi lần nào khi lock có `--autopilot`.

- **Hợp đồng là spec.** Brief lấy từ spec, Done means là các AC. AC mơ hồ thì dừng và đi `/cr`; Edit ở bước Confirm chỉ đổi cách chạy, không đổi phạm vi.
- **Bảng kiểm chứng trước khi chạy.** `verification.tests` (mặc định `ak-test`) luôn chạy; `verification.app` là `auto`, `required` hoặc `off`. Hạng L coi như `required`: AC người dùng nhìn thấy cần bằng chứng từ skill `verify-<app>`.
- **Hạng L chạy đúng plan đã duyệt.** Cần đổi plan thì dừng để người duyệt lại.
- **Chế độ tự chạy: người quyết một lần lúc lock.** `sdlc_trace.py lock <f> --by "<Tên>" --autopilot` cấp mặc định `push`, `pr`, `qa-comment`, `qa-transition`; đọc hộp xác nhận trước khi cho phép, vì nó nêu từng quyền. Cấp ít hơn bằng `--autopilot=push,pr`. Hạng L chỉ thêm `plan-review` khi chấp nhận để review tự động thay mình duyệt plan. Agent vẫn dừng hỏi khi DRIFT, cần đổi phạm vi, cần quyết định sản phẩm, review plan báo `BLOCKED`, hoặc cần thao tác chưa được cấp. Merge, Done/Cancel và `unlock` luôn là của người.
- **Lỗi gặp khi chạy để lại bài học.** Agent sửa, ghi bài học và `check.sh`; bài học tự `active` chỉ khi `knowledge-verify` chứng minh check fail trước, pass sau khi sửa.
- **Song song có giới hạn.** Tối đa 2 đến 3 phiên con, mỗi phiên một tính năng đã chốt, luôn có worktree. Phân tích (BA-Kit) chạy tuần tự ở phiên cha.
- **PR qua `/ak-ship`.** PR có `Change outline` và `Merge risk` của ak-ship, cộng bảng bằng chứng của `verification.md`. Không `--merge`; dùng issue trong `issue-ref.md`, `Refs` thay `Closes`; version và `CHANGELOG.md` để `/sdlc-release` lo. Merge risk `high` là thông tin cho người merge, không chặn.
- **Xong nghĩa là có bằng chứng.** Mỗi AC có lệnh test và kết quả, hoặc artifact của `verify-<app>`; review cô lập sạch; `sdlc_trace.py check` không DRIFT; `sdlc_trace.py checks` và `sdlc_trace.py verification <f>` exit 0.

## 5. Profile company: từ ticket tới Done

![Luồng ZT: chọn việc, phân tích, chốt và build, QA và đóng](diagrams/04-company-flow.webp)

### Phân tích và hỏi BA

- Chụp SRS đúng version BA đã chốt (`/sdlc-srs-import`); bản chụp trong `{docs}/<f>/srs/ba/` chỉ thêm, không sửa. BA ra version mới thì import thêm bản mới.
- `/sdlc-srs-review` nêu lại phạm vi bằng lời thường trước và chờ bạn xác nhận. Hiểu sai phạm vi thì sửa ở đây, trước khi tốn công phân tích.
- `/sdlc-srs-review` chế độ readiness so SRS với description ticket, thiết kế và code hiện có, rồi ghi `{docs}/<f>/analysis/questions-for-ba.md`. Câu hỏi về hệ thống hiện có (code đang làm gì, ràng buộc DB, API) được tự trả lời bằng code hoặc probe chỉ đọc, ghi kèm bằng chứng trong file review; file câu hỏi chỉ giữ quyết định nghiệp vụ. Mỗi câu hỏi trích đúng mục SRS và version, nêu lý do, đưa 2 đến 3 phương án, đánh dấu câu nào chặn việc code.
- **Tag BA đúng người.** Comment đăng dạng HTML, mở đầu bằng mention. `accountId` lấy từ `ba_contact` trong `.sdlc/config.json`, rồi từ tác giả comment chốt SRS, cuối cùng mới tra theo tên và hỏi người xác nhận. Tra theo tên có thể ra nhiều người (ví dụ "Peter Huynh" ra cả "Dennis Huynh"), nên điền sẵn `ba_contact` cho mỗi repo:

  ```json
  "ba_contact": {"name": "Peter Huynh", "account_id": "<accountId>"}
  ```

- Không tự sửa story, AC hay trang Confluence của BA; đề xuất AC ghi trong file câu hỏi, gắn nhãn "đề xuất, chờ BA duyệt".

### Jira: ba mức

![Bộ chặn MCP ba mức của profile company](diagrams/05-mcp-guard.webp)

| Mức | Thao tác | Ai quyết |
|---|---|---|
| Cho qua | Đọc Jira/Confluence, comment, tạo ticket Bug/Task/Sub-task (không kèm sprint) | Nội dung comment vẫn do người duyệt trong skill; loại ticket chỉnh ở `mcp_guard.create_issue_types` |
| Hỏi người | Transition thường (`To Work`, `To Pend`, `Request-Test`), link ticket (`createJiraIssueLink`), `executeWrite` lạ | Hộp xác nhận của Claude Code |
| Chặn | Sửa/xóa ticket, tạo Story/Epic hoặc ticket thiếu `issueType`, AC, sprint, backlog, trang Confluence, `executeDestructive`, transition thiếu `transitionName` | BA/PO làm trên Jira |
| Chặn tới khi có bằng chứng | Done, Cancel | Người chạy `allow-close`, rồi hộp xác nhận |

- **Done chỉ sau khi QA xác nhận OK; Cancel chỉ khi đã chốt hủy.** Ghi bằng chứng rồi mới để Claude đề xuất transition:

  ```bash
  .sdlc/bin/sdlc_trace.py allow-close ZT-123 --to done --evidence "<link comment QA OK>" --by "Miles"
  ```

- Đọc kỹ hộp xác nhận: hook không biết ticket có phải của mình không. Chỉ duyệt transition trên ticket mình sở hữu.
- Hook chỉ bắt tool MCP. Chuyển trạng thái bằng `orca jira` hoặc `curl` qua Bash không bị hook bắt, nên đừng dùng đường đó để lách.

### GitHub issue theo ticket

![Vòng đời nhãn GitHub issue so với trạng thái Jira](diagrams/06-issue-lifecycle.webp)

- Mỗi ticket một issue trong mỗi repo có phần việc của ticket, tiêu đề `ZT-NNN: <summary>`, body chỉ có link ticket. Việc làm thêm trên ticket cũ thì comment vào issue cũ.
- `/sdlc-intake` ghi issue vào `intent/<f>/issue-ref.md`; `/sdlc-atoz` và phiên con dùng đúng issue đó.
- Mỗi lúc một nhãn: `in progress` → `in review` → `done` (PR mở, review sạch) → `shipped` (merge).
- PR ghi `Refs ZT-NNN` và `Refs #N`, không `Closes`: issue mở tới khi QA xác nhận và ticket Done.
- Chế độ local: issue và PR chỉ ghi key, slug và mã AC, không dán nội dung intent, spec hay SRS.

## 6. `sprint-tasks`: chọn việc ZT

| Phạm vi | Khi nào | JQL |
|---|---|---|
| Sprint hiện tại (mặc định) | Lên kế hoạch ngày | `project = ZT AND sprint in openSprints()` |
| Sprint theo tên | Xem lại sprint cũ, nhiều sprint | `project = ZT AND sprint in (768, 776)` (id lấy từ `listJiraBoardSprints`, board 564) |
| `backlog` | Ticket chưa gắn sprint | `project = ZT AND sprint is EMPTY AND status not in (Done, Cancelled)` |
| `mine` | Mọi ticket đang mở của mình | `project = ZT AND assignee = currentUser() AND status not in (Done, Cancelled)` |
| `keys` | Vài ticket cụ thể | `key in (ZT-1210, ZT-1231)` |

- **Lấy đủ mọi trang.** Một sprint có thể hơn 100 ticket (Sprint 5 và 6 cộng lại 741). Đi theo `nextPageToken` tới khi `hasNextPage: false`; kết quả lớn được lưu thành file, đưa thẳng đường dẫn file cho digest, không đọc vào ngữ cảnh.
- **Lấy cả lớp phụ thuộc.** Không lọc nền tảng ngay trong JQL khi cần biết ai chặn ai; digest cần ticket core và backend để suy ra phụ thuộc.
- **Lọc theo tên trạng thái, không theo `statusCategory`.** "Ready to Test" nằm trong nhóm To Do.
- **Đọc lướt ticket không thẻ.** Nhiều ticket không có thẻ nền tảng; digest liệt kê riêng, xem qua trước khi kết luận "không còn việc".
- **Đối chiếu ghi chép local.** `plans/STATUS.md` của repo và của phiên điều phối thường đi trước Jira (PR đã merge, build QA đã ra). Ghi rõ ngày của ghi chép, vì chúng có thể cũ.
- **Sync là đề xuất.** Bảng sync (đóng issue khi ticket Done, gắn lại nhãn khi QA mở lại, mở issue cho ticket vừa chọn) chỉ áp dụng dòng người đã duyệt. Comment tag người khác, ticket mới, Done, Cancel cần duyệt riêng.
- **Bắt đầu một ticket:** chọn ticket → mở issue (đã duyệt) → sang repo của nền tảng → `/sdlc-intake ZT-NNN`.

## 7. Thói quen hằng ngày

1. Sáng: `sprint-tasks` cho nền tảng của mình; chọn 1 đến 2 ticket theo thứ tự: bug PROD hoặc High, việc đã hết phụ thuộc, việc của mình đang chặn người khác.
2. Trước khi nhận việc: xem việc đang dở có chạm cùng file không. Việc gần xong và đã được approve thì merge trước, việc chưa push thì rebase sau.
3. Trong ngày: `/sdlc-flow <f>` khi không nhớ bước tiếp theo; `sdlc_trace.py status` cho toàn cảnh.
4. Sau sự cố hoặc lỗi lặp lại: `/sdlc-lesson` để ghi bài học thành bản ghi `proposed` trong `knowledge/`, kèm eval; bài học có test tái hiện thì `knowledge-verify` kích hoạt khi check fail trước, pass sau, còn lại người kích hoạt.
5. Cuối ngày: cập nhật `plans/STATUS.md`, một dòng trạng thái cho mỗi việc đang mở.

## 8. Xử lý khi bị chặn

| Thông báo | Nghĩa | Làm gì |
|---|---|---|
| `spec ... not locked` | Spec chưa chốt | Đọc spec (và plan với hạng M), người chạy `lock` |
| `changed after the spec was locked` | DRIFT | `/cr` → `unlock` → cập nhật → review → `lock` |
| `needs its own approval` | Hạng L chưa duyệt plan | Người đọc plan, chạy `approve-plan` |
| `changed after it was approved` | `/sdlc-atoz` hạng L: plan sửa sau khi duyệt | Đọc lại, `approve-plan` lần nữa |
| `/sdlc-atoz runs one feature` | Thiếu hoặc sai tên tính năng | `/sdlc-atoz <slug trong intent/>` |
| `stays blocked until a human records the evidence` | Done/Cancel chưa có bằng chứng | QA OK hoặc quyết định hủy, rồi `allow-close` |
| ``pass `transitionName` `` | Transition chỉ có id | Lấy tên từ `listJiraIssueTransitions` |
| `installed with --local` khi `git add -f` | File kit không được vào git | Muốn chia sẻ thì `install.sh --shared` |

## 9. Vẽ lại diagram

Nguồn là các file `.mmd` trong `diagrams/`. Sau khi sửa, render PNG bằng Mermaid CLI rồi chuyển sang WebP:

```bash
cd docs/diagrams
for f in *.mmd; do
  npx @mermaid-js/mermaid-cli@11.4.0 -i "$f" -o "/tmp/${f%.mmd}.png" -b white -s 2
  cwebp -q 85 -m 6 -metadata none "/tmp/${f%.mmd}.png" -o "${f%.mmd}.webp"
done
```
