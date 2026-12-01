# ADR-0029: Chỉnh độ dài kịch bản khi creative là tiến trình riêng — vòng gọi model ở lại runner, creative trả từng bước

> Ngày: 2026-12-02 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-02** (sửa lỗi của G5.5; bổ sung ADR-0027)

## Bối cảnh
- **Lỗi (job 0005, 2026-12-02):** bước Kịch bản báo "job fill lỗi: RPC cannot send function".
  - Runner (`services/orchestrator/runner.py`) gọi `ports.creative().local_fit_script(jid, call, timeout, say=…)`,
    trong đó `call` và `say` là **hai hàm** của runner:
    - `call` gọi model qua `self._stoppable(...)`: mỗi giây kiểm người dùng có tạm dừng / huỷ job không;
    - `say` in log ngay lúc chạy.
  - Hàm không đi qua RPC được (ADR-0024). Creative đã được gỡ khỏi `remote` mặc định (2026-12-02); job chạy lại được
    sau khi chạy lại `./run.sh`.
  - Golden không bắt được: nhánh này chỉ chạy với engine local, khi kịch bản sai độ dài; golden dùng engine claude.
- **`local_agent.fit_script`** (≈ 60 dòng) lặp tối đa 2 vòng:
  - mỗi vòng tính các section quá ngắn / quá dài;
  - với mỗi section, gọi model tối đa 2 lần để viết lại, rồi ghi `script.json`.
  - `stage_cli` (lệnh `./scripts/stage.sh`, chạy trong tiến trình creative) cũng dùng hàm này, với `call` của chính
    nó.
- Đây là **lời gọi duy nhất** truyền hàm qua một port của service chạy riêng (đã quét `services/`).

## Quyết định
1. **`fit_script` tách thành hai bước thuần trong creative**, với cùng logic, cùng prompt, cùng thứ tự:
   - `fit_next(job, state) -> dict | None`: việc tiếp theo `{prompt, section, say[]}`, hoặc `None` khi xong;
   - `fit_take(job, state, ok, text) -> state`: nhận câu trả lời, ghi `script.json` như trước, trả trạng thái mới
     (dict JSON: vòng, section, lần thử, ghi chú).
   - `fit_script(job, call, timeout_s, say, rounds)` **giữ nguyên chữ ký** và chạy trên hai bước này, nên `stage_cli`
     và test cũ không đổi.
2. **Runner tự chạy vòng lặp**, qua port, với `call` / `say` của chính nó:

   ```python
   st = creative.local_fit_start(jid, rounds)
   while (step := creative.local_fit_next(jid, st)):
       say(...)
       ok, text = self._stoppable(...)
       st = creative.local_fit_take(jid, st, ok, text)
   ```

   - Tạm dừng / huỷ giữa chừng: **như nguồn** (`JobStopped` ngay, không ghi thêm).
   - Log hiện ngay lúc chạy, model chạy dưới ngữ cảnh lời gọi của stage (ADR-0027).
   - Port: thêm `local_fit_start` / `local_fit_next` / `local_fit_take`; **bỏ** `local_fit_script` (ngoài port vẫn
     còn cho `stage_cli`).
3. **Chặn trước để không lặp lại:** thêm một test quét mọi lời gọi `ports.<service>().<phương thức>(…)` trong
   `services/`. Một lời gọi truyền `lambda` / hàm tới port của service có thể chạy riêng thì **trượt**.
4. Sau khi test xanh và golden khớp, thêm một kịch bản kiểm nhánh chỉnh độ dài với engine local giả: `creative` **trở
   lại `remote` mặc định**.

## Hệ quả
- **Được:**
  - đúng hành vi nguồn: tạm dừng giữa lúc chỉnh, log ngay, không ghi sau khi dừng;
  - một logic duy nhất cho runner và `stage_cli`;
  - lỗi cùng loại bị chặn sớm bằng test.
- **Phải trả:**
  - `fit_script` được viết lại thành vòng trên hai bước, nhưng logic không đổi; test cũ của `fit_script` phải xanh
    nguyên;
  - mỗi lần viết lại một section thêm hai vòng RPC local.

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên.
- **B.** Creative tự chạy `fit_script` với `call` của nó (`run_local_agent`) và `say = print` (stdout về runner qua
  RPC, ADR-0027). Runner bọc cả lời gọi trong `_stoppable`.
  - Nhược điểm: tạm dừng giữa chừng thì runner bỏ kết quả, nhưng creative **vẫn ghi `script.json`** tới khi xong (có
    thể đè lên bản người dùng sửa lúc tạm dừng). Log chỉ hiện khi xong.
  - Ưu điểm: sửa ít nhất (đổi mặc định của hai tham số).
- **C.** RPC gọi ngược (service gọi lại hàm của người gọi).
  - Nhược điểm: thêm một kênh ngược trong RPC cho đúng một chỗ dùng. Phức tạp, khó kiểm.
