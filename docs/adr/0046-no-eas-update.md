# ADR-0046: Không dùng EAS Update: bản sửa JS của app đi bằng bản build mới

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án quyết trong chat, 2026-12-07 ("Giữ quy tắc 10")
> Thay một phần [ADR-0010](0010-expo-app-web-mobile.md): câu "cập nhật JS bằng EAS Update" ở mục *Phát hành nội bộ*. Phần còn lại của ADR-0010 giữ nguyên.

## Bối cảnh

ADR-0010 ghi app nhận bản sửa JS bằng **EAS Update**. EAS Update là cơ chế OTA: bản app đã cài tự tải bundle JS mới từ máy chủ của Expo (`u.expo.dev`) lúc chạy.

AGENTS.md quy tắc 10 (cũng do ADR-0010 đặt ra) cấm điều đó: *"Không tải script từ CDN lúc chạy: bundle tự chứa, phiên bản khoá trong lockfile"*. Hai câu mâu thuẫn nhau.

Lần chạy `eas build` đầu tiên (2026-12-07), EAS CLI thấy `channel` trong `eas.json` nên tự cài `expo-updates` và ghi `updates.url` vào `app.json`. Agent đã gỡ phần này theo quy tắc 10 rồi hỏi chủ dự án nên theo bên nào.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (chọn)** | **Giữ quy tắc 10, bỏ EAS Update.** Bản sửa JS đi bằng bản build mới (EAS Build → cài lại APK / TestFlight) | Code chạy trên điện thoại luôn là code của một bản build đã kiểm (`make check`, lockfile), không có đường nạp code từ ngoài lúc chạy. Không phụ thuộc máy chủ OTA của Expo | Mỗi bản sửa JS phải build và cài lại |
| B | Bật lại EAS Update, sửa quy tắc 10 để cho phép riêng trường hợp này | Sửa JS tới máy ngay, không cài lại | Thêm một đường nạp code từ xa (tài khoản Expo bị lộ = đẩy được code vào app). Phải sửa quy tắc 10 |

## Quyết định

**A.**

## Hệ quả

- `apps/app/eas.json`: không có `channel`. `apps/app/app.json`: không có `updates`, `runtimeVersion`. `package.json`: không có `expo-updates`.
- Nếu `eas build` hỏi cài `expo-updates` thì chọn **No**.
- Phát hành bản sửa = build lại (lệnh chạy lâu, người dùng chạy — quy tắc 3).
