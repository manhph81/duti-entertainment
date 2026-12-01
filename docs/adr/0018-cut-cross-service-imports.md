# ADR-0018: Cắt import chéo giữa các service — port + adapter in-process, dữ liệu qua libs

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt 2026-12-01** (áp dụng PLAN G3.2; liên quan ADR-0006, ADR-0016) · mục tiêu "0 ngoại lệ" → "0 ngoại lệ ngoài composition root": [ADR-0019](0019-composition-root.md)

## Bối cảnh
Sau G2 (chép 1:1, ADR-0016), code của 10 service import thẳng lẫn nhau: **172 cặp module** (237 chỗ import, 172 nằm trong
hàm), có vòng hai chiều (orchestrator ↔ creative, orchestrator ↔ media, orchestrator ↔ publish). `services/bff/api.py`
một mình ≈ 100 chỗ. AGENTS.md quy tắc 6 đòi service chỉ import `libs/*` và chính nó; G3.1 đã khoá 172 cặp làm baseline
trong `.importlinter` (chỉ được giảm — `tests/harness/test_boundaries.py`). PLAN G3.2 nói "cắt thành port / adapter
in-process" nhưng chưa nói port đặt ở đâu, nối thế nào, và phần dữ liệu dùng chung xử lý ra sao.

Đo theo module bị import nhiều nhất: `creative.series` (10), `catalog.channel` (9), `orchestrator.checkpoint` (7),
`orchestrator.releases` (7), `catalog.music_suggest` (6), `qa.captions` (6), `creative.story`, `creative.engine` (5),
`qa.script_timing`, `orchestrator.versions`, `edge.public_url`, `media.character`, `notify.commands` (4)… Phần lớn là
**đọc dữ liệu** của service khác (hồ sơ kênh, series, checkpoint, bản phát hành), phần còn lại là **gọi hành vi**
(chấm QA, cắt nhạc, đăng bài, chạy stage, gửi LINE) và vài **quy tắc thuần** (đổi âm tiết ↔ giây).

## Quyết định
Mỗi import chéo được xử lý theo đúng **một** trong 3 cách, theo loại của nó:

1. **Đọc / ghi dữ liệu thuộc service khác → `libs/contracts` + `ArtifactStore` (G3.5 kéo lên làm cùng).**
   - Dữ liệu nằm trong `projects/<job>/` (checkpoint, versions, releases, brief, script…) và `_series/`, `library/`
     (kênh, nhân vật, nhạc) được đọc qua *read model* có kiểu trong `libs/contracts/` (hàm đọc + validate schema,
     không logic nghiệp vụ), đi qua `ArtifactStore` (ADR-0005: giữ nguyên layout).
   - **Ghi** vẫn chỉ do service sở hữu: checkpoint / invalidate / versions chỉ orchestrator ghi (AGENTS.md quy tắc 7);
     service khác muốn đổi trạng thái thì gọi port của orchestrator (cách 2).
2. **Gọi hành vi của service khác → port.**
   - Hợp đồng: `libs/contracts/ports/<service>.py` — một `Protocol` + kiểu vào / ra (dataclass / TypedDict, có version).
   - Adapter in-process: `services/<service>/port.py` hiện thực `Protocol` bằng chính code hiện có (không đổi logic).
   - Nối: `libs/common/ports.py` giữ **một bảng duy nhất** `service → "services.<service>.port:Adapter"`, nạp bằng
     `importlib` khi gọi lần đầu (`ports.qa().score_script(job)`). Đây là chỗ đảo phụ thuộc có chủ ý: import-linter
     không thấy chuỗi này; G4 / G5 đổi bảng sang Temporal activity / REST client (ADR-0006) mà người gọi không đổi.
   - Test harness kiểm: mỗi adapter trong bảng hiện thực đủ `Protocol` của nó; không chỗ nào khác dùng `importlib` để
     với sang service khác.
3. **Quy tắc thuần dùng ở ≥ 2 service → `libs/common/<chủ đề>.py` ("shared kernel").** Chỉ khi: hàm thuần, không IO,
   không đọc config / file, không phụ thuộc service nào. Mỗi lần dời ghi 1 dòng trong MAP (chủ sở hữu nghiệp vụ vẫn
   là service cũ). Ứng viên đã thấy: phép tính thời lượng của `qa.script_timing`; còn lại xét từng PR.

**Không đổi hành vi.** Mỗi PR của G3.2: 607 test nguồn xanh, golden `api` + `flow` (G0.3) phát lại trùng khớp,
`make lint` xanh và **hạ `BASELINE_MAX`** trong `tests/harness/test_boundaries.py` đúng bằng số cặp đã cắt.

**Test (AGENTS.md quy tắc 13):** khi code chuyển sang port / read model, test được đổi **đích monkeypatch và câu import**
cho đúng chỗ mới; giữ nguyên tên test và assert. Không bỏ test nào. ADR này là căn cứ cho các thay đổi đó.

**Thứ tự (mỗi bước 1 PR, từ ít rủi ro đến nhiều):**

| Bước | Phạm vi | Cặp cắt dự kiến |
|---|---|---|
| a | `libs/contracts` read model + `ArtifactStore` cho kênh, nhân vật, series, story, checkpoint / versions / releases (chỉ đọc) | phần lớn import tới `catalog.channel`, `creative.series/story`, `media.character`, `orchestrator.checkpoint/releases/versions` |
| b | shared kernel (`script_timing` …) + port `qa`, `catalog`, `notify` | `qa.*`, `catalog.music_suggest`, `notify.*` |
| c | port `media`, `beat`, `publish` | `media.*`, `beat.*`, `publish.*` |
| d | port `creative`, `orchestrator`, `edge` (các vòng hai chiều với orchestrator) | phần còn lại ngoài bff |
| e | `bff`: tách `api.py` thành router theo domain (PLAN G3.3), mỗi router chỉ gọi port / read model | ≈ 100 chỗ của bff → **0** |

## Hệ quả
- (+) Quy tắc 6 đạt bằng cơ chế kiểm được (import-linter 0 ngoại lệ); G4 / G5 chỉ thay adapter, không sửa người gọi.
- (+) Dữ liệu dùng chung có một chỗ đọc có kiểu + validate, khớp với `ArtifactStore` cần cho profile `hosted` (R2).
- (−) Thêm một lớp gián tiếp (Protocol + adapter + bảng) — với 1 người vận hành là chi phí đọc code; giữ bảng 1 chỗ
  và mỗi Protocol nhỏ (chỉ những gì đang thật sự được gọi chéo).
- (−) Đổi đích monkeypatch trong test (giữ tên + assert) — rủi ro sót, nhưng golden G0.3 + 607 test bắt được lệch.
- (−) G3.5 (ArtifactStore) làm sớm hơn thứ tự trong PLAN (cùng bước a).

## Phương án đã cân nhắc
- **Dời mọi module dùng chung vào `libs/`:** nhanh nhất, nhưng `libs` thành nơi chứa nghiệp vụ không chủ, quyền ghi dữ
  liệu (checkpoint) bị phân tán — trái quy tắc 7.
- **Cho phép import 1 module "public" của mỗi service (`services/<x>/api.py`):** ít code hơn, nhưng vẫn là phụ thuộc
  lúc import giữa service, trái quy tắc 6, G5 vẫn phải sửa người gọi.
- **Bỏ qua G3.2, tách thẳng ở G5 thành gọi mạng:** big-bang, mất lưới an toàn in-process; trái chiến lược strangler của PLAN §4.
