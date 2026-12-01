# ADR-0033: Dời baseline của đợt port sang commit nguồn đã sửa (sau `ec535f8`) — kiểm kê, golden và tài sản tĩnh ghi lại từ đó

> Ngày: 2026-12-06 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-06** (PLAN Δ1.2) · đi cùng ADR-0032

## Bối cảnh
- **Baseline hiện tại** là `aa7dd88` (2026-12-01, 607 test, 367 hạng mục). Nó được ghim ở ba chỗ:
  - `docs/port/BASELINE.md`: `tools/parity/inventory.py` `baseline_rev()` đọc commit ở đây;
  - `tools/port/layout.py` `BASELINE = "aa7dd88"`: tài sản tĩnh + `STATIC_PATCHES`, mà `tests/harness/test_port_parity.py`
    so với commit này;
  - golden G0.3 (`tests/golden/api/source.json`, `flows.json`), ghi từ sandbox của nguồn tại commit đó (`make golden`).
- **Quy tắc 13** định thay đổi sau baseline thì ghi vào bảng delta rồi port kèm. Cách đó hợp với **sửa lỗi nhỏ**.
- **Delta hiện có** (bảng delta, `docs/port/BASELINE.md`) lớn và đổi bề mặt:
  - 179 file, +11 554 dòng;
  - 11 endpoint mới, 3 tác vụ UI mới, 1 pipeline mới, 2 schema mới, 1 màn UI mới, khoảng 61 test mới;
  - nếu ADR-0032 được duyệt, thêm cả mảng hoạt hình.
- **Golden ghi tại `aa7dd88` không thể có các endpoint / kịch bản mới.** P-1 (367) và P-5 (607) cũng không còn là con
  số của nguồn hiện hành.
- **Commit `ec535f8` làm hỏng nguồn** (xoá nhầm 14 file, dấu xung đột). PLAN Δ1.0: chủ dự án sửa ở nguồn, rồi commit;
  commit đó gọi là **điểm đồng bộ** dưới đây.
- **`make port-layout` đã tự từ chối từ G3**, vì `services/` / `libs/` khác baseline. Hiện chưa có công cụ chép riêng
  tài sản tĩnh của một delta.

## Quyết định
1. **Baseline mới = điểm đồng bộ** (commit Δ1.0 của nguồn, nguồn có pytest xanh).
   - `docs/port/BASELINE.md`: commit, ngày, số test và hạng mục tại commit mới. Giữ một dòng lịch sử cho `aa7dd88`.
   - `tools/port/layout.py`: `BASELINE` thành commit mới.
   - Bảng delta: các dòng `ead98a8` / `ec535f8` chuyển trạng thái thành "gộp vào baseline mới".
2. **Kiểm kê:** `make inventory` sinh lại từ commit mới.
   - Giữ ID và cột đã điền của 367 dòng cũ. Hạng mục mới nhận ID mới, cột *Đích* / *Parity* trống tới khi port.
   - Hạng mục nguồn đã bỏ (nếu có) ghi rõ "bỏ ở nguồn, commit …", không xoá dòng.
   - **P-1 = số dòng mới.**
3. **Tài sản tĩnh: công cụ mới `tools/port/delta.py`.**
   - Chép các file **tĩnh** (`STATIC_PATHS`: config, pipelines, schemas, skills, library, ui, scripts, docs…) đã đổi
     giữa baseline cũ và mới.
   - Áp `STATIC_PATCHES` (đổi tên module ADR-0016 + bản vá có chủ ý, gồm `anim.prompt_dir` của ADR-0032).
   - **Không đụng code** `services/` / `libs/` / `tests/`: với file code đã đổi, nó in danh sách kèm đích theo bảng
     ADR-0016 để port tay (quy tắc ADR-0018: import chéo qua port).
   - Có `--dry-run`. Chạy lại được, không đổi gì khi đã đồng bộ.
   - `test_port_parity` tiếp tục so tài sản tĩnh với baseline mới.
4. **Golden:**
   - `make golden` ghi lại từ commit mới. **Người dùng chạy** (quy tắc 3): cần sandbox của nguồn và `uv sync` ở đó.
   - Kịch bản golden P-2 thêm lời gọi 11 endpoint mới. P-4 thêm kịch bản `animation` (LLM giả + công cụ hoạt hình
     giả), nếu SPEC duyệt.
   - `KNOWN` / `INTENTIONAL_TEXT` của `golden_api.py` kiểm lại: các vị trí byte có thể đổi.
5. **P-5:** số test nguồn tại commit mới thành mốc mới. Test của nhóm X (xoá nhầm) có lại sau Δ1.0. Test chép vẫn giữ
   tên + assert (quy tắc 13).
6. **Từ nay:** commit nguồn mới (sửa lỗi) vẫn theo bảng delta. Lần dời baseline sau cũng phải có ADR.

## Hệ quả
- **Được:**
  - parity đo với nguồn **hiện hành**: golden có endpoint / kịch bản mới, P-1 / P-5 đúng số;
  - phần tĩnh của delta chép bằng công cụ (lặp lại được), không chép tay hơn trăm file;
  - code vẫn port tay theo service, có test.
- **Phải trả:**
  - một lần ghi lại inventory + golden (người dùng chạy golden);
  - viết `tools/port/delta.py` + test;
  - khoảng thời gian bảng parity chưa xanh (dòng mới chờ port).
- **Không đổi:** cách port code (ADR-0016 / 0018), các khác biệt có chủ ý đã ghi, quy tắc 13.

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên: dời baseline, công cụ delta cho tài sản tĩnh.
- **B.** Giữ `aa7dd88`, port theo bảng delta, thêm tay dòng inventory và một golden phụ cho phần mới.
  - Nhược điểm: hai mốc golden song song, P-1 / P-5 không còn khớp một commit nguồn nào, công cụ parity phải biết hai
    baseline. Chép tay hơn trăm file tĩnh, dễ sót.
- **C.** Dời baseline nhưng chép lại toàn bộ bằng `make port-layout`.
  - Nhược điểm: đè lên `services/` / `libs/` đã tách service (G3–G6). Lệnh đó tự từ chối là có lý do.
