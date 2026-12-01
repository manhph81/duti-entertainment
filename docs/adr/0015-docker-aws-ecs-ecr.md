# ADR-0015: Đóng gói Docker; hosting chạy trên AWS ECS (Fargate), image ở Amazon ECR

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án yêu cầu: chạy source bằng Docker, sau này deploy lên AWS ECS + ECR.
> Thay một phần [ADR-0012](0012-hosting-platform.md):
> - *nền tảng container managed (Fly.io / Render / Railway)* → **AWS ECS Fargate + ECR**;
> - *Postgres managed* → **Amazon RDS for PostgreSQL**;
> - *secret store của nền tảng container* → **AWS Secrets Manager**.
>
> Phần còn lại của ADR-0012 giữ nguyên: Vercel cho app web, Temporal Cloud, Cloudflare R2, domain `app.` / `api.` / `hook.`, `staging` + `production`, Terraform.

## Bối cảnh

- Profile `hosted` ([ADR-0011](0011-deploy-profiles-capabilities.md)) cần chạy các service Python (FastAPI + worker Temporal) dưới dạng tiến trình dài.
- Chủ dự án chọn **AWS ECS** để chạy và **Amazon ECR** để lưu image, nên cần một cách đóng gói thống nhất cho máy dev, CI và AWS.
- Ràng buộc kế thừa:
  - Worker GPU / MLX **luôn native**, không chạy trong Docker trên Mac (ADR-0002, ADR-0014). Fargate không có GPU.
  - Profile `local` (`./run.sh`, 1 máy) vẫn là chuẩn parity 1:1, **không** bắt buộc Docker.
  - Không bí mật trong image, log, API (AGENTS.md quy tắc 8). Lệnh chạy lâu (build image, push, deploy) giao người dùng chạy (quy tắc 3).
- Repo hiện chưa có code service (chép ở G2). Đóng gói phải dùng được ngay cho phần đang có (tool + test harness) và cho code sau G2, không sửa lại cấu trúc.

## Quyết định

### 1. Một `Dockerfile` nhiều stage ở gốc repo

| Stage | Nội dung | Dùng cho |
|---|---|---|
| `base` | `python:3.11-slim-bookworm` (ghim digest) + `ffmpeg`, `fonts-dejavu-core` (font tiếng Việt cho phụ đề Pillow), `tini`; user không phải root `duti` (uid 10001) | nền chung |
| `deps` | `uv sync --frozen --no-dev` vào `/opt/venv` (uv ghim phiên bản, lấy từ image chính thức) — chỉ phụ thuộc `pyproject.toml` + `uv.lock` để cache layer | |
| `test` | `deps` + `git`, `make`, dependency dev; chạy `make test` lúc build | CI, kiểm image |
| `runtime` | `base` + `/opt/venv` + mã nguồn (chủ sở hữu root, chỉ đọc); chạy bằng user `duti`, `ENTRYPOINT tini`; **lệnh chạy do ECS task / compose chỉ định** (vd `python -m services.bff` sau G2) | ECS, compose |

- **Tới G4:** 1 image `duti/app` chứa mọi service; mỗi ECS service chọn lệnh riêng.
- **Từ G5:** mỗi service 1 repo ECR `duti/<service>`, build từ cùng `Dockerfile` (build-arg `SERVICE`, chỉ chép service đó + `libs/`).
- `.dockerignore` loại `.git`, `.env*` (trừ `.env.example`), `projects/`, `models/`, `.venv`, cache, file media của `library/`.
- Image chạy được với **root filesystem chỉ đọc**: chỉ ghi vào `/tmp` và volume dữ liệu. Artifact đi qua `ArtifactStore` (R2), không ghi vào container.

### 2. Chạy bằng Docker trên máy: `compose.yaml` (profile `compose`)

`docker compose` dựng trên máy một bản giống `hosted` để thử trước khi lên AWS:

| Service compose | Thay cho trên AWS |
|---|---|
| `temporal` (Temporal CLI `server start-dev`, UI :8233) | Temporal Cloud |
| `postgres` (16) | RDS PostgreSQL |
| `s3` (SeaweedFS, API S3 :8333) | Cloudflare R2. Image MinIO không còn kéo được công khai từ Docker Hub / Quay (kiểm 2026-12-01). |
| `check` (stage `test`) | CI |
| các service app (sau G2, profile compose `app`) | ECS services |

- Cổng chỉ mở trên `127.0.0.1`. Container app chạy với `DUTI_PROFILE=hosted`, nên capability `ai.local` / `ops.machine` tắt đúng như trên AWS.
- Worker GPU / Ollama vẫn chạy native trên máy và nối vào `temporal` của compose, giống mô hình worker của ADR-0014.

### 3. Amazon ECR

- Repo `duti/app` (sau G5: `duti/<service>`).
- **Tag bất biến** (immutable) = git SHA đầy đủ của commit build; không dùng `latest`.
- Quét lỗ hổng khi push (scan on push). Lifecycle: giữ 30 image gần nhất; image không tag xoá sau 7 ngày.
- Build cho `linux/amd64` (Fargate X86_64), build trên CI. Build trên Mac M1 chỉ để chạy compose (kiến trúc máy). Chuyển sang Graviton (arm64) = ADR mới.

### 4. Amazon ECS (Fargate)

- **Cluster:** mỗi môi trường 1 cluster (`duti-staging`, `duti-production`).
- **Service:** mỗi đơn vị chạy là 1 ECS service:
  - `edge`, `bff`: sau ALB;
  - các worker: `orchestrator`, `creative`, `qa`, `publish`, `notify`, `catalog`, `media-cpu`.
- **Mạng:**
  - ALB ở public subnet, định tuyến theo host: `hook.` → `edge`, `api.` → `bff`. Listener rule của `hook.` chỉ cho 4 nhóm đường (`/line/webhook`, `/media/*`, `/healthz`, OAuth redirect), giữ nguyên nguyên tắc cổng public của nguồn, kiểm cả ở app.
  - Task ở private subnet, ra internet qua NAT (LINE, YouTube / Meta / TikTok, Temporal Cloud, R2, Claude API).
  - REST nội bộ qua ECS Service Connect.
- **Bảo mật:**
  - task role riêng cho từng service, quyền tối thiểu; execution role chỉ kéo ECR + đọc đúng secret của service;
  - bí mật nạp từ **Secrets Manager** vào `secrets` của task definition, không bao giờ để trong `environment`;
  - `readonlyRootFilesystem: true`, `user: 10001`.
- **Vận hành:**
  - log ra CloudWatch Logs (giữ 30 ngày);
  - health check `/healthz` (edge / bff);
  - deploy rolling + circuit breaker tự rollback;
  - `stopTimeout` 120 s để worker Temporal dừng êm, activity dài dựa vào heartbeat + retry (ADR-0001).
- **Dữ liệu:** RDS PostgreSQL ở private subnet, mỗi service 1 database + user (ADR-0004). Multi-AZ tắt ở `staging`; bật ở `production` = quyết định chi phí ở spike G8.5.
- **IaC:** Terraform trong `deploy/aws/terraform/` (VPC, ALB, ECS, ECR, RDS, Secrets Manager, IAM, CloudWatch) — làm ở G8.5. Repo này có sẵn mẫu task definition `deploy/aws/ecs/taskdef.bff.example.json` để chốt quy ước.

### 5. CI/CD (GitHub Actions)

- `docker.yml` (mỗi push / PR): build stage `test` (chạy test trong container) + build `runtime` (không push).
- `ecr.yml` (chạy tay, `workflow_dispatch`):
  - đăng nhập AWS bằng **OIDC** (role trong biến `AWS_ROLE_ARN`, không dùng access key tĩnh);
  - push image tag = SHA lên ECR, kèm SBOM + provenance;
  - chạy trong GitHub Environment có người duyệt (cổng phát hành của SDLC, README §11).
- Cập nhật ECS service sang image mới: thêm ở G8.5, cùng cổng duyệt.
- Trước khi có CI: người dùng build / push bằng `scripts/ecr_push.sh` (docs/DEPLOY-AWS.md).

### 6. Kiểm chứng cho câu hỏi còn mở của ADR-0012 (LINE + redirect)

Spike G8.5 thử thật việc LINE tải video qua `hook.<domain>/media/...` (kiểm HMAC → redirect sang URL ký R2). Nếu LINE không theo redirect, `edge` trên ECS stream thẳng nội dung từ R2 (có hỗ trợ `Range`). Phương án này không đổi API hay link đã gửi.

## Hệ quả

- (+) Một image cho máy dev (compose), CI và AWS; tag bất biến theo commit nên biết chính xác code nào đang chạy.
- (+) Không khoá cứng vào ECS: image chuẩn OCI, chạy được ở nền tảng khác nếu đổi ADR.
- (−) Chi phí AWS cố định: NAT gateway, ALB, RDS, Fargate. Ước tính ở spike G8.5 kèm ADR bổ sung, trước khi tạo `production`.
- (−) Thêm Terraform + IAM phải review bảo mật (threat model G8.4).
- (−) Fargate không có GPU, nên bước media GPU ở hosting vẫn phụ thuộc máy local làm worker (ADR-0014).
- Cập nhật theo: AGENTS.md (quy tắc Docker), README §9, PLAN (G6.3, G8.5), SPEC (P-6, P-9), MAP, `.env.example` (G8).

## Phương án đã cân nhắc

- **Fly.io / Render / Railway** (ADR-0012 cũ): ít vận hành hơn, nhưng chủ dự án chọn AWS.
- **EKS (Kubernetes):** mạnh hơn nhưng quá nặng cho 1 người vận hành.
- **App Runner:** đơn giản nhưng khó chạy worker nền dài (không có cổng HTTP) và ít kiểm soát mạng.
- **EC2 + Docker tự quản:** rẻ nhưng tự lo vá OS, scale, deploy.
