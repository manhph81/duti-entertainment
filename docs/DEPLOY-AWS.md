# Chạy bằng Docker và đưa lên AWS (ECR + ECS)

Quyết định: [ADR-0015](adr/0015-docker-aws-ecs-ecr.md). Các bước build / push / deploy là **lệnh chạy lâu → anh/chị tự chạy** rồi báo lại (AGENTS.md quy tắc 3). Agent chỉ kiểm kết quả sau khi được báo.

> Hiện repo mới có tool + test harness (G1); các service app có sau **G2**. Từ giờ tới G2, image chạy được test (`--target test`) và lệnh mặc định chỉ in hướng dẫn.

## 1. Chạy bằng Docker trên máy (macOS / WSL2)

Cần Docker Desktop (macOS) hoặc Docker Engine trong WSL2 (`docker version` chạy được, không cần `sudo`).

### 1.1. Build và chạy test trong image

```bash
make docker-test
```
Thành công: dòng cuối có `... passed` và `secret scan: 0 finding(s)`, lệnh kết thúc không lỗi. Lần đầu tải base image (≈ vài phút).

```bash
make docker-build
```
Thành công: `docker image ls duti/app` có tag `local`; `docker run --rm duti/app:local` in dòng `duti image: set the command …`.

### 1.2. Dựng hạ tầng giống hosting (profile `compose`)

```bash
make compose-up
```
- Lần đầu container `init` tạo mật khẩu Postgres + token service ngẫu nhiên trong volume `duti-secrets` (không commit, không vào image).
- Thành công khi `docker compose ps` thấy `temporal`, `postgres` (healthy), `s3` đang chạy, và http://127.0.0.1:8233 mở được Temporal UI.
- Cổng trên máy: Temporal `7233` / UI `8233`, Postgres `15432`, S3 `18333` (chỉ `127.0.0.1`). Trùng cổng (`port is already allocated`) → đặt `DUTI_POSTGRES_PORT`, `DUTI_S3_PORT`, `DUTI_TEMPORAL_PORT`, `DUTI_TEMPORAL_UI_PORT` trong `.env` rồi chạy lại.
- `make compose-up` tự kiểm mọi cổng đã mở thật (`tools/compose_ports.py`). WSL2 ở chế độ `networkingMode=mirrored`: Windows giữ một số dải cổng (xem `netsh interface ipv4 show excludedportrange protocol=tcp` trong PowerShell) và Docker **không báo lỗi** khi cổng rơi vào dải đó — bước kiểm này bắt trường hợp ấy.
- Tắt: `make compose-down`.
- Từ G6.5 ([ADR-0037](adr/0037-compose-up-new-machine.md)): `docker compose up` (không cần `--profile`, không cần `make`) bật luôn 7 service RPC + `gateway` (`:8080`, `:8081`); `make compose-golden` để kiểm tra. Hướng dẫn máy mới: [RUNBOOK.md](RUNBOOK.md) §0.

Worker GPU / Ollama **không** chạy trong Docker: chạy native trên máy và nối vào Temporal của compose ở `127.0.0.1:7233`.

## 2. Chuẩn bị AWS (một lần)

Cần AWS CLI v2 đã đăng nhập (`aws sts get-caller-identity` chạy được) với quyền tạo ECR. Region đề xuất: `ap-southeast-1` (Singapore, gần Temporal Cloud namespace).

### 2.1. Tạo repo ECR

```bash
aws ecr create-repository --region ap-southeast-1 --repository-name duti/app --image-tag-mutability IMMUTABLE --image-scanning-configuration scanOnPush=true
```
Thành công: JSON có `repositoryUri` dạng `<account>.dkr.ecr.ap-southeast-1.amazonaws.com/duti/app`.

Lifecycle (giữ 30 image, xoá image không tag sau 7 ngày) sẽ nằm trong Terraform ở G8.5.

### 2.2. Đẩy image (tạm thời từ máy, trước khi có CI)

```bash
./scripts/ecr_push.sh --region ap-southeast-1
```
- Script từ chối chạy nếu còn thay đổi chưa commit, vì tag = SHA của commit.
- Mật khẩu ECR chỉ đi qua stdin, không in ra.
- Trên Mac M1 bước build `linux/amd64` chạy giả lập nên chậm. Nên đẩy bằng CI (mục 3).

Thành công: dòng cuối `pushed <account>.dkr.ecr.ap-southeast-1.amazonaws.com/duti/app:<sha>`, và `aws ecr describe-images --region ap-southeast-1 --repository-name duti/app` thấy tag đó, `imageScanStatus` có kết quả.

## 3. CI đẩy image (khuyến nghị)

1. Tạo IAM role cho GitHub OIDC (trust `token.actions.githubusercontent.com`, chỉ repo `duti-entertainment`, chỉ environment `staging` / `production`), quyền `ecr:GetAuthorizationToken` + push vào `duti/app`.
2. Trên GitHub → Settings:
   - Environments `staging`, `production` (bật *Required reviewers*);
   - biến `AWS_REGION`, `AWS_ROLE_ARN` (theo environment), `ECR_REPOSITORY` (tuỳ chọn).
3. Actions → **ecr** → *Run workflow* → chọn environment → người duyệt bấm *Approve*.

Không có access key tĩnh nào trong GitHub.

## 4. ECS (G8.5 — chưa làm)

Terraform `deploy/aws/terraform/` sẽ dựng:
- VPC (public / private subnet, NAT), ALB (`hook.` → `edge`, `api.` → `bff`);
- ECS cluster Fargate + 1 service cho mỗi đơn vị;
- RDS PostgreSQL, Secrets Manager, IAM role từng service, CloudWatch Logs.

Quy ước task definition: xem mẫu [deploy/aws/ecs/taskdef.bff.example.json](../deploy/aws/ecs/taskdef.bff.example.json):
- image theo SHA;
- `user: 10001`, `readonlyRootFilesystem`, `/tmp` là volume;
- bí mật chỉ trong `secrets` (Secrets Manager), không trong `environment`;
- lệnh chạy `python -m services.bff.serve`, `STUDIO_LISTEN=0.0.0.0` để ALB vào được. Chỉ dùng với profile `hosted`: ở đó không ai được coi là "máy studio", mọi trình duyệt phải đăng nhập;
- health check `/healthz`, `stopTimeout: 120`, log `awslogs`.

Trước khi tạo `production`: spike G8.5 ước tính chi phí (NAT, ALB, RDS, Fargate) và thử LINE tải video qua `/media` (ADR-0012 *Đính chính*), trình anh/chị bằng ADR bổ sung.
