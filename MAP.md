# MAP — Bản đồ dự án

Cập nhật mỗi khi thêm, xoá hoặc đổi tên thư mục / file quan trọng. Cột *Tầng* = Harness 4 tầng (README §11.3).

| Đường dẫn | Vai trò | Tầng | Trạng thái |
|---|---|---|---|
| [README.md](README.md) | Kiến trúc Orchestrator + Saga, 11 mục (§11 SDLC + Harness) | 1 | ✅ |
| [AGENTS.md](AGENTS.md) · [CLAUDE.md](CLAUDE.md) | Quy tắc chung cho mọi agent · import + rule riêng Claude | 1 | ✅ |
| [MAP.md](MAP.md) | File này | 1 | ✅ |
| [context/](context/README.md) | Kiến thức nghiệp vụ cho agent | 1 | 🟡 nội dung chép ở G2 |
| [SPEC.md](SPEC.md) | Tiêu chí nghiệm thu port P-1…P-7 + kế thừa SPEC nguồn + nhật ký thay đổi yêu cầu | 2 | ✅ |
| [PLAN.md](PLAN.md) | Kế hoạch port G0–G7 | 2 | ✅ đã duyệt 2026-12-01 |
| [docs/adr/](docs/adr/README.md) | ADR-0001 Temporal … ADR-0010 app Expo web + iOS + Android (thay phần UI của 0003) · ADR-0011 profile local / hosted + capability (thay 0002) · ADR-0012 hosting · ADR-0013 Claude API · ADR-0014 media qua worker local · ADR-0015 Docker + AWS ECS / ECR + mẫu | 2 | ✅ |
| [docs/prompts/architecture-brief.md](docs/prompts/architecture-brief.md) | Đề bài gốc của README | 2 | ✅ |
| [docs/port/BASELINE.md](docs/port/BASELINE.md) | Mốc nguồn: commit `aa7dd88`, kết quả test, bảng delta | 2 | ✅ |
| [docs/port/BASELINE-INVENTORY.md](docs/port/BASELINE-INVENTORY.md) | 367 hạng mục parity với AI-film-studio (đích + trạng thái từng dòng) | 3 | ✅ sinh tự động |
| [tools/parity/inventory.py](tools/parity/inventory.py) · [tools/parity/check.py](tools/parity/check.py) | `make inventory` (sinh lại, giữ cột đã điền) · `make parity` (tiến độ, `STRICT=1` cho nghiệm thu) | 3 | ✅ |
| [tools/secret_scan.py](tools/secret_scan.py) | Quét bí mật trong file git sẽ theo dõi (không in giá trị) — chạy trong `make check` | 3 | ✅ |
| [tests/harness/](tests/harness/test_harness.py) | Test harness: đủ file các tầng, README 11 mục, ADR đúng mẫu, `.env.example` chỉ tên, inventory, secret scan | 3 | ✅ |
| [Makefile](Makefile) · [pyproject.toml](pyproject.toml) | `setup` · `check` · `test` · `secrets` · `parity` · `inventory` · `docker-test` · `docker-build` · `compose-*` | 3 | ✅ |
| [.github/workflows/check.yml](.github/workflows/check.yml) | CI matrix macOS + Ubuntu: `make check` + `make parity` | 3 | ✅ chưa chạy (repo chưa có commit nào trên GitHub) |
| [Dockerfile](Dockerfile) · [.dockerignore](.dockerignore) · [compose.yaml](compose.yaml) · [tools/compose_secrets.py](tools/compose_secrets.py) | Image nhiều stage (`test`, `runtime`, user 10001) · hạ tầng profile `compose` (Temporal, Postgres, S3 SeaweedFS) — ADR-0015 | 4 | ✅ khung · service app thêm từ G2 |
| [docs/DEPLOY-AWS.md](docs/DEPLOY-AWS.md) · [scripts/ecr_push.sh](scripts/ecr_push.sh) · [deploy/aws/ecs/](deploy/aws/ecs/taskdef.bff.example.json) · [.github/workflows/docker.yml](.github/workflows/docker.yml) · [ecr.yml](.github/workflows/ecr.yml) · [.github/dependabot.yml](.github/dependabot.yml) | Chạy Docker trên máy · đẩy image ECR (tag SHA) · mẫu task definition ECS · CI build image / đẩy ECR qua OIDC có người duyệt · cập nhật digest | 4 | ✅ khung · Terraform ECS ở G8.5 |
| [.env.example](.env.example) · [.gitattributes](.gitattributes) · [.gitignore](.gitignore) | Tên biến (giống nguồn) · LF · bỏ `.env`, `projects/*`, model, `.temporal/` | 2 · 1 | ✅ |
| `services/` · `libs/` · `apps/app/` (Expo, Track UI) · `ui/` cũ (tới P-8) · `apps/game/` · `pipelines/` · `skills/` · `schemas/` · `config/` · `library/` · `scripts/` | Bố cục đích (ADR-0007) | — | ⬜ G2 |
