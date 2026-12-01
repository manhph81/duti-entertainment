# ADR-0045: Phiên WebView cho điện thoại đã ghép (game, xem trước tập hoạt hình)

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người yêu cầu: PLAN U4 / SPEC P-8 (18/18 màn trên iOS + Android) · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận (phương án A)** — chủ dự án duyệt trong chat, 2026-12-07 ("Duyệt phương án A")
> Liên quan: [ADR-0010](0010-expo-app-web-mobile.md) (app Expo), PLAN U4 (ghép thiết bị: token Bearer trong `expo-secure-store`)

## Bối cảnh

Điện thoại đã ghép gọi `/api/*` với header `Authorization: Bearer <device token>` (`services/bff/api.py` `make_guard`). Header này đủ cho mọi lời gọi JSON, cho trình phát video / âm thanh (`expo-video` / `expo-audio` nhận `headers` cho mọi request, kể cả tua) và cho tải file lên.

Có 2 màn cần **một trang web hoàn chỉnh** trong WebView (`react-native-webview`):

| Màn | Trang | Hiện được bảo vệ bằng |
|---|---|---|
| Duti Paint (UI-007 / UI-016) | `/ui/duti_pain.html` + `games/…` (giọng AI) | `ui_router` `local_only`: máy local hoặc cookie đăng nhập từ xa |
| Xem trước tập hoạt hình (UI-018) | `/api/anim/jobs/<job>/page/index.html?preview=1` + JS / ảnh / giọng của trang | guard `/api` (cookie `studio_token` hoặc Bearer) |

WebView chỉ gắn được header cho **request đầu tiên**. Script, ảnh, âm thanh mà trang tải sau đó không có header nên nhận 401 / 403. Vì vậy điện thoại cần một **phiên cookie trong WebView**: một cơ chế xác thực mới, nên phải có ADR.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | **Vé dùng 1 lần đổi lấy cookie.** App (Bearer) gọi `POST /api/device/web-session {next}` và nhận vé ngẫu nhiên, sống 60 s, dùng 1 lần. Server chỉ lưu sha256 của vé, cùng chỗ với thiết bị trong `services/bff/repo.py`. WebView mở `GET /remote/device?t=<vé>`. Server tiêu vé, đặt **cookie phiên từ xa** đúng như đăng nhập bằng mật khẩu (`services/bff/remote.py`, HttpOnly, SameSite=Strict, Secure khi https), gắn mã thiết bị, sống tối đa 12 giờ, rồi chuyển hướng tới `next`. Server chỉ nhận `next` là đường dẫn tương đối dưới `/ui/` hoặc `/api/anim/jobs/…/page/`. **Gỡ thiết bị thì mọi phiên của nó mất hiệu lực ngay.** Không bao giờ qua cổng public | Game và trang tập chạy y như trên web, không sửa trang. Tái dùng phiên từ xa đã có threat model (SECURITY §4). Vé lộ (log proxy, lịch sử) cũng hết hạn sau 60 s và chỉ dùng được 1 lần | Thêm 2 endpoint + kiểm phiên theo thiết bị. Cookie nằm trong kho cookie của WebView (tách khỏi Safari / Chrome), xoá khi gỡ ghép |
| B | Gắn header Bearer vào WebView | Không cần endpoint mới | **Không chạy được**: tài nguyên con của trang không có header |
| C | Ký URL theo thư mục (kiểu `/media/<job>/…?sig=`) cho trang tập | Không cần cookie | Trang tập dùng đường dẫn tương đối, mất chữ ký sau request đầu. Game ở `/ui/` vẫn bị chặn. Phải thêm kiểu ký thứ hai |
| D | Không có game / xem trước tập trên điện thoại, chỉ hiện "có trên bản web" như hiện nay | Không đổi gì | Không đạt P-8 (18/18 màn trên iOS + Android). Cần sửa SPEC |

## Quyết định

**A** — chủ dự án duyệt 2026-12-07.

Chi tiết khi làm: phiên của thiết bị dùng cookie riêng `studio_device` (ký bằng khoá phiên của `remote.py`, gắn `device_id`, 12 giờ), không dùng cookie đăng nhập bằng mật khẩu `studio_remote`. Lý do: đổi mật khẩu đăng nhập từ xa không được làm điện thoại đang ghép mất phiên (muốn chặn một điện thoại thì gỡ thiết bị đó). Ghép điện thoại vẫn cần đã bật đăng nhập từ xa như [ADR-0010](0010-expo-app-web-mobile.md) (sửa 2026-12-07: bản đầu của đoạn này ghi nhầm là không cần). Cookie này cho cùng quyền với token Bearer của thiết bị (đọc `/ui/` và `/api`). Lệnh đổi dữ liệu (POST / PUT / DELETE) qua cookie phải cùng origin.

## Hệ quả (nếu duyệt A)

- `services/bff/repo.py`: thêm vé (sha256, hạn 60 s, 1 lần, gắn `device_id`). `revoke` xoá luôn các vé và phiên của thiết bị.
- `services/bff/remote.py`: phiên từ xa có thêm `device_id`. `ok()` từ chối phiên của thiết bị đã gỡ. Giữ giới hạn 12 giờ.
- Endpoint `POST /api/device/web-session` (chỉ Bearer) và `GET /remote/device` (không guard, vé là bằng chứng, giới hạn số lần sai như `claim`). Có test: vé dùng 2 lần, vé hết hạn, `next` ra ngoài phạm vi, gỡ thiết bị, cổng public.
- App: `react-native-webview` (người dùng cài), component `GameFrame.native.tsx` và `EpisodeStage.native.tsx` xin vé rồi mở WebView. Gỡ ghép thì xoá cookie WebView.
- `docs/SECURITY.md` §4 thêm dòng "vé WebView".
