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
