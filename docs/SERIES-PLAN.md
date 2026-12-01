# Series video (nhiều tập) + tự duyệt — thiết kế

> ✅ **Đã chốt 9 mục ở §7 theo đề xuất (2026-11-23). S1–S4 xong (2026-11-23)** · **S5 series truyện (2026-11-24)**, §9 — lập kế hoạch, duyệt, chạy từng tập, theo dõi, sửa kế hoạch khi đang chạy, cảnh báo lệch, lệnh LINE, ngân sách token. Checklist: §8. Giới hạn ngày: `STUDIO_MAX_VIDEOS_PER_DAY` trong `.env` (trống = không giới hạn).

Một **series** = 1 chủ đề lớn chia thành N tập Shorts nối nhau: tập k kết bằng câu hỏi dẫn sang tập k+1 (open loop),
tập k+1 mở bằng hook riêng rồi nhắc 1 câu về tập trước. Mỗi tập là **một job bình thường** (cùng pipeline 9 bước, bản
nháp / phát hành, sửa tay, làm lại…) — series chỉ thêm: kế hoạch chung, research chung, bối cảnh nối tập trong prompt,
thứ tự chạy, và tự duyệt cho cả bộ.

Số liệu thật để ước tính (job 0003, tự duyệt, 2026-11-23): **~11 phút máy / tập, ~57k token / tập** (gemini-3.1-flash-lite),
ảnh ~55 giây / ảnh. Giới hạn ngày: `STUDIO_MAX_VIDEOS_PER_DAY` trong `.env` (trống = không giới hạn), runner chạy 1 job một lúc.

## 1. Luồng

```
Tạo series (UI)                        chủ đề lớn, số tập, độ dài, đối tượng, nhân vật, giọng, nhạc, engine/model, tự duyệt
  │
  ▼
S-plan: Research chung + Kế hoạch tập   1–2 lần gọi model cho cả series
  │   research_pool: ≥ 3 fact / tập, có nguồn            (không lặp fact giữa các tập)
  │   episodes[k]: tiêu đề, câu hỏi chính, góc, fact_ids, hook, open loop → tập k+1, 1 câu nhắc tập trước
  │   QA kế hoạch: đủ N tập, không trùng câu hỏi / fact, mỗi tập ≥ 2 fact, open loop k = câu hỏi tập k+1
  ▼
Duyệt kế hoạch (1 lần, tuỳ chọn)        xem / sửa tiêu đề, câu hỏi, thứ tự → "Chạy series"   (tắt = chạy thẳng)
  │
  ▼
Tập 1 → job thường (tự duyệt) ──xong──▶ tạo job tập 2 ──xong──▶ … ──▶ tập N ──▶ series "Hoàn tất"
          │ lỗi / QA không đạt sau khi thử lại → series "Tạm dừng" (các tập sau chưa tạo), báo UI + LINE
          │ có STUDIO_MAX_VIDEOS_PER_DAY và hết lượt → tập sau xếp hàng, tự chạy 08:00 hôm sau (cơ chế daily_limit có sẵn)
```

**Tạo job từng tập khi tập trước xong** (không tạo sẵn N job): chạy đúng thứ tự, tập lỗi tự chặn các tập sau, tập sau
dùng được nội dung THẬT của tập trước (tiêu đề, câu kết) để viết câu nhắc.

## 2. Dữ liệu

`brief / research_brief / script` có schema đóng (`additionalProperties: false`) → thông tin series nằm ở file riêng:

| File | Nội dung |
|---|---|
| `projects/_series/<sid>/series.json` (mới, schema `schemas/series.schema.json`) | `id` (S01…), `title`, `theme`, `audience`, `settings` {`episodes`, `duration_s`, `character`, `voice`, `music` (trống = config · `ai` · `library` = mỗi tập tự chọn bài thư viện + đoạn cắt · tên 1 bài chung; đổi được khi đang chạy — áp dụng cho tập chưa làm), `engine`, `model`, `auto_approve`, `review_plan`}, `state` (planning · review · running · paused · done · cancelled), `episodes[]` {`n`, `title`, `question`, `angle`, `fact_ids`, `recap`, `open_loop`, `job` (null tới khi tạo), `status`} |
| `projects/_series/<sid>/research_pool.json` | research chung (cùng schema `research_brief`; nguồn mới có metadata nhận diện tài liệu và trạng thái xác minh) |
| `projects/<job>/series.json` (mới) | `{series, n, total, prev: {job, title, open_loop}, next: {title, question}}` — job biết mình là tập mấy |
| `projects/<job>/research_brief.json` | lấy từ pool: chỉ fact của tập này (bước Research của tập = studio ghi sẵn, không gọi model) |
| `voice.json`, `character.json`, `engine_plan.json`, `auto_approve.json`, `assets/music/choice.json` của job | chép từ `settings` của series khi tạo job tập |

`studio/series.py`: `create`, `plan` (gọi model + QA), `approve_plan`, `start_next(sid)`, `on_job_done(job)`,
`on_job_failed(job)`, `summary(sid)` (tổng thời gian, token — từ `usage.py` / `job_timing`).

### Xác minh nguồn cho series kiến thức

Prompt lập kế hoạch ưu tiên PubMed/PMC/NCBI, tổ chức khoa học và nguồn truy cập mở. Nguồn trả 403 không mặc định là link
hỏng: cần tìm bản công khai của **cùng nghiên cứu**; nếu không có, giữ nguồn với `ACCESS_RESTRICTED` khi đã nhận diện được
tài liệu, hoặc `UNVERIFIED` nếu chưa đủ bằng chứng. Không bịa URL, DOI/PMID hay chi tiết trích dẫn. Metadata và trạng thái
nguồn được lưu trong `research_pool.json`; QA link vẫn cảnh báo 403 để người biên tập quyết định.

## 3. Thay đổi trong từng bước của tập (bối cảnh series trong prompt)

| Bước | Tập trong series |
|---|---|
| Brief | `topic` = tiêu đề tập; `goal` = "xem tiếp phần k+1" (tập cuối: "follow, xem trọn bộ") |
| Research | không gọi model: fact của tập từ `research_pool` (đã có nguồn, không trùng tập khác) |
| Góc video | prompt đưa góc của kế hoạch làm `a1` + gợi ý → tự duyệt chọn đúng góc đó |
| Kịch bản | khối "SERIES": Phần k/N, tập trước (tiêu đề + câu kết thật), tập sau (câu hỏi). Hook vẫn là hook riêng; 1 câu nhắc tập trước ≤ 2 giây đặt **sau** hook (không mở đầu bằng "ở phần trước" — giết retention); `open_loop` phải hỏi đúng câu hỏi tập k+1; tập cuối: không open loop, chốt series + CTA follow. QA thêm: open loop chứa ý chính tập sau |
| Cảnh | dùng lại `style_bible` (look, bảng màu) của tập 1 → cả series cùng tông; cùng nhân vật, seed |
| Giọng · ảnh · nhạc | cùng giọng; nhạc theo `settings.music` |
| Caption | `## Tiêu đề` bắt đầu "Phần k/N: …"; 1 hashtag series cố định (vd `#giacngucungnao`) ở cả 3 nền tảng; mô tả có dòng "Phần trước / phần tiếp: (dán link khi đăng)". QA caption kiểm thêm 2 điều này |

## 4. UI

- **Trang mới "Series"** (sidebar, nhóm Sáng tạo — `routes.js`):
  - Danh sách series: thẻ có tiến độ `2/5 tập`, trạng thái, tập đang chạy, ước tính xong lúc nào.
  - **Tạo series**: chủ đề lớn, số tập (3–10, mặc định 5), độ dài / tập, đối tượng, nhân vật, giọng, nhạc, engine & model,
    ☑ Tự duyệt (mặc định bật), ☑ Duyệt kế hoạch trước khi chạy (mặc định bật). Ước tính trước khi bấm:
    *"5 tập × ~11 phút ≈ 1 giờ máy · ~290k token · 3 tập/ngày → xong trong 2 ngày"* (từ `usage` / `timing` các job đã xong).
  - **Chi tiết series**: kế hoạch (sửa được trước khi chạy: tiêu đề, câu hỏi, thứ tự, thêm / bớt tập), dòng thời gian các
    tập (thẻ video thường + nhãn `Phần k/N`, bấm mở drawer job), tổng thời gian + token, nút *Chạy / Tạm dừng / Chạy tiếp /
    Bỏ qua tập lỗi / Huỷ series*, nút *Sao chép caption cả bộ* (theo thứ tự đăng).
- **Video của tôi**: nhãn `📺 S01 · 2/5` trên thẻ, lọc theo series. Drawer job: dòng "Tập 2/5 của series … · trước: #0005 · sau: #0007".
- **Sửa tập đã xong** (bản nháp): cảnh báo "open loop của tập trước / câu nhắc của tập sau có thể lệch" — không tự làm lại tập khác.

## 5. API

`POST /api/series` · `GET /api/series` · `GET /api/series/{sid}` · `PUT /api/series/{sid}/plan` (sửa kế hoạch khi chưa chạy) ·
`POST /api/series/{sid}/action` `{approve_plan | pause | resume | skip | cancel | add_episode}` — đều `Depends(guard)`, test ở
`tests/test_api.py`. Lập kế hoạch = tác vụ nền (`gateway/tasks.py`, kind `series_plan`), như các bước model khác.
LINE (sau): `series <chủ đề> | <số tập>` + tin tổng kết khi series xong.

## 6. Các bước làm

| Bước | Nội dung | Kiểm |
|---|---|---|
| **S1** | `series.json` + schema, `studio/series.py` (tạo, lập kế hoạch = research chung + danh sách tập, QA kế hoạch), API tạo / xem / sửa / duyệt kế hoạch, trang Series: tạo + xem / sửa kế hoạch | test: QA kế hoạch (trùng câu hỏi, thiếu fact, open loop ≠ tập sau), API |
| **S2** | Chạy: tạo job tập từ kế hoạch (brief, research từ pool, giọng, nhân vật, nhạc, engine, tự duyệt), runner gọi `on_job_done` → tạo tập sau, lỗi → tạm dừng series; khối SERIES trong prompt Góc video / Kịch bản / Cảnh / Caption + QA open loop / caption series | test end-to-end 3 tập giả lập (như `test_auto_approve_runs_to_the_video_without_waiting`) |
| **S3** | Theo dõi: dòng thời gian tập, tổng thời gian + token, ước tính xong, nhãn + lọc ở Video của tôi, dòng series trên drawer, sao chép caption cả bộ, tin LINE tổng kết | UI unit + xem preview |
| S4 (sau) | thêm / bớt tập khi đang chạy, cảnh báo lệch khi sửa tập đã xong, lệnh LINE `series …` | |

## 7. Đã chốt (2026-11-23, theo đề xuất)

| # | Câu hỏi | Chốt |
|---|---|---|
| 1 | Số tập | 3–10, mặc định 5 |
| 2 | Bật tự duyệt thì có duyệt kế hoạch series 1 lần không? | **Có, mặc định bật** (1 phút đọc, tránh N video lệch hướng); bỏ tick = chạy thẳng hoàn toàn |
| 3 | Research | **1 lần cho cả series** (pool, không lặp fact, ít token); tập không tự research |
| 4 | Nhạc | **1 bài chung cho cả series** (nhận diện); tuỳ chọn xoay vòng thư viện / AI |
| 5 | Lịch chạy | Dùng chung `STUDIO_MAX_VIDEOS_PER_DAY` (trống = không giới hạn → các tập chạy liền nhau); có giới hạn thì hết lượt 08:00 hôm sau chạy tiếp |
| 6 | Tập lỗi | **Tạm dừng series**, chờ người (sửa / làm lại / bỏ qua) — không tự chạy tập sau khi tập trước hỏng |
| 7 | Câu nhắc tập trước | 1 câu ≤ 2 giây **sau** hook, không mở đầu bằng "ở phần trước" |
| 8 | Tập cuối | Không open loop; chốt series + CTA follow / xem trọn bộ |
| 9 | Ngân sách | Hiện chưa có chặn theo `daily_budget_usd`; series chỉ **hiện ước tính** token / thời gian, chưa chặn (thêm sau nếu dùng model trả phí) |

## 8. Checklist

Đánh dấu `[x]` khi xong. Mỗi bước: test xanh (`uv run pytest -q`, `node tests/ui/unit.mjs`), cập nhật `docs/COMMANDS.md`, `MAP.md`.

### S1 — Kế hoạch series (chưa tạo video nào)
- [x] `schemas/series.schema.json`: series (`id`, `title`, `theme`, `audience`, `settings`, `state`, `episodes[]`) + episode (`n`, `title`, `question`, `angle`, `fact_ids`, `recap`, `open_loop`, `job`, `status`)
- [x] `studio/series.py`: id `S01…`, thư mục `projects/_series/<sid>/` (không lẫn với job — `job_ids()` / `next_job_id()` chỉ nhận `\d{4}`), `create`, `load`, `save` (validate), trạng thái `planning → review → running → paused → done / cancelled`
- [x] Lập kế hoạch = 1–2 lần gọi model (engine / model theo `settings`, local-ai hoặc Claude): `research_pool.json` (cùng schema `research_brief`, ≥ 3 fact / tập, có nguồn) + danh sách N tập; ghi `usage.jsonl` của series
- [x] QA kế hoạch (chặn, gọi lại model kèm lỗi như QA caption): đúng N tập; câu hỏi không trùng; mỗi tập ≥ 2 fact; fact có trong pool và không dùng lại ở tập khác; `open_loop` tập k nhắc câu hỏi tập k+1; tập cuối không có open loop; tiêu đề ≤ 60 ký tự
- [x] Tác vụ nền `series_plan` (`gateway/tasks.py`, `@kind`, argv từ tham số đã kiểm tra) + CLI `uv run python -m gateway.series_plan <sid> [--feedback …]`
- [x] API (`Depends(guard)`): `POST /api/series` · `GET /api/series` · `GET /api/series/{sid}` · `PUT /api/series/{sid}/plan` (sửa khi chưa chạy) · `POST /api/series/{sid}/action` `approve_plan | cancel`
- [x] Ước tính trước khi chạy: N × thời gian / token trung bình của các job đã xong (`usage.py`, `job_timing`), giới hạn ngày → số ngày
- [x] UI: mục **Series** trong sidebar (`routes.js`, `views/SeriesView.js`); danh sách series; form tạo (chủ đề, số tập 3–10 mặc định 5, độ dài, đối tượng, nhân vật, giọng, 1 bài nhạc chung / AI, engine & model, ☑ Tự duyệt, ☑ Duyệt kế hoạch — cả hai mặc định bật, dòng ước tính); trang kế hoạch: sửa tiêu đề / câu hỏi / thứ tự, thêm / bớt tập, *Duyệt & chạy*
- [x] Test: `tests/test_series.py` (tạo, QA kế hoạch từng lỗi, API), UI unit (form, trang kế hoạch)

Ghi chú S1: lõi ở `studio/series.py` (prompt, parse, QA, apply, sửa, duyệt), gọi model ở `gateway/series_plan.py` (local-ai hoặc `claude -p`, token vào `projects/_series/<sid>/usage.jsonl`), skill `skills/directors/series_plan.md`. Duyệt kế hoạch → trạng thái *Đã duyệt — chờ chạy* (S2 tạo các tập).

### S2 — Chạy series
- [x] `start_next(sid)`: tạo job tập k qua `runner.handle(video …)` + brief từ kế hoạch (`topic` = tiêu đề tập, `goal` = xem phần tiếp / tập cuối: follow, `duration_s`, `audience`); ghi `projects/<job>/series.json` (`series`, `n`, `total`, `prev`, `next`)
- [x] Research của tập: `research_brief.json` = fact của tập lấy từ pool (validate) → bước Research hoàn tất không gọi model (ghi chú "từ research chung của series")
- [x] Chép cài đặt series vào job: `voice.json`, nhân vật (`character.attach`), `engine_plan.json`, `auto_approve.json`, nhạc (bài chung → `preselect_music`; `library` → `pick_library_music`, chọn bài khi tới bước nhạc)
- [x] Runner: job của series xong (`_finish`) → `series.on_job_done` → `start_next`; job lỗi (`_fail`) → series `paused` + tin UI / LINE; huỷ job → series `paused`
- [x] Action `pause | resume | skip` (bỏ qua tập lỗi, chạy tập sau) · `cancel`
- [x] Khối **SERIES** trong prompt (local-ai + Claude):
  - [x] Góc video: góc của kế hoạch là `a1` + đề xuất (tự duyệt chọn đúng)
  - [x] Kịch bản: `Phần k/N`; tập trước (tiêu đề + câu kết THẬT từ script của job trước); câu hỏi tập sau; 1 câu nhắc ≤ 2 giây đặt sau hook; tập cuối: chốt series + CTA follow
  - [x] Cảnh: `style_bible` (look, bảng màu) của tập 1 cho các tập sau
  - [x] Caption: tiêu đề "Phần k/N: …", 1 hashtag series cố định, dòng "Phần trước / phần tiếp: (dán link khi đăng)"
- [x] QA thêm: kịch bản — open loop chứa ý chính câu hỏi tập sau (chặn, tập cuối thì không có open loop); caption — "Phần k/N" ở tiêu đề + hashtag series ở cả 3 nền tảng (chặn)
- [x] Test: end-to-end 3 tập giả lập (model + script giả, tự duyệt) chạy đúng thứ tự; tập 2 lỗi → series dừng, tập 3 chưa tạo; `skip` → tập 3 chạy; có / không `STUDIO_MAX_VIDEOS_PER_DAY`

Ghi chú S2: `gateway/series_run.py` — runner gọi `tick` mỗi vòng (đồng bộ trạng thái job của từng tập, tạo tập sau, tạm dừng khi tập lỗi / bị huỷ, báo LINE khi xong). Job tập có `projects/<job>/series_episode.json`; khối SERIES trong prompt Brief / Góc video / Kịch bản / Cảnh / Caption (`studio/series.prompt_block`), QA `script_issues` + `caption_issues`. Kế hoạch giờ cần **≥ 3 fact / tập** (research_brief của 1 job cần ≥ 3 fact). Trang Series: *Duyệt kế hoạch & chạy*, *Tạm dừng*, *Chạy tiếp*, *Bỏ qua tập lỗi*, trạng thái + tiến độ từng tập.

### S3 — Theo dõi
- [x] Trang chi tiết series: dòng thời gian các tập (thẻ video + `Phần k/N`, tập chưa tạo = "chờ"), tập đang chạy + tiến độ ảnh, tổng thời gian + token (cộng các job + lần lập kế hoạch), ước tính xong
- [x] Nút *Tạm dừng / Chạy tiếp / Bỏ qua tập lỗi / Huỷ series*; *Sao chép caption cả bộ* theo thứ tự đăng
- [x] Video của tôi: nhãn `📺 S01 · 2/5` trên thẻ, lọc theo series (`#/videos?series=S01`); drawer job: dòng "Tập 2/5 của series … · trước #… · sau #…"
- [x] LINE: tin khi series dừng (tập nào, vì sao) và khi xong (N video, tổng thời gian, link UI)
- [x] Test API + UI unit

Ghi chú S3: `GET /api/series/{sid}` có `jobs` (trạng thái, ảnh đại diện, thời gian, token từng tập) + `totals` (máy / tổng thời gian, token cả series gồm lần lập kế hoạch, còn ~phút); `GET /api/series/{sid}/captions` = caption các tập đã xong theo thứ tự; `GET /api/jobs?series=S01`; thẻ job có `series` {id, n, total, prev_job, next_job}. Tin LINE khi tạm dừng (S2) và khi xong (số tập, thời gian máy, token).

### S4 — Bổ sung
- [x] Thêm / bớt / đổi thứ tự tập khi series đang chạy (chỉ các tập chưa tạo)
- [x] Sửa tập đã xong (bản nháp) → cảnh báo open loop / câu nhắc của tập kề có thể lệch
- [x] Lệnh LINE `series <chủ đề> | <số tập>`
- [x] Chặn theo ngân sách token / $ (khi dùng model trả phí)

Ghi chú S4: sửa kế hoạch khi đang chạy = `series.edit_running` (tập đã làm giữ nguyên ở đầu, chỉ gửi các tập chưa tạo; open loop lệch của tập đã làm = lưu ý); `series.link_warnings` đọc trực tiếp script các job (trang Series + drawer job); LINE `series <chủ đề> | <số tập> | <đối tượng> | <giây>` → tác vụ lập kế hoạch → tin danh sách tập + nút *Duyệt & chạy* / *Hủy series* (`action=series&series=S01&do=…`), `series` = danh sách; `settings.max_tokens` (form tạo + nút *đổi* ở trang Series) → hết thì tạm dừng trước tập kế tiếp (`paused_reason: budget`, báo LINE).

Bổ sung sau S4 (2026-11-23): **tập lỗi tự chạy lại** — `settings.auto_retry` (0–3, mặc định 2), chờ `RETRY_DELAY_S` = 60 giây giữa các lần (`gateway/series_run.py`), số lần đã chạy lại ở `episodes[].retries`; vẫn lỗi → `settings.on_fail`: `pause` (mặc định) | `skip`. Job bị người huỷ không tự chạy lại. Series có sẵn (không có cài đặt) dùng mặc định 2 lần / tạm dừng.

## 9. S5 — Series truyện (truyện hư cấu nhiều tập, 2026-11-24)

**Vì sao:** series cũ chỉ có 1 kiểu là kiến thức có nguồn (mỗi tập 1 câu hỏi + ≥ 3 fact có URL, kịch bản "Sự thật thứ hai…").
Nhập một ý tưởng truyện (vd S03–S05 "chàng trai ngu dốt và cơ hội đổi đời vì tiểu thư nhà họ phạm") thì model bị ép
vào khung đó → ra 5 bài tâm lý học (hiệu ứng hào quang, EQ, networking), không có cốt truyện.

**Cách làm:** `settings.mode` = `facts` (mặc định; series cũ không có trường này) | `story`. Mỗi tập vẫn là 1 job bình thường.

| Phần | Series kiến thức | Series truyện (`studio/story.py`) |
|---|---|---|
| Kế hoạch | `research_pool.json` + `fact_ids` mỗi tập | `story_bible.json` (`schemas/story_bible.schema.json`: logline, thể loại, giọng, bối cảnh, 2–6 nhân vật có `look` tiếng Anh, kết truyện, quy tắc) + `beats` (3–6 diễn biến) mỗi tập, `fact_ids = []` |
| Skill lập kế hoạch | `skills/directors/series_plan.md` | `skills/directors/series_story.md` (đường cong mở đầu → leo thang → đảo chiều → kết; `question` = điều người xem muốn biết, **tuỳ chọn**; `open_loop` = cliffhanger — tiết lộ / tình huống treo / thoại bỏ lửng, **không bắt buộc là câu hỏi**) |
| QA kế hoạch | fact đủ / không lặp; mỗi tập có câu hỏi; open loop k nhắc ≥ 2 từ khoá câu hỏi / tiêu đề tập k+1 (chặn) | bible đúng schema, `look` tiếng Anh ≥ 8 từ, tên không trùng, 3–6 beats, không fact, tập 1 … N−1 có cliffhanger (chặn); câu hỏi không bắt buộc; lưu ý (không chặn): beats không nhắc nhân vật nào, cliffhanger không có ≥ 2 từ của tiêu đề / câu hỏi / beats tập sau (`story.follows`). Chung: đủ N tập, không trùng tiêu đề (câu hỏi nếu có), tập cuối không open loop |
| Research của tập | fact của tập từ pool | `research_brief.story` (bible + beats của tập + `previously` các tập trước; `ending` chỉ ở tập cuối), `facts = []`. Schema `research_brief`: ≥ 3 fact chỉ bắt khi không có `story` (`if/else`) |
| Brief | — | `tone` theo truyện, `constraints` = truyện hư cấu, không số liệu, giữ nhân vật / diễn biến |
| Góc video | a1 = góc kế hoạch | a1 = cách kể của kế hoạch, a2 = kể qua mắt nhân vật thứ 2, a3 = mở bằng khoảnh khắc gay cấn rồi kể lại |
| Kịch bản | `script.md` + rules của manifest | biến thể `story:` của stage script trong `pipelines/shorts-viral.yaml` → `skills/directors/story_script.md` + rules truyện (`story.stage_spec`, dùng ở prompt Claude và local-ai). Giữ các `kind` của schema: hook = mở giữa tình huống, value = cảnh truyện, open_loop = cliffhanger dẫn vào tập sau (prompt đưa tiêu đề, câu hỏi nếu có, beat đầu của tập sau). QA kịch bản chỉ chặn khi thiếu open_loop, không bắt hỏi lại câu hỏi tập sau; *cảnh báo lệch* khi sửa tập đã xong cũng dùng `story.follows` |
| QA kịch bản | điểm nguồn / con số | truyện: không chấm nguồn / con số (số trong truyện là của truyện), `sources` có ghi → lưu ý (không chặn). Các mục còn lại như cũ (hook ≤ 5s, beat ≤ 8s, thời lượng, câu ngắn) |
| Cảnh / caption | — | khối SERIES đưa nhân vật của truyện vào `style_bible.characters` (chép nguyên văn `look`); caption kể như phim ngắn, mô tả YouTube có "Truyện hư cấu, nhân vật không có thật."; mục *Nguồn nghiên cứu* = "Truyện hư cấu — không dẫn số liệu" |
| UI / API | — | form *Loại series*; `POST /api/series {mode}`; `GET /api/series/{sid}` có `story`; trình sửa kế hoạch có ô *Diễn biến* (mỗi dòng 1 beat), nhãn *Câu hỏi kịch tính* / *Cliffhanger*; khung *Bối cảnh truyện* (kết truyện gập lại) |

Chưa làm: lệnh LINE `series` chỉ tạo series kiến thức; chưa có giọng riêng cho từng nhân vật (1 giọng TTS kể cả truyện, thoại ghi rõ ai nói).
Test: `tests/test_series.py` (QA kế hoạch truyện, apply, research tập, khối prompt, stage_spec, QA kịch bản, sửa beats), `tests/test_api.py::test_series_api_story_mode`, UI unit (form, trình sửa beats, bối cảnh truyện).

**Sửa kèm (2026-11-24) — engine rơi về Agent chat.** S03 / S04 không chọn engine → lấy mặc định của máy = *chat* → series
được tạo rồi mới `plan_failed`. Gốc: `scripts/dev.sh` chỉ tìm `<local-ai-agent>/chat.sh`, còn local-ai-agent ≥ 0.1.1 để ở
`scripts/chat.sh` → máy có local-ai-agent vẫn bị coi là *chat*. Giờ `dev.sh` hỏi `gateway.local_agent.chat_script()` (biết cả
hai chỗ); engine thật của lần lập kế hoạch tính ở một chỗ (`series.plan_engine`) — là *chat* thì **từ chối ngay**: `POST /api/series`
(400), tác vụ `series_plan` (lập lại kế hoạch), lệnh LINE `series …`, kèm cách sửa (`series.CHAT_BLOCK`); form Series hiện cảnh
báo đỏ khi engine đang chọn / mặc định là *Agent chat*. Cần chạy lại `./run.sh` để máy nhận chế độ *local*.

**Lập kế hoạch bằng Agent chat (2026-11-25):** thay cho từ chối — `POST /api/series` với engine *chat* vẫn tạo series (không
tác vụ, `chat: true`), form bỏ tick *Tự duyệt các tập* (bước sáng tạo của tập cũng chờ agent chat). `GET /api/series/<sid>` trả
`plan_chat` {agent_prompt, answer_file} khi engine là chat và còn lập được kế hoạch (`replan_blocker` trống): prompt ngắn để dán
vào agent chat — agent chạy `gateway.series_plan <sid> --print-prompt` (đề bài = `series.prompt`, sau lần chưa đạt kèm bản trước +
lỗi QA; được tra web), ghi `projects/_series/<sid>/plan_answer.md`, nộp `--answer` → `series_plan.submit` (parse → `series.review`
→ `apply`, như 1 vòng của model; chưa đạt → `plan_failed` + `plan_issues`). Agent không chạy được lệnh: `GET …/plan/prompt` (đề bài
đầy đủ) + `POST …/plan/answer {text}` (dán câu trả lời). *Lập lại kế hoạch* / *Đổi loại* / *Đổi engine → chat* với Agent chat:
chỉ lưu góp ý, không tác vụ; *Đồng ý sửa theo đề xuất* trả 409. LINE `series …` vẫn từ chối (không dán prompt được trên LINE).

**Nhãn trình sửa kế hoạch (2026-11-24):** bỏ chữ chuyên môn — kiến thức: *Câu hỏi chính của tập* · *Góc kể* · *Câu nhắc tập
trước (tuỳ chọn)* · *Câu hỏi dẫn sang tập k*; truyện: *Điều người xem muốn biết (tuỳ chọn)* · *Cách kể / cảm xúc* · *Diễn biến* ·
*Câu nối tập trước (tuỳ chọn — trống thì model tự viết từ cliffhanger)* · *Cliffhanger → tập k*. Mỗi ô có 1 dòng gợi ý. Tập 1 không có
ô nhắc tập trước, tập cuối không có ô câu kết (QA đòi trống). Truyện không còn lưu ý "chưa có câu nhắc tập trước".

**Đổi loại series (2026-11-24):** nút *Đổi sang series truyện / kiến thức* ở trang chi tiết — chỉ khi **chưa có tập nào được
làm** (draft · review · approved · plan_failed, không job nào, không đang lập kế hoạch). `POST /api/series/{sid}/action
{action: set_mode, mode, feedback?}` → `series.set_mode`: kế hoạch cũ (series.json, research_pool.json / story_bible.json,
plan_answer.log) cất ở `projects/_series/<sid>/versions/plan/<id>/`, kế hoạch + tên + hashtag xoá, về *draft*, rồi chạy tác vụ
lập kế hoạch mới (kèm góp ý). Giữ nguyên mọi cài đặt (số tập, độ dài, giọng, nhạc, engine & model, tự duyệt, ngân sách).
Engine *chat* → từ chối trước khi xoá gì. Dùng cho series tạo nhầm loại (vd S06 tạo bằng server cũ, chưa có chế độ truyện).

**Đổi engine / model của series (2026-11-24):** trang chi tiết có dòng *🧠 Engine & model* + nút *đổi* (mọi trạng thái trừ
done / cancelled). `POST /api/series/{sid}/action {action: set_engine, engine, model, claude_model, replan?}` →
`series_run.set_engine`: đổi `settings` (dùng cho lần lập kế hoạch + các tập chưa làm); tập đã tạo nhưng chưa chạy / đang lỗi
cũng ghi `engine_plan.json` mới (bấm *Chạy tiếp* ở job đó); tập đang chạy / đã xong giữ model cũ. Ô *Lập lại kế hoạch ngay*
(khi chưa làm tập nào; mặc định bật khi kế hoạch lỗi). Engine thành *chat* → 400. **Lỗi provider tạm thời** (503 / 5xx / 429 /
timeout / quá tải) khi lập kế hoạch: tự gọi lại sau 30 s rồi 90 s (`gateway/series_plan.TRANSIENT`) trước khi `plan_failed`;
vẫn lỗi → thông báo chỉ tới nút đổi model.

**Lưu ý kèm đề xuất (2026-11-24):** QA kế hoạch trả thêm `advice` (lưu ở `series.json` → `plan_advice`: `id` a1…, `episode`,
`text` = vấn đề + hậu quả, `fix` = đề xuất cho người đọc, `instruction` = việc model phải làm). Có đề xuất: cliffhanger không
dẫn vào tập sau (đề xuất: giữ cliffhanger, thêm vào đầu tập sau 1 diễn biến trả lời nó; nhân vật mới → thêm vào bối cảnh),
diễn biến không có tên nhân vật (viết lại cho rõ ai làm gì), series kiến thức thiếu câu nhắc tập trước (viết 1 câu ≤ 15 âm
tiết). Trang Series: mỗi lưu ý là 1 thẻ *⚠ vấn đề · 💡 Đề xuất* + **Đồng ý sửa theo đề xuất** (hoặc *Đồng ý tất cả*) →
`POST /api/series/{sid}/action {action: fix_advice, advice: [a1…]}` → tác vụ `series_plan --fix=a1,…`: model nhận kế hoạch
hiện tại + chỉ dẫn, **chỉ sửa đúng chỗ đó**, QA như thường, về *chờ duyệt* (kể cả khi tắt duyệt kế hoạch). Sửa không được
(model lỗi / QA chưa đạt) → kế hoạch giữ nguyên, vẫn duyệt được, kèm 1 dòng lý do. Chỉ khi chưa có tập nào được làm; đã có tập →
đề xuất để sửa tay.

**Model dự phòng (2026-11-24):** `settings.fallback_models` — lập kế hoạch + mọi tập tự chuyển model khi model chính lỗi 503 /
quá tải / hết quota (chi tiết `docs/ENGINE-PLAN.md` §11). Dòng *🧠 Engine & model* hiện “· dự phòng: …”; hộp *đổi* đề xuất sẵn
1 model mạnh khác cùng tài khoản + 1 model mạnh ở nhà cung cấp khác.

**Nhân vật & phác thảo (2026-11-24):** `series.json → outline` (≤ 12000 ký tự, form tạo series + khung *Nhân vật & phác thảo của bạn*
ở trang chi tiết: *Lưu* / *Lưu & lập lại kế hoạch* — `POST /api/series/{sid}/action {action: set_outline, outline, replan?}`). Prompt
lập kế hoạch có mục **PHÁC THẢO CỦA TÁC GIẢ — BÁM SÁT** trước skill: giữ đúng tên / vai / tính cách / ngoại hình / diễn biến / cách chia
tập / kết, chỉ tự nghĩ phần trống (series kiến thức: dàn ý / ghi chú). QA: tên nhân vật liệt kê đầu dòng trong phác thảo (`Tùng: …`,
`- Vy (22 tuổi) – …`, `Tên: Khôi`; `studio/story.outline_names`) mà bối cảnh truyện không có → lưu ý kèm đề xuất (không chặn). Chọn file: nút *📄 Chọn file* → `PUT /api/outline/extract?name=` (thân = file, ≤ 2 MB) → chữ của .txt / .md / .docx (`studio/outline_file.py`, chỉ thư viện chuẩn; .docx có DOCTYPE / ENTITY bị từ chối) điền vào ô (Thay / Thêm vào cuối); không lưu file.
