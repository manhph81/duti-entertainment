# Bảo mật & Threat Model — Duti Entertainment (G6.2)

Tài liệu mô tả mô hình đe doạ (threat model), ranh giới tin cậy và các biện pháp kiểm soát bảo mật đang được hiện thực cho profile `local` và `compose` (xem thêm [README §8](../README.md#8-bảo-mật-và-bí-mật), [ADR-0015](adr/0015-docker-aws-ecs-ecr.md), [ADR-0024](adr/0024-service-processes.md), [ADR-0025](adr/0025-g5-notify-edge.md)). Threat model riêng cho hosting công khai: §4 (G8.4).

---

## 1. Tài sản cần bảo vệ và ranh giới tin cậy

| Thành phần | Vùng tin cậy | Tiếp xúc ngoài |
|---|---|---|
| Cổng public `:8081` (`services/edge`) | Untrusted internet (VS Code dev tunnel / webhook) | Chỉ 4 nhóm đường: `POST /line/webhook`, `GET/HEAD /media/{job}/{path}`, `GET/HEAD /healthz`, `GET/HEAD /publish/oauth/tiktok/callback` |
| Cổng UI `:8080` (`services/bff`) | Loopback `127.0.0.1` mặc định; hoặc LAN / tunnel Private khi bật `STUDIO_REMOTE_PASSWORD` | Trình duyệt chủ studio |
| Cổng LAN `:8082` của bản Docker ([ADR-0045](adr/0045-compose-lan-access.md)) | Không bao giờ tin: NAT của Docker giấu IP thật, nên mọi request vào socket này (`libs/platform/container.on_lan_port`) phải đăng nhập `STUDIO_REMOTE_PASSWORD` (khoá khi sai nhiều lần như `/remote/login`). Chỉ `127.0.0.1` trừ khi `DUTI_LAN_BIND=0.0.0.0` | Trình duyệt trong mạng LAN (HTTP thường — chỉ Wi-Fi tin cậy) |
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

---

## 4. Profile `hosted` — UI / API public (PLAN G8.4, [ADR-0011](adr/0011-deploy-profiles-capabilities.md))

> Trạng thái: **đã duyệt** — chủ dự án chấp nhận threat model này 2026-12-07 (chat: "Chấp nhận 8.4"), kể cả các giới hạn ở §4.3.

Ở `hosted`, UI và `/api/*` nằm sau ALB công khai ([ADR-0012](adr/0012-hosting-platform.md), [ADR-0015](adr/0015-docker-aws-ecs-ecr.md)), không còn "người ngồi ở máy studio". Mọi trình duyệt / app phải đăng nhập chủ studio.

### 4.1. Ranh giới tin cậy mới

| Thành phần | `local` / `compose` | `hosted` |
|---|---|---|
| Request từ `127.0.0.1` | Tin (chủ studio ở máy) | **Không tin** — capability `auth.trust_machine` tắt, `api.is_local()` luôn `False` (health check, tiến trình trong task không được miễn) |
| Đăng nhập | Từ xa: mật khẩu (+ TOTP nếu đặt) | **Bắt buộc** mật khẩu ≥ 12 ký tự **và** TOTP; thiếu một trong hai → đăng nhập tắt, không ai vào được (fail-closed) |
| Khoá ký phiên | Theo tiến trình (khởi động lại = đăng xuất) | `STUDIO_SESSION_KEY` ≥ 32 ký tự trong Secrets Manager — bền, dùng chung mọi task ECS |
| `STUDIO_REMOTE_TEST` | Mở tunnel không cần đăng nhập (chỉ để thử) | **Bị bỏ qua** + cảnh báo lúc khởi động |
| Bí mật | `.env` | Chỉ `secrets` của task definition (Secrets Manager), đọc qua `get_secret` — không bao giờ ở `environment` |

### 4.2. Threat model (STRIDE) bổ sung

| # | Nguy cơ | Bề mặt | Biện pháp & nơi kiểm |
|---|---|---|---|
| H1 | **Đoán / dò mật khẩu** từ internet | `POST /remote/login` | Mật khẩu ≥ 12 ký tự + mã TOTP 6 số (RFC 6238, khoá ≥ 128 bit); sai mật khẩu **hoặc** sai mã đều tính 1 lần sai: 5 lần / IP / 15 phút, 20 lần / giờ toàn bộ → 429. So sánh hằng thời gian (`hmac.compare_digest`). Test: `tests/bff/test_hosted_login.py` |
| H2 | **Lộ mật khẩu** (phishing, dùng lại ở nơi khác) | Chủ studio | TOTP là yếu tố thứ hai: chỉ mật khẩu không đăng nhập được |
| H3 | **Phát lại mã TOTP** đã nhìn thấy (vai, log, màn hình chia sẻ) | `POST /remote/login` | Mỗi bước 30 s chỉ chấp nhận 1 lần, không nhận bước cũ hơn bước đã dùng (`remote.check_totp`). Giới hạn: nhớ trong bộ nhớ của từng task (4.3) |
| H4 | **Đánh cắp / giả cookie phiên** | Cookie `studio_remote` | HttpOnly, Secure (https), SameSite=Strict, ký HMAC-SHA256 bằng `STUDIO_SESSION_KEY`, hết hạn 12 giờ; cookie mang dấu vân tay của mật khẩu + khoá TOTP → đổi một trong hai (hoặc đổi `STUDIO_SESSION_KEY`) là mọi phiên mất hiệu lực. Đăng xuất: `POST /remote/logout` |
| H5 | **CSRF / trang lạ đọc API** | `/api/*` | Không gửi header CORS cho origin nào (trình duyệt chặn trang lạ đọc kết quả); lệnh đổi dữ liệu phải cùng origin hoặc thuộc `STUDIO_UI_ORIGINS` (https) (`api.same_origin`); cookie SameSite=Strict. App web trên Vercel gọi `/api` qua proxy cùng origin (`deploy/vercel-ui`) |
| H6 | **Bỏ qua đăng nhập qua đường "máy local"** | `is_local`, `STUDIO_REMOTE_TEST`, `DUTI_LOCAL_CLIENTS` | `auth.trust_machine` tắt ở `hosted` → không còn đường miễn đăng nhập; test ma trận `tests/libs/test_capabilities.py` + `tests/bff/test_hosted_login.py` |
| H7 | **Cấu hình thiếu khi deploy** | Khởi động gateway | Cảnh báo lúc khởi động (`remote.startup_warnings`): thiếu mật khẩu / TOTP (đăng nhập tắt), thiếu `STUDIO_SESSION_KEY`, có `STUDIO_REMOTE_TEST`. Không in giá trị |
| H8 | **Lộ khoá TOTP / khoá phiên** | Secrets Manager, log, kết quả CLI | Chỉ đọc qua `get_secret`; `python -m services.bff.remote totp-new` in khoá ra terminal của chủ studio, không ghi vào file kết quả (`STUDIO_RESULT`), log, trace; `tools/secret_scan.py` chặn commit |
| H9 | **Mất điện thoại đã ghép** | Device token (U4) | Gỡ thiết bị trên trang Trạng thái → token, push và phiên WebView mất hiệu lực ngay; gateway chỉ giữ sha256 của token và mã ghép; token chỉ trong `expo-secure-store`; không nhận qua cổng public. Test: `tests/bff/test_devices.py` |
| H10 | **Đoán mã ghép** | `POST /api/devices/claim` (không guard) | Mã 8 ký tự (≈ 40 bit), dùng 1 lần, hết hạn 10 phút; 10 lần sai / 10 phút (toàn bộ) → 429 |
| H11 | **Lộ / dùng lại vé WebView** ([ADR-0045](adr/0045-webview-session-for-paired-phone.md)) | `GET /remote/device?t=` | Vé chỉ xin được bằng token Bearer, sống 60 s, dùng 1 lần, chỉ lưu sha256; chỉ mở được trang dưới `/ui/` hoặc trang một tập hoạt hình; 10 vé sai / 10 phút → 429; trả `Cache-Control: no-store`, `Referrer-Policy: no-referrer`. Cookie `studio_device`: HttpOnly, SameSite=Strict, Secure khi https, ký bằng khoá phiên, 12 giờ, gắn thiết bị (gỡ thiết bị = hết phiên); lệnh đổi dữ liệu qua cookie phải cùng origin. Test: `tests/bff/test_device_webview.py` |

### 4.3. Giới hạn đã biết (chấp nhận ở staging)

- Bộ đếm đăng nhập sai và bước TOTP đã dùng nằm trong bộ nhớ của **từng task**. Staging chạy 1 task; chạy nhiều task thì chuyển sang bảng chung (Postgres) — cùng lúc với G8.5.
- Một chủ studio, không có tài khoản nhiều người; muốn nhiều người dùng phải có ADR mới.
- Mất app xác thực: chủ studio tạo khoá TOTP mới (`totp-new`) và đặt lại trong Secrets Manager (cần quyền AWS).

### 4.4. Cài đặt (người dùng chạy)

```bash
uv run python -m services.bff.remote totp-new                     # STUDIO_REMOTE_TOTP=… + link otpauth:// → app xác thực
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'     # giá trị cho STUDIO_SESSION_KEY
# đặt STUDIO_REMOTE_PASSWORD, STUDIO_REMOTE_TOTP, STUDIO_SESSION_KEY vào Secrets Manager (secrets của task definition)
```
