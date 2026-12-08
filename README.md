# sdlc-kit 0.5.2

Bộ cài harness SDLC AI-native theo [The AI-Native SDLC Playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook) của Anthropic. Nó nối **BA-Kit** (phân tích nghiệp vụ) với **AgentKit** (lập plan và code) bằng một cổng duy nhất: **spec phải được người chốt trước khi plan và code**.

```
Jira ──/sdlc-intake──┐
Claude Design ──/sdlc-design-import──┤
                     ▼
        intent/<feature>/intent.md ──(PO duyệt)
                     ▼
  BA-Kit: /brainstorm /meet → /srs → /user-flow → /userstory → /ac (+ /erd /sequence /api-map)
                     ▼
        /sdlc-srs-review  ── Verdict: PASS | PASS-WITH-NOTES | BLOCKED ──(BLOCKED: quay lại BA-Kit)
                     ▼
        /sdlc-spec → [NGƯỜI] chốt: sdlc_trace.py lock <feature> --by "Tên" (hộp xác nhận)
                     ▼  (hook chặn /ak-plan, /ak-cook nếu chưa chốt hoặc drift)
  AgentKit: /ak-plan --tdd → /ak-plan validate → /ak-cook → /ak-test → /ak-code-review → /ak-ship
                     ▼
  CI review (REVIEW.md) → người approve → BA-Kit /jira, /doc-drift → /sdlc-release → /sdlc-lesson
```

Cách dùng hằng ngày, kèm diagram: [Best practices: sdlc-kit và sprint-tasks](docs/sdlc-kit-best-practices.md).

## Hai profile: cá nhân và công ty

Một máy dùng được cho cả hai: profile đặt theo repo (`profile` trong `.sdlc/config.json`, hoặc `install.sh --profile`), và từng tính năng có thể ghi đè bằng `srs_owner: self|ba` trong `intent.md`.

| | `personal` (mặc định) | `company` |
|---|---|---|
| Ai viết SRS | Claude + BA-Kit (`/srs`, `/userstory`, `/ac`) | BA công ty, trên Confluence, chốt version trong ticket Jira |
| SRS trong repo | `{docs}/<f>/srs/<f>-spec.md`, sửa được | Bản chụp đúng version: `{docs}/<f>/srs/ba/<ngày>-v<version>.md`, **chỉ thêm file mới, không sửa** (hook) |
| BA-Kit dùng để | Viết và phân tích | Phân tích: `/gap`, `/user-flow`, `/erd`, `/api-map`, `/test-cases`, `/doc-drift`; `/srs` chỉ để chuẩn hóa bản chụp; `/ac` chỉ để đề xuất AC gửi BA |
| Bước phân tích | `/sdlc-srs-review` chế độ review | `/sdlc-srs-review` chế độ **readiness**: chỉ phần việc được giao, đủ để code chưa, câu hỏi gửi BA (`{docs}/<f>/analysis/questions-for-ba.md`) |
| Jira / Confluence | Đọc; ghi qua BA-Kit `/jira` | Đọc + **comment** (người duyệt nội dung). Chuyển trạng thái: người xác nhận từng lần; Done/Cancel cần `allow-close` trước. Tạo ticket Bug/Task/Sub-task: cho qua; link ticket: người xác nhận. Hook chặn tạo Story/Epic, sửa ticket, sprint, sửa trang |
| Drift | Mình sửa SRS | BA ra version mới → `/sdlc-srs-import` thêm bản chụp mới → spec báo DRIFT |
| Chốt spec | Cần review PASS | Cần thêm bản chụp trong `srs/ba/`; dòng `SRS:` của review và `srs_version` trong spec phải khớp bản chụp mới nhất |

Luồng company: `/sdlc-intake SHOP-88` → `/sdlc-srs-import <slug>` → `/sdlc-design-import` → `/sdlc-srs-review` (readiness; hỏi BA nếu BLOCKED) → `/sdlc-spec` → chốt → build.

- **Tag BA khi hỏi:** comment câu hỏi đăng dạng HTML, mở đầu bằng mention BA. `accountId` lấy từ `ba_contact` trong `.sdlc/config.json`, nếu trống thì lấy người chốt SRS trong comment của ticket, cuối cùng tra theo tên và hỏi người dùng xác nhận (tra tên có thể ra nhiều người). `.sdlc/config.json` là file của người, Claude không sửa: tự điền `"ba_contact": {"name": "...", "account_id": "..."}` nếu muốn cố định.
- **GitHub issue theo ticket:** `/sdlc-intake` tìm issue `<KEY>: …` của repo, chưa có thì đề xuất tạo (người đồng ý mới tạo), ghi vào `intent/<f>/issue-ref.md` (ngoài nguồn spec lock băm, nên ghi sau khi chốt không gây DRIFT). `/sdlc-atoz` và phiên con gắn nhãn `in progress` → `in review` → `done` → `shipped`, PR ghi `Refs <KEY>`, `Refs #<số>`, không `Closes`; issue đóng khi ticket Done.

## Phân hạng: S, M, L

| Hạng | Khi nào | Cổng |
|---|---|---|
| **S** | Việc nhỏ không gắn tính năng (typo, cấu hình, refactor nhỏ) | Không cổng: `/ak-cook "<mô tả>"` → PR (đồng nghiệp approve) |
| **M** (mặc định) | Tính năng thường | Đường có plan: `/ak-plan` được chạy khi đã có spec; người đọc **spec + plan một lần** rồi `lock` (lock ghi luôn duyệt plan). Đường không plan (điều kiện ở bước 9): người `lock` spec, rồi đọc test theo AC và khóa bằng `tests-lock`. `/ak-cook` cần đã chốt |
| **L** | Có `risk` (thanh toán, dữ liệu, bảo mật, API công khai, kiến trúc) hoặc `tier: L` | `lock` cần mục "Phương án đã cân nhắc" có ít nhất 2 phương án hoặc lý do chỉ có một; `/ak-plan` cần đã chốt; `/ak-cook` cần thêm `sdlc_trace.py approve-plan <f> --by "<Tên>"` |

Spec có `risk` luôn là L, kể cả khi ghi `tier: M`.

## Bug: `/sdlc-bug <KEY>`

Đọc ticket, tìm điều khoản SRS/spec mô tả hành vi đúng, rồi chia làn: **hotfix** (production đang lỗi: `hotfix/*` từ tag production, sửa tối thiểu, release manager duyệt, sau đó `/sdlc-lesson`) · **làm rõ trước** (SRS mơ hồ: soạn comment cho BA, người duyệt rồi đăng) · **đúng thiết kế** (không sửa, trả lời kèm điều khoản) · **hạng L** (đi như tính năng) · **hạng S** (`fix/<KEY>`, test tái hiện fail → commit → sửa → PR). Mọi làn có sửa code: test tái hiện commit trước, hook khóa test.

## Ai lo phần nào

| Giai đoạn | BA-Kit | sdlc-kit | AgentKit |
|---|---|---|---|
| Plan | `/prd`, `/discover` | `/sdlc-intake` (đọc, lọc Jira), `/sdlc-intent` | — |
| Clarify | `/brainstorm`, `/meet` | — | `/ak-brainstorm` (hướng kỹ thuật) |
| Design | `/user-flow`, wireframe, `/figma` | `/sdlc-design-import` (Claude Design) | — |
| Specify | `/srs`, `/userstory`, `/ac`, sơ đồ | — | — |
| Analyze | `/gap` | `/sdlc-srs-review` + subagent `sdlc-srs-analyst` | — |
| Lock | `/cr` khi đổi yêu cầu | `/sdlc-spec`, `sdlc_trace.py lock/unlock/check/refs`, cổng hook | mục "Cách có thể sai" của spec áp Failure Mode Analyst và Assumption Destroyer từ `ak-plan/references/red-team-personas.md` |
| Build | — | hook: bảo vệ đường dẫn, chặn secret, lint; `/sdlc-atoz` (giao trọn tính năng đã chốt) | `/ak-plan`, `/ak-cook`, luật chạy tự động của `ak-atoz` |
| Test | `/test-cases`, `/playwright-gen`, `/doc-drift` | khóa test khi fix bug, `tests-lock` (hạng M không plan), `intent/<f>/verification.md` + `sdlc_trace.py verification`, `evals/` | `/ak-test` |
| Deploy | `/jira` (ghi ngược) | `REVIEW.md` + CI review, chặn lệnh production, `/sdlc-release` (kèm dọn plan đã xong) | `/ak-code-review`, `/ak-ship`, `ak plan archive` |
| Maintain | — | `ops/bands.yaml`, `sdlc-diagnoser`, `/sdlc-lesson` | `sdlc-diagnoser` theo Phase 1–3 của `ak-debug/references/systematic-debugging.md` |
| Điều phối | `/dashboard` | `/sdlc-flow` | `/ak-agentkit` |

Tên lệnh không trùng nhau: BA-Kit không có tiền tố (`/srs`), AgentKit là `/ak-*`, sdlc-kit là `/sdlc-*` và `policy-*`.

## Cài đặt

```bash
cd /path/to/your-repo
git checkout -b chore/sdlc-kit

# 1. BA-Kit: chép .claude/ và _templates/ của BA-Kit vào repo theo hướng dẫn của BA-Kit
# 2. AgentKit (scope project)
ak kit init
# 3. sdlc-kit — cài SAU hai kit trên để gộp hook đúng
/path/to/sdlc-kit/install.sh --dry-run
/path/to/sdlc-kit/install.sh --agentkit-docs docs/_engineering

git add -A && git commit -m "chore: install sdlc-kit 0.2.0"
```

Mở Claude Code trong repo, chạy `/mcp` để đăng nhập Atlassian (OAuth).

BA-Kit và AgentKit có thể cài ở scope project (`<repo>/.claude/skills`) hoặc scope user (`~/.claude/skills`); installer và `doctor.sh` nhận cả hai, ưu tiên scope project. BA-Kit được nhận cả tên không tiền tố (`srs`) lẫn tên có tiền tố `ba-` (`ba-srs`), và phần "Bước tiếp theo" in đúng tên lệnh đang cài. Bản ở scope user chỉ có trên máy bạn: đồng nghiệp, CI và cloud thread không có các lệnh đó, nên với repo dùng chung nhóm vẫn nên cài vào repo. sdlc-kit thì luôn cài vào repo (hook, spec-lock, cấu hình và CI thuộc từng repo).

| Tùy chọn | Ý nghĩa |
|---|---|
| `--agentkit-docs DIR` | đặt `paths.docs` của AgentKit sang thư mục khác (ví dụ `docs/_engineering`) để tách khỏi `docs/` của BA-Kit; chỉ nên dùng khi `docs/` còn trống, vì tài liệu AgentKit đang có ở `docs/` sẽ bị bỏ lại. `ak` không cho đặt khóa này bằng lệnh (từ 3.4) thì installer in đoạn YAML để thêm vào `.agentkit/config.yaml` |
| `--ba-docs DIR` | đặt thư mục tài liệu BA của repo (ghi `docs_dir=DIR` vào `.ba-kit/config`; mặc định `docs`), ví dụ `requirements` để `docs/` còn lại là tài liệu của repo; khi cài `--local` chỉ thư mục này bị ẩn khỏi git. Installer điền thư mục này vào skill, template và (khi cài `--local`) khối CLAUDE.md lúc cài, nên đổi `docs_dir` sau đó thì chạy lại `install.sh` (`doctor.sh` cảnh báo khi lệch). Nếu thư mục cũ đã có tài liệu BA thì chuyển chúng sang (xem mục lưu ý `docs/`). Cần BA-Kit bản đọc `docs_dir`, nếu không skill BA-Kit vẫn ghi vào `docs/` (`doctor.sh` cảnh báo) |
| `--jira auto\|yes\|no` | thêm Atlassian MCP vào `.mcp.json` (auto: khi thấy BA-Kit; bỏ qua nếu đã có) |
| `--jira-url URL` | mặc định `https://mcp.atlassian.com/v1/mcp/authv2`; Atlassian có hướng dẫn mới dùng `https://mcp.atlassian.com/v2/mcp`, chọn theo tài liệu hiện hành của Atlassian |
| `--profile personal\|company` | đặt profile của repo; `company` tự thêm Atlassian MCP |
| `--local` | file của kit chỉ nằm trên máy này, không vào git (xem mục dưới); lần cài sau giữ chế độ này |
| `--shared` | chuyển về chế độ mặc định: file của kit được commit để dùng chung |
| `--agentkit auto\|yes\|no`, `--no-ci`, `--force`, `--target DIR`, `--dry-run` | như bản 0.1 |

### Chế độ local: chỉ giữ trên máy
Dùng `install.sh --local` khi chưa muốn đưa intent, spec, SRS và cấu hình của kit lên GitHub (công ty hay cá nhân).
- Ghi một khối `# sdlc-kit` vào `.git/info/exclude` (không bao giờ được push) gồm `intent/`, `design/`, thư mục tài liệu BA (`docs/`, hoặc `docs_dir` trong `.ba-kit/config` cùng `.ba-kit/`), `plans/`, `.sdlc/`, các file kit cài, `CLAUDE.local.md`, `.claude/settings.local.json`, và `.mcp.json`, `.agentkit/` nếu chúng chưa nằm trong git. File đã nằm trong git (ví dụ `docs/` có sẵn của repo) không bị ảnh hưởng.
- Không sửa file đã được git theo dõi: hook vào `.claude/settings.local.json`, luật vào `CLAUDE.local.md`; `.mcp.json` đã commit thì chỉ in lệnh `claude mcp add --transport http atlassian --scope local <url>`; `.agentkit/` đã commit thì bỏ qua prefs AgentKit (AgentKit không có scope local).
- Không cài `.github/workflows`, không sửa `.gitignore`. Hook chặn Claude chạy `git add -f`/`--force`.
- `doctor.sh` báo lỗi nếu file của kit đã bị commit hoặc stage.
- Worktree và sub-session: installer ghi khối `# sdlc-kit` vào `.worktreeinclude` (cũng nằm trong exclude; dòng bạn tự thêm được giữ) để Claude Code chép `intent/`, thư mục tài liệu BA, `plans/`, `.sdlc/`, hook, skill, `CLAUDE.local.md` và `.claude/settings.local.json` sang worktree mới. Áp dụng cho `claude --worktree`, subagent `isolation: worktree` và phiên song song của app desktop; không áp dụng cho `git worktree add` gõ tay, và bị bỏ qua khi có hook `WorktreeCreate` (`doctor.sh` cảnh báo). Nếu `.worktreeinclude` đã nằm trong git thì installer không sửa và cảnh báo.
- Bản chép là ảnh chụp lúc tạo worktree: chốt spec trước khi tạo worktree. File sinh ra trong worktree (plan, báo cáo, `plan-ref.md`) không tự về checkout chính; chép tay nếu cần giữ.
- Lịch sử chốt (`lock-log.md`) chỉ nằm trên đĩa.
- Khi cần đưa lên git: `install.sh --shared`, rồi commit như bình thường.

**Mặc định cho mọi repo trên máy**: tạo `~/.config/sdlc-kit/config.json` (hoặc `$XDG_CONFIG_HOME/sdlc-kit/config.json`) với `{"default_mode": "local"}`. Thứ tự ưu tiên: cờ `--local`/`--shared` → chế độ đã lưu trong `.sdlc/manifest.json` của repo → `default_mode` → `shared`. Khi một repo đang cài shared mà `default_mode` là local, `doctor.sh` cảnh báo kèm remote mà file kit và CI sẽ được push lên.

Cài lại hoặc nâng cấp: chạy lại `install.sh` (idempotent; file kit bạn đã sửa tay được giữ; khóa cấu hình mới được bổ sung vào `.sdlc/config.json`, giá trị cũ giữ nguyên). Kiểm tra: `doctor.sh`; nên chạy sau mỗi lần cập nhật BA-Kit hoặc AgentKit. `doctor.sh` cảnh báo khi file AgentKit mà sdlc-kit mượn phương pháp bị thiếu hoặc mất mục (`ak-plan/references/red-team-personas.md`, `ak-debug/references/systematic-debugging.md`); khi đó skill liên quan dùng câu hỏi dự phòng. Gỡ: `uninstall.sh` (giữ intent/, thư mục tài liệu BA, design/, lock và cấu hình của bạn).

**Nâng cấp lên 0.5.0.** Template intent, spec hay skill bạn đã sửa tay được giữ bản cũ (installer in "bỏ qua … (bạn đã sửa tay; dùng --force để ghi đè)"). Gộp tay hai tiêu đề mới của spec (`## Phương án đã cân nhắc`, `## Cách có thể sai`) từ `intent/_template/spec.md` của kit, hoặc chạy `install.sh --force` để lấy bản mới. Spec hạng L đã chốt không bị ảnh hưởng tới lần chốt lại. Thay đổi hợp đồng:
- `lock` hạng L có thêm điều kiện phương án (mục trên).
- Lệnh mới của `sdlc_trace.py`: `tests-lock` (chỉ người chạy, có hộp xác nhận), `tests-verify`, `verification` và `refs` (chỉ đọc).
- Template mới `intent/_template/verification.md`.
- `lock` và `unlock` xóa thêm `intent/<f>/tests-lock.json`; hook chặn sửa file test đã khóa trên mọi nhánh (`SDLC_ALLOW_TEST_EDIT=1` để người bỏ qua).
- `status --json` không đổi, nên sdlc-pilot không cần cập nhật.

## Một tính năng từ đầu đến cuối

Mỗi tính năng có **một slug** dùng chung: `intent/<feature>/`, `{docs}/<feature>/` (BA-Kit), `design/<feature>/`. `{docs}` là thư mục tài liệu BA: `docs_dir` trong `.ba-kit/config` của repo, mặc định `docs` (xem mục lưu ý `docs/`).

1. **Jira** — `/sdlc-intake "project = SHOP AND sprint in openSprints() AND statusCategory != Done"`
   Đọc ticket qua Atlassian MCP (không ghi), loại ticket xong/trùng/đã xử lý, phân loại *sẵn sàng / cần làm rõ / ngoài phạm vi*, gom theo epic thành tính năng, ghi báo cáo `{docs}/_intake/…`. Với tính năng bạn chọn: `{docs}/<feature>/jira/snapshot.md` và `intent/<feature>/intent.md` (`source: [SHOP-12, SHOP-15]`; link Claude Design của ticket vào `design: [...]`).
2. **Product owner** chốt intent: `/sdlc-intent` hỏi bằng hộp lựa chọn (Chốt / Sửa tiếp), chọn Chốt thì Claude đổi sang `status: accepted` và ghi `accepted_by:` là người chọn.
3. **Làm rõ** — BA-Kit `/brainstorm`, `/meet` cho các câu hỏi mở.
4. **Claude Design** — làm khi `design:` trong intent có link. Trong Claude Design: Export → *Handoff to Claude Code* → Copy command (hoặc tải ZIP). Trong Claude Code: `/sdlc-design-import <feature>` rồi dán lệnh/đường dẫn. Bundle vào `design/<feature>/handoff/`, inventory (màn hình, trạng thái, trường, nội dung chữ, component, token) vào `{docs}/<feature>/design/design-inventory.md`. **Không code ở bước này.**
5. **SRS** — BA-Kit `/srs <feature>` (đầu vào: intent, snapshot, inventory) → `/user-flow` → `/userstory` → `/ac`; thêm `/erd`, `/sequence`, `/api-map` khi cần.
6. **Phân tích SRS** — `/sdlc-srs-review <feature>`: nêu lại phạm vi bằng lời thường và chờ người dùng xác nhận, chạy `/gap` của BA-Kit, gọi subagent độc lập, kiểm tra đầy đủ / nhất quán / thiết kế / mơ hồ / kiểm chứng / luồng lỗi / dữ liệu / NFR / policy, tự trả lời câu hỏi về hệ thống hiện có bằng code hoặc probe chỉ đọc (kèm bằng chứng) và chỉ giữ câu hỏi nghiệp vụ cho BA, lập ma trận *Jira → FR → US/AC → màn hình → test*, ghi `{docs}/<feature>/srs/<feature>-srs-review.md` với `Verdict:`. BLOCKED thì sửa bằng lệnh BA-Kit được gợi ý rồi chạy lại.
7. **Spec** — `/sdlc-spec <feature>`: spec kỹ thuật trỏ tới FR/US/AC/SCR (không chép SRS), thêm thiết kế kỹ thuật, dữ liệu/API, kiểm chứng, rollback; kiểm policy. Hạng L điền "Phương án đã cân nhắc" (mỗi phương án có giả định nó dựa vào và điều kiện làm nó hỏng). Mục "Cách có thể sai" ghi tình huống hỏng khi chạy và giả định sai, mỗi tình huống gắn AC hoặc FR và có cách kiểm chứng. `.sdlc/bin/sdlc_trace.py refs <feature>` đối chiếu đường dẫn trong "Thiết kế kỹ thuật" với repo (file sẽ tạo ghi `(mới)`).
8. **Chốt** — `/sdlc-spec` vẽ hình nhỏ nhất của thiết kế (cây gọi hàm, cây component, cây file hay khối `diff`; đọc skill `show-me` của HumanLayer khi có cài) rồi hỏi tech lead/PO bằng hộp lựa chọn; hạng L vẽ thêm hình của plan trước `approve-plan`; chọn Chốt thì Claude chạy `.sdlc/bin/sdlc_trace.py lock <feature> --by "Lan (Tech Lead)"` và Claude Code hiện hộp xác nhận (hạng, kết quả review, trạng thái intent, plan duyệt kèm). Người bấm cho phép thì spec mới được chốt. Tự chạy trong terminal cũng được:
   ```bash
   .sdlc/bin/sdlc_trace.py lock <feature> --by "Lan (Tech Lead)"
   git add intent/<feature> && git commit -m "spec-lock: <feature>"
   ```
   Lệnh này kiểm tra intent `accepted`, review `PASS`/`PASS-WITH-NOTES`, không còn `needs-policy-review`, và với hạng L có ít nhất 2 phương án hoặc lý do chỉ có một; đặt spec `accepted`; ghi `spec.lock.json` chứa sha256 của mọi nguồn (intent, spec, SRS, story, Jira snapshot, design bundle, inventory) và nhật ký `lock-log.md`.
9. **Build** — `/ak-plan --tdd intent/<feature>/spec.md` (risk cao: `--hard` → `/ak-plan red-team` → `/ak-plan validate`), ghi đường dẫn plan vào `intent/<feature>/plan-ref.md`, duyệt plan, rồi `claude --worktree <feature>` → `/ak-cook <plan.md> --tdd` → `/ak-test` → `/ak-code-review --pending` → `/ak-ship`.
   Hạng M có thêm đường không plan, chỉ khi đủ ba điều kiện: spec nêu chỗ sửa và nơi đang dùng mỗi interface hay dữ liệu bị đổi, việc làm xong trong một phiên mà không phải compact, và `refs` exit 0. Thiếu một điều kiện thì đi đường có plan ở trên. Đường không plan: `/ak-test create` theo bảng "Tiêu chí nghiệm thu" (mỗi AC ít nhất một test ghi ID như `AC1`, test fail trước khi có code) → người đọc test rồi chạy `.sdlc/bin/sdlc_trace.py tests-lock <feature> --by "<Tên>" <file test>...` (hộp xác nhận nêu số file và số AC; hook chặn sửa các file này trên mọi nhánh) → `/sdlc-atoz <feature>` hoặc `/ak-cook intent/<feature>/spec.md --fast` → ghi `intent/<feature>/verification.md` theo mẫu và chạy `.sdlc/bin/sdlc_trace.py verification <feature>` tới khi exit 0 → `/ak-code-review` ở phiên mới.
10. **Sau merge** — BA-Kit `/doc-drift <feature>` (code khớp tài liệu không), `/jira` cập nhật story; `/sdlc-release` khi phát hành. `/sdlc-release` cũng dọn plan của tính năng đã phát hành: lưu trữ bằng `ak plan archive` và liệt kê plan đề xuất xóa để người tự `git rm`. Sau khi ship, code là nguồn sự thật cho cách làm; AC và "Phương án đã cân nhắc" của spec vẫn là nguồn cho hành vi đúng và lý do chọn.

Không nhớ đang ở đâu: `/sdlc-flow <feature>`. Toàn cảnh: `.sdlc/bin/sdlc_trace.py status` (thêm `--json` cho script).

### Giao trọn bằng `/sdlc-atoz <feature>`
Thay bước 9 bằng một lệnh khi muốn agent tự chạy tới PR: brief lấy từ spec đã chốt (Done means là các AC, không phỏng vấn lại), một lần Confirm cách chạy và bảng kiểm chứng (không hỏi khi lock có `--autopilot`, xem mục dưới), rồi thực thi theo luật chạy tự động của AgentKit `ak-atoz` đang cài (skill đọc bản cài mỗi lần chạy, không chép; `doctor.sh` cảnh báo khi thiếu). Hạng M cần spec đã chốt; hạng L cần thêm plan đã duyệt và chạy đúng plan đó. Trước khi báo xong, `.sdlc/bin/sdlc_trace.py checks` và `.sdlc/bin/sdlc_trace.py verification <feature>` phải exit 0; bảng bằng chứng theo AC trong `intent/<feature>/verification.md` đi vào mô tả PR. PR mở qua `/ak-ship` (không `--merge`), nên có thêm `Change outline` và `Merge risk`; sdlc-atoz dặn nó dùng đúng issue trong `issue-ref.md`, ghi `Refs` thay `Closes` (profile company), không bump version hay sửa `CHANGELOG.md` (việc của `/sdlc-release`), bỏ review lặp khi review cô lập đã xem đúng diff, và với `mode: local` không dán nội dung intent, spec hay SRS. Kiểm chứng theo `verification` trong `.sdlc/config.json`: `tests` (mặc định `ak-test`, luôn chạy) và `app` = `auto` (dùng skill `verify-<app>` của repo khi có), `required` hoặc `off`; hạng L coi như `required`.

### Chế độ tự chạy: `lock --autopilot`
Người quyết một lần lúc chốt spec; sau đó `/sdlc-atoz` chạy tới PR không hỏi lại.
```bash
.sdlc/bin/sdlc_trace.py lock <feature> --by "Lan (Tech Lead)" --autopilot
```
- **Quyền:** `--autopilot` cấp `autopilot.default_grants` trong `.sdlc/config.json` (mặc định `push`, `pr`, `qa-comment`, `qa-transition`). Chọn ít hơn hoặc thêm: `--autopilot=push,pr` hay `--autopilot=push,pr,qa-comment,qa-transition,plan-review`. Hộp xác nhận của lock nêu từng quyền bằng lời; quyền ghi vào khối `autopilot` của `spec.lock.json` (`grants`, `tickets` lấy từ `source:` của intent, `by`, `at`) và một dòng trong `lock-log.md`.
  - `push`: push nhánh của tính năng, không bao giờ main.
  - `pr`: mở PR (`Refs`, không `Closes`).
  - `qa-comment`: sau merge, comment cho QA theo `autopilot.qa_comment_template`; nội dung ngoài mẫu vẫn cần người duyệt.
  - `qa-transition`: chuyển ticket của tính năng sang trạng thái khớp regex `autopilot.qa_transition` (mặc định khớp trọn tên: Ready for Test/QA, Waiting for Test/QA, Request-Test, To Test; đặt lại theo tên thật của dự án); hook cho qua không hỏi. Ticket khác, transition khác hay lock đang DRIFT vẫn hỏi; Done/Cancel vẫn cần `allow-close`.
  - `plan-review` (hạng L): `/sdlc-atoz` chạy `/ak-plan red-team` và reviewer theo `risk:`, rồi `.sdlc/bin/sdlc_trace.py plan-review <feature> --report <file>` ghi `intent/<feature>/plan-review.json` (sha256 của plan và của lock, kết luận, đường dẫn report). Chỉ lệnh này ghi file đó (hook chặn Edit, Write và lệnh shell); `lock` và `unlock` xóa nó, nên chốt lại sau CR thì phải review lại. Cổng mở khi kết luận `PASS`/`PASS-WITH-NOTES`, report còn đó, và plan lẫn lock chưa đổi sau review; report `BLOCKED` thì agent dừng hỏi. Hạng M bỏ quyền này vì lock đã duyệt plan.
- **Agent dừng hỏi người khi:** DRIFT; AC không đạt được nếu không đổi phạm vi; cần quyết định sản phẩm; review plan hạng L báo `BLOCKED`; thao tác phá hủy hay ghi ra ngoài chưa được cấp; bị chặn.
- **Lỗi gặp khi chạy:** sửa trong phạm vi spec, rồi `/sdlc-lesson` ghi bài học và `check.sh`; bài học tự `active` khi `knowledge-verify` chứng minh check fail trước và pass sau khi sửa (mục Bài học). Trước khi báo xong: `checks` exit 0; `autopilot.dogfood: true` (mặc định) thì chạy `/ak-dogfood` chỉ để đề xuất, không áp dụng.
- **Người vẫn giữ:** chốt intent, lock, đồng nghiệp approve và merge PR, `allow-close` (Done/Cancel), `unlock`.
- **Tắt:** chốt lại không kèm `--autopilot` (unlock rồi lock) xóa khối quyền; lock không có `--autopilot` chạy như trước.

### Khi yêu cầu hoặc thiết kế thay đổi sau khi chốt
`sdlc_trace.py check` (và cổng hook) báo **DRIFT** kèm danh sách file đổi. Quy trình: BA-Kit `/cr` (phân tích ảnh hưởng) → người chạy `sdlc_trace.py unlock <feature> --by "…" --reason "CR-12 …"` → cập nhật SRS/spec → `/sdlc-srs-review` → chốt lại. Mọi lần chốt/mở đều nằm trong `lock-log.md` và git.

## Bài học: `knowledge/`
`/sdlc-lesson` ghi mỗi bài học thành một bản ghi trong `knowledge/<yyyy-mm-dd>-<slug>.md` theo mẫu `knowledge/_template.md`: `id` (`K-<ULID>`, lấy bằng `.sdlc/bin/sdlc_trace.py knowledge-id`), `kind`, `scope`, `stage`, `search_context`, `status`, `enforced_by`, `check_type`, `check_ref`, `verified_before`, `verified_after`, `verified_at`, `source_ref`, `supersedes`, `created_at`, `updated_at`, và các mục `problem`, `correction`, `reason`, `example_before`, `example_after`, `evidence_note`. Bản ghi mới luôn là `status: proposed`. Bài học có eval thì `check_ref` trỏ tới `evals/tasks/<id>/`.

Bài học thành `active` theo một trong hai cách:
- **Có bằng chứng:** bài học `check_type: deterministic` có `check_ref` trỏ tới `evals/tasks/<slug>/check.sh`, chạy thẳng trên code (không gọi `claude`). Claude chạy `.sdlc/bin/sdlc_trace.py knowledge-verify <id> --before <commit test tái hiện> --after <commit sửa>`; lệnh chạy `check.sh` của cây hiện tại trong hai worktree tạm (xóa sau khi chạy), và chỉ khi check fail ở `before`, pass ở `after` mới ghi `status: active`, `verified_*` và một dòng `evidence_note`. Pass cả hai, fail cả hai hay quá `autopilot.check_timeout_sec` (mặc định 600 giây; khi quá giờ, cả nhóm tiến trình của check bị dừng) thì bản ghi giữ nguyên. `check.sh` không được đọc file của kit (`intent/`, `.sdlc/`), vì worktree tạm của repo cài `--local` không có chúng.
- **Người kích hoạt:** qua sdlc-pilot, hoặc sửa tay. Hook chặn Claude tự đặt `status: active`, sửa `verified_*` hay lặp khóa `status` trong front matter (Edit, Write), và chặn lệnh shell không chỉ đọc mà ghi vào `knowledge/` kèm `active`/`verified_`, chép file từ ngoài vào `knowledge/`, chuyển hướng vào đó, hay `git`, `tee`, `dd` trên bản ghi. Đây vẫn là luật đọc chữ trong lệnh, không phải sandbox.

`.sdlc/bin/sdlc_trace.py checks [--json]` chạy `check.sh` của mọi bài học `active` deterministic trên code hiện tại, exit 1 khi có check fail. `doctor.sh` đếm bài học `proposed`, `active` có bằng chứng và `active` do người kích hoạt.

`LESSONS.md` không còn được ghi thêm. Repo có mục cũ: chạy một lần trong terminal (hook chặn Claude chạy lệnh này)
```bash
.sdlc/bin/sdlc_trace.py lessons-import
```
Lệnh chép mỗi mục thành một bản ghi `proposed`, bỏ qua mục đã nhập, không sửa `LESSONS.md`.

## Chạy bằng sdlc-pilot
sdlc-pilot (control plane chạy trên máy, repo riêng) chạy các skill này bằng `claude -p` và đọc trạng thái qua sdlc-kit thay vì tự đọc file:
- `.sdlc/bin/sdlc_trace.py status --json`: mỗi tính năng có `tier`, `srs_owner`, `intent` (`status`, `accepted_by`), `srs_review` (`verdict`, `path`), `spec`, `lock` (`state`, `sha256` của `spec.lock.json`, `locked_by`, `locked_at`, `changed`, `added`, `removed`), `lock.autopilot` (`grants`, `tickets`, `by`, `at`, hoặc `null` khi lock không có `--autopilot`), `plan` (`plan_ref`, `plan_approved`), `source` (key Jira), `design` (`links` trong `design:` của intent, `handoff` là đã có `design/<feature>/handoff/`, `inventory` là đường dẫn design inventory hoặc `null`), `docs_dir`, `sources`.
- `.sdlc/bin/sdlc_trace.py check --json [<feature>]`: trạng thái khóa từng tính năng, exit code như bản chữ. Lỗi cấu hình (`docs_dir` hỏng) in `{"error": ...}` và exit 2.
- Skill không cần chế độ riêng: pilot truyền `--json-schema` (`status: done | needs_decision`, `question`, `options`, `recommended`, `kind`, `summary`) và một câu dặn headless qua `--append-system-prompt`; chỗ nào skill định hỏi người thì kết thúc lượt bằng `needs_decision`. Chốt spec và duyệt plan vẫn là việc của người (hạng L: hoặc review plan tự động khi lock cấp `plan-review`). Kích hoạt bài học là việc của người, hoặc của `knowledge-verify` khi có bằng chứng fail trước, pass sau: pilot đọc thêm `verified_*` của bản ghi để phân biệt.

## Chạy song song bằng sub-session

Phù hợp với phiên con trong app desktop (mỗi phiên con bật **Worktree**), `claude --worktree <tên>`, và subagent `isolation: worktree`.

```
Phiên cha (thư mục chính, nhánh feat/<f> đã commit spec-lock)
 ├─ /sdlc-flow status, /sdlc-intake, cập nhật {docs}/_shared/
 ├─ Phiên con A  [worktree] → /ak-plan → (duyệt) → /ak-cook → /ak-test → /ak-ship → báo PR
 └─ Phiên con B  [worktree] → tính năng khác đã chốt → … → báo PR
```

- **Hook đúng trong worktree.** Claude Code giữ `${CLAUDE_PROJECT_DIR}` ở thư mục chính và truyền worktree qua trường `cwd`; từ 0.2.1 hook đọc `cwd`, nên khóa spec, đường dẫn bảo vệ, khóa test và cổng `/ak-*` áp dụng cho file của chính worktree (kể cả khi phiên chính sửa file trong `.claude/worktrees/…`).
- **Lock đi theo nhánh.** sdlc-kit đặt `worktree.baseRef: "head"` (chỉ khi bạn chưa đặt) để worktree mới mang theo commit spec-lock. Nếu worktree tạo từ `main` chưa có lock, cổng chặn `/ak-plan`: an toàn, chỉ cần commit lock rồi mở lại.
- **Khóa test khi fix bug** tính từ lúc tạo nhánh `fix/*` (theo reflog), nên nhánh fix tách từ nhánh tính năng vẫn được viết test tái hiện trước.
- **Phân tích chạy tuần tự** (hoặc mỗi tính năng một worktree) vì BA-Kit ghi file chung trong `{docs}/_shared/`.
- **Cloud thread của Projects không nạp** `.claude/settings.json`, skills hay `.mcp.json` của repo: không có hook và cổng. Chỉ dùng cloud thread cho việc đọc/phân tích; build chạy ở phiên local hoặc SSH. Lớp bảo vệ còn lại ở cloud là branch protection, CI review và environment approval.
- Nhớ commit `.claude/` (settings, hooks, skills của cả ba kit) để mọi worktree đều có.

## Cổng và hook

| Hook | Làm gì |
|---|---|
| `UserPromptSubmit` → `prompt` | Bạn gõ `/ak-plan` hoặc `/ak-cook` trỏ tới một tính năng (`intent/<f>/…`, `{docs}/<f>/…`, hoặc plan trong `plan-ref.md`) mà spec chưa chốt hoặc đang drift → lệnh không chạy, hiện lý do. Việc nhỏ không gắn tính năng (`/ak-cook "sửa typo"`) vẫn chạy. Cố ý bỏ qua: thêm `--sdlc-skip-gate`. `/sdlc-atoz` luôn bị cổng (kể cả khi `gated_commands` không liệt kê), phải gắn tính năng, không bỏ qua được bằng `--sdlc-skip-gate`, và hạng L bị chặn khi plan sửa sau `approve-plan`. Hạng L có quyền `plan-review` trong lock: cổng mở bằng `intent/<f>/plan-review.json` khớp sha256 của plan hiện tại, thay cho `approve-plan`. |
| `PreToolUse: Skill` → `pre-skill` | Cùng cổng khi chính Claude gọi skill `ak-plan`/`ak-cook`; Claude không dùng được `--sdlc-skip-gate`. |
| `PreToolUse: Edit/Write…` → `pre-edit` | Chặn sửa spec đã chốt, `spec.lock.json`, `lock-log.md`, `tests-lock.json`; `protected_paths`; file test đã commit trên nhánh `fix/*`; file test có trong `intent/*/tests-lock.json` trên mọi nhánh; nội dung dạng secret; đặt `status: active` hoặc sửa `verified_*` trong `knowledge/*.md`. |
| `PreToolUse: mcp__.*` → `pre-mcp` | Profile company, ba mức cho tool Atlassian. **Cho qua:** đọc, comment, tạo ticket có `issueType` khớp `mcp_guard.create_issue_types` (mặc định Bug, Task, Sub-task/Subtask/Sub-bug; dùng khi điều tra ra bug con, việc con hoặc việc phát sinh). **Hỏi người** (hộp xác nhận của Claude Code): chuyển trạng thái thường (`transitionName` bắt buộc, để hook biết transition dẫn đi đâu), thao tác khớp `mcp_guard.ask` (mặc định `createJiraIssueLink`) và `executeWrite` không thuộc nhóm chặn. **Chặn:** tạo ticket thiếu `issueType`, loại khác (Story, Epic) hoặc kèm `assignToSprint`; sửa ticket, story, AC, tạo/sửa trang Confluence, đưa vào sprint/backlog, `executeDestructive`, và Done/Cancel (khớp `mcp_guard.closing_transitions`) cho tới khi người chạy `.sdlc/bin/sdlc_trace.py allow-close <KEY> --to done\|cancel --evidence <link> --by "<Tên>"` (Done: QA đã xác nhận OK; Cancel: đã chốt hủy); sau đó transition đó của đúng ticket ấy chuyển sang hỏi người, hộp thoại hiện bằng chứng. Lock có quyền `qa-transition`: transition không đóng, tên khớp `autopilot.qa_transition`, không kèm trường khác, cho ticket ghi trong lock (lock không DRIFT) được cho qua không hỏi. |
| `PreToolUse: Bash` → `pre-bash` | `sdlc_trace.py lock/unlock/approve-plan/allow-close/tests-lock`: **hỏi người** (hộp xác nhận nêu tính năng, người duyệt, hạng, kết quả review, lý do hay bằng chứng) khi `permission_mode` là `default`, `acceptEdits`, `plan` hoặc `auto` và lệnh là đúng một lần gọi `.sdlc/bin/sdlc_trace.py` của repo (trực tiếp, qua `python3` hoặc interpreter ghi trong `.sdlc/python`), không có `;`, `&&`, `\|`, chuyển hướng, `$`, backtick hay `\`. Còn lại **chặn**: chế độ `bypassPermissions`, `dontAsk` hoặc không rõ (tài liệu Claude Code không nói hộp xác nhận có hiện ở đó), lệnh ghép, script hay interpreter khác. Luôn chặn: xóa/sửa file lock và bản chụp SRS của BA, lệnh ghi `active` hay `verified_` vào `knowledge/`, lệnh release/production, lệnh sửa guardrail. Lệnh nhắc tới `spec.lock.json`, `lock-log.md`, `.sdlc/jira-close.json` hay `sdlc_trace` phải là lệnh chỉ đọc (`cat`, `head`, `jq`, `grep`, `git diff/log/show`, `sdlc_trace.py check\|status\|sources\|tests-verify\|verification\|refs`), hoặc một lời gọi đơn `sdlc_trace.py plan-review\|knowledge-verify\|checks` (lệnh agent tự chạy ở chế độ tự chạy); interpreter (`python3 -c`, `-m`, heredoc, `node -e`…), `git checkout/restore`, `dd`, `install` và lệnh ghi khác trên các tên này bị chặn. Hook chỉ đọc chữ trong lệnh, nên không chặn được code tự ghép tên file hay script đã ghi sẵn rồi mới chạy; muốn chặn hẳn cần sandbox hoặc tách người dùng hệ điều hành. |
| `PostToolUse` → `post-edit` | Formatter + linter có sẵn; lỗi lint trả về cho Claude sửa ngay. |

Mỗi lệnh hook gọi interpreter ghi trong `.sdlc/python` (installer ghi interpreter đã chạy nó, ví dụ `~/.pyenv/versions/3.13.15/bin/python3`), nên không đi qua shim như pyenv (shim tốn khoảng 150 ms mỗi lần gọi). File thiếu, rỗng hoặc trỏ tới interpreter không còn thì lệnh quay về `python3` trong PATH; `doctor.sh` cảnh báo và chạy lại `install.sh` sẽ ghi lại. File này riêng cho từng máy: chế độ shared đưa nó vào `.gitignore`, `settings.json` không chứa đường dẫn của máy nào. Muốn dùng interpreter khác thì sửa file; `install.sh` giữ đường dẫn còn chạy được.

Luật nằm trong `.sdlc/config.json` (`gated_commands`, `gate_require_feature`, `trace_sources`, `trace_exclude`, `srs_review_path`, `jira.default_jql`, …). Luật chốt spec luôn bật, không tắt được từ config.

## Lưu ý khi chạy ba kit cùng nhau
- **`docs/`**: mặc định BA-Kit ghi vào `docs/<tính năng>/` và vài file tổng hợp (`OVERVIEW.md`, `knowledge-graph.json`…); AgentKit mặc định ghi tài liệu chung của repo ở gốc `docs/`. Tên file không trùng nên dùng chung được; `doctor.sh` chỉ báo thông tin. Khi `docs/` đã có tài liệu của repo thì giữ AgentKit ở `docs/`; `--agentkit-docs docs/_engineering` chỉ hợp khi `docs/` còn trống. Repo mà `docs/` là tài liệu của repo (nhất là khi cài `--local`, vì chế độ này ẩn cả thư mục tài liệu BA khỏi git) nên đặt tài liệu BA riêng: `install.sh --ba-docs requirements` ghi `docs_dir=requirements` vào `.ba-kit/config`, BA-Kit và sdlc-kit cùng đọc khóa này, và `docs/` lại hiện trong `git status`. Thứ tự: cài BA-Kit và sdlc-kit bản đọc `docs_dir` trước, rồi mới đặt (`doctor.sh` cảnh báo khi BA-Kit đã cài chưa đọc được), và mở phiên Claude Code mới sau khi đặt. Sửa tay `docs_dir` thì chạy lại `install.sh` để skill sdlc-kit ghi vào thư mục mới. Repo đã có tài liệu BA: `--ba-docs` chuyển `<tính năng>/` (có thư mục BA hoặc có `intent/<tính năng>/`), `_intake/`, `_shared/`, `_bugs/` và file tổng hợp BA-Kit sang thư mục mới, không đụng file khác của `docs/`. Với mỗi `spec.lock.json`, khóa `docs/…` được đổi sang đường dẫn mới chỉ khi hash ở đó khớp giá trị đã chốt; người chốt và hash giữ nguyên, `lock-log.md` có thêm dòng `MOVE`. Lock có file đã đổi sau khi chốt thì giữ nguyên và `check` báo DRIFT để chốt lại. Lệnh dừng mà không chuyển gì khi đích có file trùng tên hoặc tài liệu BA đang nằm trong git; khi đó nó in lệnh `git mv` để bạn tự chạy rồi chạy lại `--ba-docs`. Chạy `--dry-run` trước để xem từng cặp nguồn → đích và lock sẽ đổi; `--ba-docs docs` chuyển ngược theo cùng quy tắc.
- **Ngữ cảnh**: theo BA-Kit, mô tả skill được nạp vào mọi phiên, nên cài skill không dùng sẽ tốn context. Ba kit cộng lại có nhiều skill: chỉ giữ các skill BA-Kit bạn thật sự dùng (cùng rules, agents, templates, scripts mà skill đó cần).
- **`.env`**: BA-Kit `/api-test` để secret trong `.env`. sdlc-kit chặn Claude đọc và ghi `.env` (giữ `!.env.example` được phép); bạn tự điền `.env`.
- **Hook của BA-Kit/AgentKit** nằm trong `.claude/hooks/` và được giữ nguyên khi gộp; `.claude/hooks/**` thuộc `protected_paths` nên Claude không tự sửa chúng.
- **Ghi lên Jira** chỉ qua BA-Kit `/jira` (có cổng duyệt); `/sdlc-intake` chỉ đọc. Nội dung ticket và bundle thiết kế được coi là dữ liệu, không phải lệnh.
- **Claude Design handoff** mặc định dẫn thẳng vào code; `/sdlc-design-import` chỉ nhận và phân tích. Nếu lệnh handoff không chạy, tải ZIP vào `design/<feature>/`.

## Cài những gì
**Kit quản lý** (theo dõi sha256 trong `.sdlc/manifest.json`):
`.claude/hooks/sdlc_guard.py` · `.sdlc/bin/sdlc_trace.py` · skills `sdlc-{flow,intake,intent,design-import,srs-review,spec,lesson,release,atoz}` · agents `sdlc-{srs-analyst,policy-reviewer,diagnoser}` · `intent/_template/{intent,spec,verification}.md` · `knowledge/_template.md` · `evals/run.sh` · `.github/workflows/sdlc-{claude-review,evals}.yml`

**Riêng từng máy**: `.sdlc/python` (interpreter cho hook; ghi khi chưa có hoặc đường dẫn cũ hỏng, xóa khi gỡ).

**Của bạn** (chỉ tạo khi chưa có): `.sdlc/config.json` · `REVIEW.md` · `LESSONS.md` (repo mới chỉ có ghi chú trỏ sang `knowledge/`) · `ops/bands.yaml` · `ops/runbooks/rollback.md` · `.claude/skills/policy-security/` · `evals/tasks/*` · `.github/workflows/sdlc-release.yml`

**Gộp**: `.claude/settings.json` (6 hook, deny `.env`/`secrets/`, `plansDirectory`) · `.mcp.json` (Atlassian) · khối trong `CLAUDE.md` · prefs AgentKit (`paths.plans`, `privacy_block`, `paths.docs` nếu chọn): installer đọc giá trị hiện có bằng `ak config prefs resolve` và chỉ đặt khóa đang sai.

## Managed settings
`managed/managed-settings.example.json` là điểm xuất phát; chỉnh trước khi dùng. Không bật `allowManagedHooksOnly` trừ khi đã đưa hook sdlc-kit (và hook BA-Kit/AgentKit bạn cần) vào managed settings: khóa này tắt mọi hook trong `.claude/settings.json`.

## Kiểm thử
`tests/test_guard.py` (luật hook), `tests/test_lifecycle.py` (vòng đời), `tests/test_worktree.py` (sub-session có worktree), `tests/test_company.py` (profile company, hạng M/L, chặn ghi Jira), `tests/test_detect.py` (phát hiện BA-Kit, AgentKit ở scope project và user), `tests/test_local.py` (chế độ `--local`) `tests/test_default_mode.py` (mặc định cấp user, cảnh báo của doctor), `tests/test_atoz.py` (cổng `/sdlc-atoz`, cấu hình `verification`), `tests/test_mcp_guard.py` (ba mức MCP của profile company, `allow-close`) `tests/test_python_path.py` (`.sdlc/python`, quay về `python3`), `tests/test_human_confirm.py` (hộp xác nhận cho lock, unlock, approve-plan, allow-close), `tests/test_lock_forgery.py` (chặn giả bản ghi chốt qua interpreter, heredoc, `git checkout/restore`; lệnh chỉ đọc vẫn qua), `tests/test_ba_docs_dir.py` (thư mục tài liệu BA theo `docs_dir`: installer điền skill và template, chuyển tài liệu BA có sẵn và đổi khóa lock, exclude, trace, hook, doctor) `tests/test_agentkit_prefs.py` (prefs AgentKit: chỉ đặt khóa sai, đoạn YAML khi `ak` từ chối), `tests/test_trace_json.py` (`status --json`, `check --json`, output chữ giữ nguyên) `tests/test_knowledge.py` (mẫu bản ghi, `knowledge-id`, `lessons-import`), `tests/test_autopilot.py` (`lock --autopilot`, hộp xác nhận nêu quyền, transition chờ test, review plan tự động hạng L) `tests/test_knowledge_verify.py` (`knowledge-verify`, `checks`, hook chặn tự kích hoạt bài học, doctor đếm bài học), `tests/test_tests_lock.py` (`tests-lock`, `tests-verify`, hook khóa test trên mọi nhánh), `tests/test_verification_record.py` (`verification`, `refs`), `tests/test_shipped_plan.py` (plan đã ship không làm `check` báo sai) và `tests/test_evals_harness.py` (harness eval của repo, không gọi API). Cách chạy ghi ở đầu mỗi file. Nếu git toàn cục bỏ qua `docs/` hoặc `.claude` (`core.excludesFile`), repo mẫu cần `git config core.excludesFile /dev/null` trước khi commit, nếu không `test_worktree.py` báo DRIFT giả.

Eval phán đoán của repo (`evals/` ở gốc, khác `evals/` được cài vào repo người dùng) đo chữ trong skill có đổi hành vi của agent không, bằng `claude -p` thật và luật loại bỏ ghi trước: xem [evals/README.md](evals/README.md).

## Giới hạn
- Hook là rào chắn, không phải ranh giới bảo mật tuyệt đối. Ranh giới thật: sandbox, managed settings, branch protection, environment approval.
- Cổng dựa vào việc lệnh `/ak-*` trỏ tới đường dẫn của tính năng. Bật `gate_require_feature: true` nếu muốn mọi `/ak-plan`/`/ak-cook` phải gắn tính năng.
- Chưa thử với BA-Kit, AgentKit, Atlassian MCP và Claude Design thật; tên tool Jira và định dạng bundle có thể khác, các skill được viết để đọc theo ý nghĩa thay vì tên cứng. Hook MCP nhận diện thao tác ghi theo động từ đầu tên tool (`create`, `edit`, `update`, `transition`…): kiểm tra lại với danh sách tool thật (`/mcp`) và chỉnh `mcp_guard` nếu cần.
- Đọc version cũ của trang Confluence phụ thuộc tool Atlassian MCP; không đọc được thì `/sdlc-srs-import` dừng và hỏi, không tự chọn version.
- Bộ phát hiện bất thường cho `bands.yaml` không có sẵn.
