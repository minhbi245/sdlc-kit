---
id: K-                    # .sdlc/bin/sdlc_trace.py knowledge-id
kind: feedback            # feedback | preference | decision | hypothesis | improvement
scope: repo               # repo, hoặc skill, loại việc, module áp dụng (vd sdlc-spec, export, db/migrations)
stage: any                # any | intake | design | srs | review | spec | plan | implement | test | review-code | release
search_context: ""        # việc + stage + triệu chứng + điều kiện áp dụng, bằng từ người và agent sẽ dùng khi tìm
status: proposed          # proposed | active | superseded | retired; active do sdlc_trace.py knowledge-verify (có bằng chứng) hoặc người kích hoạt
enforced_by: knowledge    # knowledge | eval | config | claude-md
check_type: none          # deterministic | review | none
check_ref: ""             # vd evals/tasks/<id>/, hoặc tiêu chí review
verified_before: ""       # commit check fail; chỉ knowledge-verify ghi
verified_after: ""        # commit check pass; chỉ knowledge-verify ghi
verified_at: ""           # lúc knowledge-verify kích hoạt
source_ref: ""            # link PR, issue, kênh sự cố, hoặc file nguồn
supersedes: ""            # id bản ghi bị thay, nếu có
created_at: ""            # ISO 8601 có múi giờ
updated_at: ""
---

## problem

## correction

## reason

## example_before

## example_after

## evidence_note
