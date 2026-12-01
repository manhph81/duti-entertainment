# ADR-0017: Chia `tests/` theo service ngay từ G2

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án yêu cầu 2026-12-01** ("tests cần chia vào các folder để dễ quản lý"); cách chia nhóm do agent đề xuất, chủ dự án xem lại (thay mục 5 của ADR-0016)

## Bối cảnh
ADR-0016 §5 giữ 42 file test nguồn phẳng trong `tests/` suốt G2, chỉ chia khi tới G3. Chủ dự án muốn chia ngay để dễ quản lý.

## Quyết định
- `tests/<nhóm>/test_*.py`, nhóm = service sở hữu phần code được test (cùng bảng ánh xạ ADR-0016): `orchestrator`, `bff`, `edge`, `creative`, `qa`, `media`, `publish`, `catalog`, `beat`, `libs` (cho `libs/platform`). Bảng file → nhóm nằm trong `tools/port/layout.py` (`TEST_GROUPS`), sinh lại bằng `make port-layout`.
- Giữ ở gốc `tests/`: `conftest.py` (fixture autouse dùng chung), `ui/` (test node của `ui/` cũ), `golden/` (fixture, vd job `0001`), `harness/`.
- Không thêm `__init__.py`; helper dùng chung giữa test đổi đường import (`tests.test_publish` → `tests.publish.test_publish`). Tên test + assert giữ nguyên (AGENTS.md quy tắc 13).
- Một file test chạm nhiều service (vd `orchestrator/test_gateway.py` gọi cả notify, media) xếp theo service mà nó chủ yếu kiểm; khi chuyển test vào từng service ở G3/G5 có thể tách tiếp.

## Hệ quả
- (+) Nhìn thư mục là biết test thuộc service nào; chạy riêng một nhóm `uv run pytest tests/publish`.
- (+) Bước chuyển sang `services/<tên>/tests/` ở G3/G5 chỉ còn là đổi thư mục cha.
- (−) Đường dẫn trong bảng kiểm BASELINE-INVENTORY (nhóm T) khác nguồn; cột *Đích* ghi đường mới.

## Phương án đã cân nhắc
- Giữ phẳng tới G3 (ADR-0016 §5).
- Chia ngay vào `services/<tên>/tests/`: đúng đích cuối nhưng `conftest.py` dùng chung phải tách hoặc nhân bản, rủi ro hơn trong G2.
