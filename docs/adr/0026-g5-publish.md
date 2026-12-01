# ADR-0026: G5.4 — publish thành tiến trình riêng: phần ghép trong bff chuyển vào publish, codec thêm thời gian, token chỉ ở publish

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (PLAN G5.4; cụ thể hoá ADR-0024 cho publish)

## Bối cảnh
- **Đăng bài thật** đã chạy bằng tiến trình riêng: OpsTask `publish` chạy `publish.sh`
  (`services/orchestrator/tasks.py`). G5.4 không đổi phần này.
- `PublishPort` có 41 phương thức, gọi từ bff (`routes/publish.py`, `routes/series.py`, `api.py`) và orchestrator
  (`series_publish.py`, `tasks.py`). Phần lớn là dữ liệu JSON, trừ những chỗ sau:
  - **Đối tượng và context manager:** `http_client()` (một `httpx.Client`), `publisher(platform)` (một Publisher),
    `http_interactive()` và `tokens_using(slot)` (context manager đặt **contextvar** của tiến trình: timeout ngắn
    cho người đang chờ, token của kênh).
    - bff **ghép** chúng ngay trong route: `with http_interactive(), http_client() as c, tokens_using(cid):
      publisher(p).disconnect(c)`, rồi tương tự cho danh sách phát YouTube, huỷ / dời lịch, và làm mới trạng thái bài.
    - Không thể gửi những thứ này qua RPC, và contextvar không có tác dụng xuyên tiến trình.
  - **Thời gian:** `parse_at` trả `datetime`; `schedule_*` nhận `now: datetime` và trả `timedelta` trong tuple. Codec
    RPC chưa có hai kiểu này.
  - **Tham số `client=`** của `run_refresh` / `run_cancel` / `run_reschedule` / `series_publish_act`: chỉ chính
    publish truyền vào (route series không truyền).
- **Token đăng bài** (Facebook / YouTube / TikTok) nằm trong `.env`. `services/publish/tokens.py` tự đọc và tự ghi
  file đó qua `env_file()` (đường dẫn tường minh), nên công tắc `DUTI_DOTENV=0` của test (G5.2) không chặn được.

## Quyết định
1. **publish = tiến trình con** `python -m services.publish.serve` (ADR-0024). Mặc định `remote` thêm `publish` sau
   khi test xanh.
2. **Mỗi khối ghép trong bff thành một phương thức của publish**, chép nguyên code (đúng thứ tự `with`, cùng lỗi):
   - `disconnect(platform, cid) -> bool`
   - `youtube_playlists(slot) -> dict`: `{"items": [], "connected": False}` khi chưa kết nối; ném `PublishError`.
   - `cancel_now(job, post_id) -> dict` / `reschedule_now(job, post_id, at) -> dict`: gọi `run_cancel` /
     `run_reschedule` trong `http_interactive()`.
   - `refresh_all(job, budget_s) -> list[str]`: vòng làm mới trạng thái của route, trả các dòng `problems`.

   Route bff gọi các phương thức mới và vẫn ánh xạ lỗi sang 404 / 409 / 502 như cũ. `/api/*` không đổi; golden P-2
   kiểm điều đó.
3. **Port bỏ** `http_client`, `http_interactive`, `publisher`, `tokens_using`: sau mục 2, ngoài publish không còn ai
   dùng. Tham số `client=` giữ trong chữ ký (khớp nguồn), nhưng qua RPC chỉ được để `None`; truyền vào thì báo
   `TypeError` rõ ràng, như `fetch` của qa.
4. **Codec RPC thêm thời gian:** `datetime` → `{"$datetime": ISO 8601, giữ múi giờ}`, `date` → `{"$date"}`,
   `timedelta` → `{"$timedelta": giây}`.
5. **Token đăng bài chỉ đọc và ghi trong publish** (tiến trình service và tiến trình con OpsTask `publish.sh`).
   - Gateway hỏi trạng thái kết nối qua RPC (`connect_overview`, `state_accounts`, `tokens_token`).
   - `tokens.py`: khi `DUTI_DOTENV=0` (test và tiến trình test bật), `env_file()` mặc định của máy thì **không đọc và
     từ chối ghi** (`RuntimeError`). Test trỏ `env_file` sang file tạm vẫn chạy như cũ.
   - Khoá `flock` khi ghi `.env` giữ nguyên, vì service và `publish.sh` có thể ghi cùng lúc.
6. **Publish gọi edge qua RPC** (`public_url_get()` cho redirect OAuth) trên socket nội bộ của gateway (ADR-0025).
   Đây là lần đầu tiến trình con dùng RPC của edge.
7. **Timeout:** các phương thức có gọi mạng mà người dùng đang chờ (`disconnect`, `youtube_playlists`, `cancel_now`,
   `reschedule_now`, `refresh_all`, `preflight_check`, `connect_*`) = 120 s. Bên trong publish vẫn dùng timeout ngắn
   của `http_interactive`.
8. **Test:**
   - contract hai phía cho các phương thức dữ liệu và các phương thức mới (HTTP giả qua transport của test, trong
     tiến trình con);
   - token không bị đọc từ `.env` thật;
   - một `client=` truyền qua RPC bị từ chối;
   - publish gọi được `public_url_get` của edge;
   - golden P-2 + P-4 với `catalog,notify,qa,publish`.

## Hệ quả
- **Được:**
  - token đăng bài chỉ còn ở publish;
  - publish chết không làm hỏng gateway (route trả 503 qua `ServiceUnavailable`);
  - bff mỏng hơn: không còn ghép đối tượng HTTP của publish.
- **Phải trả:**
  - code ghép chuyển từ bff vào publish (cùng logic, khác chỗ). Vì vậy `routes/publish.py` khác nguồn ở năm route,
    ghi vào bảng khác biệt có chủ ý của `docs/port/BASELINE.md`;
  - thêm 5 phương thức vào port.
- **Không đổi:** OpsTask `publish` (`publish.sh`), `/api/*`, quy tắc 7 "không bao giờ tự đăng bài".

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên.
- **B.** Giữ port nguyên chữ ký; `http_client` / `publisher` trả về một proxy từ xa, còn `http_interactive` /
  `tokens_using` gửi cờ kèm mỗi lời gọi.
  - Nhược điểm: phải có proxy đối tượng có trạng thái (một client HTTP sống qua nhiều lời gọi) và trạng thái ngữ cảnh
    truyền ngầm. Phức tạp, dễ sai, khó kiểm.
- **C.** Giữ publish trong gateway (chỉ OpsTask là tiến trình riêng).
  - Nhược điểm: không đúng PLAN; token đăng bài vẫn nằm trong gateway.
