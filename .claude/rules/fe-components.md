---
paths:
  - "apps/app/app/**/*.tsx"
  - "apps/app/src/components/**/*.tsx"
---

# Component dùng chung (app Expo)

Đường dẫn tính từ `apps/app/`.

## Bắt buộc

- Tìm ở các nơi sau trước khi viết mới:

| Cần | Dùng |
|---|---|
| Nút, thẻ, tiêu đề trang, ô nhập, chọn, hộp thoại, nhãn trạng thái, chọn engine / model, chọn file | `src/components/ui/index.ts` |
| Bảng, phân trang | `src/components/data/index.ts` |
| Skeleton | `src/components/skeleton/index.ts` |
| Lỗi, rỗng | `ErrorCard`, `EmptyState` ở `src/components/states.tsx:4` và `:18` |
| Thông báo, hỏi xác nhận | `toast`, `confirm` ở `src/stores/feedback.ts:53` và `:58` |
| Phát video / âm thanh, tải file | `src/components/media/Media.tsx` |

- Thiếu biến thể thì thêm prop tuỳ chọn có mặc định vào component chung, không chép ra bản riêng.
- Nút dùng `kind` có sẵn (`primary`, `ok`, `ghost`, `danger`, `cta`): `src/components/ui/Button.tsx:5`.
- Màu nhấn: `brand` trong `tailwind.config.js:9`. Màu trạng thái: `TONE_CLASS` ở `src/lib/format.ts:82`. Mọi nền sáng có cặp `dark:`.
- Tên class phải là chuỗi đầy đủ, không ghép động: NativeWind chỉ thấy chuỗi nguyên.

## Bẫy

- Chưa có component tab dùng chung: 4 nơi tự viết (`app/videos/index.tsx:41`, `app/anim/index.tsx:31`, `app/dub/index.tsx:27`, `app/voices.tsx:222`). Cần thêm tab thứ năm thì đề xuất tách component trước.
- Hộp thoại chỉ mount khi mở, vì trên web cái mount sau nằm trên: `src/components/ui/Dialog.tsx:17-19`.
- NativeWind không áp class cho `Animated.View`: `src/components/skeleton/Skeleton.tsx:24-25`.
- Icon lucide đang nhận mã màu viết thẳng vì chưa có token. Dùng lại mã đang có (`#64748b`, `#94a3b8`), không thêm mã mới.
