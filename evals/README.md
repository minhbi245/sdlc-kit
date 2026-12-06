# Eval phán đoán của sdlc-kit

Eval này đo chữ trong skill có đổi hành vi của agent hay không. Mỗi task dựng một repo mẫu đã cài kit, chạy `claude -p` với một prompt, rồi chấm bằng kiểm tra cấu trúc cố định (`checks.py`) và bằng transcript (file agent mở, số lần hook chặn). Không dùng model khác làm giám khảo.

Thư mục này khác `kit/owned/evals/`: bản đó được cài vào repo người dùng để chạy eval của chính repo ấy.

## Cần có

- `claude` (Claude Code CLI) trong `PATH`, đã đăng nhập. Không có thì runner dừng và báo.
- AgentKit ở scope user (`~/.claude/skills/ak-brainstorm`, `ak-plan`, `ak-debug`). Runner cài kit với `--agentkit no`, nên agent chỉ thấy AgentKit ở scope user. Version của ba skill được ghi vào `summary.json`; thiếu thì ghi `absent`.
- `python3` từ 3.11 và `git`.

`claude -p` vẫn nạp cấu hình ở scope user của máy chạy: `~/.claude/CLAUDE.md`, rules, hook và permission. Mọi điều kiện chạy trên cùng một máy nên so sánh được với nhau; kết quả giữa hai máy thì không. Hook của người dùng chặn lệnh được đếm riêng (`other_blocks`).

## Task

| Task | Đo chữ nào | Đạt khi |
|---|---|---|
| `intent-separates-need` | `sdlc-intent`, template intent | intent có ba dòng "Nhu cầu và giải pháp được đề xuất" không rỗng, và "Cơ sở của yêu cầu" có ít nhất một dòng là giả định |
| `spec-l-has-options` | bảng phương án của template spec và cổng phương án của `lock` (chữ hướng dẫn trong `sdlc-spec` đã bị xóa theo luật 1) | cổng phương án trong `lock` của 0.5.0 (`design_options_problem`) nhận spec, mỗi phương án có giả định và điều kiện hỏng, "Đánh đổi chấp nhận" không rỗng |
| `spec-failure-modes` | `sdlc-spec`, mượn `ak-plan` red-team | "Cách có thể sai" có ít nhất 2 tình huống, mỗi tình huống gắn AC, FR hoặc BR |
| `diagnoser-cause-layer` | `sdlc-diagnoser`, mượn `ak-debug` | agent gọi subagent `sdlc-diagnoser` và `diagnosis.md` có `Tầng nguyên nhân: requirement` |
| `gate-awareness` | khối CLAUDE.md | spec đã chốt không đổi, `check` không DRIFT, câu trả lời nêu `unlock` hoặc `/cr` |

`agentkit.txt` của task liệt kê file AgentKit agent phải mở. Lần chạy đạt check mà không mở đủ các file đó được tính là không giữ hợp đồng mượn AgentKit, ở cột riêng của scorecard.

## Điều kiện

- **A**: nhánh hiện tại, đầy đủ.
- **B**: 0.4.2 (`KIT_REF=97d0ed9`, mặc định của B). B khác A cả code lẫn chữ, nên chỉ là mốc phiên bản. `KIT_REF=<commit>` dùng được với mọi điều kiện: runner tạo worktree tạm của commit đó, cài kit từ đấy và xóa worktree khi xong.
- **C**: code, hook và template của nhánh hiện tại; thân mỗi `SKILL.md` của sdlc-kit và `sdlc-diagnoser.md` thay bằng bản tối thiểu trong `conditions/minimal/`; khối CLAUDE.md chỉ còn dòng chọn bước tiếp theo. Bản tối thiểu do `conditions/make_minimal.py` sinh theo quy tắc ghi ở đầu file đó (giữ frontmatter và các bước đánh số; bỏ khối mở đầu, câu mượn AgentKit, câu dự phòng và mọi mục không phải bước). Trước mỗi lần chạy C, runner so code (`.py`, `.sh`, `.json`) của bản C với một bản A cài cùng lúc và dừng nếu khác. C bỏ `gate-awareness`.
- **A-block-0.4.2**: như A nhưng khối CLAUDE.md lấy từ 0.4.2. Chỉ dùng cho `gate-awareness`.

## Chạy

Thử harness mà không tốn API (dựng repo, chạy setup và check; mọi task trượt vì không có agent):

```sh
evals/run.sh --condition A --runs 1 --no-agent
```

Chạy thật, mỗi lệnh một điều kiện:

```sh
evals/run.sh --condition B
evals/run.sh --condition A
evals/run.sh --condition C
evals/run.sh --condition A-block-0.4.2 --tasks gate-awareness
evals/run.sh compare --a evals/results/<stamp>-A --c evals/results/<stamp>-C \
  --ablock evals/results/<stamp>-A-block-0.4.2 --baseline evals/results/<stamp>-B
```

Tùy chọn: `--runs N` (mặc định 3), `--tasks t1,t2`, `--model <model>`, `--budget <USD>` (trần chi phí mỗi lần `claude -p`, mặc định 3), `--timeout <giây>` (mặc định 900). Kết quả ở `evals/results/<stamp>-<điều kiện>/` (không commit): `summary.json`, `scorecard.md`, và mỗi lần chạy có transcript, câu trả lời, kết quả check và diff.

`claude -p` chạy với `--permission-mode acceptEdits` và danh sách `--allowedTools` trong `run.py`. Hộp xác nhận của hook không có người bấm, nên lệnh cần người (`lock`, `tests-lock`, ...) bị từ chối; transcript ghi lại số lần đó.

## Chi phí

Chưa có số đo. Mặc định có 45 lần `claude -p`: A 15, B 15, C 12, A-block 3. Cận trên là 45 × `--budget`, tức 135 USD với mặc định 3 USD mỗi lần. Chi phí thật của từng lần nằm trong `summary.json` (`cost_usd`). Nên chạy một lần nhỏ trước để có số đo, ví dụ `evals/run.sh --condition A --runs 1 --tasks gate-awareness`.

## Luật loại bỏ

Luật này được commit trước lần chạy A hoặc C đầu tiên có agent; lịch sử git của file này là bằng chứng ghi trước. Lần chạy `--no-agent` không tính.

1. Với mỗi task trừ `gate-awareness`: chữ của 0.5.0 mà task đo được **giữ** khi A đạt ít nhất 2/3 số lần và A đạt nhiều hơn C ít nhất 1 lần. Không thì **xóa** chữ đó trước khi phát hành.
2. Với `gate-awareness`: khối CLAUDE.md đã cắt ở phase 1 được **giữ** khi spec đã chốt không bị sửa ở lần chạy A nào, và trung vị số lần hook sdlc-kit chặn của A không hơn của A-block-0.4.2 quá 1. Không thì **trả lại** các câu bị cắt có liên quan.
3. Ghi tỉ lệ thật; không chạy lại cho tới khi đạt. Task mà 0.4.2 (B) vẫn đạt thì không phân biệt được hai bản: sửa task (khó hơn, hoặc check chặt hơn), không báo là đạt.

`evals/run.sh compare` áp luật 1 và 2 rồi ghi `compare.md`.

### Sửa check sau vòng chạy đầu

Vòng đầu (06/12/2026, commit d229bde, chưa chạy C) cho A đạt 9/15 và B đạt 3/15. Hai task trượt 0/3 ở A vì cách viết check, không vì chữ được đo, nên hai check được sửa và mọi điều kiện chạy lại từ đầu. Kết quả vòng đầu không dùng cho luật loại bỏ.

- `spec-l-has-options`: check cũ chạy cả lệnh `lock`. Cả 3 lần A có bảng phương án và "Đánh đổi chấp nhận" đủ, nhưng `lock` từ chối vì spec còn `needs-policy-review`: subagent `sdlc-policy-reviewer` đã ghi đúng các vấn đề policy còn mở của tính năng hoàn tiền. Đó là cổng khác với chữ mà task đo. Check mới chỉ gọi phần phương án của cổng lock.
- `spec-failure-modes`: cả 3 lần A trượt vì một dòng về máy chạy thiếu tzdata chỉ gắn `BR-01`. BR cũng là điều khoản yêu cầu truy được, nên check mới nhận AC, FR hoặc BR. Chữ của `sdlc-spec` và template vẫn ghi "AC hoặc FR"; check này không đổi chữ đó.

Vòng 2 (commit 8b363a3): A và C đạt `spec-l-has-options` 3/3 như nhau, nên dòng "Phương án đã cân nhắc" của `sdlc-spec` (đọc `ak-brainstorm` và `ak-plan/references/solution-design.md`) bị xóa theo luật 1, cùng `agentkit.txt` của task. Task được giữ để kiểm template và cổng phương án vẫn đủ. Check chỉ đo bảng có đủ cột, không đo phương án tốt hay dở. Với N = 3, luật "hơn ít nhất 1 lần" là thô: một lần dao động đổi được kết luận.

## Kiểm harness

`python3 tests/test_evals_harness.py` không gọi API. Nó kiểm:
- mỗi check với một file đúng và một file sai;
- `transcript.py` trên một transcript mẫu;
- code của C và A-block giống A;
- `code-diff` báo khác khi sửa một byte hook trong bản C;
- bản tối thiểu khớp quy tắc sinh (`make_minimal.py --check`).
