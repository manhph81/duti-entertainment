# ADR-0027: G5.5 — creative thành tiến trình riêng: ngữ cảnh lời gọi model đi theo RPC cả hai chiều

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (PLAN G5.5; cụ thể hoá ADR-0024 cho creative)

## Bối cảnh
- `CreativePort` có 62 phương thức: engine, prompt và lời gọi model (local-ai-agent `:8888` / Ollama), series, story,
  usage. Chúng được gọi từ runner, series_run, tasks, bff, media (`story_scene_image`) và qa
  (`series_caption_issues`). Phần lớn là dữ liệu JSON.
- **Ngữ cảnh model của một stage là một contextvar** (`services/creative/engine.py` `_CALL`):
  - Runner bọc mỗi stage bằng `with ports.creative().engine_using(engine, model, job, stage, fallbacks) as call`.
  - Bên trong khối đó:
    - `local_agent.complete()` (creative) đọc `engine.current()` để biết model, model dự phòng, job và stage;
    - `run_claude` (runner) đọc `engine_current()` để biết `--model`.
  - `complete()` còn **ghi ngược** vào dict đó (`fallback_from`, `fallback_note`) khi phải đổi sang model dự phòng.
    Runner đọc `call["fallback_note"]` sau đó để báo LINE / log.
  - Nếu creative ở tiến trình khác, nó không thấy contextvar của runner: sẽ **chạy sai model, mất model dự phòng**,
    và runner không biết đã đổi model.
- **Lời gọi model kéo dài nhiều phút** (`local_timeout_s` mặc định 1800 s; `lab_try_stage(timeout_s)`), trong khi
  timeout RPC mặc định là 30 s.
- **Runner dừng giữa chừng** (`_stoppable`): người dùng tạm dừng / huỷ job thì runner bỏ kết quả, còn lời gọi model
  "tự chạy cho xong" (như nguồn).

## Quyết định
1. **creative = tiến trình con** `python -m services.creative.serve` (ADR-0024). Mặc định `remote` thêm `creative`
   sau khi test xanh.
2. **`engine.using` / `engine.current` chuyển vào `libs/contracts/engines.py`**, chép nguyên.
   - Đây là hàm thuần trên một contextvar, không có IO. `services/creative/engine.py` re-export như các lần chuyển
     của ADR-0018.
   - Runner gọi thẳng `libs.contracts.engines.using()` / `current()`.
   - Port **bỏ** `engine_using` / `engine_current`.
3. **RPC mang ngữ cảnh lời gọi, cả hai chiều** (`libs/common/rpc.py`):
   - Có một bảng `CONTEXT` các contextvar của `libs.*` được phép đi theo; hiện chỉ có `creative_call` của
     `libs.contracts.engines`.
   - **Client** gửi giá trị hiện tại của từng biến (dict JSON) kèm request.
   - **Server** đặt các biến đó cho riêng lời gọi này, chạy hàm, rồi trả lại dict sau khi chạy.
   - **Client cập nhật dict của người gọi tại chỗ.** Nhờ vậy `call["fallback_note"]` mà runner đang giữ có giá trị
     như khi chạy in-process.
   - Không có biến nào khác đi theo (không ngầm truyền trạng thái khác).
4. **Timeout theo tham số:** lời gọi có tham số `timeout_s` / `timeout` / `budget_s` thì timeout RPC = giá trị đó
   + 60 s. Các lời gọi còn lại theo `config/services.yaml`. `series_plan` và `story_scene_image` đặt riêng 1800 s.
5. **Dừng giữa chừng: giữ đúng nguồn.** Runner bỏ kết quả như cũ. Request RPC vẫn chạy ở creative cho tới khi model
   trả lời; luồng phía runner chờ và bỏ kết quả. `gpu-lock` / Ollama vẫn do runner giữ như cũ (G5.7 mới đổi).
6. **Capability `ai.local`** (ADR-0011) không đổi: creative chỉ chạy trong nhóm tiến trình mà gateway `local` bật. Lời
   gọi `:8888` / `:11434` vẫn từ máy này.
7. **Test:**
   - contract hai phía: prompt, ghi output, kiểm script / scene plan, series, story, engine, usage;
   - **ngữ cảnh đi về:** một `complete` giả đổi sang model dự phòng → `call["fallback_note"]` của người gọi có giá
     trị;
   - model, job và stage tới được creative;
   - timeout lấy từ tham số;
   - golden P-2 + P-4 với `catalog,notify,qa,publish,creative` (prompt từng stage là một phần của golden).

## Hệ quả
- **Được:**
  - lời gọi model và việc dựng prompt chạy ở tiến trình riêng: creative chết không làm sập gateway;
  - runner vẫn giữ một khối `with … as call` như nguồn.
- **Phải trả:**
  - RPC có thêm một cơ chế (ngữ cảnh đi theo request), giới hạn trong một bảng tường minh;
  - một lời gọi model bị bỏ vẫn giữ một luồng HTTP của runner tới khi model trả lời (giống luồng `model-<job>` của
    nguồn).
- **Không đổi:** prompt, model, model dự phòng, tin LINE, `/api/*`.

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên.
- **B.** Thêm tham số ngữ cảnh tường minh cho các hàm creative cần nó (`local_complete(prompt, timeout_s, call)`…).
  - Nhược điểm: đổi chữ ký nguồn ở nhiều hàm (`complete`, `_complete_one`, ghi usage…). Ghi ngược vẫn phải trả về
    riêng. Nhiều chỗ sửa hơn và lệch nguồn hơn.
- **C.** Chuyển cả khối stage (dựng prompt → gọi model → ghi output) sang creative như publish (ADR-0026).
  - Nhược điểm: khối đó nằm giữa vòng retry, QA, cổng duyệt và dừng giữa chừng của runner (orchestrator). Chuyển đi
    là đổi logic điều phối, trái quy tắc 5 (chỉ orchestrator điều phối).
