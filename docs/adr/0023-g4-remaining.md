# ADR-0023: Phần còn lại của G4 — activity theo bước, kịch bản lỗi, các saga còn lại, gỡ thread

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (bổ sung ADR-0022) · **`gpu-lock` trên Temporal thay bởi ADR-0028** (sang G8) · **mục 5 (gỡ `threads` sau M1) thay bởi ADR-0030**

## Bối cảnh
G4.2a (ADR-0022) đã xong: mỗi job là một `VideoProductionWorkflow`, activity `advance` gói cả `Runner.run`, mặc định
đã là Temporal, golden P-4 đạt 9/9. PLAN còn 4 việc: 2b (activity theo stage, signal có kiểu, `gpu-lock`), 4.4 (kịch
bản lỗi), 4.3 (các saga còn lại), 4.5 (gỡ thread và `recover_interrupted`).

Ba điểm PLAN §3.3 chưa tính tới:

- **`gpu-lock`.** Khoá GPU là mutex trong tiến trình (`services/orchestrator/gpu.py`), dùng chung cho runner, tác vụ UI
  và Lab qua port. Ở profile `local` mọi thứ chạy trong một tiến trình, nên khoá này đã đảm bảo "một việc nặng một
  lúc" (quy tắc 5).
  - Mutex trên Temporal chỉ cần khi có từ hai tiến trình cùng dùng GPU (G5 tách `media`).
  - Làm sớm thì mỗi lần giữ khoá phải đi một vòng signal giữa thread của UI, task và Lab với workflow, chưa đem lại lợi
    ích nào.
- **`recover_interrupted`.** Golden P-4 kịch bản `restart` ghi lại đúng tin LINE và event `machine_restart` mà hàm này
  ghi khi gateway khởi động lại. Bỏ hẳn hàm thì P-4 vỡ.
- **Đường lùi `threads`.** macOS M1 chưa đo (G4.1 hoãn). Nếu M1 không đạt thì ADR-0001 quay về phương án B, nên gỡ
  hẳn thread lúc này là quá sớm.

## Quyết định
1. **2b — một activity cho mỗi bước**, không đổi logic.
   - **Tách `Runner.run` thành hai hàm**, giữ nguyên thân vòng lặp:
     - `begin(job, lane)`: kiểm giới hạn ngày, ghi event `started`, đặt trạng thái `running`;
     - `step(job, lane, last, repeats)`: đúng một vòng của vòng lặp hiện nay (đọc job, chọn stage kế tiếp, giữ GPU,
       chạy `_do_stage`, nhả GPU).

     Chế độ `threads` vẫn là `begin` rồi lặp `step`, nên vẫn là đúng một đoạn code.
   - **Workflow** gọi `begin`, rồi mỗi stage một activity `step`, với tên activity theo loại stage.

     | Loại stage | Kiểu (quy tắc 5) | Bù / ghi chú |
     |---|---|---|
     | creative (intake → scene_plan, package) | C | bù bằng `versions/` + `invalidate` như nguồn |
     | assets | C | GPU, heartbeat |
     | edit | R | |
     | compose | C | GPU, heartbeat |
     | finish | P | đã gửi video qua LINE |

     UI của Temporal giờ thấy từng stage. Hai đối số `last` / `repeats` nằm trong trạng thái của workflow.
   - **Signal có kiểu:** `Runner.handle` gửi `command` mang `Command` v1 (ADR-0020) thay vì `changed` không có nội dung.
     Workflow ghi lại lệnh cuối để query. Nhịp đánh thức vẫn dùng `changed`.
   - **Versioning:** mọi chỗ đổi nằm sau `workflow.patched("g4-per-step")`. History cũ
     (`tests/orchestrator/histories/`) vẫn replay được, và history mới được ghi kèm để test.
2. **`gpu-lock` trên Temporal để sang G5,** cùng lúc tách `media` thành tiến trình riêng.
   - Tới lúc đó vẫn dùng mutex trong tiến trình. Activity của các stage GPU giữ khoá đúng như runner hiện nay.
   - Quy tắc 5 vẫn được đảm bảo vì chỉ có một tiến trình.
3. **4.4 — kịch bản lỗi bằng Temporal, có test tích hợp:**
   - **Retry khi crash.** Activity `step` được retry khi lỗi đến từ Temporal: heartbeat quá hạn hoặc worker chết, tức
     `kill -9` hay tắt máy. Lỗi nghiệp vụ thì runner vẫn tự ghi thành `failed` kèm tin LINE như nguồn và trả về bình
     thường, nên không bị retry. Bước chạy lại vẫn idempotent nhờ checkpoint, và `assets.sh` / `render.sh` bỏ qua file
     đã có.
   - **Test `kill -9`.** Một tiến trình con chạy engine với runner giả, bị `kill -9` giữa bước assets, rồi chạy lại. Kiểm
     tra: bước assets chạy tiếp, các bước trước không chạy lại.
   - **Test hết quota.** `resume_at` gần, timer bền hết hạn thì job tự chạy tiếp (đã có cơ chế, thêm test).
4. **4.3 — các saga còn lại, chia theo bản chất:**
   - **Vòng nền thành workflow có nhịp:**
     - thread đăng bài theo lịch → `PublishScheduleWorkflow`, nhịp 30 s, gọi `publish_tick.tick` và
       `series_publish.tick` làm activity;
     - `_series_tick` ở lại trong `StudioTickWorkflow` (đã chạy trên Temporal từ 2a).
   - **OpsTask** (25 loại tác vụ, gồm cả Beat, CharacterLoRA và việc đăng bài) → mỗi tác vụ một `OpsTaskWorkflow`:
     - activity chạy tiến trình, có heartbeat;
     - huỷ = cancel workflow, giết cả nhóm tiến trình như hiện nay;
     - `TaskManager` giữ nguyên API cho UI (bảng `tasks` vẫn là nguồn để hiển thị).
   - **StepEdit, MusicSwap, SeriesPlan** là lệnh đồng bộ: UI hay LINE chờ câu trả lời ngay. Chúng **không thành workflow
     riêng**:
     - vẫn chạy trong `Runner.handle` hoặc bff như nguồn, và đã tự bù bằng `versions/`;
     - sau đó gửi signal `command` để workflow của job chạy tiếp.

     Thành workflow riêng thì phải dùng Temporal Update, đổi đường đi của khoảng 40 endpoint mà không có lợi ích gì.
5. **4.5 — gỡ thread, theo hai bước:**
   - **Ngay sau 4.3:**
     - `app.py` không còn tự bật thread nào ở chế độ Temporal (thread đăng bài đã chuyển sang workflow);
     - `recover_interrupted` chuyển thành activity `recover` chạy một lần khi engine khởi động. Nó giữ đúng event và tin
       LINE `machine_restart` cho P-4, còn việc chạy tiếp thật do Temporal retry hoặc nhịp đảm nhận;
     - vòng `tick()` không còn chạy ở chế độ Temporal.
   - **Sau khi macOS M1 đạt G4.1:** gỡ hẳn chế độ `threads` (`Runner.tick`, `tick_agent`, `DUTI_ORCHESTRATOR=threads`).
     Tới lúc đó `threads` vẫn là đường lùi của ADR-0001.

## Hệ quả
- **Được:**
  - UI của Temporal thấy từng stage;
  - tắt máy hay `kill -9` thì chạy tiếp bằng retry, có test chứng minh;
  - không còn vòng thread nào ở chế độ Temporal;
  - P-4 vẫn trùng khớp, vì logic stage là cùng một đoạn code.
- **Phải trả:**
  - hai chế độ cùng tồn tại tới khi M1 được đo;
  - `gpu-lock` trên Temporal lùi sang G5.
- **Không đổi:** tin LINE, `/api/*`, checkpoint, khoá GPU trong tiến trình, `Runner.handle` là façade.

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên.
- **B.** Làm đúng nguyên văn PLAN §3.3: mỗi saga một workflow (cả StepEdit, MusicSwap), `gpu-lock` trên Temporal ngay ở
  G4, gỡ hẳn thread ở 4.5.
  - Nhược điểm: khoảng 40 endpoint đồng bộ phải chuyển sang Temporal Update; mỗi lần giữ GPU phải đi một vòng signal;
    gỡ thread thì mất đường lùi khi M1 chưa đo.
- **C.** Dừng G4 ở 2a, các việc còn lại để G5.
  - Nhược điểm: `kill -9` hay tắt máy vẫn dựa vào `recover_interrupted` mà không có test; vòng đăng bài vẫn là thread.
