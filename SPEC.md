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

**Ngưỡng spike G4.1 (Temporal, ADR-0001)** — đo bằng `./scripts/temporal.sh spike` trên macOS M1 16 GB và WSL2 (`docs/spikes/G4.1-temporal.md`); không đạt trên một máy → phương án B của ADR-0001 bằng ADR mới. WSL2 ✅ 2026-12-01; macOS M1 hoãn theo quyết định của chủ dự án (nhật ký bên dưới):

| Đo | Ngưỡng |
|---|---|
| Server vừa khởi động, rảnh 60 s | RAM ≤ 300 MB · CPU ≤ 2 % một nhân |
| Sau tải 200 workflow cùng lúc | RAM ≤ 450 MB |
| Độ trễ một job (chạy riêng, trừ thời gian chờ timer) | ≤ 5 s |
| Lỗi | 0 workflow mất (200 / 200 xong) |

## Kế thừa từ nguồn (giữ nguyên, kiểm lại ở P-7)
- **P0:** `final.mp4` 1080×1920, 30 fps, đúng độ dài ±10%, có giọng + phụ đề + nhạc, −14 LUFS.
- **P1:** QA script ≥ 85 và 0 lỗi chặn trên 3 video liên tiếp; render QA đạt (−14 ±1.5 LUFS, true peak ≤ −1 dBTP); ngắt assets / render rồi chạy lại không làm lại phần đã xong, kết quả giống hệt.
  - (nguồn SPEC P1 #1–2, duyệt 2026-12-01) agent chạy một job mới chỉ từ `job new` + `pipelines/shorts-viral.yaml` + director skill, không bước nào dùng script tạm ngoài repo; mỗi stage để lại artifact hợp lệ theo schema cùng checkpoint, `job next <id>` in đúng bước tiếp theo.
- **P3:** giao 1 video từ LINE tới khi nhận đường dẫn `final.mp4`; giả lập hết quota → tạm dừng rồi tự chạy tiếp.
- **Đăng bài:** không bao giờ đăng khi chưa có người bấm; ngắt giữa lúc tải lên → tải tiếp, không bài trùng; không token trong log / API / `publish.json`; hẹn giờ đúng (TikTok lỡ > 1 giờ thì không đăng).
  - (nguồn SPEC Đăng bài #1, #2, #6, duyệt 2026-12-01; nguyên văn ở `docs/PUBLISH-PLAN.md` §9) từ 1 job đã phát hành đăng được 3 nền tảng bằng UI, mỗi bài đúng caption đã chọn, link nằm trong `publish.json` hợp lệ schema; nhãn AI tự bật ở YouTube (`containsSyntheticMedia`) và TikTok Direct Post (`is_aigc`), Facebook + TikTok hộp nháp có nhắc bật tay; hẹn giờ YouTube / Facebook do nền tảng giữ lịch, TikTok chờ trong `publish.json` và gateway đăng đúng giờ.

## Ngoài phạm vi
Multi-tenant, tính năng mới chưa có ở nguồn (trừ app Expo — ADR-0010 và profile hosted — ADR-0011).

## Nhật ký thay đổi yêu cầu
| Ngày | Người quyết | Thay đổi |
|---|---|---|
| 2026-12-01 | Chủ dự án | Duyệt PLAN port 1:1; chọn Temporal làm orchestrator (ADR-0001); ADR-0002…0009 theo đề xuất của PLAN |
| 2026-12-01 | Chủ dự án | UI đổi sang **một app Expo (React Native) cho web + iOS + Android**, thay web UI JS thuần (ADR-0003 phần UI → [ADR-0010](docs/adr/0010-expo-app-web-mobile.md)); thêm tiêu chí P-8; `ui/` cũ giữ tới khi đạt P-8 |
| 2026-12-01 | Chủ dự án | **Toàn app deploy được lên hosting**; AI local (local-ai-agent / Ollama) chỉ chạy ở profile `local`, tắt ở `hosted`; thêm P-9 và mã lý do `engine_unavailable` — [ADR-0011](docs/adr/0011-deploy-profiles-capabilities.md) (thay ADR-0002). Q1–Q3 (nơi hosting, Claude, media) chờ quyết |
| 2026-12-01 | Chủ dự án | Xác nhận Temporal (ADR-0001) và port đủ 3 mảng (ADR-0009); Q1–Q3 theo đề xuất: hosting [ADR-0012](docs/adr/0012-hosting-platform.md), Claude API khi bật + ngân sách [ADR-0013](docs/adr/0013-claude-on-hosting.md), media qua máy local làm worker + API dự phòng [ADR-0014](docs/adr/0014-media-on-hosting.md); thêm mã lý do `worker_offline` |
| 2026-12-01 | Chủ dự án (agent đề xuất) | Đối chiếu SPEC nguồn: bổ sung vào "Kế thừa từ nguồn" các tiêu chí còn thiếu (P1 #1–2; Đăng bài #1, #2, #6). Không đổi tiêu chí nào đã có. Kèm PLAN 7.3b (PB6 audit TikTok) |
| 2026-12-01 | Chủ dự án | Chạy bằng **Docker** (1 `Dockerfile` nhiều stage + `compose.yaml`) và hosting trên **AWS ECS Fargate + ECR** (RDS, Secrets Manager) — [ADR-0015](docs/adr/0015-docker-aws-ecs-ecr.md), thay phần container / Postgres / secret của ADR-0012 |
| 2026-12-01 | Chủ dự án (agent đề xuất) | Ngưỡng đạt của spike G4.1 (Temporal): RAM rảnh ≤ 300 MB lúc vừa khởi động, CPU rảnh ≤ 2 %, RAM sau tải 200 workflow ≤ 450 MB, độ trễ 1 job ≤ 5 s ngoài timer, 0 workflow mất — thay đề xuất đầu (≤ 250 MB rảnh, 200 job ≤ 60 s) sau lần đo WSL2 đầu tiên |
| 2026-12-01 | Chủ dự án | G4.1 nghiệm thu **trên WSL2 trước** (đạt cả 5 ngưỡng); đo macOS M1 **hoãn**, chưa bỏ — vẫn phải đạt trước khi dùng Temporal thật trên M1 (G4.2 chạy được trên WSL2, rủi ro RAM của ADR-0001 trên M1 còn mở) |
| 2026-12-01 | Chủ dự án | Bước intake **giữ nguyên chủ đề người dùng nhập**: sửa `skills/directors/intake.md` (trước đó skill bảo viết `topic` "cụ thể, có góc nhìn" nên model đổi chủ đề, job 0002); góc nhìn cụ thể để bước proposal. Khác nguồn, ghi ở `docs/port/BASELINE.md` |
| 2026-12-01 | Chủ dự án | Bước intake cũng **giữ nguyên đối tượng (`audience`)** đã có trong brief (người dùng nhập hoặc mặc định lúc tạo job), chỉ tự viết khi trống — cùng bản sửa `skills/directors/intake.md` |
| 2026-12-01 | Chủ dự án | Đối tượng của job mới quyết bằng code lúc tạo job: nhập → giữ nguyên · không nhập → đối tượng của hồ sơ kênh · còn lại → mặc định của config; model ở bước intake không viết lại (khối hồ sơ kênh chỉ còn áp `tone`) |
| 2026-12-01 | Chủ dự án | **Orchestrator mặc định = Temporal** (ADR-0022 đủ điều kiện: P-4 9/9 trên Temporal, job 0002 tự duyệt + 0003 có cổng duyệt chạy thật đúng). `DUTI_ORCHESTRATOR=threads` để về thread; thiếu Temporal CLI → tự chạy thread + cảnh báo; Temporal của compose đang giữ cổng → dùng luôn |
| 2026-12-02 | Chủ dự án | **Bỏ đường lùi `threads` của gateway trước khi đo macOS M1** (ADR-0030, thay một phần ADR-0023 mục 5): gateway luôn chạy Temporal, không có Temporal thì dừng khởi động với hướng dẫn cài; `DUTI_ORCHESTRATOR` bỏ (còn trong `.env` → cảnh báo, bỏ qua). Rủi ro chấp nhận: Mac M1 chưa đo mà không còn đường lùi — M1 không đạt thì ADR mới. `Runner.tick` giữ làm "một nhịp" cho test nguồn + golden P-4 |
