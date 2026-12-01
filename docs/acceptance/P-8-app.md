# P-8 — App Expo trên web + Android (PLAN U4, U5; iOS hoãn → U4b)

Tiêu chí: SPEC P-8 — đủ 18/18 màn của `ui/` cũ (+ `#/anim`) trên **web và Android**; mọi hành vi trong [apps/app/COVERAGE.md](../../apps/app/COVERAGE.md) có test; ghép thiết bị + push hoạt động; chủ dự án duyệt trên web + Android → mới xoá `ui/` cũ (U5).

> **iOS hoãn** (SPEC, 2026-12-07: chưa có Apple Developer Program). Cột iOS dưới đây để trống, không tính vào kết luận; điền khi làm PLAN U4b (biên bản riêng P-8 iOS).

- Commit: `…` · Bản build: Android `…` (EAS preview APK) · iOS `…` (internal / TestFlight)
- Máy: web (trình duyệt …) · iPhone … (iOS …) · Android … (Android …)

## 1. Tự động

| Kiểm | Lệnh | Kết quả |
|---|---|---|
| typecheck + ESLint + Jest + audit | `make app-check` (trong `make check`) | |
| E2E web | `make app-web && make app-e2e` (Playwright: `apps/app/e2e/`, gateway thật + dữ liệu tạm — `tools/app_e2e_server.py`) | ✅ 2026-12-07 xanh (desktop + phone) |

## 2. Ghép thiết bị + push (U4)

| # | Kiểm | iOS | Android |
|---|---|---|---|
| 2.1 | Web → Trạng thái → Điện thoại → Ghép: QR + mã hiện, địa chỉ không phải 127.0.0.1 | — | — |
| 2.2 | Quét QR bằng camera → app mở `/pair` điền sẵn → Ghép → vào được studio | | |
| 2.3 | Nhập tay địa chỉ + mã cũng ghép được; mã dùng lần 2 bị từ chối | | |
| 2.4 | Tắt hẳn app, mở lại → vẫn ghép | | |
| 2.5 | Cho phép thông báo → web hiện "có thông báo"; *Gửi thông báo thử* tới máy | | |
| 2.6 | Tin của job (vd duyệt bước) tới máy; bấm thông báo mở đúng job | | |
| 2.7 | Gỡ trên web → máy bị từ chối ngay (401), không nhận push nữa | | |
| 2.8 | Gỡ ghép từ máy → biến khỏi danh sách trên web | | |

## 3. 18 màn

Đánh ✅ / ❌ / — (không áp dụng) cho từng nền tảng. Hành vi chi tiết của từng màn: cột *Trạng thái* của COVERAGE.

| Kiểm kê | Màn | Web | iOS | Android | Ghi chú |
|---|---|---|---|---|---|
| UI-001 | Bảng điều khiển | | | | |
| UI-002 | Tạo video | | | | |
| UI-003 | Series | | | | |
| UI-004 | Nhân vật | | | | |
| UI-005 | Kênh | | | | |
| UI-006 | Tách beat | | | | |
| UI-007 | Duti Paint (game) | | | | điện thoại: WebView |
| UI-008 | Video của tôi | | | | |
| UI-009 | Hàng đợi & lịch sử | | | | |
| UI-010 | Kho giọng | | | | |
| UI-011 | Thư viện nhạc | | | | |
| UI-012 | Trạng thái & cấu hình | | | | |
| UI-013 | Hướng dẫn đăng bài | | | | |
| UI-014 | Trang hát karaoke | | | | điện thoại: ghi âm `expo-audio` |
| UI-015 | Trang job (giao, duyệt, xem video) | | | | |
| UI-016 | Trang game (iframe sandbox) | | | | |
| UI-017 | Đăng nhập từ xa | | — | — | điện thoại dùng token thiết bị |
| UI-018 | Làm hoạt hình 2D | | | | điện thoại: xem trước tập bằng WebView |

## 4. Kịch bản trọn trên điện thoại (tiêu chí U4)

| # | Kiểm | iOS | Android |
|---|---|---|---|
| 4.1 | Giao 1 video từ app (Tạo video) | | |
| 4.2 | Duyệt các cổng trên app | | |
| 4.3 | Xem `final.mp4` trên app | | |

## Kết luận (chủ dự án)

- [ ] Đạt P-8 trên web + Android → được xoá `ui/` cũ + `/ui-legacy/`, chuyển `deploy/vercel-ui` sang bản Expo (U5) · [ ] Không đạt
- Ghi chú: …
- Ngày · người duyệt: …
