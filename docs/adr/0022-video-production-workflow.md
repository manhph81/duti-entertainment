# ADR-0022: `VideoProductionWorkflow` ở G4.2 — vỏ Temporal quanh runner hiện có trước, tách activity theo stage sau

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (cụ thể hoá ADR-0001 / PLAN §3.3)

## Bối cảnh
ADR-0001 đã chốt dùng Temporal. Spike G4.1 đạt trên WSL2 (macOS hoãn). PLAN §3.3 mô tả đích cuối: saga
VideoProduction, mỗi stage là một activity, cổng duyệt / pick / nhạc là signal, quota / giới hạn ngày là timer bền,
GPU giữ bằng mutex `gpu-lock`.

Hiện trạng đo được:
- **`services/orchestrator/runner.py`** (1 852 dòng, chép 1:1 từ nguồn) gộp hai việc:
  - máy trạng thái: `tick()` → `run()` → `_do_stage()`; trạng thái ghi vào bảng `jobs` và checkpoint;
  - logic từng stage: `_creative`, `_assets` (chọn nhạc, cắt nhạc), `_compose` (QA), `_finish`, cùng tin LINE.

  Mọi stage đã **chạy tiếp được** nhờ checkpoint. Gọi lại `run()` thì bỏ qua các stage đã `completed`.
- **Hai thread nền chạy tuần tự:** runner lane và agent lane (Agent chat). Mỗi lane xử lý **một job một lúc**. Đây là
  hành vi của nguồn, kéo theo: một máy chỉ tạo asset cho một video tại một thời điểm.
- **`tick()` còn làm việc toàn cục:** nhận lại việc agent đã làm, hết 300 s chờ chọn nhạc thì chọn AI, thả job bị
  giữ sang ngày mai, chạy tiếp job sau khi xử lý tiến trình mồ côi, `_series_tick`.
- **Test và golden:** 88 test `test_gateway` (45 test đi qua `tick()`), 17 test `test_steps`, 12 test `test_tasks`,
  9 kịch bản golden P-4 đều đánh vào runner này. `Runner.handle()` là façade chung của LINE và UI.

## Quyết định
Đi theo hai bậc, mỗi bậc giữ P-4 trùng khớp.

1. **G4.2a — vỏ Temporal, logic stage không đổi.**
   - **Workflow:** mỗi job có một `VideoProductionWorkflow` (id `job-<id>`). Vòng lặp của nó:
     - gọi activity `advance(job)`, tức là đúng `Runner.run(job)` hiện nay;
     - đọc trạng thái job vừa ghi, rồi quyết định bước tiếp:

     | Trạng thái | Workflow làm gì |
     |---|---|
     | `running` / `queued` | chạy tiếp `advance`; khi GPU bận thì đặt timer ngắn rồi thử lại |
     | `paused` có `resume_at` (hết quota, giới hạn ngày) | **timer bền** tới giờ đó |
     | `waiting_user` / `waiting_agent` / `failed` / `paused` của người dùng | chờ **signal** |
     | `done` / `cancelled` | kết thúc |

     Thứ tự stage vẫn đọc từ manifest, nằm trong activity (IO không vào workflow, quy tắc 5).
   - **Hai lane = hai task queue,** mỗi worker chỉ chạy **một activity một lúc** (`max_concurrent_activities=1`),
     giống hệt hai thread hiện nay. Các job vẫn đi tuần tự như nguồn.
   - **Signal / query:**
     - `Runner.handle()` vẫn kiểm lệnh, ghi trạng thái và trả lời như cũ (tin LINE không đổi). Sau đó nó gửi signal
       `changed` tới workflow của job; job mới thì gửi signal-with-start.
     - Query `state` trả trạng thái và stage cuối cùng.
   - **Việc toàn cục của `tick()`** chuyển sang một `StudioTickWorkflow` duy nhất: timer cùng chu kỳ với vòng thread
     hiện nay, gọi activity `housekeeping` (đúng phần đầu của `tick()`). G4.3 tách nó theo từng saga.
   - **Activity:**
     - `advance` thuộc loại **R** với `maximum_attempts=1`: lỗi đã được runner tự ghi thành job `failed` + tin LINE
       như nguồn, nên không retry để khỏi gửi tin trùng.
     - Heartbeat 10 s từ một thread phụ, vì assets / render có thể chạy hàng giờ.
     - Huỷ job: runner vẫn dừng tiến trình con như cũ, workflow nhận signal rồi kết thúc.
   - **Công tắc:** `DUTI_ORCHESTRATOR=threads|temporal` trong `.env`, mặc định `threads`. Chế độ `temporal` thì
     `services/edge/app.py` không bật 2 thread runner / agent mà bật worker, cùng server dev ở profile `local`.
     - Đổi mặc định sang `temporal` chỉ khi đủ hai điều kiện: 9 kịch bản P-4 phát lại trùng khớp ở chế độ
       `temporal`, và bạn chạy thật một video.
     - Thread cũ cùng `recover_interrupted` gỡ ở G4.5.
2. **G4.2b — tách theo stage, sau khi 2a đạt.**
   - `advance` tách thành activity theo loại stage: creative / assets / edit / compose / package, có lệnh `RunStage`
     v1 (ADR-0020).
   - Pick / duyệt / sửa / nhạc thành signal có kiểu, `gpu-lock` thành workflow mutex.
   - Đổi code workflow lúc đó dùng `workflow.patched()` kèm test replay (quy tắc 5).
3. **Test:**
   - **Đơn vị, không cần server:** hàm thuần `next_action(state)` mà workflow dùng, với bảng mọi trạng thái của
     `STATES`.
   - **Tích hợp:** `WorkflowEnvironment.start_local(dev_server_existing_path=.temporal/bin/temporal)`, dùng binary đã
     ghim ở G4.1, không tải gì lúc chạy test. Skip có lý do nếu chưa `./scripts/temporal.sh install` (CI tải bằng
     chính script đó).
     - Không dùng test server time-skipping vì nó tự tải binary khác lúc chạy. Timer dài được thử bằng cách truyền
       `resume_at` gần.
   - **Replay:** history mẫu lưu ở `tests/orchestrator/histories/`, `Replayer` kiểm workflow vẫn deterministic sau mỗi
     lần đổi.
   - **88 + 17 + 12 test cũ** vẫn chạy ở chế độ `threads`. Golden P-4 thêm chế độ `temporal`: sandbox cho phép tiến
     trình con của server dev, còn mọi tiến trình con khác vẫn là `FakePopen`.

## Hệ quả
- **Được:**
  - quota, giới hạn ngày và tắt máy giữa chừng trở thành timer bền và replay sớm, mà logic stage không phải viết lại
    một lần nữa;
  - P-4 đo được ngay ở bậc 2a;
  - rủi ro chia thành hai bậc nhỏ.
- **Phải trả:**
  - một thời gian có hai chế độ (công tắc);
  - ở bậc 2a, Temporal mới thấy "một activity lớn mỗi lượt", chưa thấy từng stage: UI Temporal chưa có từng bước,
    retry chưa theo bước. Bậc 2b mới lấy được hết lợi ích.
- **Không đổi:** tin LINE, `/api/*`, checkpoint, thứ tự tuần tự của hai lane, `Runner.handle()` làm façade.

## Phương án đã cân nhắc
- **A (đề xuất).** Hai bậc 2a → 2b như trên.
- **B.** Viết lại ngay theo PLAN §3.3: mỗi stage là một activity, mỗi lệnh là một signal, `Runner.handle()` viết lại.
  - Ưu điểm: tới đích một lần.
  - Nhược điểm: khoảng 1 850 dòng logic và 88 test viết lại cùng lúc với việc đổi runtime; khi P-4 lệch thì không
    biết do runtime hay do logic.
- **C.** Mỗi job một workflow chạy song song, không giữ lane tuần tự.
  - Ưu điểm: nhanh hơn khi có nhiều job.
  - Nhược điểm: đổi hành vi của nguồn (nhiều job cùng giành CPU / RAM / API), vỡ P-4, và rủi ro RAM trên M1 (ADR-0001).
- **D.** Giữ thread, chỉ dùng Temporal cho saga mới (đăng bài theo lịch…).
  - Nhược điểm: trái ADR-0001, không có replay khi tắt máy.
