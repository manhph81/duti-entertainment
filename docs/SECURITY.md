# Bảo mật & Threat Model — Duti Entertainment (G6.2)

Tài liệu mô tả mô hình đe doạ (threat model), ranh giới tin cậy và các biện pháp kiểm soát bảo mật đang được hiện thực cho profile `local` và `compose` (xem thêm [README §8](../README.md#8-bảo-mật-và-bí-mật), [ADR-0015](adr/0015-docker-aws-ecs-ecr.md), [ADR-0024](adr/0024-service-processes.md), [ADR-0025](adr/0025-g5-notify-edge.md)). Threat model riêng cho hosting công khai sẽ mở rộng ở G8.4.

---

## 1. Tài sản cần bảo vệ và ranh giới tin cậy

| Thành phần | Vùng tin cậy | Tiếp xúc ngoài |
|---|---|---|
| Cổng public `:8081` (`services/edge`) | Untrusted internet (VS Code dev tunnel / webhook) | Chỉ 4 nhóm đường: `POST /line/webhook`, `GET/HEAD /media/{job}/{path}`, `GET/HEAD /healthz`, `GET/HEAD /publish/oauth/tiktok/callback` |
| Cổng UI `:8080` (`services/bff`) | Loopback `127.0.0.1` mặc định; hoặc LAN / tunnel Private khi bật `STUDIO_REMOTE_PASSWORD` | Trình duyệt chủ studio |
| RPC nội bộ (`catalog`, `notify`, `qa`, `publish`, `creative`, `beat`, `media`, `edge`, `orchestrator`) | `127.0.0.1` (`local`) hoặc Docker network nội bộ (`compose`) | Không mở ra ngoài; xác thực bằng `X-Duti-Service-Token` |
| Temporal (`:7233`, UI `:8233`), Postgres, SeaweedFS S3 | Loopback / Docker network nội bộ | Không expose công khai |
| Bí mật (`.env`, `.compose/`, token OAuth đăng bài, `LINE_CHANNEL_*`) | Disk cục bộ / Docker secrets (`/run/secrets/*`) | Đọc qua `libs.platform.env.get_secret()` |

---

## 2. Threat Model (STRIDE) và biện pháp kiểm soát

| # | Nguy cơ | Bề mặt | Biện pháp hiện thực & nơi kiểm |
|---|---|---|---|
| T1 | **Lộ UI/API ra internet qua dev tunnel** | Cổng public `:8081` | Middleware `PublicPortOnly` ([services/bff/api.py](../services/bff/api.py)) + `public_url.allowed()` ([services/edge/public_url.py](../services/edge/public_url.py)) trả 404 cho mọi đường ngoài 4 nhóm; `is_local()` từ chối mọi request từ cổng public, có proxy header (`X-Forwarded-*`), hoặc Host không phải loopback. `serve.py` cấm `--public-port == --port`. |
| T2 | **Giả mạo webhook LINE hoặc gửi lặp** | `POST /line/webhook` | Kiểm chữ ký `X-Line-Signature` (HMAC-SHA256); whitelist `LINE_OWNER_USER_ID` (fail-closed nếu trống); chống replay bằng `_SEEN` (`webhookEventId`, tối đa 1000 event gần nhất) trong [services/edge/app.py](../services/edge/app.py). |
| T3 | **Rò rỉ file media hoặc path traversal** | `GET /media/{job}/{path}` | URL ký HMAC-SHA256 + thời hạn `exp` (`media_url_ttl_h`), `resolve()` kiểm regex job `\d{4}`, cấm `..`, kiểm `root in f.parents` ([services/edge/media.py](../services/edge/media.py)). Khoá mặc định random per-process nếu thiếu `LINE_CHANNEL_SECRET`. |
| T4 | **CSRF / XSS / brute-force trên UI & Remote login** | `:8080`, `/api/*`, `/remote/login` | `make_guard()` yêu cầu token `studio_token` (SameSite=Strict) hoặc header `X-Studio-Token`; `same_origin()` kiểm `Sec-Fetch-Site` + `Origin` (`STUDIO_UI_ORIGINS` chỉ nhận `https://`). File job phục vụ với `FILE_HEADERS` (`X-Content-Type-Options: nosniff`, CSP `sandbox; default-src 'none'`). Game HTML chạy sandbox CSP. Remote login tắt mặc định, đòi mật khẩu ≥ 12 ký tự, giới hạn sai 5 lần/IP/15 phút & 20 lần/giờ ([services/bff/remote.py](../services/bff/remote.py)). |
| T5 | **Gọi nhầm hoặc giả mạo RPC giữa service** | `/rpc/{method}`, `/healthz` | `X-Duti-Service-Token` kiểm bằng `hmac.compare_digest` (401 nếu thiếu/sai; server từ chối khởi động nếu token trống). `local` chỉ nghe `127.0.0.1` (`DUTI_RPC_HOST` chỉ mở `0.0.0.0` trong mạng nội bộ `compose`). `CONTEXT` chỉ truyền contextvar cho phép; `_safe_class()` không deserialize class tuỳ ý; `DUTI_DOTENV=0` chặn test đọc `.env` thật ([libs/common/rpc.py](../libs/common/rpc.py)). |
| T6 | **Command injection từ trình duyệt** | `POST /api/tasks` | Whitelist `@kind` trong `services/orchestrator/tasks.py`, kiểm regex tham số (`CHAR_ID_RE`, `VOICE_RE`, `JOB_RE`), dựng `argv` dạng list, không `shell=True`. |
| T7 | **Lộ secret trong code, log, trace, API, container** | Git, CI, `projects/_traces/`, `projects/_logs/`, Docker | `get_secret(NAME)` đọc env → `NAME_FILE` → `.env`. `tools/secret_scan.py` chạy ở `make check`, CI (`.github/workflows/check.yml`), Docker stage `test`, và hook `.githooks/pre-commit`. `libs/platform/trace.py` chỉ ghi thuộc tính trong `ALLOWED`, dùng `NoOpTracer` cho FastAPI để không ghi `url.query` OAuth/media. `.dockerignore` loại `.env*`, `.git`, `projects/`, `models/`, `.compose/`. |
| T8 | **Container privilege escalation / ghi đè rootfs** | Docker (`compose`, ECR/ECS) | User non-root `10001:10001`, `read_only: true`, chỉ ghi `/tmp` và volume dữ liệu `/var/lib/duti`, `tini` PID 1, base image ghim `@sha256:`, ECR tag = git SHA bất biến, đẩy qua OIDC có Environment approval ([ADR-0015](adr/0015-docker-aws-ecs-ecr.md)). |
| T9 | **Chuỗi cung ứng & bản quyền (AGPL / weights)** | Python deps, `ui/vendor/`, model AI | `ui/index.html` không tải CDN lúc chạy; `ui/vendor/` ghim SHA-384 ([ui/vendor/README.md](../ui/vendor/README.md)). `tools/sbom.py` kiểm toàn bộ `uv.lock` + `ui/vendor/` + chính sách weights thương mại (cấm GPL/AGPL/NonCommercial) trong `make check`, xuất SBOM CycloneDX 1.5 (`make sbom`). Clean-room OpenMontage (AGPL-3.0, [AGENTS.md](../AGENTS.md) quy tắc 2). |

---

## 3. Kiểm tra bảo mật & Hook

```bash
make hooks      # cài .githooks/pre-commit (chặn commit có secret)
make secrets    # quét secret toàn repo (tools/secret_scan.py)
make licenses   # kiểm license uv.lock, ui/vendor sha384, weights thương mại
make sbom       # xuất SBOM CycloneDX 1.5 JSON ra stdout (hoặc --sbom path.json)
make check      # chạy toàn bộ test (gồm tests/bff/test_api.py + tests/edge/test_security.py) + schemas + secrets + lint + licenses
```
