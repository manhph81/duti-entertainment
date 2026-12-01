# Spike: giọng đọc tiếng Anh trên máy (ADR-0049 §6)

> Ngày mở: 2026-12-07 · Trạng thái: **chờ người dùng chạy** · Liên quan: [ADR-0049](../adr/0049-english-story-video.md)

## Câu hỏi cần trả lời

1. Kokoro-82M cài được trên WSL2 (và M1 khi có), trên máy native **và** trong stack `docker compose` không?
2. Đọc 60 s lời mất bao lâu (RTF), RAM đỉnh bao nhiêu, CPU hay GPU?
3. **Từ/giây** thực tế (→ `tts.en.words_per_s` cho QA độ dài và ngân sách lời của prompt script).
4. Giọng nào nghe tự nhiên cho truyện kể (3 giọng: `af_heart` nữ Mỹ · `am_michael` nam Mỹ · `bf_emma` nữ Anh).
5. Phương án D: VieNeu đọc tiếng Anh có dùng được không (để so).
6. Giấy phép: model Apache-2.0 — xem lại thẻ model `hexgrad/Kokoro-82M` trên Hugging Face lúc cài.

## Cách cài (giống VieNeu — ADR-0040)

- Gói chạy trong môi trường tạm `uv run --with …`, **không** thêm vào `pyproject.toml` / `/opt/venv`:
  `kokoro>=0.9.4` + `soundfile` + `psutil` + wheel `en_core_web_sm` 3.8.0 (biến `KOKORO_PKG` / `KOKORO_SPACY` trong
  `scripts/lib/env.sh`). Wheel spaCy đưa sẵn vì G2P `misaki` sẽ tự `pip install` model lúc dùng lần đầu — việc này hỏng
  trong env tạm của uv và venv chỉ đọc của image.
- Model (~330 MB) tải từ Hugging Face vào `HF_HOME` (máy: `~/.cache/huggingface`; Docker: `/app/models/hf-home`).
- Docker: gói vào `UV_CACHE_DIR=/app/models/uv-cache` → volume `duti-models`, **giữ qua mỗi lần `docker compose up`**;
  image `studio` thêm `espeak-ng` (apt) cho từ lạ / tên riêng. Không cần cài trước: lần đầu dùng tự cài, như VieNeu.
- Kéo theo `torch` (Linux x86: bản CUDA ~2.5 GB lần đầu) — tính vào thời gian cài.

## Lệnh (người dùng chạy — AGENTS.md quy tắc 3)

| Bước | WSL2 / macOS | Docker (compose) |
|---|---|---|
| 1. Cài | `./scripts/tts_en.sh install` | `docker compose up -d --build` (image mới có espeak-ng) rồi `docker compose exec gateway ./scripts/tts_en.sh install` |
| 2. Đo | `./scripts/tts_en.sh spike` | `docker compose exec gateway ./scripts/tts_en.sh spike --no-vieneu` |

Dấu hiệu thành công: `✔ Kokoro sẵn sàng` (cài) · 3 dòng `✔ <giọng>: …s audio in …s (RTF …), … words/s` và
`projects/_tts_en/result.json` (đo). Lỗi: gửi `projects/_tts_en/run.log`.

## Kết quả (agent ghi sau khi người dùng báo)

| Máy | Thiết bị | Giọng | Lời (s) | Đọc (s) | RTF | Từ/giây | RAM đỉnh (MB) | Nghe thử |
|---|---|---|---|---|---|---|---|---|
| WSL2 | | af_heart | | | | | | |
| WSL2 | | am_michael | | | | | | |
| WSL2 | | bf_emma | | | | | | |
| Docker | | af_heart | | | | | | |
| WSL2 | VieNeu (D) | — | | | | | | |

## Kết luận

*(chưa có — đạt: RTF < 1 trên CPU, ≥ 1 giọng nghe tự nhiên → code provider `kokoro`; không đạt → ADR mới chọn phương án C của ADR-0049)*
