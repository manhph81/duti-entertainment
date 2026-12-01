# Giọng · ảnh · nhạc: chọn nguồn (máy hoặc model API của local-ai-agent)

Trước đây giọng đọc, ảnh, nhạc chỉ làm trên máy (VieNeu, Z-Image mflux, ACE-Step / thư viện nhạc), giọng là một
`tts.voice` cho cả máy. Kế hoạch này cho chọn giọng theo job / nhân vật, rồi thêm model **API** (Gemini, OpenRouter —
account nằm trong local-ai-agent) cho ảnh và nhạc. Phần chữ (research → caption) đã có: [ENGINE-PLAN.md](ENGINE-PLAN.md).

## Các bước

| Bước | Nội dung | Trạng thái |
|---|---|---|
| **V1** | Giọng theo job (`voice.json`) → theo nhân vật (`voice` trong `character.json`) → config. Ô *Giọng* trong form làm lại, trang Nhân vật. Đổi giọng = đổi bước Giọng · ảnh · nhạc (bản nháp, các bước sau "chưa làm") | ✅ `studio/voice_choice.py` |
| **V2** | Gọi thử 1 ảnh + 1 đoạn nhạc bằng model API: API trả về dạng gì, free tier có cho không, mất bao lâu, ảnh tham chiếu giữ mặt An tốt không | ⛔ đã thử 2026-11-22: **không account nào tạo được** (free tier Gemini = 0, OpenRouter cần số dư ≥ $1) — xem kết quả bên dưới |
| V3 | local-ai-agent: `POST /api/media` (token như `/api/complete`) + danh sách model ảnh / nhạc trong `/api/models` | chờ account trả phí |
| V4 | AI-film: nguồn ảnh *Z-Image (máy)* / *model API* theo job và theo lần làm lại; hash ảnh có nguồn + model | chờ account trả phí |
| V5 | AI-film: nguồn nhạc thứ 3 *Lyria (API)* bên cạnh ACE-Step và thư viện; vẫn qua bước cắt đoạn | chờ account trả phí |

## V2 — gọi thử (bạn chạy, có thể tính tiền)

Web UI local-ai-agent (`http://127.0.0.1:8888`) → tab **AI Film** → mục *Thử model ảnh / nhạc (V2)*: 4 nút gọi thử
(1 ảnh Gemini · 2 ảnh + mặt An · 3 nhạc Lyria · 4 ảnh OpenRouter, trừ credit — chỉ khi Gemini báo lỗi), kết quả hiện ngay bên dưới.
CLI tương đương, chạy trong `~/local-ai-agent`: `.venv/bin/python -m tools.media list` / `probe …`.
Kết quả mỗi lần ở `.logs/media/<thời điểm>-<kind>-<model>/`: file ảnh / audio, `response.json`, `result.json`.

### Kết quả lần thử 2026-11-22

| Lần | Model | Account | Kết quả |
|---|---|---|---|
| 1 | `gemini-3.1-flash-image` | Gemini · Archie | HTTP 429 — `free_tier_requests, limit: 0` |
| 2 | `gemini-2.5-flash-image` + ảnh An | Gemini · 43K14 | HTTP 429 — `limit: 0` |
| 3 | `gemini-3.1-flash-lite-image` + ảnh An | Gemini · 43K14 | HTTP 429 — `limit: 0` |
| 4 | `google/gemini-3.1-flash-image` | OpenRouter · Archie | HTTP 402 — cần số dư ≥ $1.00 cho output ảnh / video |
| 5 | `lyria-3-clip-preview` | Gemini · Archie | HTTP 429 — `limit: 0` |

Kết luận: free tier của Google **không có hạn mức** (0) cho model ảnh và Lyria — không phải "hết lượt hôm nay", ngày mai
cũng vậy. Muốn dùng: bật billing cho project Google AI Studio của 1 key Gemini, hoặc nạp ≥ $1 cho OpenRouter (người dùng
tự làm). Lỗi giờ báo đúng loại: `no_free_tier` / `credit` (tools/media.py). Câu 2–5 dưới đây vẫn chưa có lời đáp.

Cần biết sau V2:
1. Model ảnh nào chạy được với account nào (Gemini free tier hay báo `quota_day` / `limit: 0`; OpenRouter trừ credit).
2. Ảnh có đúng 9:16 không, mất bao giây.
3. Với `--ref` (ảnh An): mặt có giống An hơn Z-Image không LoRA không.
4. Lyria: trả về định dạng gì (wav / mp3), dài bao nhiêu giây (bản *clip* có thể ngắn hơn 60 s → cần ghép / lặp).
5. Lỗi `request` (HTTP 400) = model không nhận kiểu yêu cầu: gửi `response.json` / `result.json` để chỉnh `tools/media.py`.

## Quyết định cần chốt sau V2 (đề xuất)

- **Ảnh API giữ mặt nhân vật bằng ảnh tham chiếu** (không có seed / LoRA). Ảnh An là ảnh AI → được gửi đi (AGENTS.md).
- **Mặc định vẫn là máy**; model API chọn theo job hoặc lần làm lại, kèm cảnh báo "gửi prompt + ảnh tham chiếu ra ngoài" và ước tính chi phí.
- **Nhạc Lyria đi qua bước cắt** như ACE-Step (`assets/music/music_source.*` → `music.wav`), ghi nguồn + model vào `music.json`.
- **Điều khoản**: nhạc / ảnh AI của Google có watermark SynthID; kiểm tra điều khoản đăng mạng xã hội trước khi dùng cho video thật.
