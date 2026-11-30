---
name: sdlc-lesson
description: Khép vòng lặp sau sự cố, cảnh báo production, PR bị lỗi, hoặc khi Claude lặp lại cùng một lỗi - ghi LESSONS.md, tạo eval cố định, đề xuất dòng sửa cho CLAUDE.md hoặc luật hook, và tạo intent mới nếu cần sửa. Giai đoạn Maintain của playbook SDLC. Dùng khi gõ /sdlc-lesson hoặc người dùng báo "lại lỗi này", "post-mortem", "incident".
---

# /sdlc-lesson — giai đoạn Maintain

Mỗi sự cố hoặc lỗi lặp lại phải để lại dấu vết kiểm chứng được, để nó không xảy ra lần nữa.

## Các bước
1. **Thu thập**: mô tả của người dùng, link PR/issue/kênh sự cố, log hoặc kết quả chẩn đoán từ subagent `sdlc-diagnoser` nếu đến từ cảnh báo `ops/bands.yaml`.
2. **LESSONS.md**: thêm một mục ở đầu danh sách theo mẫu trong file (ngày, chuyện gì xảy ra, nguyên nhân gốc, phát hiện thế nào, đã sửa gì, phòng ngừa). Viết ngắn, có link.
3. **Eval cố định**: tạo `evals/tasks/<yyyy-mm-dd>-<slug>/`:
   - `prompt.md`: yêu cầu thực tế mà trước đây dẫn tới lỗi.
   - `check.sh`: lệnh trả về 0 khi hành vi đúng (chạy test cụ thể, grep kết quả, kiểm tra file không bị đổi…). `chmod +x`.
   - Chạy thử `check.sh` trên code hiện tại để chắc nó kiểm đúng điều cần kiểm.
4. **Lỗi lặp lần 2?** Tìm trong LESSONS.md và mục "Lỗi hay gặp" của file chứa khối sdlc-kit: `CLAUDE.md`, hoặc `CLAUDE.local.md` khi kit cài bằng `--local` (`"mode": "local"` trong `.sdlc/manifest.json`). Nếu đây là lần thứ hai: đề xuất đúng **một dòng** cho mục "## Lỗi hay gặp" của chính file đó (ngoài khối sdlc-kit), hiển thị diff, chỉ ghi khi người dùng đồng ý. Không ghi vào `CLAUDE.md` khi kit cài `--local`. Với `CLAUDE.md`, nhắc rằng đổi file sẽ kích hoạt evals trong CI.
5. **Luật phải luôn đúng?** Nếu bài học là điều không được phép xảy ra lần nào nữa (ví dụ không sửa migration cũ), đề xuất thêm vào `.sdlc/config.json` (`protected_paths`, `release_command_patterns`…). File đó được bảo vệ: in ra đoạn JSON để người sửa tay.
6. **Cần sửa code?** Tạo `intent/<id>/intent.md` với `source: incident/<...>`, `status: draft`, rồi hướng dẫn chạy `/sdlc-flow`.
7. **Bàn giao**: liệt kê file đã tạo/sửa và lệnh commit gợi ý: `git commit -m "lesson: <slug>"`. Khi kit cài `--local`, không gợi ý commit file của kit (LESSONS.md, evals/, intent/, CLAUDE.local.md); chỉ commit phần code nếu có.
