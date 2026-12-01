# ADR-0030: G4.5b — gỡ chế độ `threads` của gateway trước khi đo macOS M1; `Runner.tick` ở lại làm "một nhịp" cho test nguồn

> Ngày: 2026-12-02 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-02** (chủ dự án yêu cầu làm 4.5b ngày 2026-12-02)
> **Thay một phần:** ADR-0023 mục 5 (điều kiện "sau khi macOS M1 đạt G4.1" và việc gỡ `Runner.tick` / `tick_agent`).

## Bối cảnh
- **ADR-0023 mục 5:** "Sau khi macOS M1 đạt G4.1: gỡ hẳn chế độ `threads` (`Runner.tick`, `tick_agent`,
  `DUTI_ORCHESTRATOR=threads`). Tới lúc đó `threads` vẫn là đường lùi của ADR-0001." M1 chưa đo (hoãn từ G4.1).
- **Chế độ `threads` gồm:**
  1. **Trong gateway** (`services/edge/app.py`): khi `engine_start()` trả `None` (`DUTI_ORCHESTRATOR=threads` hoặc
     không có Temporal), gateway chạy 4 luồng nền như nguồn:
     - `runner` → `Runner.tick()`;
     - `agent-lane` → `tick_agent()`;
     - `publish-schedule`;
     - `tasks` (0,5 s), cùng `recover_interrupted` gọi thẳng.
  2. **`Runner.tick()` / `tick_agent()`:** một nhịp của runner (dọn dẹp, rồi chạy job cũ nhất). Code Temporal không
     dùng chúng (Temporal dùng `begin` / `step` + `housekeeping`), nhưng:
     - **88 lời gọi trong test và golden**: `tests/orchestrator/test_gateway.py` 50 (test chép từ nguồn), golden P-4
       bản khớp từng bước 23, cùng `test_gpu`, `test_tasks`, `test_orphans`, `test_api`, `test_result`,
       `test_publish_schedule`;
     - quy tắc 13: giữ tên + assert test nguồn; đổi / bỏ phải có ADR.
  3. **Test:** `tests/conftest.py` đặt `DUTI_ORCHESTRATOR=threads` cho mọi test. Các test bật lifespan của app
     (khởi động / tắt, thông báo LINE, service con) chạy 4 luồng trên.
- **Temporal trên WSL2** đã chạy thật (mặc định từ 2026-12-01, history replay, `kill -9`, golden 9 flow, vòng lặp 15
  lần xanh).

## Quyết định
1. **Gateway luôn chạy Temporal** (`services/edge/app.py`, `services/orchestrator/port.py` `engine_start`):
   - bỏ 4 luồng nền, nhánh `engine is None` và lời gọi thẳng `recover_interrupted`. Khôi phục chỉ qua
     `StudioStartWorkflow`;
   - không có Temporal (không có CLI, server không lên) thì gateway **dừng khởi động với thông báo rõ** (cách cài:
     `./scripts/temporal.sh install`; `run.sh` đã tự tải ở bước 5c), không âm thầm chạy kiểu khác;
   - **`DUTI_ORCHESTRATOR` bị bỏ:** còn trong `.env` thì gateway cảnh báo một dòng và bỏ qua. Bỏ khỏi `MACHINE_KEYS`,
     `.env.example`, AGENTS.md, docs.
2. **`Runner.tick()` / `tick_agent()` ở lại, đổi vai trò:** chúng là "một nhịp" (đúng code nguồn) **chỉ để test chép
   từ nguồn và golden P-4 khớp từng bước dùng**. Không đường chạy nào của studio gọi chúng nữa (có test quét bảo
   đảm). 88 lời gọi trong test giữ nguyên, nên không đổi test nguồn nào.
3. **Test bật lifespan:** `tests/conftest.py` không đặt `DUTI_ORCHESTRATOR` nữa. Nó thay `engine_start` bằng một
   engine giả không chạy job ("engine tắt cho test"); test nào cần Temporal thật thì tự bật server dev như hiện nay.
   Các test lifespan vẫn kiểm khởi động / tắt / thông báo như cũ.
4. **Golden:**
   - P-4 bản khớp từng bước với nguồn vẫn chạy bằng `tick()` (mục 2);
   - P-4 trên Temporal (`test_the_nine_flows_replay_on_temporal`) và P-2 giữ nguyên;
   - không có golden nào phụ thuộc vào luồng nền của gateway.
5. **Rủi ro macOS M1 được chấp nhận:** nếu khi đo G4.1 trên M1 Temporal không đạt, ADR mới sẽ chọn đường lùi (đưa lại
   luồng nền từ git, hoặc phương án B của ADR-0001). Tới lúc đó, studio trên Mac cần Temporal chạy được.
6. **Ghi SPEC** (nhật ký thay đổi): bỏ đường lùi `threads` trước khi đo M1, kèm ngày và người quyết.

## Hệ quả
- **Được:**
  - một đường chạy duy nhất cho studio: không còn hai chế độ phải giữ cho giống nhau (G4.2 đã tốn công giữ golden hai
    chế độ khớp);
  - bỏ cờ và nhánh code;
  - PLAN 4.5 xong.
- **Phải trả:**
  - mất đường lùi khi Temporal hỏng trên máy (ví dụ cổng 7233 bị chiếm, binary lỗi): studio dừng với thông báo, thay
    vì chạy bằng luồng;
  - Mac M1 chưa đo mà đã không còn đường lùi;
  - `Runner.tick` còn trong code dù studio không dùng (đổi lại là không phải viết lại 88 lời gọi của test nguồn).
- **Không đổi:** workflow, activity, history (không cần `patched`), `/api/*`, tin LINE.

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên: gỡ chế độ chạy `threads` của gateway, giữ `Runner.tick` làm nhịp cho test nguồn.
- **B.** Gỡ cả `Runner.tick` / `tick_agent` (đúng chữ ADR-0023).
  - Nhược điểm: phải viết lại 88 lời gọi trong test chép từ nguồn sang Temporal (mỗi test một server dev → bộ test chậm
    hơn nhiều), đổi assert theo nhịp (quy tắc 13).
  - Golden P-4 bản khớp từng bước với nguồn mất cách so trực tiếp (chỉ còn bản Temporal "bỏ nhãn bước").
- **C.** Giữ như ADR-0023: chờ đo M1 rồi mới gỡ.
  - Nhược điểm: hai chế độ còn tồn tại tới khi có máy Mac để đo.
