# Phương án: chọn Claude hoặc local-ai-agent (Ollama + API provider) cho bước sáng tạo

Trạng thái: **P1, P2, P3 xong** (2026-11-22) · P4 chưa làm. Liên quan: `gateway/local_agent.py`, `gateway/runner.py`, `studio/engine.py`, `~/local-ai-agent`.

## 1. Hiện trạng

### AI-film-studio
- 6 bước sáng tạo (Brief, Research, Góc video, Kịch bản, Cảnh, Caption) do **một** engine làm cho cả gateway, chọn lúc bật `./run.sh`: `claude` (`claude -p`, không chọn model) · `local` · `chat`.
- `local` = `subprocess` gọi `~/local-ai-agent/scripts/chat.sh -m <line.local_model> -- <prompt>`.
- `chat.sh` **chỉ gọi Ollama** (`ollama run`). Phải gỡ word-wrap/ANSI của `ollama run` (`unwrap_ollama`).
- Không chọn được model theo job hay theo bước. `projects/<job>/engines.json` mới ghi *engine* đã làm.

### local-ai-agent (0.1.1)
- **API provider**: Gemini, Groq, OpenRouter, Hugging Face, Cohere, Meta. Key nằm trong `.logs/api-providers.json` (chmod 600). Hiện có 7 account, khoảng 1.200 model.
- Chọn model bằng **chuỗi**: `qwen3:8b` = Ollama, `api:<account_id>:<model_id>` = API provider (`api_providers.parse_model_selection`).
- Sẵn có:
  - danh sách model kèm phân loại: `GET /api/providers/models` (`coding_fit`, `workflow_ok`, hạn mức ⛔/⏳, `free`), `GET /api/system/models`;
  - xử lý lỗi provider trong `tools/llm_client.py`: chờ 429, tự hạ `max_tokens`, bỏ tham số bị từ chối;
  - ghi hạn mức (`tools/quota.py`);
  - bộ chọn model 2 cấp trên UI: **Nguồn (Local / từng account) → Model**.
- Gateway `:8888` (`scripts/dev_ui.sh`) có 4 tab: Tasks · Chat · API Providers · System.
- Gọi API provider hiện chỉ có qua **phiên chat** (`POST /api/chats/{name}/message`, SSE). Đường này có 3 vướng:
  - giữ lịch sử phiên (20 tin gần nhất), không phù hợp cho các lần gọi độc lập của pipeline;
  - không dùng cơ chế chờ 429 của `llm_client`;
  - không ghi hạn mức.

### Rủi ro bảo mật cần sửa trước
`:8888` bind `0.0.0.0`, CORS `*` và **không có xác thực**. Vì vậy:
- máy khác trong LAN, hoặc
- bất kỳ trang web nào đang mở trong trình duyệt

đều gọi được chat bằng key API trả phí của bạn. Key không bị lộ qua `/api/providers/accounts` (đã lọc `api_key`), nhưng **dùng ké** được.

## 2. Mục tiêu
1. Chọn **engine**: Claude **hoặc** local-ai.
2. Nếu chọn local-ai: chọn **model** của local-ai (Ollama hoặc bất kỳ model API nào đã thêm), theo 3 mức:
   1. **mặc định** cho cả studio;
   2. **theo job** (lúc Tạo video);
   3. **theo lần chạy** (nút làm lại một bước).
3. local-ai-agent có tab **AI Film** để quản lý phần "model cho flow làm video".
4. Biết bước nào đã làm bằng engine/model nào, và tốn bao lâu.

## 3. Kiến trúc đề xuất

```text
AI-film-studio (nguồn sự thật: bước nào dùng engine/model nào)
  runner / stage.sh / nút UI
     │ engine = claude ──────────► claude -p [--model sonnet|opus|haiku]       (như hiện nay, thêm chọn model)
     │ engine = local-ai ────────► POST http://127.0.0.1:8888/api/complete     (MỚI, không lưu phiên)
     │                               {model: "qwen3:8b" | "api:<acc>:<model>", prompt, client:"ai-film", job, stage}
     │                               ↳ lỗi kết nối + model Ollama → dự phòng chat.sh như hiện nay
     ▼
local-ai-agent (nguồn sự thật: model nào tồn tại, key, hạn mức)
  /api/complete → llm_client (chờ 429, hạ max_tokens…) → Ollama hoặc provider
               → ghi .logs/ai-film-calls.jsonl (job, bước, model, giây, token, lỗi) + quota
  tab "AI Film" ← đọc/ghi cấu hình định tuyến qua API của AI-film-studio, đọc nhật ký gọi
```

**Vì sao chia như vậy:**
- AI-film-studio là bên chạy pipeline. Nó cần biết trước bước sau dùng gì (QA, số lần thử, đường ghi file), nên **giữ quyết định định tuyến**.
- local-ai-agent đã có key, danh mục model, hạn mức và xử lý lỗi provider, nên **giữ phần gọi model**.
- Không chép key sang dự án video.

Model API cũng chỉ trả **chữ** (không tự ghi file như `claude -p`). Vì vậy engine `local-ai` đi đúng đường của chế độ `local` hiện nay:
- `write_outputs` → kiểm schema → QA → gửi lỗi cho model sửa;
- `fit_script`, `apply_character`.

Không cần viết lại phần này.

## 4. Thay đổi cụ thể

### P1 — local-ai-agent: API gọi model không lưu phiên + khoá cửa
- `POST /api/complete`:
  - Nhận: `{model, prompt | messages, think?, max_tokens?, timeout_s?, client?, job?, stage?}`.
  - Trả: `{ok, text, model, elapsed_s, usage?, error_kind?: auth|quota_day|quota_minute|context|network|model, error?}`.
  - Dùng `llm_client` cho cả Ollama lẫn API.
- `python -m tools.complete --model … < prompt.txt`: cùng chức năng dạng CLI (dùng khi gateway không chạy). `chat.sh -m api:…` chuyển sang gọi CLI này.
- Nhật ký `.logs/ai-film-calls.jsonl`: không lưu nội dung prompt, chỉ độ dài, để tránh phình file và lộ dữ liệu.
- **Bảo mật:**
  - bind `127.0.0.1` (trừ khi đặt `UI_HOST`);
  - CORS chỉ `http://localhost:*` / `127.0.0.1:*`;
  - `/api/complete` cần header `X-Agent-Token` (đọc từ `.env.dev` `AGENT_API_TOKEN`; AI-film-studio đọc cùng biến trong `.env` của nó).
- Test: Ollama giả, provider giả (429 → chờ, 401 → `error_kind=auth`), sai token → 401.

### P2 — AI-film-studio: chọn engine + model
- **Cấu hình** (`config/studio.yaml`, giữ tương thích `line.creative_mode` / `line.local_model`):
  ```yaml
  creative:
    engine: claude            # claude | local-ai | chat  (env STUDIO_CREATIVE_MODE vẫn ghi đè)
    claude_model: ""          # "" = mặc định của Claude CLI | sonnet | opus | haiku
    model: ""                 # local-ai: "" = Ollama tự chọn theo máy | "qwen3:8b" | "api:<acc>:<model>"
    stages: {}                # tuỳ chọn, theo bước: {research: {engine: local-ai, model: "api:…:gemini-…"}}
  ```
- **Theo job:** `projects/<job>/engine_plan.json` (engine, model, theo bước), ghi lúc Tạo video, sửa được trong job. Thứ tự ưu tiên khi chạy một bước: **lần chạy > job theo bước > job > config theo bước > config**.
- `local_agent.run_local_agent(prompt, timeout, model)`: gọi `/api/complete`. Gặp lỗi kết nối và model là Ollama thì dự phòng `chat.sh`. Gặp `quota_day` / `auth` thì dừng job với lý do rõ ràng (`model_quota`, `model_auth`), giống `claude_quota` hiện nay. `quota_minute` thì local-ai-agent đã tự chờ.
- `engines.json` ghi thêm **model thật** và thời gian của từng bước. Nhãn dưới mỗi bước trên UI hiện dạng "Gemini · gemini-3.5-flash-lite".
- **API mới:**
  - `GET /api/engines/models`: gộp Claude (sonnet/opus/haiku), Ollama đã cài, model API (proxy `GET :8888/api/providers/models`). Chỉ giữ model sinh chữ (bỏ TTS/embedding/ảnh), có cache 5 phút.
  - `PUT /api/config/creative`: sửa đúng dòng như `tts.voice`, giữ comment.
  - `PUT /api/jobs/{id}/engine`.
- **UI (component `EnginePicker`, bộ chọn 2 cấp giống local-ai-agent):**
  - *Trạng thái*: chọn mặc định (thay cho bảng "Ai làm bước nào" chỉ để xem).
  - *Tạo video*: chọn cho job.
  - *Công cụ* của job: "Chạy bước bằng [model]" thay cho "Chạy bằng model local".
  - Ẩn hoặc làm mờ model ⛔ hết hạn mức ngày, và model có token/phút quá nhỏ so với prompt của bước. Prompt research/kịch bản khoảng 6–12k token: Groq free 6–8k TPM không chạy nổi.
- Test: chọn engine theo thứ tự ưu tiên; dự phòng `chat.sh`; lỗi hạn mức → job tạm dừng; picker escape; config giữ comment.

### P3 — local-ai-agent: tab "AI Film"
Một tab mới bên cạnh Tasks · Chat · API Providers · System:

| Khối | Nội dung |
|---|---|
| Kết nối | AI-film gateway `:8080` sống không, chế độ hiện tại, job đang chạy (bước nào, engine/model nào), nút **Mở AI-film UI** |
| Định tuyến model | Bảng 6 bước sáng tạo × (engine, model) dùng bộ chọn 2 cấp sẵn có. **Lưu** = gọi `PUT /api/config/creative` của AI-film (server→server qua `127.0.0.1`, AI-film vẫn là nơi lưu). Có preset: "Tiết kiệm (Ollama)", "Nhanh (Gemini Flash)", "Chất lượng (Claude cho Kịch bản + Cảnh)" |
| Nhật ký gọi | Từ `.logs/ai-film-calls.jsonl`: job · bước · model · thời gian · token · lỗi/429 · số lần thử QA. Lọc theo job/model, tổng theo model (đếm lần gọi, % lỗi, thời gian trung bình) |
| So sánh model (A/B) | Chọn một job mẫu + một bước (vd Kịch bản), chạy cùng prompt với 2–3 model **không ghi vào job**. Xem kết quả, điểm QA kịch bản, thời gian. Chọn được thì **Dùng cho bước này** |

Không đưa nút tạo/duyệt video vào tab này. Phần đó vẫn ở UI AI-film, để không có 2 nơi điều khiển cùng một job.

### P4 — tinh chỉnh (sau khi chạy thật)
- Gợi ý model theo bước, dựa trên nhật ký: tỷ lệ qua QA ngay lần đầu, thời gian.
- Ước tính chi phí theo job: OpenRouter có giá theo token; Gemini/Groq free thì chỉ đếm hạn mức.
- Research bằng model API **không có web**: vẫn chỉ dùng nguồn trong prompt, giữ nguyên quy tắc "mọi số liệu phải có nguồn".

## 5. Đã chốt (2026-11-22, theo đề xuất)
1. **Nơi lưu định tuyến**: AI-film-studio (`config/studio.yaml` → `creative`, job → `engine_plan.json`). Tab AI Film của local-ai-agent đọc/ghi qua API của AI-film.
2. **Theo bước**: có ngay từ P2 (`creative.stages`, và theo bước trong `engine_plan.json`).
3. **Claude chọn được model**: `claude_model` = mặc định | sonnet | opus | haiku.
4. **Provider bên ngoài**: không giới hạn provider nào. Khi chọn model API, UI ghi rõ "dữ liệu job (chủ đề, research, kịch bản) gửi tới <provider>".

## 6. Thứ tự và khối lượng
| Giai đoạn | Dự án | Việc chính |
|---|---|---|
| P1 ✅ | local-ai-agent | `/api/complete` + CLI + nhật ký + token/bind/CORS + test — xong 2026-11-22 (xem dưới) |
| P2 ✅ | AI-film-studio | config `creative`, `engine_plan.json`, gọi `/api/complete`, `EnginePicker` ở 3 nơi, `engines.json` có model + test |
| P3 ✅ | local-ai-agent | tab AI Film: kết nối, định tuyến (ghi qua API AI-film), nhật ký, A/B |
| P4 | cả hai | gợi ý model, chi phí |

P1 → P2 dùng được ngay (chọn model trong AI-film). P3 làm sau, vì cần P1 (nhật ký) và P2 (API định tuyến).

## 7. P1 đã làm (local-ai-agent, 2026-11-22)
Code của local-ai-agent sinh ra từ `scripts/bootstrap.sh` (`tools/`, `gateway/` bị gitignore). Mọi thay đổi nằm trong `bootstrap.sh` rồi trích ra bằng `tests/extract_generated.py`. 323 test qua.

- `tools/complete.py`: `complete(prompt | messages, model, think, temperature, client, job, stage)` → `{ok, text, model, model_label, elapsed_s, usage, error_kind, error}`, không ném lỗi.
  - `error_kind` ∈ `auth · credit · quota_day · quota_minute · context · model · network · timeout · error`.
  - CLI: `.venv/bin/python -m tools.complete -m <model> [--json] "câu hỏi"` (đọc stdin chỉ khi là pipe/file).
- `POST /api/complete` (`gateway/routes_complete.py`):
  - header `X-Agent-Token` = nội dung `~/local-ai-agent/.logs/complete-token` (tự tạo khi gateway khởi động, chmod 600) hoặc `AGENT_COMPLETE_TOKEN` trong `.env.dev`;
  - `timeout_s` (5–7200);
  - nhãn `client/job/stage` theo `^[A-Za-z0-9._:/-]{0,80}$`.
- Nhật ký `~/local-ai-agent/.logs/complete-calls.jsonl` + `GET /api/complete/calls?client=ai-film`: không có nội dung prompt.
- `chat.sh -m api:<account>:<model> "câu hỏi"` → `tools.complete` (chưa hỗ trợ phiên `-s`).
- Bảo mật:
  - `dev_ui.sh` nghe `127.0.0.1` (`UI_HOST` để đổi);
  - CORS chỉ `localhost / 127.0.0.1 / [::1]`.

Đổi so với đề xuất: biến token là `AGENT_COMPLETE_TOKEN` (tránh nhầm với `AGENT_API_KEY` của MCP), nhật ký tên `complete-calls.jsonl` (dùng chung mọi client, lọc theo `client`).

**P2 dùng:** AI-film đọc token từ `<line.local_agent_dir>/.logs/complete-token`. Model lấy từ `GET :8888/api/providers/models` + `GET :8888/api/system/models`. Gọi `POST :8888/api/complete` với `client: "ai-film", job, stage`.

## 8. P2 đã làm (AI-film-studio, 2026-11-22)
- **Chọn engine/model** (`studio/engine.py`):
  - `resolve(job, stage, cfg, override)` theo thứ tự lần chạy > job·bước > job > config·bước > config > máy, tách riêng cho engine / model local / model Claude. Trả cả nguồn (`source`, `model_source`).
  - Kế hoạch theo job: `projects/<job>/engine_plan.json`.
  - Config: khối `creative:` trong `config/studio.yaml`, ghi lại cả khối, đọc lại kiểm tra rồi mới lưu.
- **Gọi model** (`gateway/local_agent.complete`):
  - `POST <local_agent_url>/api/complete`, token đọc từ `<local_agent_dir>/.logs/complete-token` hoặc `STUDIO_LOCAL_AGENT_TOKEN`.
  - Gateway không chạy + model Ollama → `scripts/chat.sh`. Model API → báo cách bật `dev_ui.sh`.
  - `/no_think` bị bỏ khỏi prompt khi gọi model API.
  - Sửa luôn lỗi: `chat.sh` đã chuyển vào `scripts/` từ local-ai-agent 0.1.1, AI-film trước đây không tìm thấy.
- **Runner:**
  - mỗi bước sáng tạo dùng engine/model đã resolve;
  - Claude chạy `claude -p --model <sonnet|opus|haiku>`;
  - lỗi `quota_day`/`credit` → job tạm dừng `model_quota` (chạy lại theo `limits.resume_time`); `auth` → `model_auth`;
  - `engines.json` ghi model thật đã chạy.
- **`stage.sh run … --model <model>`**, tác vụ `stage_run` nhận `model`. Model API không vào hàng đợi GPU.
- **API:**
  - `GET /api/engines[?refresh=true]`: Claude, Ollama, model API của local-ai-agent. Bỏ model không sinh chữ và model hết credit; ⛔ hết quota ngày thì không chọn được. Cache 60s.
  - `PUT /api/config/creative`.
  - `PUT /api/jobs/{id}/engine`.
  - `POST /api/jobs` nhận `engine/model/claude_model`.
  - `GET /api/jobs/{id}` có `engine_plan` và `planned` cho từng bước.
- **UI:** bộ chọn `EnginePicker` (Engine → model Claude, hoặc Nguồn → Model; model API có cảnh báo dữ liệu gửi ra ngoài), dùng ở:
  - *Trạng thái → Engine & model* (mặc định + riêng từng bước, kèm "→ sẽ dùng gì, theo đâu");
  - *Tạo video*;
  - bảng job (*Engine & model của job*, và model cho lần chạy ở nút "Chạy bằng model local");
  - nhãn dưới mỗi bước hiện model sẽ dùng hoặc đã dùng.
- Chưa có UI đặt riêng từng bước **cho một job** (API có sẵn).

## 9. P3 đã làm (2026-11-22)
- **AI-film:** `POST /api/lab/try {job, stage, model}` (`gateway/lab.py`) chạy thử 1 bước sáng tạo bằng model local-ai, **không ghi gì vào job**.
  - Cùng prompt với runner, cùng cách đọc câu trả lời (`local_agent.extract_outputs`, tách khỏi `write_outputs`).
  - Chấm: schema từng output, QA kịch bản (điểm, lỗi chặn), tỉ lệ cảnh ảnh AI.
  - Mỗi lần chỉ chạy 1 lượt thử. Cần job đã có input của bước. Nhãn trong nhật ký gọi: `lab:<bước>`. Claude không thử được vì `claude -p` tự ghi file.
- **local-ai-agent:** tab **AI Film** + `gateway/routes_film.py`. Gọi API AI-film từ server (lấy cookie qua `/api/session`; địa chỉ `AIFILM_URL`).
  - Trạng thái AI-film (runner, mặc định, quota, link mở UI).
  - **Định tuyến** mặc định + 6 bước bằng bộ chọn 2 cấp có sẵn của local-ai-agent. Preset Tiết kiệm / Nhanh / Chất lượng. Lưu = `PUT /api/config/creative` của AI-film.
  - **So sánh A/B** 2–3 model lần lượt, nút *Dùng cho bước này*.
  - **Nhật ký gọi** theo model: lần gọi, % thành công, thời gian TB, token, số lần thử ở lab, lỗi gần nhất.

## 10. Phân loại model theo bước (2026-11-22)
`studio/model_fit.py` phân loại model theo tên:
- **Ẩn hẳn** model không viết chữ: TTS, embedding, rerank, ảnh / video, nhạc (Lyria), live / realtime, transcribe, robotics / computer-use / agent, guard, `:batch`.
- **"Không nên"**: model chuyên dịch, chuyên ngôn ngữ khác, thị giác, đa phương tiện (omni), code, nhập vai.
- Phần còn lại xếp hạng **mạnh** (pro / opus / sonnet / ≥ 27B…), **nhanh** (flash / lite / mini / haiku / 10–26B) hoặc **nhỏ** (≤ 9B / tiny / nano).

Mỗi bước cần một loại: **mạnh** cho Research, Góc video, Kịch bản, Cảnh; **nhanh** cho Brief, Caption.

Bộ chọn model (AI-film và tab AI Film của local-ai-agent):
- chia nhóm **✓ Nên dùng / ◐ Dùng được / ✗ Không nên** *cho đúng bước đó*, kèm lý do và cờ (thử nghiệm, free, cũ / bị giới hạn);
- dưới ô chọn có 1 dòng đánh giá model đang chọn;
- chọn chung cho mọi bước thì xét theo bước khó nhất (Kịch bản / Cảnh).

**Ô Nguồn** cũng xét theo bước:
- mỗi nguồn ghi số model hợp bước đó (`— ✓n · ◐m`);
- Ollama đứng đầu, rồi đến nguồn có nhiều model "nên dùng" nhất;
- nguồn không có model hợp bước đó nằm cuối (ghi rõ "không có model hợp bước này");
- tab AI Film còn ẩn nguồn mà AI-film không có model nào dùng được.

Ô chọn có độ rộng cố định (lưới cột), không còn co giãn theo tên model.

## 11. Model dự phòng (2026-11-24)

**Vì sao:** S06 — `gemini-3.1-flash-lite` trả `503 Service Unavailable` từ `generativelanguage.googleapis.com` (Google quá tải
model đó) trên **cả hai** tài khoản Gemini từ ~19:00; đổi tài khoản không giúp, phải đổi **model** / nhà cung cấp.

**Cấu hình** `fallback_models` (≤ 3 model local-ai, thử lần lượt; `engine.check_fallbacks`) — lớp đầu tiên có danh sách thắng:
lần chạy > job (`engine_plan.json`) > config (`creative.fallback_models`). Không theo từng bước. Chỉ áp cho engine *local*.
Series: `settings.fallback_models` (form tạo + *Engine & model → đổi*), dùng cho lần lập kế hoạch và chép vào `engine_plan.json`
của mỗi tập (`series_run._setup_episode` / `set_engine`). Trang *Trạng thái & cấu hình → Engine & model*: ô *Model dự phòng*
(lưu `creative.fallback_models`; lưu không gửi danh sách thì giữ danh sách cũ).

**Khi nào chuyển** (`local_agent.complete`): lỗi mà model khác có thể không gặp — `engine.should_switch`: 503 / 5xx / 429 /
timeout / quá tải **và** hết quota ngày / credit của tài khoản đó. Sai key / lỗi khác: không chuyển (báo như cũ). Chuyển ngay,
không chờ; mọi lần gọi (cả lần lỗi) đều tính token (`usage.record`). `ctx["fallback_note"]` → runner ghi 1 dòng log, `engines.json`
ghi model thật đã chạy; kế hoạch series ghi lưu ý “Lập bằng model dự phòng — …”. Chờ 30 s / 90 s rồi gọi lại
(`series_plan`, `engine.is_transient`) chỉ cho lỗi tạm thời — 503 / 5xx / 429 / quá tải — sau khi cả chuỗi model đều lỗi.
**Timeout không chờ, không gọi lại** (lần gọi đó đã tốn trọn thời gian chờ, tới 30 phút với model local): chỉ chuyển model
dự phòng; hết model thì `plan_failed` kèm gợi ý *Engine & model → đổi*.

**Giao diện:** mỗi ô dự phòng là đúng bộ chọn của model chính (`EngineFields` localOnly: *Nguồn ▾ → Model ▾*, nhóm Nên dùng / Dùng được / Không nên, dòng độ hợp, lưu ý gửi dữ liệu ra nhà cung cấp); tên ô `<prefix>fallback_<i>_model`.

**Đề xuất sẵn** (UI `suggestFallbacks`, khi chưa đặt): 1 model *mạnh* khác cùng tài khoản (model khác = sức chứa khác) + 1 model
*mạnh* ở **nhà cung cấp khác** (Google quá tải không kéo theo nó). Người dùng đổi / bỏ rồi bấm Lưu.

**Bảng job — đổi model khi hết quota (2026-11-24):** trước đây bảng job tải lại mỗi 5 giây khi job chưa xong (kể cả *tạm dừng*)
và vẽ lại cả ô Engine & model → lựa chọn chưa lưu nhảy về model cũ (job 0017 hết quota gemini-3.5-flash, không đổi được). Giờ
form engine có thay đổi chưa lưu thì không vẽ lại (`formChanged`, như form ảnh / giọng). Job *tạm dừng / lỗi*: nút **Lưu & chạy
tiếp** (lưu model + gửi `resume`), dòng nhắc khi dừng vì hết quota / bị từ chối, và ô *Model dự phòng* của riêng job
(`engine_plan.json` → `fallback_models`; chưa có ở job lẫn config thì đề xuất sẵn).
