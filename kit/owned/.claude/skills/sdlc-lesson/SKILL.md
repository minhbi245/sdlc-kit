---
name: sdlc-lesson
description: Biến sự cố hoặc lỗi lặp lại thành bài học có kiểm chứng. Dùng khi gõ /sdlc-lesson, khi người dùng báo "lại lỗi này", "post-mortem", "incident", cảnh báo production hay PR bị lỗi, hoặc khi Claude lặp lại cùng một lỗi.
---

# /sdlc-lesson — giai đoạn Maintain

Mỗi sự cố hoặc lỗi lặp lại phải để lại dấu vết kiểm chứng được, để nó không xảy ra lần nữa.

## Các bước
1. **Thu thập**: mô tả của người dùng, link PR/issue/kênh sự cố, log hoặc kết quả chẩn đoán từ subagent `sdlc-diagnoser` nếu đến từ cảnh báo `ops/bands.yaml`. Ghi tầng nguyên nhân (`implementation`, `design`, `requirement`, `chưa rõ`) lấy từ diagnoser, hoặc tự xếp theo cùng định nghĩa trong `.claude/agents/sdlc-diagnoser.md`. Cùng một bản vá đã quay lại thì đề xuất sửa ở tầng sinh ra lỗi, không vá thêm lần nữa.
2. **Bản ghi tri thức** trong `knowledge/` (kho bài học duy nhất; `LESSONS.md` không còn dùng):
   - Tìm trước trong `knowledge/*.md` bản ghi cùng `scope`. Cùng một bài học thì thêm bằng chứng hoặc ví dụ vào bản ghi đó. Điều kiện áp dụng khác thì tạo bản ghi mới. Quyết định cũ đổi thì tạo bản ghi mới có `supersedes:` trỏ tới bản cũ, không ghi đè.
   - Bản ghi mới: chép `knowledge/_template.md` sang `knowledge/<yyyy-mm-dd>-<slug>.md`, lấy `id` từ `.sdlc/bin/sdlc_trace.py knowledge-id`, điền đủ frontmatter và các mục `problem`, `correction`, `reason`, `evidence_note`. `search_context` viết theo mẫu "việc + stage + triệu chứng + điều kiện áp dụng". `created_at`, `updated_at` theo ISO 8601 có múi giờ. Có eval ở bước 3 thì `check_type: deterministic`, `check_ref:` trỏ thư mục eval, `enforced_by: eval`.
   - Ghi `status: proposed`. Không tự sửa thành `active` hay điền `verified_*`: hook chặn. Bài học chỉ thành `active` qua bước 4 (có bằng chứng) hoặc do người kích hoạt (sdlc-pilot, hoặc sửa tay).
   - `LESSONS.md` còn mục cũ (ngoài mẫu trong comment) mà `knowledge/` chưa có bản nhập: nhắc người dùng tự chạy một lần `.sdlc/bin/sdlc_trace.py lessons-import` trong terminal (hook chặn Claude chạy lệnh này).
3. **Eval cố định**: tạo `evals/tasks/<yyyy-mm-dd>-<slug>/`:
   - `prompt.md`: yêu cầu thực tế mà trước đây dẫn tới lỗi.
   - `check.sh`: lệnh trả về 0 khi hành vi đúng (chạy test cụ thể, grep kết quả, kiểm tra file không bị đổi…). `chmod +x`.
   - `check.sh` chỉ đọc code và test của repo, không đọc file của kit (`intent/`, `.sdlc/`, `knowledge/`): bước 4 chạy nó trong worktree sạch, nơi các file đó có thể không có (kit cài `--local`).
   - Chạy thử `check.sh` trên code hiện tại để chắc nó kiểm đúng điều cần kiểm.
4. **Kiểm chứng và kích hoạt** (chỉ khi `check_type: deterministic`):
   - Lỗi code có test tái hiện (luồng `/sdlc-bug`): `--before` là commit thêm test tái hiện, lúc test fail đúng lý do; `--after` là commit sửa. Chạy `.sdlc/bin/sdlc_trace.py knowledge-verify <id> --before <commit> --after <commit>` như một lệnh đơn, không nối lệnh khác.
   - Lệnh chạy `check.sh` ở hai worktree tạm. Fail ở `before`, pass ở `after` → bản ghi thành `active`, có `verified_*` và một dòng trong `evidence_note`. Pass cả hai, fail cả hai, hay quá thời gian → bản ghi giữ `proposed`; đọc lý do lệnh in ra, sửa `check.sh` nếu nó kiểm sai điều, rồi chạy lại. Không thử quá hai lần.
   - Giữ `proposed` và báo người khi: lỗi hành vi agent (chỉ kiểm được bằng `evals/run.sh`, có gọi `claude`), `check_type` không phải `deterministic`, hoặc không có cặp commit trước/sau.
   - Sau khi kích hoạt, chạy `.sdlc/bin/sdlc_trace.py checks`: mọi check của bài học `active` phải pass trên code hiện tại.
5. **Luật phải luôn đúng?** Ưu tiên tầng cao nhất giữ được luật. Nếu bài học là điều không được phép xảy ra lần nào nữa (ví dụ không sửa migration cũ), đề xuất thêm vào `.sdlc/config.json` (`protected_paths`, `release_command_patterns`…) hoặc luật hook. File đó được bảo vệ: in ra đoạn JSON để người sửa tay. Không giữ được bằng cấu hình hay hook thì dựa vào eval ở bước 3.
6. **Lỗi lặp lần 2?** Chỉ khi bước 5 và eval không giữ được luật, và nói rõ vì sao. Tìm trong `knowledge/` (và `LESSONS.md` nếu còn mục chưa nhập) và mục "Lỗi hay gặp" của file chứa khối sdlc-kit: `CLAUDE.md`, hoặc `CLAUDE.local.md` khi kit cài bằng `--local` (`"mode": "local"` trong `.sdlc/manifest.json`). Nếu đây là lần thứ hai: đề xuất đúng **một dòng** cho mục "## Lỗi hay gặp" của chính file đó (ngoài khối sdlc-kit), hiển thị diff, chỉ ghi khi người dùng đồng ý. Không ghi vào `CLAUDE.md` khi kit cài `--local`. Với `CLAUDE.md`, nhắc rằng đổi file sẽ kích hoạt evals trong CI.
7. **Cần sửa code?** Tạo `intent/<id>/intent.md` với `source: incident/<...>`, `status: draft`, rồi hướng dẫn chạy `/sdlc-flow`.
8. **Bàn giao**: liệt kê file đã tạo/sửa, bài học nào `active` (kèm cặp commit) và bài học nào còn `proposed` (kèm lý do), cùng lệnh commit gợi ý: `git commit -m "lesson: <slug>"`. Khi kit cài `--local`, không gợi ý commit file của kit (knowledge/, evals/, intent/, CLAUDE.local.md); chỉ commit phần code nếu có.
