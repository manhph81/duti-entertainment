# ADR-0019: Chỗ ráp app (composition root) của profile `local` trong G3

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (bổ sung ADR-0018)

## Bối cảnh
ADR-0018 cắt import chéo giữa service bằng read model, shared kernel và port; baseline đã từ 172 xuống 89. Còn một
loại ADR-0018 chưa nói: **chỗ ráp app**. `services/edge/app.py` (nguồn: `gateway/app.py`) là chỗ duy nhất *dựng* mọi
thứ của profile `local` (1 tiến trình, PLAN G2.3): `Store`, `Runner`, `LineClient`, `TaskManager`, router của `bff`
(`api.router`, `ui_router`, `publish_oauth_router`, middleware `GzipText` / `PublicPortOnly`), `remote`, 3 thread nền
(runner, agent lane, publish loop gọi `orchestrator.publish_tick` + `series_publish`), `recover_interrupted`, `orphans`.
Đó là **9 cặp** import chéo (`edge.app → bff.api, bff.remote, notify.line_api, orchestrator.{runner, store, tasks,
orphans, publish_tick, series_publish}`). Dựng đối tượng thì phải biết lớp cụ thể — port không thay được việc này.

`uvicorn` chạy `services.edge.app:app` (`services/bff/serve.py`), test import `services.edge.app` (có `importlib.reload`
ở `tests/orchestrator/test_gateway.py`), golden G0.3 dựng đúng app này.

## Quyết định (đề xuất A)
1. **`services/edge/app.py` là composition root của profile `local`** cho tới G5: module **duy nhất** được import
   nhiều service, chỉ để *dựng và nối* (tạo đối tượng, gắn router, chạy thread nền) — không thêm logic nghiệp vụ.
2. Trong `.importlinter`, 9 cặp `services.edge.app -> …` tách thành nhóm **"composition root (ADR-0019)"** có ghi chú,
   không tính vào baseline phải về 0 của ADR-0018. `tests/harness/test_boundaries.py` kiểm: chỉ `services.edge.app` có
   cặp trong nhóm này, và nhóm đó không thêm đích mới.
3. Mục tiêu của G3.2 đổi từ "0 ngoại lệ" (ADR-0018 *Hệ quả*) thành **"0 ngoại lệ ngoài composition root"**.
4. G5 (mỗi service một tiến trình): mỗi service có entrypoint riêng, `edge.app` chỉ còn webhook / `/media` /
   `/healthz` / OAuth redirect; nhóm ngoại lệ về 0 (ADR mới khi đó).

## Hệ quả
- (+) Không đổi gì người dùng thấy: `./run.sh`, `services.edge.app:app`, test, golden giữ nguyên (P-6, P-2, P-4).
- (+) Ngoại lệ có tên, có ranh giới, có test — không phải "danh sách bỏ qua" chung.
- (−) G3 kết thúc với 9 import chéo (có chủ ý) thay vì 0.
- (−) Phải giữ kỷ luật "chỉ dựng, không logic" ở `edge/app.py`; webhook LINE (`/line/webhook`) và `/media` hiện cũng ở
  file này (của edge, đúng chỗ) — giữ nguyên.

## Phương án đã cân nhắc
- **B — dời phần ráp sang package riêng không phải service** (vd `apps/studio/main.py`), `edge/app.py` chỉ còn router của
  edge: ranh giới sạch hơn ngay, nhưng đổi đường `uvicorn`, `run.sh` / `serve.py`, mọi test import `services.edge.app`
  (≈ 10 chỗ, có `reload`), golden runner — rủi ro lớn hơn cho lợi ích chưa cần trước G5.
- **C — ráp qua port** (`ports.orchestrator().make_runner(…)`…): biến port thành factory của mọi lớp, che chứ không
  bỏ phụ thuộc; trái ý ADR-0018 §2 (port = hành vi được gọi, không phải nơi tạo đối tượng).
