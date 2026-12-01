# ADR-0049: Video truyện lồng tiếng tiếng Anh (ô "Ngôn ngữ" khi tạo video)

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "đưa file docs/prompts/story_en.md vào phần mô tả và chủ đề bằng tiếng anh thì có làm ra được truyện lồng tiếng bằng tiếng anh không ?" → "Soạn ADR") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** (2026-12-07, chủ dự án — chat: "Duyệt ADR-0049") — 3 câu hỏi mở theo mặc định; bước tiếp: spike Kokoro (mục 6, `docs/spikes/en-tts.md`) trước khi code TTS
> Liên quan: SPEC "Ngoài phạm vi" (tính năng mới chưa có ở nguồn → cần mục nhật ký), [ADR-0043](0043-video-type-on-create.md) (truyện lẻ), [ADR-0048](0048-outline-on-single-video.md) (sườn), [ADR-0011](0011-deploy-profiles-capabilities.md) (capability), AGENTS.md quy tắc 3 (tải model = người dùng chạy)

## Bối cảnh

Studio hiện chỉ làm video **tiếng Việt**, gắn ở nhiều tầng:

| Tầng | Hiện tại |
|---|---|
| Brief | `services/orchestrator/job.py` luôn ghi `"language": "vi"` (schema có trường, chưa ai đọc) |
| Bước sáng tạo | skill / rule (`skills/directors/*.md`, `pipelines/shorts-viral.yaml`) viết bằng tiếng Việt và đòi lời thoại tiếng Việt |
| Giọng đọc | `tts.provider: vieneu` (fallback `zerotts`): TTS tiếng Việt; `TTS_PROVIDERS = ("vieneu", "zerotts")` |
| Độ dài | `tts.syllables_per_s: 4.75` (đo VieNeu ở P0); `count_syllables` đếm từ — với tiếng Anh ra số **từ**, cần tốc độ riêng |
| Phụ đề | Whisper `align.language: vi` |
| QA | chấm hook (`services/qa/hookscore.py`) theo công thức tiếng Việt; caption truyện bắt câu "Truyện hư cấu, nhân vật không có thật." |
| Caption / hashtag | skill `package.md` tiếng Việt |

File `docs/prompts/story_en.md` của chủ dự án là một **prompt mẫu cho chatbot** (truyện 550–650 chữ kết bằng cliffhanger, prompt thumbnail, prompt video 15–20 s cho Grok / Kling / Runway / Hailuo, truyện 1.800 chữ, gói Facebook), dài 8.397 ký tự và còn chỗ trống `[PASTE THE ORIGINAL STORY HERE]` — không dùng trực tiếp làm chủ đề / sườn được; các ý hay của nó (hook 3 giây đầu, twist có manh mối cài trước, giữ ngoại hình nhân vật) đưa vào skill (mục 3).

## Phương án đã cân nhắc

### Phạm vi đợt 1

| | Phạm vi | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Chỉ **📖 Truyện ngắn hư cấu, video lẻ** có tiếng Anh | Đúng nhu cầu; truyện không cần nguồn → ít tầng phải đổi (không research nguồn, không QA số liệu) | Kiến thức / series / hoạt hình tiếng Anh để sau |
| B | Mọi loại video (Kiến thức, Truyện, series, Hoạt hình) | Đủ một lần | Gấp 3–4 lần việc: research nguồn tiếng Anh, chấm hook, QA số liệu, kế hoạch series, giọng puppet — khó nghiệm thu một lần |

### Cách cho model viết tiếng Anh

| | Cách | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Giữ skill tiếng Việt, thêm **khối "NGÔN NGỮ ĐẦU RA: English"** vào prompt các bước (như khối sườn ADR-0048) + rule riêng cho tiếng Anh trong manifest | Một bộ skill, sửa một chỗ; model (Qwen / Claude) đọc hướng dẫn tiếng Việt viết tiếng Anh tốt | Model nhỏ đôi khi lẫn tiếng Việt → QA phải bắt (mục 5) |
| B | Bộ skill tiếng Anh riêng (`skills/directors/en/*.md`) | Prompt thuần một ngôn ngữ | Hai bộ skill phải giữ khớp mỗi lần sửa |

### Giọng đọc tiếng Anh (TTS chạy trên máy)

| | TTS | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | **Kokoro-82M** (model nhỏ ~82M tham số, nhiều giọng Anh-Mỹ / Anh-Anh, giấy phép Apache-2.0 — kiểm lại ở spike) làm provider `kokoro` | Nhẹ, chạy CPU được trên M1 và WSL2; giấy phép cho phép kênh kiếm tiền | Thêm 1 model phải tải (người dùng chạy); chưa đo tốc độ / chất lượng |
| B | XTTS-v2 / F5-TTS | Giọng tự nhiên, nhân bản giọng | Giấy phép model **không cho thương mại** (CPML / CC-BY-NC) → loại vì kênh có kiếm tiền |
| C | TTS trả tiền (ElevenLabs / OpenAI…) qua `media.api` | Chất lượng cao, không tải model | Tốn tiền mỗi video; `media.api` mặc định tắt, cần trần ngân sách (ADR-0014) |
| D | VieNeu đọc tiếng Anh | Không thêm model | VieNeu là TTS tiếng Việt — chưa có bằng chứng đọc tiếng Anh tự nhiên; spike thử cho chắc |

## Quyết định (đề xuất: phạm vi A · cách viết A · TTS A, spike trước khi code TTS)

1. **App — màn Tạo video**: ô **Ngôn ngữ** (🇻🇳 Tiếng Việt mặc định · 🇬🇧 English) — đợt 1 chỉ hiện khi Loại = 📖 Truyện ngắn hư cấu. Chọn English: ô *Giọng đọc* liệt kê giọng Kokoro; *Ý tưởng truyện* và *Sườn* (ADR-0048) nhập tiếng Anh hay tiếng Việt đều được. Giao diện app, tin LINE, tóm tắt từng bước gửi chủ studio **vẫn tiếng Việt**; chỉ nội dung video (lời đọc, phụ đề, chữ trên cảnh, caption) là tiếng Anh.
2. **API** `POST /api/jobs` (`NewJob`, `libs/contracts`): thêm `language: "vi" | "en"` (mặc định `vi`, giá trị lạ → 422); `en` không đi với `mode` khác `story` hoặc `pipeline: animation` → 400 (đợt 1). Ghi `brief.language`; bước intake giữ nguyên (thêm vào `BRIEF_FIXED`). Không gửi = như cũ (golden P-2 / P-4 không đổi).
3. **Prompt**: `series.prompt_block` (cả local / Claude API / Claude CLI / chat) thêm khối **"NGÔN NGỮ ĐẦU RA: ENGLISH"** cho intake · research · proposal · script · scene_plan · package khi `brief.language == "en"`: mọi chữ khán giả thấy / nghe (narration, subtitle_text, title, hook, chữ trên text_card, caption, hashtag) viết tiếng Anh tự nhiên (không dịch word-by-word); tên nhân vật giữ như tác giả đặt; `line/<stage>.txt` vẫn tóm tắt tiếng Việt cho chủ studio. Skill `story_single.md` / `story_script.md` thêm các ý của `story_en.md` áp cho **cả hai ngôn ngữ**: hook ở 3 giây đầu bằng một sự kiện / đối đầu / phát hiện cụ thể, twist có manh mối cài từ trước (không trùng hợp ngẫu nhiên), giữ ngoại hình nhân vật giữa các cảnh — *(xem câu hỏi mở 1)*.
4. **Giọng · độ dài · phụ đề**:
   - `services/media/tts.py`: provider `kokoro` (chỉ dùng cho job `language: en`; job tiếng Việt giữ VieNeu); `TTS_PROVIDERS` thêm `kokoro`; Kho giọng có danh sách giọng Kokoro. Cài model = lệnh người dùng chạy (`./scripts/tts.sh install kokoro` hoặc nút trong Kho giọng — whitelist OpsTask, đánh dấu GPU nếu cần), thuộc capability **`media.local_models`** đã có (tắt ở `hosted` như VieNeu) — không thêm capability mới.
   - Cấu hình theo ngôn ngữ: `tts.en.voice`, `tts.en.words_per_s` (đo ở spike) — QA độ dài và ngân sách lời thoại của prompt script dùng **từ/giây** cho `en`, **âm tiết/giây** cho `vi`.
   - Whisper: `align.language` lấy từ `brief.language`.
5. **QA**:
   - Script tiếng Anh: chặn khi narration có chữ tiếng Việt có dấu (model lẫn ngôn ngữ) → model sửa lại.
   - Chấm hook (`hookscore`) theo công thức tiếng Việt: với `en` chỉ báo, không chặn (đợt 1).
   - Caption truyện tiếng Anh: bắt câu "Fictional story. Characters are not real." thay câu tiếng Việt.
6. **Spike trước khi code TTS** (`docs/spikes/en-tts.md`): người dùng cài Kokoro trên WSL2 (và M1 khi có), agent đo: thời gian đọc 60 s lời, từ/giây, RAM, nghe thử 3 giọng; thử thêm VieNeu đọc một đoạn tiếng Anh (phương án D). Không đạt → ADR mới chọn C.
7. **Test**: app (Jest: ô Ngôn ngữ chỉ ở Truyện, body có `language`, giọng Kokoro khi `en`), bff (422 / 400, `brief.language`), creative (khối ngôn ngữ trong prompt, không có khi `vi`), media (chọn provider theo ngôn ngữ, từ/giây), qa (bắt chữ tiếng Việt trong script `en`, câu caption tiếng Anh), E2E tạo truyện tiếng Anh.
8. **Tài liệu**: SPEC nhật ký, PLAN (dòng mới), `docs/COMMANDS.md` (cài Kokoro), `apps/app/COVERAGE.md`, `docs/port/BASELINE.md` "Khác biệt có chủ ý", MAP.

## Câu hỏi mở (agent đề xuất mặc định trong ngoặc)

> **Đã trả lời 2026-12-07** — chủ dự án (chat: "Tôi đồng ý cả 3"): theo cả 3 mặc định. Câu 1 làm ngay cho truyện tiếng Việt (series + video lẻ), không chờ ADR này: xem SPEC nhật ký 2026-12-07 "kỹ thuật kể chuyện".

1. Các ý của `story_en.md` (hook 3 giây, twist có manh mối, giữ ngoại hình) áp cho **cả truyện tiếng Việt** hay chỉ tiếng Anh? *(Cả hai — là kỹ thuật kể chuyện chung.)*
2. Kết truyện: truyện lẻ của studio **kể trọn và có kết** (ADR-0043); `story_en.md` dừng ở cliffhanger + "Full story in the first comment". Giữ kể trọn? *(Giữ kể trọn; kiểu "phần 2 ở comment" là tính năng khác.)*
3. Hồ sơ kênh có trường `language` mặc định (kênh tiếng Anh tự chọn English)? *(Để đợt sau; đợt 1 chọn theo từng video.)*

## Hệ quả

- Có video truyện ngắn lồng tiếng Anh, phụ đề và caption tiếng Anh; quy trình duyệt / LINE / app giữ nguyên tiếng Việt.
- Thêm 1 model TTS trên máy (tải một lần); `hosted` không làm được video tiếng Anh cho tới khi có TTS qua `media.api` (như VieNeu).
- Khác nguồn (AI-film-studio chỉ tiếng Việt) → ghi ở BASELINE.md; golden không đổi vì mặc định `vi`.
- Kiến thức / series / hoạt hình tiếng Anh: ADR sau, dùng lại ô Ngôn ngữ, khối prompt và TTS của ADR này.
