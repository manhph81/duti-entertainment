# Architecture Decision Records

Mỗi quyết định kiến trúc 1 file `NNNN-ten.md` (mẫu: [template.md](template.md)). Agent soạn, **chủ dự án duyệt**; đổi quyết định = ADR mới ghi *Thay cho ADR-NNNN*, không sửa nội dung quyết định của ADR cũ. Chỉ được sửa ADR đã chấp nhận ở: dòng *Trạng thái* (chấp nhận / thay bởi / liên kết), và đính chính câu chữ **không đổi quyết định** (ghi ở mục *Đính chính* cuối ADR, có ngày + lý do).

Tên profile: `cloud` trong ADR-0002…0005 chính là profile `hosted` (đổi tên ở ADR-0011).

| ADR | Quyết định | Trạng thái |
|---|---|---|
| [0001](0001-orchestrator-temporal.md) | Orchestrator dùng Temporal | Chấp nhận |
| [0002](0002-local-first-profile.md) | Profile mặc định là `local` (1 máy) | Thay bởi 0011 |
| [0003](0003-stack-python-vanilla-ui.md) | Giữ Python 3.11 + FastAPI, UI JS thuần không build | Chấp nhận · phần UI thay bởi 0010 |
| [0004](0004-database-per-service.md) | Mỗi service một kho dữ liệu | Chấp nhận |
| [0005](0005-artifact-store-layout.md) | Giữ layout `projects/<job>/` sau `ArtifactStore` | Chấp nhận |
| [0006](0006-communication.md) | Lệnh = activity, truy vấn = REST nội bộ, event = outbox | Chấp nhận |
| [0007](0007-monorepo-layout.md) | Monorepo | Chấp nhận |
| [0008](0008-no-git-history.md) | Chép code không kèm lịch sử git | Chấp nhận |
| [0009](0009-product-scope.md) | Port đủ 3 mảng: studio video, beat/karaoke, game Duti Paint | Chấp nhận (xác nhận 2026-12-01) |
| [0010](0010-expo-app-web-mobile.md) | Một app Expo (React Native) cho iOS, Android và web — thay phần UI của 0003 | Chấp nhận |
| [0011](0011-deploy-profiles-capabilities.md) | Deploy toàn app lên hosting; AI local (Ollama) chỉ bật khi chạy local — profile + capability | Chấp nhận (Q1–Q3 chốt ở 0012–0014) |
| [0012](0012-hosting-platform.md) | Hosting: Vercel (app web) · container managed (service) · Temporal Cloud · Postgres · Cloudflare R2 | Chấp nhận · container / Postgres / secret thay bởi 0015 |
| [0013](0013-claude-on-hosting.md) | Engine Claude ở hosting: Claude API, chỉ khi chủ studio bật, có trần ngân sách | Chấp nhận |
| [0014](0014-media-on-hosting.md) | Media ở hosting: máy local gắn làm worker, phần CPU chạy trên hosting, API trả tiền dự phòng có ngân sách | Chấp nhận |
| [0015](0015-docker-aws-ecs-ecr.md) | Đóng gói Docker; hosting trên AWS ECS Fargate, image ở ECR, RDS, Secrets Manager (thay một phần 0012) | Chấp nhận |
| [0016](0016-python-package-layout.md) | Package Python `services.*` / `libs.*` + bảng ánh xạ module `studio` / `gateway` → service, đổi import bằng script (bổ sung 0007) | Chấp nhận · mục 5 (test phẳng) thay bởi 0017 |
| [0017](0017-tests-by-service.md) | Chia `tests/` theo service ngay từ G2 (`tests/<service>/`) | Chấp nhận (chủ dự án yêu cầu) |
| [0018](0018-cut-cross-service-imports.md) | Cắt 172 import chéo: dữ liệu qua `libs/contracts` + ArtifactStore, hành vi qua port + adapter in-process (bảng 1 chỗ), quy tắc thuần vào shared kernel | Chấp nhận |
| [0019](0019-composition-root.md) | `services/edge/app.py` là composition root của profile `local` tới G5: 9 import chéo có tên, có test, ngoài baseline phải về 0 | Chấp nhận (phương án A) |
| [0020](0020-message-contracts.md) | Schema lệnh / event giữa service: JSON Schema có version trong `libs/contracts/messages/`, envelope chung, ví dụ + test contract hai phía; event ghi song song cột `msg`, không đổi hành vi (G3.4) | Chấp nhận (phương án A) |
| [0021](0021-artifact-store-repositories.md) | `ArtifactStore` (`libs/platform/artifacts.py`, FS ở local, validate schema khi ghi) + repository mỗi service bọc kho hiện có; chuyển `data_dir() / job` dần với baseline chỉ giảm; không đổi định dạng lưu (G3.5) | Chấp nhận (phương án A) |
| [0022](0022-video-production-workflow.md) | `VideoProductionWorkflow` G4.2: bậc 2a = vỏ Temporal quanh `Runner.run` (activity `advance`, 2 task queue × 1 activity = 2 lane tuần tự như nguồn, timer bền cho quota / giới hạn ngày, signal từ `Runner.handle`, công tắc `DUTI_ORCHESTRATOR`); bậc 2b = activity theo stage + signal có kiểu + `gpu-lock` | Chấp nhận (phương án A) |
| [0023](0023-g4-remaining.md) | Phần còn lại của G4: activity mỗi bước (`begin` / `step` tách từ `Runner.run`, patched + replay), signal `command` có kiểu; `gpu-lock` Temporal sang G5; retry khi crash + test `kill -9`; publish loop + OpsTask thành workflow, StepEdit / MusicSwap ở lại `handle`; `recover` thành activity, gỡ hẳn `threads` sau khi M1 đạt | Chấp nhận (phương án A) · `gpu-lock` Temporal thay bởi 0028 · mục 5 thay bởi 0030 |
| [0024](0024-service-processes.md) | G5 tách service: mỗi service 1 tiến trình (`/healthz` + `/rpc/<phương thức>` trên 127.0.0.1, token service), `RemoteAdapter` chung thay adapter in-process theo `config/services.yaml`, gateway giám sát tiến trình con (không sửa `run.sh`), lời gọi port = RPC đồng bộ, activity Temporal của service từ G5.7 (media); bắt đầu bằng catalog | Chấp nhận (phương án A) · mục 5 thay bởi 0028 |
| [0025](0025-g5-notify-edge.md) | G5.2: notify thành tiến trình con (`NotifyPort` mới, token LINE chỉ ở notify, `LineSender` qua RPC, notify không trả lời = như LINE mất mạng, codec thêm `bytes`); edge là chính tiến trình gateway (bff + orchestrator ở lại — không tách ở G5), RPC của edge trên socket nội bộ 127.0.0.1 | Chấp nhận (phương án A) |
| [0026](0026-g5-publish.md) | G5.4: publish thành tiến trình con; 5 khối ghép đối tượng HTTP / contextvar trong route bff chuyển nguyên vào publish (`disconnect`, `youtube_playlists`, `cancel_now`, `reschedule_now`, `refresh_all`), port bỏ `http_client` / `http_interactive` / `publisher` / `tokens_using`; codec thêm `datetime` / `date` / `timedelta`; token đăng bài chỉ ở publish, `DUTI_DOTENV=0` chặn cả `.env` của `tokens.py` | Chấp nhận (phương án A) |
| [0027](0027-g5-creative.md) | G5.5: creative thành tiến trình con; `engine.using` / `current` (contextvar model của stage) chuyển vào `libs/contracts/engines.py`, port bỏ `engine_using` / `engine_current`; RPC mang ngữ cảnh lời gọi cả hai chiều (bảng `CONTEXT` tường minh, `fallback_note` ghi ngược tới runner); timeout RPC theo `timeout_s` / `budget_s` + 60 s; dừng giữa chừng giữ như nguồn | Chấp nhận (phương án A) |
| [0028](0028-g5-media-gpu-lock.md) | G5.7: gateway phục vụ port orchestrator trên socket nội bộ (một `gpu-lock` cho mọi tiến trình — sửa lỗi Lab của creative giữ khoá riêng; mọi lần ghi trạng thái qua orchestrator), GPU của tiến trình con chết được trả; media thành tiến trình con (12 phương thức), `assets.sh` / `render.sh` giữ như cũ; worker Temporal của media + `gpu-lock` trên Temporal chuyển sang G8 (thay một phần 0024 §5, 0023) | Chấp nhận (phương án A) |
| [0029](0029-fit-script-over-rpc.md) | Sửa lỗi G5.5 (job 0005 "RPC cannot send function"): `fit_script` tách thành `fit_next` / `fit_take`, runner tự chạy vòng gọi model (tạm dừng, log như nguồn), port bỏ `local_fit_script`; test chặn mọi `lambda` / hàm truyền qua port; creative trở lại `remote` sau đó | Chấp nhận (phương án A) |
| [0030](0030-remove-threads-mode.md) | G4.5b trước khi đo macOS M1: gateway luôn chạy Temporal (bỏ 4 luồng nền, `DUTI_ORCHESTRATOR`, `recover_interrupted` gọi thẳng; không có Temporal = dừng với thông báo); `Runner.tick` / `tick_agent` ở lại chỉ làm "một nhịp" cho test nguồn + golden P-4 khớp từng bước; test lifespan dùng engine giả (thay một phần 0023 mục 5) | Chấp nhận (phương án A) |
| [0031](0031-observability.md) | G6.1 Quan sát: trace OpenTelemetry, trace id suy từ job id (1 job = 1 trace qua Temporal, RPC `traceparent`, công cụ con `TRACEPARENT`), thuộc tính theo danh sách cho phép (không prompt / key); file `projects/_traces/` + lệnh `services.orchestrator.trace <job>`, OTLP tuỳ chọn; log JSON song song `projects/_logs/` (log chữ giữ nguyên); metric từ span, `usage.jsonl` giữ; `DUTI_TRACE=0` tắt | Chấp nhận (phương án A) |
