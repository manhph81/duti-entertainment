# ADR-0028: G5.7 — gateway phục vụ port orchestrator (một gpu-lock cho mọi tiến trình), media thành tiến trình riêng; worker Temporal của media và gpu-lock trên Temporal chuyển sang G8

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (PLAN G5.7)
> **Thay một phần:** ADR-0024 mục 5 (activity Temporal của media từ G5.7) và ADR-0023 (`gpu-lock` trên Temporal ở G5).

## Bối cảnh
- **Lỗi tìm thấy khi bắt đầu G5.7 (do G5.5).**
  - `gpu-lock` là một khoá luồng **trong bộ nhớ** của gateway (`services/orchestrator/gpu.py`): runner, TaskManager
    và Lab dùng chung khoá đó.
  - Lab (`services/creative/lab.py`) lấy GPU qua `ports.orchestrator().gpu_claim()`. Từ khi creative là tiến trình
    riêng (G5.5), lời gọi đó vào **bản orchestrator in-process của tiến trình creative**, tức một khoá khác.
  - Hậu quả: Lab (Ollama) có thể chạy cùng lúc với một bước GPU của runner, nên card 6 GB có thể OOM.
  - Tạm thời: `creative` đã được gỡ khỏi `remote` mặc định (2026-12-01).
  - Các service riêng khác gọi orchestrator bằng những hàm ghi file của job (checkpoint, versions, releases), giống
    như `publish.sh` / `assets.sh` vẫn làm ở nguồn, nên không cần khoá chung.
- **Port `media`** có 12 phương thức dữ liệu: nhân vật, giọng, trạng thái asset, argv của render, giấy phép nhạc.
  - Việc nặng (`assets.sh`: ảnh / TTS / nhạc; `render.sh`) đã là **tiến trình con của runner**, chạy trong activity
    `step_assets` / `step_compose` (ADR-0023), có quản lý tiến trình mồ côi (`orphans.py`).
- **ADR-0024 mục 5** định rằng từ G5.7, `step_assets` / `step_compose` là activity trên queue `svc-media` của một
  worker media. **ADR-0023** chuyển `gpu-lock` trên Temporal sang G5.
  - Muốn làm vậy phải tách `Runner.step` của hai stage này thành phần trước / phần chạy / phần sau. Phần trước và
    sau (checkpoint, LINE, cổng duyệt, retry, QA render) là logic điều phối và phải ở lại orchestrator (quy tắc 5).
    Đó là đổi cấu trúc điều phối, nên rủi ro cho P-4.
  - Trên **một máy**, cả hai việc này không thêm bảo đảm nào so với một khoá chung trong gateway. Chúng cần khi có
    **nhiều máy**: G8, hosted, máy local gắn làm worker GPU (ADR-0014).

## Quyết định
1. **Gateway phục vụ port `orchestrator`** trên socket nội bộ của nó, như edge (ADR-0025): `gateway: [edge,
   orchestrator]`.
   - Tiến trình con gọi orchestrator qua RPC, nên **chỉ có một `gpu-lock`**.
   - Mọi lần ghi trạng thái từ service khác (`checkpoint_write`, `invalidate_*`, `versions_save`, `releases_*`) do
     chính tiến trình orchestrator thực hiện. Quy tắc 7 nhờ vậy chặt hơn.
   - `DUTI_SERVICE_SELF` của gateway thành `edge,orchestrator` (`rpc.remote_services` hiểu một danh sách). Bên trong
     gateway, mọi lời gọi vẫn in-process.
   - Phương thức nhận đối tượng (`engine_start(runner)`, `series_run_act(…, runner)`, `agent_work_waiting(store)`…)
     chỉ có bff / edge gọi, trong gateway. Qua RPC, chúng chỉ nhận dữ liệu; truyền đối tượng vào thì báo `TypeError`.
   - `ClaudeResult` (kết quả `run_claude`, creative `series_plan` dùng) chuyển vào `libs/contracts` để đi qua RPC.
2. **GPU khi tiến trình con chết:**
   - Mỗi request RPC mang tên service gọi (`X-Duti-Caller`). Gateway ghi lại chủ của mỗi lần `gpu_claim` qua RPC.
   - Khi supervisor thấy một tiến trình con chết (rồi bật lại, hoặc bỏ), gateway **trả GPU mà service đó đang giữ**.
     Một Lab chết giữa chừng không khoá GPU mãi mãi.
   - Sau mục 1–2 và test, **`creative` trở lại `remote` mặc định.**
3. **media = tiến trình con** `python -m services.media.serve` cho 12 phương thức của port (như beat).
   - `assets.sh` / `render.sh` vẫn là tiến trình con của runner trong `step_assets` / `step_compose`, giữ `gpu-lock`
     và theo dõi tiến trình mồ côi **như hiện nay**.
   - Không đổi `Runner.step`, workflow, P-4.
4. **Chuyển sang G8 (không làm ở G5):**
   - worker Temporal của media (`svc-media`, activity media do workflow gọi);
   - `gpu-lock` là một mutex trên Temporal (lease, nhiều máy).

   Cả hai làm cùng lúc với "máy local gắn làm worker GPU" (ADR-0014), khi lần đầu có nhiều máy.
   **Đây là thay đổi so với ADR-0024 mục 5 và ADR-0023**: hai ADR đó ghi "Thay một phần bởi ADR-0028" ở dòng trạng
   thái.
5. **Test:**
   - **GPU xuyên tiến trình:** runner (gateway) giữ GPU → Lab trong tiến trình creative bị từ chối, và ngược lại.
   - **Tiến trình con giữ GPU bị `kill -9`** → GPU được trả.
   - **Contract hai phía:** orchestrator (checkpoint, invalidate, versions, releases, gpu, `job_fill`, `run_claude`
     giả) và media.
   - **Golden P-2 + P-4** với mọi service riêng, cộng orchestrator / edge phục vụ ở tiến trình golden. Supervisor của
     golden phục vụ chúng như gateway thật.

## Hệ quả
- **Được:**
  - sửa lỗi hai khoá GPU;
  - mọi lần ghi trạng thái đi qua orchestrator;
  - G5 xong với đủ 7 nhóm service ở tiến trình riêng (orchestrator, edge, bff ở gateway);
  - không đổi điều phối, workflow, P-4.
- **Phải trả:**
  - mỗi checkpoint / versions do một service khác ghi thêm một vòng HTTP local;
  - G8 nhận thêm worker media và mutex GPU trên Temporal (đã có lý do rõ: nhiều máy).
- **Không đổi:** `assets.sh` / `render.sh`, tiến trình mồ côi, `/api/*`, tin LINE.

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên.
- **B.** Làm đúng ADR-0024 mục 5 / ADR-0023 ngay ở G5.7: worker media trên Temporal, `gpu-lock` là mutex Temporal.
  - Nhược điểm: tách `Runner.step` của assets / compose (đổi điều phối, rủi ro P-4). Mọi nơi giữ GPU (Lab trong
    creative, tác vụ UI) phải xin lease qua Temporal. Trên một máy không thêm bảo đảm nào; vẫn phải sửa ngay lỗi hai
    khoá.
- **C.** Không phục vụ port orchestrator; chỉ phục vụ ba hàm GPU qua RPC.
  - Nhược điểm: sửa được khoá GPU, nhưng các lần ghi trạng thái từ service khác vẫn chạy code orchestrator trong tiến
    trình của chúng. Hai tiến trình có thể ghi cùng một checkpoint mà không có khoá in-process của orchestrator.
