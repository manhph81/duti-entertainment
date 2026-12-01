# ADR-0054: Làn `model` riêng cho bước sáng tạo gọi model qua mạng — render / dựng không còn xếp hàng sau lượt gọi model của job khác

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-09**

## Bối cảnh

### Chuyện đã xảy ra (job 0058 và 0059, 2026-12-09)
Nguồn: `projects/_traces/2026-12-09.jsonl` (ADR-0031), `projects/0059/usage.jsonl`.

| Giờ (UTC) | Job 0058 (Agent chat, hoạt hình) | Job 0059 (engine `local`, model `api:…:gemini-3.7-flash`) |
|---|---|---|
| 05:29:40 – 05:31:10 | | research (1 lượt gọi model, 88 s) |
| 05:31:10 – 05:31:38 | voices (24 s) → compose (4 s) | |
| 05:31:38 – 05:34:36 | **chờ** | proposal (178 s) |
| 05:34:37 – 05:37:51 | **chờ** | script (2 lượt, 72 s + 122 s) |
| 05:37:51 – 05:39:59 | **chờ** | animation_plan (122 s) |
| 05:39:59 – 05:41:32 | **chờ** | voices → compose → render (67 s) |
| 05:41:33 – 05:42:37 | render (64 s) | |

Render của 0058 (64 s CPU) chờ **gần 10 phút**. Suốt thời gian đó máy không bận gì nặng: các lượt của 0059 chỉ chờ
câu trả lời của Gemini qua mạng, không dùng GPU, gần như không dùng CPU.

### Vì sao
- **Làn `runner` chỉ chạy 1 activity một lúc** (`services/orchestrator/temporal_worker.py`: worker của mỗi làn có
  `ThreadPoolExecutor(1)` + `max_concurrent_activities=1`, giữ đúng "một luồng runner" của nguồn — ADR-0022/0023).
- **Từ G4.2b, mỗi stage là một activity** (`begin`, `step_<kind>`, ADR-0023). Activity của các job cùng xếp vào hàng
  `orchestrator-runner`.
- **Hàng của Temporal không bảo đảm thứ tự đến trước làm trước** (task queue có nhiều partition). Trace cho thấy rõ:
  - lúc 05:31:34, compose của 0058 chạy trước proposal của 0059, dù proposal vào hàng từ 05:31:10;
  - ngược lại, sau đó render của 0058 thua liền 4 lượt của 0059.
  
  Một bước ngắn có thể thua nhiều lượt liền.
- **Phân làn hiện nay** (`_snapshot`): bước sáng tạo trên engine `chat` → làn `agent` (chỉ giao việc, tức thì); mọi
  thứ khác → làn `runner`. Gồm cả bước sáng tạo gọi model qua mạng:
  - engine `local` với model `api:…` (local-ai-agent → nhà cung cấp API);
  - engine `claude` (CLI `claude`) và `claude_api` (ADR-0013).
  
  Mỗi lượt các bước này mất 1–3 phút, có lượt tới `api_timeout_s`.
- **GPU không phải lý do:** `Runner._stage_needs_gpu` đã trả `False` cho bước sáng tạo dùng model `api:`. Chỉ Ollama
  trên máy mới cần `gpu-lock`.

### Hệ quả cho người dùng
- Một job dùng model API làm job khác chậm thêm vài phút mỗi lần chạy song song. Với series tự chạy (S13: 3 tập
  nối tiếp) cùng một video lẻ, chuyện này xảy ra thường xuyên.
- Trên app, job bị chờ hiện "đang xếp hàng" mà không có việc nặng nào đang chạy.

## Quyết định (phương án A)

1. **Thêm làn thứ ba `model`**:
   - task queue `orchestrator-model` (`QUEUE["model"]` trong `services/orchestrator/workflows.py`);
   - một worker riêng trong `Engine.start` (`temporal_worker.py`), số activity chạy cùng lúc =
     `orchestrator.model_lane_slots` trong `config/studio.yaml`. Mặc định **2**; `1` vẫn đủ gỡ việc chặn làn `runner`.
     *Đính chính 2026-12-09 (khi làm, không đổi quyết định):* `config/studio.yaml` phải giữ đúng bản baseline (parity
     tĩnh, golden `GET /api/config`), nên số slot đặt bằng `STUDIO_MODEL_LANE_SLOTS` trong `.env` (máy riêng, quy tắc
     4.6). Trống = 2 (hằng `MODEL_LANE_SLOTS`), `0` = tắt.
2. **Làn của một bước** — một hàm duy nhất `Runner.lane_for(jid, stage)`, thay biểu thức trong `_snapshot` và kiểm
   tra `agent_lane` trong `Runner.step`:

   | Bước tiếp theo | Làn |
   |---|---|
   | không còn bước (`_finish`) hoặc bước sáng tạo trên engine `chat` | `agent` (như nay) |
   | bước sáng tạo (`CREATIVE`), engine khác `chat`, **không** cần GPU (`not _stage_needs_gpu`): `local` + `api:…`, `claude`, `claude_api` | **`model`** |
   | mọi bước khác (Ollama trên máy, voices, assets, compose, render, edit…) | `runner` (như nay) |

3. **Workflow:**
   - **Đã có sẵn:** `VideoProductionWorkflow` lấy làn từ kết quả activity (`Snapshot.lane`) và chuyển làn bằng
     `switch` (`next_action`).
   - **Không đổi:** chuỗi lệnh của history cũ. Làn đọc từ kết quả activity đã ghi trong history, nên khi phát lại vẫn ra
     đúng hàng cũ.
   - **Thêm:** khoá `"model"` vào `QUEUE`. Không cần `workflow.patched` nếu test replay chứng minh history cũ vẫn phát
     lại được (AGENTS.md quy tắc 5). Nếu không, bọc nhánh mới bằng `workflow.patched("model-lane")`.
4. **Làn `model` không có `StudioTickWorkflow` / housekeeping riêng**:
   - việc dọn dẹp chung vẫn ở `runner` / `agent`;
   - job vào làn `model` khi workflow của nó được đánh thức như hôm nay.
5. **Giữ nguyên các ràng buộc:**
   - một job chỉ chạy một bước một lúc (`Runner._active`);
   - chỉ orchestrator ghi trạng thái;
   - Ollama / mọi bước cần GPU vẫn giữ `gpu-lock` và ở làn `runner`;
   - trần ngân sách `claude_api` / `media.api` (ADR-0013, ADR-0014) vẫn kiểm **trước mỗi lượt gọi**.

   Với 2 slot, hai lượt có thể cùng qua kiểm tra trần rồi cùng gọi. Mức vượt tối đa = giá của 1 lượt; ghi rõ trong
   `docs/STUDIO-GUIDE.md` phần ngân sách. Nếu cần chặt hơn, trần phải giữ chỗ trước khi gọi (việc riêng, không thuộc
   ADR này).
6. **Hiển thị:** `queue_info` (app "đang xếp hàng sau …") tính theo làn mới, để job chờ ở làn `model` không báo nhầm
   là chờ render của job khác.

### Test cần có (trước khi đổi code)
- `tests/orchestrator/`: bảng `lane_for` (chat / local+api / local+Ollama / claude / claude_api / voices / render / hết bước).
- Test với Temporal dev server:
  - job B có bước sáng tạo `api:` chạy lâu (model giả ngủ vài giây), job A đến bước render;
  - render của A **bắt đầu trước khi** lượt model của B xong.
- Test replay: history của `VideoProductionWorkflow` ghi trước khi đổi vẫn phát lại xanh (golden G4.2 / `test_the_nine_flows_replay_on_temporal`).
- Test GPU: bước sáng tạo Ollama vẫn ở làn `runner` và vẫn chờ `gpu-lock`.
- Test ma trận profile: `hosted` (`claude_api`) cũng vào làn `model`.

## Hệ quả
- **Được:**
  - render / dựng / giọng của job này không còn chờ lượt gọi model qua mạng của job khác (0058: −10 phút);
  - hai job dùng model API chạy song song;
  - thay đổi gói gọn ở chỗ chọn làn và cấu hình worker; workflow gần như không đổi.
- **Phải trả:**
  - thêm một worker và một hàng để theo dõi (`temporal.sh status`, trace có thêm `lane=model`);
  - ngân sách API có thể vượt trần tối đa 1 lượt gọi khi 2 slot cùng chạy (mục 5);
  - nhiều lượt gọi cùng lúc tới một tài khoản API dễ chạm rate limit hơn. Đã có sẵn chuyển sang model dự phòng
    (`engine.should_switch`), nhưng sẽ gặp thường hơn với `model_lane_slots` > 1.
- **Không đổi:**
  - `/api/*`, tin LINE, schema;
  - bước trên engine `chat` (làn `agent`);
  - GPU một việc một lúc;
  - thứ tự stage của job.

## Phương án đã cân nhắc
- **A (đề xuất).** Làn `model` riêng như trên.
- **B. Độ ưu tiên trong hàng `runner`.**
  - Temporal SDK 1.37 có `Priority(priority_key=…)` trên activity: cho voices / compose / render / finish ưu tiên cao
    hơn bước sáng tạo.
  - Ưu điểm: không thêm worker.
  - Nhược điểm:
    - vẫn một slot: render vẫn chờ hết lượt model đang chạy (tới vài phút) và hai job API vẫn nối đuôi nhau;
    - phải đổi lệnh trong workflow (`workflow.patched`);
    - phải kiểm Temporal dev server của máy có bật task-queue priority không (cần spike).
- **C. Tăng `max_concurrent_activities` của làn `runner` lên 2.**
  - Đơn giản nhất.
  - Nhược điểm: hai render HyperFrames (mỗi bản dùng hết lõi CPU) hoặc assets + render có thể chạy cùng lúc; mọi giả
    định "một việc nặng một lúc" của runner (orphans, tasks UI, `_keep_user_pause`) phải xem lại. Rủi ro hơn nhiều so
    với lợi ích.
- **D. Cho bước sáng tạo gọi model vào làn `agent`.**
  - Nhược điểm: làn `agent` có mục đích là giao việc cho Agent chat ngay lập tức (job 0021). Đặt lượt gọi 2–3 phút vào
    đó làm chậm chính việc này.
- **E. Giữ như cũ.**
  - Chấp nhận chờ vài phút khi hai job chạy song song.
  - Hợp lý nếu studio hiếm khi chạy hai job cùng lúc. Nhưng series tự chạy + video lẻ đã làm chuyện này thành
    thường xuyên.
