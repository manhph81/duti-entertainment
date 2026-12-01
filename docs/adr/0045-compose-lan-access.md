# ADR-0045: Vào app của bản Docker bằng IP trong mạng LAN

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat: "Tại sao chạy docker thì không vào được = ip") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Liên quan: [ADR-0037](0037-compose-up-new-machine.md) (cổng chỉ ở 127.0.0.1, gateway tin IP cổng mạng Docker), [ADR-0011](0011-deploy-profiles-capabilities.md) (`auth.trust_machine`), [ADR-0044](0044-compose-equals-local.md) (Docker = local)

## Bối cảnh

- Bản native (`./run.sh`):
  - đặt `STUDIO_LISTEN=0.0.0.0` là mở cổng UI 8080 ra LAN;
  - gateway thấy IP thật của từng máy: chỉ `127.0.0.1` được vào thẳng, máy khác (điện thoại, laptop) phải đăng nhập `STUDIO_REMOTE_PASSWORD` (≥ 12 ký tự, TOTP tuỳ chọn) qua `services/bff/remote.py`.
- Bản Docker ([ADR-0037](0037-compose-up-new-machine.md)):
  - mọi cổng chỉ mở trên `127.0.0.1` của máy (`compose.yaml`), nên `http://192.168.2.137:8080` bị từ chối kết nối;
  - trình duyệt đi vào container qua NAT / proxy của Docker. Gateway chỉ thấy IP cổng mạng của Docker (`192.168.65.1` trên Docker Desktop, `172.x.0.1` trên Docker Engine), không thấy IP thật;
  - IP đó được tin là "máy này" (`DUTI_LOCAL_CLIENTS`). Cách này chỉ an toàn vì cổng không mở ra ngoài.
- Chỉ đổi cổng 8080 sang `0.0.0.0` thì **sai**: máy khác trong LAN có thể cũng hiện ra bằng IP cổng mạng Docker và vào thẳng studio không cần mật khẩu.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | **Thêm cổng LAN riêng, không bao giờ được tin.** Gateway nghe thêm cổng **8082** trong container (cùng app, cùng API như 8080). Mọi request vào 8082 đều là "máy khác": `is_local()` trả `False` theo socket nhận (`scope["server"]`), giống cách cổng public 8081 đang được nhận diện. Bên máy: `"${DUTI_LAN_BIND:-127.0.0.1}:${DUTI_LAN_PORT:-8082}:8082"`. Mặc định vẫn chỉ ở 127.0.0.1, đặt `DUTI_LAN_BIND=0.0.0.0` trong `.env` để mở ra LAN. Cổng 8080 giữ nguyên chỉ `127.0.0.1` và vẫn vào thẳng không mật khẩu. Thiếu `STUDIO_REMOTE_PASSWORD` thì trang đăng nhập báo cần đặt (như native) và có thêm cảnh báo lúc khởi động | Trên máy vẫn dùng `localhost:8080` không mật khẩu; máy khác dùng `http://<IP máy>:8082` + mật khẩu; không bao giờ có lối "tin nhầm" | Thêm 1 cổng cần nhớ; mật khẩu đi qua HTTP thường trong LAN (như native — trang đăng nhập đã cảnh báo, chỉ dùng Wi-Fi tin cậy) |
| B | Một biến `DUTI_UI_BIND` cho cổng 8080; khi khác `127.0.0.1` thì gateway bỏ tin IP Docker, **mọi trình duyệt kể cả trên máy** phải đăng nhập | Một cổng duy nhất | Chính chủ studio trên máy cũng phải đăng nhập; dễ cấu hình sai (đổi bind mà gateway không biết → tin nhầm) |
| C | Giữ nguyên: máy khác vào qua địa chỉ VS Code Ports của cổng 8080 (https) + mật khẩu | Không sửa code, có https | Phải bật tunnel; đường đi vòng qua internet dù cùng mạng |

`hosted` không đổi (không có cổng LAN; mọi trình duyệt đăng nhập mật khẩu + TOTP).

## Quyết định

Phương án A.

## Hệ quả (nếu A)

- `services/bff/serve.py`: thêm socket `0.0.0.0:8082` khi có biến `DUTI_LAN_LISTEN_PORT` (chỉ `compose.yaml` đặt cho gateway); bản native không đổi.
- `libs/platform/container.py` `on_lan_port(scope)` → `services/bff/api.py` `is_local()` trả `False`; mọi route khác giữ nguyên (`/ui`, `/api`, đăng nhập từ xa). Cổng public 8081 giữ allow-list như cũ.
- `compose.yaml`: gateway `environment` thêm `DUTI_LAN_LISTEN_PORT: "8082"`, `ports` thêm dòng `DUTI_LAN_BIND` / `DUTI_LAN_PORT`; `.env.example` thêm 2 tên biến.
- Cảnh báo khởi động: cổng LAN mở mà chưa có `STUDIO_REMOTE_PASSWORD` đủ dài.
- Test:
  - request vào 8082 từ IP cổng mạng Docker vẫn bị chuyển sang `/remote/login`, đăng nhập đúng thì vào được, sai thì bị khoá như cũ;
  - `compose.yaml` mặc định bind `127.0.0.1` cho cả 8080 và 8082;
  - 8080 vẫn tin máy này.
- Docs: `docs/RUNBOOK.md` §0.5 (cổng) + §0.6 (sự cố), `docs/SECURITY.md` (threat model thêm cổng LAN).
- Người dùng chạy: đặt `DUTI_LAN_BIND=0.0.0.0` + `STUDIO_REMOTE_PASSWORD` trong `.env`, `make compose-up`, mở `http://<IP máy>:8082/ui/` trên điện thoại. WSL2 không dùng mirrored networking thì cần thêm `netsh interface portproxy` trên Windows; RUNBOOK sẽ ghi lệnh.
