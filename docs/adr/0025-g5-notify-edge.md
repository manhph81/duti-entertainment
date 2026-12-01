# ADR-0025: G5.2 — notify thành tiến trình riêng, edge là chính tiến trình gateway

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-01** (PLAN G5.2; cụ thể hoá ADR-0024 cho notify + edge)

## Bối cảnh
ADR-0024 định cách tách service: mỗi service một tiến trình `serve`, `RemoteAdapter`, gateway giám sát. G5.1 (catalog)
đã xong theo cách đó. G5.2 là **notify + edge**, nhưng hai service này khác catalog:

- **notify** = `services/notify/line_api.py` `LineClient` (111 dòng): `push`, `reply`, `content` (tải file / ghi âm
  người dùng gửi), `webhook_info`, `set_webhook`, cùng danh sách `sent` (lúc chạy thử, test và golden đọc).
  - Hiện **chưa có port**. Composition root (`services/edge/app.py`) tạo client bằng `LINE_CHANNEL_ACCESS_TOKEN` rồi
    đưa cho runner (`libs/contracts/notify.py` `LineSender`). bff gọi `runner.line.webhook_info` / `set_webhook`.
  - `content()` trả về **bytes**, mà codec RPC chưa có kiểu này.
- **edge** = cổng public (LINE webhook, `/media` có ký, `/healthz`, redirect TikTok), địa chỉ public
  (`public_url.py`, kho `projects/public_url.json`) và composition root.
  - Tiến trình gateway (`services.bff.serve` → `services/edge/app.py`) **chính là** edge. Nó cũng chứa bff (cổng UI
    `/api`) và orchestrator (runner, TaskManager, Temporal worker).
  - Port `EdgePort` chỉ gồm 9 hàm đọc / ghi địa chỉ public. Vài hàm trong đó (`public_url_allowed`,
    `public_url_on_public_port(scope)`) được middleware gọi ở **mỗi** request, với tham số là ASGI scope.
  - Ngoài gateway, chỉ `services/publish/connect.py` gọi `public_url_get()`. Publish thành tiến trình riêng ở G5.4.
- Thứ tự G5 (PLAN): catalog → notify + edge → qa → publish → creative → beat → media. **bff và orchestrator không có
  trong danh sách**: chúng ở lại trong tiến trình gateway.

## Quyết định
1. **notify = tiến trình con** `python -m services.notify.serve`, đúng như ADR-0024.
   - **Port mới** `NotifyPort` (`libs/contracts/ports/notify.py`), chữ ký giữ nguyên như `LineClient`: `reply`, `push`,
     `content`, `webhook_info`, `set_webhook`, cộng `sent()` (bản ghi các tin đã gửi, giống thuộc tính `sent` cũ).
     Adapter in-process: `services/notify/port.py` bọc **một** `LineClient` của tiến trình.
   - **Token LINE chỉ nằm ở tiến trình notify.** Gateway không tạo `LineClient` có token nữa khi notify ở chế độ
     remote.
   - **Gateway / runner dùng `LineSender` qua port.** Lớp này đọc `.sent` qua RPC, nên golden và test vẫn đọc được
     danh sách tin cũ.
   - **Khi notify không trả lời**, hành vi giống LINE mất mạng của nguồn: `push` / `reply` → `False`, `content` →
     `None`, `webhook_info` → `{"error": …}`, kèm một dòng log. Không âm thầm gửi bằng client in-process, và không
     làm hỏng bước của job.
   - **Codec RPC thêm `bytes`** (`{"$bytes": base64}`) cho `content`. Kích thước vẫn bị chặn bởi `max_bytes`, như
     nguồn.
   - **Nhận webhook và kiểm chữ ký vẫn ở edge**: cần `LINE_CHANNEL_SECRET`; `verify_signature` là shared kernel.
2. **edge = chính tiến trình gateway**, không có tiến trình con riêng.
   - Bff + orchestrator vẫn chạy chung trong tiến trình này: composition root, ADR-0019. Tách chúng ra **không** thuộc
     phạm vi G5.
   - Edge có RPC của riêng nó trên **một socket thứ ba, chỉ 127.0.0.1, cổng ngẫu nhiên**, với `/healthz` +
     `/rpc/<phương thức>` của `EdgePort` và cùng token. Không bao giờ đặt trên cổng UI (có thể mở ra LAN) hay cổng
     public. Gateway đặt `DUTI_SVC_EDGE_URL` cho tiến trình con.
   - Lời gọi trong chính gateway (middleware mỗi request, runner, bff) vẫn in-process (`DUTI_SERVICE_SELF=edge`), nên
     không thêm vòng HTTP nào cho request.
   - Kho `projects/public_url.json` chỉ edge ghi.
3. **Test:**
   - **Contract hai phía:** cho `NotifyPort` (chạy thử, không token) và `EdgePort` (qua socket nội bộ của gateway).
   - **Bảo mật:** token; RPC của edge chỉ trên 127.0.0.1, không trên cổng UI / public.
   - **Khi notify chết:** `push` trả `False`, job không hỏng, supervisor bật lại.
   - **Golden:** P-2 + P-4 với `DUTI_SERVICES_REMOTE=catalog,notify`, so khớp từng tin LINE (`sent`).
4. **Mặc định** `remote: [catalog, notify]` sau khi các test trên xanh. Edge không nằm trong danh sách này, vì nó
   không phải tiến trình con.

## Hệ quả
- **Được:**
  - token gửi LINE chỉ còn ở một tiến trình nhỏ;
  - notify chết hay được bật lại không ảnh hưởng gateway;
  - publish / creative (G5.4–5.5) gọi được `public_url_get()` của edge qua RPC;
  - không đổi `/api`, tin LINE, cổng UI / public.
- **Phải trả:**
  - mỗi tin LINE thêm một vòng HTTP local;
  - gateway mở thêm một socket nội bộ;
  - đọc `line.sent` thành một lời gọi RPC (chỉ test và golden dùng).
- **Không làm ở G5:** tách bff hoặc orchestrator khỏi gateway. Nếu cần, phải có ADR riêng, ví dụ cho G8 / hosted
  (ADR-0015).

## Phương án đã cân nhắc
- **A (đề xuất).** Như trên: notify là tiến trình con; edge là gateway, có RPC trên socket nội bộ.
- **B.** Tách thêm bff khỏi edge (cổng UI 8080 do một tiến trình khác giữ).
  - Nhược điểm: bff gọi runner / TaskManager trực tiếp ở hàng trăm chỗ, nên phải có port orchestrator đầy đủ trước
    (ngoài thứ tự G5). P-2 có hai cổng ở hai tiến trình. Rủi ro lớn nhất trong G5.
- **C.** Giữ notify trong gateway (client nhỏ), G5.2 chỉ thêm `/healthz` + RPC cho edge.
  - Nhược điểm: không đúng PLAN (notify không có tiến trình riêng); token LINE vẫn nằm trong gateway.
- **D.** Edge cũng là tiến trình con chỉ giữ `public_url`.
  - Nhược điểm: middleware gọi `allowed` / `on_public_port` ở mỗi request, nên mỗi request thêm một vòng RPC. Hai
    tiến trình cùng giữ cổng public là không thể; edge con khi đó chỉ còn là một kho file nhỏ.
