---
paths:
  - "apps/app/app/**/*.tsx"
  - "apps/app/src/components/**/*.tsx"
---

# Layout và kiểm giao diện (app Expo)

Jest không tính kích thước nên không bắt được lỗi layout. Đường dẫn tính từ `apps/app/`.

## Bắt buộc

- Mỗi màn tự cuộn; khung chuẩn: `<ScrollView className="flex-1" contentContainerClassName="gap-5 p-3 md:p-6" keyboardShouldPersistTaps="handled">` (`app/queue.tsx:48`). Layout gốc không cuộn.
- Form và trang chi tiết căn giữa bằng `mx-auto w-full max-w-*`: `app/create.tsx:134`. Danh sách dùng hết bề rộng.
- Phần tử co giãn trong hàng có `min-w-0`: `app/_layout.tsx:59`, để chữ dài không đẩy rộng cả hàng.
- Mốc chuyển bố cục là `md` = 768px (`src/components/shell/nav.ts:68`), xử lý bằng class, không đo bề rộng bằng JS khi render.
- Bảng: cột phụ đặt `secondary` để ẩn trên điện thoại: `src/components/data/columns.ts:8-16`.
- Trang không cuộn ngang; nội dung rộng hơn khung thì cuộn trong khung riêng.
- Đang tải thì hiện skeleton theo khối, không che cả màn khi người đang thao tác.

## Kiểm trên trình duyệt trước khi báo xong (bắt buộc khi đổi giao diện)

Ghi vào `test-report.md` mục "Kiểm trên trình duyệt"; còn ⬜ thì chưa Done.

1. Người chạy: `make app-web`, rồi `DUTI_UI_APP=expo ./run.sh`, mở `http://127.0.0.1:8080/ui/`. Sửa nhanh thì `npm --prefix apps/app run web` (cổng 8082), nhưng `/api` ở đó cần có phiên.
2. Bề rộng: 390, 768, 1280, 1440px. Giao diện: tối (mặc định) và sáng.
3. Trạng thái: có dữ liệu (chữ dài, nhiều trang), rỗng, đang tải, lỗi API.
4. Console phải trả `true`: `document.documentElement.scrollWidth <= document.documentElement.clientWidth`. Không có lỗi đỏ.
5. Đổi file `*.native.*` hoặc file gốc của cặp `.web`: cần xem trên điện thoại; chưa xem thì ghi rõ "chưa kiểm trên máy thật".

## Bẫy

- E2E chỉ chạy web: khổ desktop, và Pixel 7 riêng cho `shell.spec.ts` (`playwright.config.ts:25-29`). Màn khác ở khổ điện thoại phải tự xem.
- `DataTable` bản native nằm trong `ScrollView` của trang: nghi co chiều cao, chưa kiểm trên máy thật.

## Lỗi đã gặp

| Ngày | Hiện tượng | Nguyên nhân | Luật |
|---|---|---|---|
| 2026-12-09 | Hộp xác nhận nằm sau hộp thoại đang mở, bấm như không ăn | Modal mount sẵn cùng app: `src/components/feedback/FeedbackHost.tsx:39-42` | Chỉ mount khi mở |
