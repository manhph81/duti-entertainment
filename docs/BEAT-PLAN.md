# Tách beat: gửi 1 bài nhạc, nhận lại beat (bỏ lời, vỗ tay, tạp âm)

Tab mới **Tách beat** trên web UI: kéo thả 1 file nhạc (mp3 / wav / m4a / flac / ogg) **hoặc dán link YouTube** → studio tách ra **beat**
(phần nhạc đệm) và bỏ tiếng hát / lời nói, tiếng vỗ tay / đám đông, tạp âm nền. Nghe thử bản gốc · beat · phần đã bỏ
ngay trên trang, tải về, hoặc đưa beat vào **Thư viện nhạc** để dùng cho video.

Chạy trên máy (GPU nếu có), không gửi file lên dịch vụ ngoài. Giống giọng đọc game / Whisper: công cụ nằm trong venv
riêng, cài 1 lần.

## Nguồn: link YouTube → mp3

Như các trang "YouTube → mp3", nhưng chạy trên máy bằng **yt-dlp** (Unlicense, cài trong cùng venv). Không dùng trang
tải bên ngoài, vì các trang đó nhiều quảng cáo / mã độc. `studio/tools/beat_fetch.py` làm phần này:
- Chỉ lấy **mã video 11 ký tự** từ link (`youtube.com/watch?v=…`, `youtu.be/…`, `/shorts/…`, `m.` / `music.youtube.com`) rồi
  dựng lại `https://www.youtube.com/watch?v=<mã>`. Link playlist / kênh / trang khác bị từ chối. Không truyền nguyên
  chuỗi người dùng nhập cho yt-dlp.
- 1 video, ≤ 15 phút, không phải live, ≤ 200 MB → `<data_dir>/_beat/_in/<tên> [<mã>].mp3`. Cùng video thì không tải lại.
- YouTube cần một JavaScript runtime để giải mã: yt-dlp tự dùng deno; không có deno thì dùng node (`--js-runtimes node`).
  YouTube đổi cách chặn liên tục, nên lỗi tải thì cập nhật yt-dlp (`./scripts/beat_trial.sh install` chạy lại có `--upgrade`).
- **Chỉ dùng cho video bạn có quyền:** video của chính bạn, Creative Commons, nhạc đã mua giấy phép. Điều khoản YouTube
  không cho tải video của người khác. UI ghi rõ điều này cạnh ô dán link.

Trên UI: dán link → **Lấy nhạc** (tác vụ nền, hiện tên + thời lượng, nghe thử) → **Tách beat**. Có thêm nút gộp
*Lấy nhạc + tách beat* chạy liền 2 bước.

## Cách tách (chốt ở B0)

| Bước | Làm gì | Model / công cụ |
|---|---|---|
| 1 · Chuẩn hoá | ffprobe kiểm tra file thật là audio, ≤ 15 phút → wav 44.1 kHz stereo | ffmpeg |
| 2 · Bỏ lời | Tách thành *nhạc đệm* + *giọng* | **Demucs v4 `htdemucs`** (Meta, MIT), chế độ nhanh (fp16, `shifts 1`): ~14 s / bài 4 phút trên RTX 3050 — chốt ở B0 |
| 3 · Bỏ vỗ tay, đám đông (tuỳ chọn, mặc định tắt) | Chạy trên nhạc đệm của bước 2, giữ bass < 150 Hz | model *Crowd* (MDX-Net) qua `audio-separator` |
| 4 · Giảm tạp âm (tuỳ chọn, mặc định tắt) | Ù, xì, tiếng nền của bản thu kém, giữ bass < 150 Hz | model *DeNoise* qua `audio-separator`, hoặc ffmpeg `afftdn` nhẹ |
| 5 · Xuất | `beat.wav` + `beat.mp3` (320 kbps), chặn đỉnh −1 dBTP (không đổi độ to), file phần đã bỏ để nghe so sánh | ffmpeg |

Giới hạn cần nói rõ trên UI:
- Tách bằng AI **không sạch 100%**. Chỗ hát to hoặc vỗ tay trùng nhịp trống có thể còn vết hoặc làm méo trống.
  Bản thu live và bản thu điện thoại khó nhất.
- Với GPU 6 GB (RTX 3050), bài 3 phút ước khoảng 20–40 s ở chế độ *Nhanh*, 1–3 phút ở *Chất lượng cao*. Chỉ chạy CPU
  (Mac không CUDA) thì lâu hơn nhiều. Các con số này là ước lượng, đo lại ở B0.
- **Bản quyền:** beat tách từ bài hát của người khác **vẫn là của tác giả bài đó**. Dùng trong video đăng TikTok /
  YouTube có thể bị Content ID chặn. Khi đưa vào thư viện nhạc phải chọn nguồn (*bài của tôi* / *có giấy phép* /
  *chỉ dùng riêng*), ghi vào `.licence.json` như các bài đang có. Bài *chỉ dùng riêng* không được gợi ý cho job sẽ đăng.

## Các bước

| Bước | Nội dung | Trạng thái |
|---|---|---|
| **B0** | Thử nghiệm (**bạn chạy**, tải model ~ vài trăm MB): cài venv, tách 3 bài mẫu (bài pop có lời, bản live có vỗ tay, bản thu điện thoại) bằng 2–3 model, nghe so sánh → chốt model mặc định cho *Nhanh* / *Chất lượng cao*, đo thời gian + VRAM, kiểm tra giấy phép từng model. Lệnh: `./scripts/beat_trial.sh install` → `run <bài | link YouTube…>` → nghe `projects/_beat/_trial/<bài>/listen/`, số đo trong `report.md` | ✅ chốt Demucs (2 lần chạy, nghe thử) · chưa thử bản live |
| B1 | `studio/tools/beat.py`: `install` / `status` / `new` / `fetch` / `split` / `run` (venv `models/venvs/separator`, model trong `models/`), `<file|link> [--crowd] [--denoise]` (Demucs chế độ nhanh) → `projects/_beat/<id>/` (`source.*`, `beat.wav`, `beat.mp3`, `removed.mp3`, `beat.json`), validate theo `schemas/beat.schema.json`, kết quả qua `studio/result.py` (`--json`). Test với model giả (không tải model trong test) | ✅ 2026-11-30 |
| B2 | `scripts/beat.sh` + tác vụ nền `beat_split` trong `gateway/tasks.py` (`gpu=True`, `resource="beat:<id>"`, argv dựng từ id + lựa chọn đã kiểm tra) và `beat_install` | ✅ 2026-11-30 |
| B3 | API trong `gateway/api.py`, mọi endpoint `dependencies=[Depends(guard)]`: `PUT /api/beat/upload?name=` (raw body như `/music/upload`, ≤ 50 MB, đuôi + ffprobe) → id · `POST /api/beat/youtube {link}` → tác vụ nền `beat_fetch` (argv chỉ nhận mã video đã kiểm tra, `beat_fetch.video_id`) → id · `GET /api/beat` (danh sách + trạng thái cài) · `GET /api/beat/{id}` · file nghe / tải `GET /api/beat/{id}/file/{beat\|removed\|source}` (header như file job: `nosniff`, CSP sandbox, hỗ trợ Range) · `POST /api/beat/{id}/library` (chép vào thư viện nhạc + ghi chú + nguồn) · `DELETE /api/beat/{id}` (vào `_trash/`). Test trong `tests/test_api.py` | ✅ 2026-11-30 |
| B4 | UI: route `/beat` *Tách beat* (nhóm *Sáng tạo*, cạnh *Thư viện nhạc*) chỉ khai báo trong `ui/js/routes.js` · `ui/js/views/BeatView.js`: chưa cài → nút *Cài công cụ tách beat* + lệnh tương đương · ô kéo thả **hoặc ô dán link YouTube** (nút *Lấy nhạc* / *Lấy nhạc + tách beat*, ghi chú quyền sử dụng), chọn chế độ + 2 ô tuỳ chọn, nút *Tách beat* (tác vụ nền, xem log) · danh sách kết quả: 3 trình phát *Bản gốc / Beat / Phần đã bỏ*, tải mp3 / wav, *Đưa vào thư viện nhạc* (hộp chọn nguồn), xoá. API qua `ui/js/api.js`. Test `tests/test_ui.py` + `tests/ui/unit.mjs` | ✅ 2026-11-30 |
| B5 | Tài liệu: `docs/COMMANDS.md`, `MAP.md`, dòng lệnh trong `AGENTS.md`, README | ✅ 2026-11-30 |
| B0+ | Link YouTube → mp3: `studio/tools/beat_fetch.py` (yt-dlp, chỉ mã video, giới hạn 15 phút / 200 MB) + `./scripts/beat_trial.sh fetch <link>`, `run` nhận cả link. Test `tests/test_beat_fetch.py` | ✅ code · chờ thử thật |
| B6 *(sau, nếu cần)* | LINE: gửi file nhạc kèm chữ "tách beat" → studio trả link beat. Tách nhiều bài một lúc | chưa làm |

## Kết quả B0

### Lần 1 — 2026-11-30, 1 bài studio rap 4:12 (link YouTube), RTX 3050 6 GB, WSL2

| Model | Thời gian | VRAM thêm | Ghi chú |
|---|---|---|---|
| Demucs `htdemucs` | 29 s | 0,9 GB | nhanh nhất |
| MDX-Net Inst HQ3 | 93 s | — | **chạy bằng CPU** (lỗi cài đặt, đã sửa) |
| BS-RoFormer | 513 s | 1,7 GB | GPU nhưng fp32 + chồng 8 lượt: quá chậm |
| Crowd (bỏ vỗ tay) | ~76 s / lần | — | CPU (như trên) |
| DeNoise | ~22 s / lần | 1,1–1,3 GB | |

Đo trên file ra (độ to LUFS, năng lượng theo dải tần):
- Bài studio **không có vỗ tay**, nhưng pha *Crowd* vẫn bỏ đi phần to nhất ở **dưới 200 Hz (−22 dB) = bass / 808**: beat
  nhỏ đi 2,3 LU. Pha *DeNoise* cũng vậy (thêm −1,4 LU). Tức là 2 model này ăn mất bass của bài thu phòng.
- Sửa: **giữ bass** ở pha B/C (`--bass-guard 150`, mặc định): phần bị bỏ dưới 150 Hz được trả lại beat. Tính lại trên cùng
  file: bass bị bỏ còn −42 dB (từ −22), beat chỉ nhỏ đi 1,3 LU thay vì 2,3. Vẫn còn ăn một ít dải giữa → *Bỏ vỗ tay*
  nên **tắt mặc định**, chỉ bật cho bản thu live.
- ONNX chạy CPU vì `onnxruntime-gpu` không thấy `libcublasLt.so.13` / `libcurand.so.10`: thêm `nvidia-curand` vào
  `install` + `onnxruntime.preload_dlls()` trong script → đã kiểm tra: model `.onnx` nhận `CUDAExecutionProvider`.
  `report.md` có thêm dòng `onnx_gpu`.
- RoFormer: thử `BEAT_FAST=1` (fp16 + chồng 2 lượt; Demucs 1 lượt) để xem nhanh được bao nhiêu và có kém đi không.

### Lần 2 — 2026-11-30, cùng bài, `BEAT_FAST=1`, ONNX đã chạy GPU (`onnx_gpu: true`)

| Model | Lần 1 | Lần 2 (nhanh) | Khác biệt với lần 1 (null test) |
|---|---|---|---|
| Demucs | 29 s | **14 s** | −44 dB (beat −12 dB) → không nghe ra |
| MDX-Net Inst HQ3 | 93 s (CPU) | **24 s** (GPU, 2,2 GB) | −81 dB → như nhau |
| BS-RoFormer | 513 s | **114 s** (1,1 GB) | −48 dB → không nghe ra |
| Crowd | 76 s | **21 s** | |
| DeNoise | 22 s | 20 s | |

- Chế độ nhanh (fp16, chồng 2 lượt) **không làm kém đi** mà nhanh hơn 2–4,5 lần → dùng luôn cho cả 2 chế độ.
- So 3 model với nhau: MDX-Net và RoFormer gần giống nhau (khác −35 dB); Demucs khác hơn (−26 dB, beat to hơn 1,5 dB =
  giữ lại nhiều hơn, có thể còn sót lời). Cần nghe để biết bên nào sạch hơn.
- Có giữ bass: pha *Crowd* trên bài studio còn bỏ đi 1,2 LU (dải giữa), pha *DeNoise* chỉ 0,2 LU.

**Chốt 2026-11-30 (nghe thử đoạn rap to nhất, cùng độ to):** **Demucs `htdemucs`** sạch lời nhất trong 3 model —
cũng nhanh nhất (14 s) và giấy phép MIT rõ ràng. Dùng chế độ nhanh. MDX-Net / BS-RoFormer không dùng. *Bỏ vỗ tay* và
*Giảm tạp âm*: tuỳ chọn, **tắt mặc định**, có giữ bass (150 Hz); chưa thử trên bản live.

Chưa có: bản live có vỗ tay, bản thu điện thoại, đánh giá bằng tai, — không cần giấy phép MDX-Net / RoFormer nữa (không dùng).

## Câu hỏi cần chốt

1. **Model:** ✅ Demucs `htdemucs`, chế độ nhanh (một chế độ, không cần chọn *Nhanh* / *Chất lượng cao*). Có thể
   thử `htdemucs_ft` (bản tinh chỉnh, chậm ~4 lần) sau nếu cần sạch hơn.
2. **Có giữ phần đã bỏ (lời, vỗ tay) không?** Đề xuất: giữ 1 file `removed.mp3` để nghe kiểm tra, xoá cùng kết quả.
3. **Tự dọn sau bao lâu?** Đề xuất: không tự xoá. Trang có nút xoá, kèm dung lượng đang dùng.
4. **Tách thêm trống / bass riêng (4 phần)?** Đề xuất: chưa làm. Chỉ beat + phần đã bỏ, thêm sau nếu cần.

## Chọn model tách (2026-12-02)

Ngoài Demucs (mặc định), có thêm 3 model để bạn chọn ở ô **Model** cạnh nút *Tách beat*:

| Key | Model | Ghi chú |
|---|---|---|
| `demucs` | Demucs v4 `htdemucs` (MIT) | mặc định · nhanh (~15 s / bài 4 phút) · nghe ở B0: sạch lời nhất |
| `demucs_ft` | Demucs v4 `htdemucs_ft` (MIT) | bản tinh chỉnh · kỹ hơn, chậm ~4 lần · lần đầu tải model ~300 MB |
| `mdx` | `UVR-MDX-NET-Inst_HQ_3` | nhạc đệm dày · ~25 s (B0) |
| `roformer` | `BS-Roformer-Viperx-1297` | tách mịn · ~2 phút (B0) |

- Mỗi model tách xong được **giữ thành một bản** (`versions/<key>/beat.flac · beat.mp3 · removed.mp3`, FLAC ≈ ½ wav).
  Tách lại cùng model thì thay bản cũ của model đó; bản của model khác vẫn còn.
- Thẻ bài có khung **So sánh các bản tách**: nghe beat / phần đã bỏ của từng bản, **Dùng bản này** → bản đó thành beat
  (`beat.*`), video karaoke làm lại, lần chấm sau so với giọng gốc của bản đó (vài giây, không tách lại).
- Bài tách trước khi có bản: lần tách bằng model khác đầu tiên giữ nó lại thành bản Demucs.
- CLI: `./scripts/beat.sh split <id> --model mdx` · `./scripts/beat.sh use <id> demucs`.
- MDX-Net / RoFormer: giấy phép của file model chưa rõ (cộng đồng UVR) — dùng riêng trên máy; Demucs là MIT.
