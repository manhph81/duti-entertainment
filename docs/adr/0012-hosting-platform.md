# ADR-0012: Nơi hosting — Vercel cho app web, container cho service, Temporal Cloud, Postgres, R2

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án chọn theo đề xuất (trả lời Q1 của [ADR-0011](0011-deploy-profiles-capabilities.md)) · **thay một phần bởi [ADR-0015](0015-docker-aws-ecs-ecr.md)** (2026-12-01): container → AWS ECS Fargate + ECR, Postgres → RDS, secret → AWS Secrets Manager

## Bối cảnh

Profile `hosted` ([ADR-0011](0011-deploy-profiles-capabilities.md)) cần nơi chạy cho các phần sau:
- app web Expo;
- các service FastAPI và worker Temporal, là những tiến trình chạy lâu;
- Temporal;
- DB riêng cho mỗi service;
- kho artifact (video, ảnh, âm thanh);
- bí mật.

Nguồn đã deploy UI lên Vercel (`deploy/vercel-ui`, `deploy/vercel-game`). Vercel chạy function ngắn hạn, không giữ được worker Temporal hay tiến trình dài.

## Quyết định

| Thành phần | Chạy ở | Ghi chú |
|---|---|---|
| App Duti bản web (`expo export -p web`) + game Duti Paint | **Vercel** | Rewrite `/api/*`, `/remote/*`, `/auth/*` sang `bff` để cùng origin, nên cookie phiên dùng được (giống `deploy/vercel-ui/api/proxy.js` của nguồn). Game giữ project Vercel riêng như cũ. |
| `edge`, `bff`, `orchestrator`, `creative`, `qa`, `publish`, `notify`, `catalog` + phần CPU của `media` (edit, compose bằng ffmpeg — [ADR-0014](0014-media-on-hosting.md)) | **Nền tảng container managed** (một trong Fly.io / Render / Railway) | Chọn ở spike G8.5 theo 5 tiêu chí: mạng riêng giữa service · chạy được background worker dài · có Postgres managed · region gần Việt Nam (Singapore) · chi phí/tháng. Agent đề xuất kèm số đo, chủ dự án duyệt bằng ADR bổ sung. Image build từ cùng Dockerfile cho mọi nền tảng, nên đổi nền tảng không phải sửa code. |
| Temporal | **Temporal Cloud**, namespace region Singapore | Worker kết nối ra ngoài bằng API key / mTLS. Máy local gắn làm worker media cũng nối vào đây ([ADR-0014](0014-media-on-hosting.md)). |
| DB mỗi service | **Postgres managed** (mỗi service 1 database / schema + user riêng) | Theo [ADR-0004](0004-database-per-service.md); migration chạy khi deploy |
| Artifact `projects/<job>/`, `library/` | **Cloudflare R2** (S3-compatible) qua `ArtifactStore` | Không tính phí egress, hợp với việc phát video; giữ nguyên layout ([ADR-0005](0005-artifact-store-layout.md)). `edge /media/...` vẫn kiểm chữ ký HMAC như cũ rồi redirect sang URL ký sẵn của R2 (ngắn hạn), nên LINE vẫn nhận link HTTPS như nguồn. |
| Bí mật | Secret store của nền tảng container + Vercel env | Không file `.env` ở `hosted`. Token đăng bài do studio tự ghi lưu ở bảng mã hoá của `publish` (khoá lấy từ secret store). |
| Domain + HTTPS | 1 domain: `app.<domain>` (Vercel), `api.<domain>` (`bff`), `hook.<domain>` (`edge`: webhook LINE, `/media`, OAuth redirect) | Webhook LINE và redirect OAuth (Google / Meta / TikTok) đặt 1 lần, không còn dev tunnel |
| IaC | Terraform (Cloudflare R2 + DNS, Temporal Cloud namespace, Vercel project) + file cấu hình của nền tảng container trong `deploy/hosted/` | Deploy = lệnh người dùng chạy (AGENTS.md quy tắc 3) |
| Môi trường | `staging` + `production`, cùng IaC, khác biến | Nghiệm thu P-9 trên `staging` trước |

Biến môi trường mới (chỉ tên, thêm vào `.env.example` ở G8): `DUTI_PROFILE`, `DATABASE_URL`, `TEMPORAL_ADDRESS`, `TEMPORAL_NAMESPACE`, `TEMPORAL_API_KEY`, `R2_ACCOUNT_ID`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `DUTI_SESSION_KEY`, `DUTI_PUBLIC_APP_URL`, `DUTI_PUBLIC_HOOK_URL`.

## Hệ quả

- (+) Ít phải tự vận hành: không tự chạy Temporal, Postgres, object storage.
- (+) Video phát qua R2 không mất phí egress.
- (+) Webhook LINE và OAuth dùng domain cố định.
- (−) Chi phí cố định hằng tháng (container, Temporal Cloud, Postgres) + domain. Ước tính chi phí làm ở spike G8.5, trình kèm ADR bổ sung.
- (−) Phụ thuộc 4 nhà cung cấp (Vercel, nền tảng container, Temporal Cloud, Cloudflare). Mỗi phần có thay thế tương thích: Docker image chạy ở bất kỳ đâu, Temporal tự host được, R2 dùng API S3, Postgres chuẩn.
- (−) Profile `local` vẫn phải chạy đủ (Temporal dev server, SQLite, FS) → mọi adapter (`ArtifactStore`, repository, secret) có 2 bản cài đặt và test cả hai.

## Phương án đã cân nhắc

- **VPS / k8s tự quản lý** (tự chạy Temporal, Postgres, MinIO): rẻ hơn khi lớn, nhưng 1 người vận hành thì quá nặng.
- **AWS / GCP đầy đủ** (ECS/GKE, RDS/Cloud SQL, S3/GCS): mạnh nhưng phức tạp và đắt hơn cho quy mô 1 chủ studio.
- **Chỉ Vercel:** không chạy được worker Temporal và tiến trình dài.

## Đính chính
- 2026-12-01: hàng *Artifact* nói LINE "vẫn nhận link HTTPS như nguồn" qua redirect `/media` → URL ký R2. Điều này **chưa được kiểm chứng**: chưa rõ máy chủ LINE có theo HTTP 3xx khi tải video / ảnh xem trước. Spike G8.5 phải thử thật; dự phòng: `edge` stream thẳng từ R2 (hỗ trợ `Range`), link gửi đi không đổi (ADR-0015 mục 6). Quyết định không đổi. (review 2026-12-01, 🟡4)
