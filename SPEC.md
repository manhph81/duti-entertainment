# SPEC — Port 1:1 AI Film Studio → Duti Entertainment

> Ghi nhận thay đổi yêu cầu ở cuối file (ngày · người quyết · nội dung).

## Mục tiêu
Mọi hành vi người dùng thấy được của AI-film-studio (baseline commit `aa7dd88` — [docs/port/BASELINE.md](docs/port/BASELINE.md)) có mặt trong Duti Entertainment, chạy trên kiến trúc Orchestrator + Saga microservice ([README.md](README.md) §3–4).

## Tiêu chí nghiệm thu
Port xong khi **cả 9 lớp** đều đạt (P-1…P-8 đo ở profile `local`, P-9 ở `hosted`):

| # | Lớp | Tiêu chí | Đo bằng |
|---|---|---|---|
| P-1 | Bề mặt chức năng | 367/367 hạng mục trong [docs/port/BASELINE-INVENTORY.md](docs/port/BASELINE-INVENTORY.md) có đích và ✅ | `make parity STRICT=1` |
| P-2 | Hợp đồng HTTP | 106 endpoint cùng path, method, mã lỗi, hình JSON; `ui/` cũ (chép ở G2) chạy không sửa trên API mới — tới khi xoá ở P-8 | replay snapshot nguồn vào `bff` / `edge` |
| P-3 | Artifact | 16 schema giống nguồn; job tạo ở nguồn (vd `0001`) mở được ở đích | validate + test import |
| P-4 | Hành vi luồng | Cùng chuỗi trạng thái, checkpoint, tin LINE cho 9 kịch bản: thành công · sửa · huỷ · hết quota · giới hạn ngày · QA trượt · tắt máy giữa chừng · đổi nhạc · series | golden run (LLM giả + media smoke) nguồn ↔ đích |
| P-5 | Test | 607 test nguồn có bản tương ứng xanh (giữ tên test) | CI |
| P-6 | Nền tảng & vận hành | `./run.sh`, `make check`, `make doctor`, `wsl_check.sh` chạy trên macOS + WSL2; `make docker-test` + `docker compose --profile app up` chạy trên cả hai (ADR-0015); cổng public chỉ 4 nhóm đường | người dùng chạy thật |
| P-7 | Nghiệm thu người dùng | Đạt lại SPEC P0 / P1 / P3 / Đăng bài của nguồn: 3 video giao qua LINE, ngắt giữa chừng resume, đăng thử 3 nền tảng, karaoke 1 bài, game chạy | biên bản `docs/acceptance/` |

| P-8 | UI mới (Expo) | App `apps/app` đủ 17/17 màn của `ui/` cũ trên **web, iOS, Android**; mọi hành vi trong `apps/app/COVERAGE.md` có test; ghép thiết bị + push hoạt động; chủ dự án duyệt trên cả 3 nền tảng → mới xoá `ui/` cũ | Jest + Playwright (web) + người dùng chạy trên máy thật — [ADR-0010](docs/adr/0010-expo-app-web-mobile.md) |

| P-9 | Hosted | Toàn app deploy lên **AWS ECS Fargate** (image từ ECR, tag = SHA) bằng Terraform (ADR-0015); capability tắt ở `hosted` (`ai.local`, `ops.machine`…) bị chặn đủ 5 lớp (worker · chọn engine → `engine_unavailable` · API 409 `feature_disabled` · app ẩn · cảnh báo khởi động); không request nào tới local-ai-agent / Ollama; LINE, app web + mobile, đăng bài, series chạy trên hosting; làm trọn 1 video trên hosting khi máy local gắn làm worker (ADR-0014), `worker_offline` khi máy tắt; Claude API chỉ chạy khi bật + đúng trần ngân sách (ADR-0013) | Test ma trận profile × capability + test mạng + deploy thật — [ADR-0011](docs/adr/0011-deploy-profiles-capabilities.md) |

## Kế thừa từ nguồn (giữ nguyên, kiểm lại ở P-7)
- **P0:** `final.mp4` 1080×1920, 30 fps, đúng độ dài ±10%, có giọng + phụ đề + nhạc, −14 LUFS.
- **P1:** QA script ≥ 85 và 0 lỗi chặn trên 3 video liên tiếp; render QA đạt (−14 ±1.5 LUFS, true peak ≤ −1 dBTP); ngắt assets / render rồi chạy lại không làm lại phần đã xong, kết quả giống hệt.
- **P3:** giao 1 video từ LINE tới khi nhận đường dẫn `final.mp4`; giả lập hết quota → tạm dừng rồi tự chạy tiếp.
- **Đăng bài:** không bao giờ đăng khi chưa có người bấm; ngắt giữa lúc tải lên → tải tiếp, không bài trùng; không token trong log / API / `publish.json`; hẹn giờ đúng (TikTok lỡ > 1 giờ thì không đăng).

## Ngoài phạm vi
Multi-tenant, tính năng mới chưa có ở nguồn (trừ app Expo — ADR-0010 và profile hosted — ADR-0011).

## Nhật ký thay đổi yêu cầu
| Ngày | Người quyết | Thay đổi |
|---|---|---|
| 2026-12-01 | Chủ dự án | Duyệt PLAN port 1:1; chọn Temporal làm orchestrator (ADR-0001); ADR-0002…0009 theo đề xuất của PLAN |
| 2026-12-01 | Chủ dự án | UI đổi sang **một app Expo (React Native) cho web + iOS + Android**, thay web UI JS thuần (ADR-0003 phần UI → [ADR-0010](docs/adr/0010-expo-app-web-mobile.md)); thêm tiêu chí P-8; `ui/` cũ giữ tới khi đạt P-8 |
| 2026-12-01 | Chủ dự án | **Toàn app deploy được lên hosting**; AI local (local-ai-agent / Ollama) chỉ chạy ở profile `local`, tắt ở `hosted`; thêm P-9 và mã lý do `engine_unavailable` — [ADR-0011](docs/adr/0011-deploy-profiles-capabilities.md) (thay ADR-0002). Q1–Q3 (nơi hosting, Claude, media) chờ quyết |
| 2026-12-01 | Chủ dự án | Xác nhận Temporal (ADR-0001) và port đủ 3 mảng (ADR-0009); Q1–Q3 theo đề xuất: hosting [ADR-0012](docs/adr/0012-hosting-platform.md), Claude API khi bật + ngân sách [ADR-0013](docs/adr/0013-claude-on-hosting.md), media qua máy local làm worker + API dự phòng [ADR-0014](docs/adr/0014-media-on-hosting.md); thêm mã lý do `worker_offline` |
| 2026-12-01 | Chủ dự án | Chạy bằng **Docker** (1 `Dockerfile` nhiều stage + `compose.yaml`) và hosting trên **AWS ECS Fargate + ECR** (RDS, Secrets Manager) — [ADR-0015](docs/adr/0015-docker-aws-ecs-ecr.md), thay phần container / Postgres / secret của ADR-0012 |
