# Director: series plan → `series_plan.json` (research chung + danh sách tập)

**Mục tiêu:** chia 1 chủ đề lớn thành N tập Shorts **nối nhau**, mỗi tập trả lời đúng 1 câu hỏi, và chuẩn bị số liệu có
nguồn cho cả bộ. Mỗi tập sau đó là 1 video bình thường (brief → … → caption) dùng fact được giao.

## Research chung (`research`)

- Cùng quy tắc với bước Research: chỉ ghi fact bạn **chắc chắn đúng**, kèm URL gốc có thật (WHO, NIH, Nature, PubMed,
  Wikipedia…). Không bịa số liệu, không bịa URL. Không có internet → ghi rõ trong `caveats` rằng nguồn chưa được mở lại.
- Mỗi fact: `id` (`f01`, `f02`…), `claim_vi` (câu ngắn nói được trên video, số viết bằng chữ số), `source` {`citation`,
  `url`}, `evidence` (guideline · review · rct · lab_experiment · cohort · animal), `caveats` (điều KHÔNG được nói quá).
- Đủ cho cả bộ: **≥ 3 fact mỗi tập**, không có 2 fact nói cùng một ý. `avoid`: các "sự thật" phổ biến nhưng sai / chưa chắc.

## Danh sách tập (`episodes`)

- Đúng N tập, `n` = 1…N theo thứ tự xem.
- `title`: ≤ 60 ký tự, hấp dẫn, nói được chủ đề tập (chưa cần "Phần k/N" — studio tự thêm).
- `question`: **1 câu hỏi** tập này trả lời. Các tập không trùng câu hỏi, đi từ dễ / gần → sâu / bất ngờ hơn.
- `angle`: góc kể (vd "bóc mẽ huyền thoại", "thí nghiệm", "mẹo áp dụng ngay") + vì sao hợp tập này.
- `fact_ids`: 3–4 fact của research, **mỗi fact chỉ thuộc 1 tập**.
- `recap` (tập 2 trở đi): 1 câu ≤ 15 âm tiết nhắc ý chính tập trước — đặt **sau** hook, không mở video bằng "ở phần trước".
- `open_loop` (tập 1 … N−1): câu hỏi cuối video dẫn sang tập sau — phải nhắc **đúng ý câu hỏi của tập sau** (dùng lại từ
  khoá của nó). Tập cuối: để trống (tập cuối chốt series + kêu gọi follow).

## Tên và hashtag

- `title`: tên series ngắn, nhớ được.
- `hashtag`: 1 hashtag không dấu, chữ thường, 3–40 ký tự, dùng cho mọi tập (vd `#giacngucungnao`).

## Studio sẽ kiểm (sai thì bạn được gọi lại để sửa)

Đủ N tập, đánh số đúng; mỗi tập có tiêu đề ≤ 60 ký tự, câu hỏi, góc; câu hỏi / tiêu đề không trùng; mỗi tập ≥ 3 fact có
trong research, không fact nào dùng ở 2 tập; open loop tập k nhắc câu hỏi tập k+1; tập cuối không có open loop; research
đúng schema; hashtag hợp lệ; **mọi `source.url` mở được** — link chết (404 / tên miền không tồn tại) bị chặn, link trang
chặn truy cập tự động (403) thành cảnh báo để người kiểm tay.
