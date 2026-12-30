---
paths:
  - "apps/app/app/**/*.{ts,tsx}"
  - "apps/app/src/**/*.{ts,tsx}"
---

# Màn hình, API và state (app Expo)

Quy tắc gốc: `AGENTS.md` mục 10, ADR-0034. Đường dẫn dưới đây tính từ `apps/app/`.

## Bắt buộc

- Màn nằm ngay trong file route ở `app/`; logic thuần (giá trị form, kiểm nhập) ở `src/lib/`.
- Đường đi: màn → hook ở `src/queries/` → hàm ở `src/api/` → `get` / `send` ở `src/api/client.ts:120`. Màn và component **không** gọi `useQuery` hay hàm của `src/api/` trực tiếp (trừ hàm dựng URL ở `src/api/files`). ESLint chưa chặn việc này, nên phải tự kiểm.
- Danh sách theo mẫu `app/videos/index.tsx`: bộ lọc và trang nằm trên URL (`:28-37`), dùng `useHydrated()` trước khi đọc tham số (`:61`), hook ở `src/queries/jobs.ts:24-41`.
- Thứ tự trạng thái: có dữ liệu → lỗi → skeleton, để giữ dữ liệu cũ khi tải lại lỗi: `app/queue.tsx:51-52`.
- Mutation: một hook cho một hành động, tải lại bằng `invalidateQueries` theo tiền tố trong `src/queries/keys.ts`, không cập nhật lạc quan: `src/queries/jobs.ts:73-93`.
- Tác vụ nền chạy qua `useRunTask`, vì hook này kiểm capability trước khi gửi: `src/components/jobs/TaskLogHost.tsx:103-113`.
- Tính năng tắt: hiện lý do bằng `CapOff`: `app/beat/index.tsx:25-27`. `useCapability` trả `undefined` khi đang tải, chỉ ẩn khi là `false`.
- Chữ giao diện tiếng Việt, viết thẳng trong JSX; nhãn dùng chung và định dạng ngày, số ở `src/lib/format.ts`.
- Đổi màn thì cập nhật dòng của nó trong `COVERAGE.md` và có test Jest.

## Bẫy

- `enabled` tự đặt sẽ ghi đè phần chặn lúc build tĩnh (`src/queries/client.ts:16`): thêm `typeof window !== 'undefined'` như `src/queries/jobs.ts:61`.
- File theo cặp nền tảng (`*.web.tsx`, `*.native.ts`): sửa một bên phải xem bên kia. Jest và `tsc` nhiều khả năng chỉ đi qua file gốc.
- Form lấy giá trị ban đầu từ dữ liệu server: đặt `key` theo dữ liệu để dựng lại, không `setState` trong `useEffect` (ESLint chặn). Mẫu: `src/components/jobs/MusicLyricSteps.tsx`.
- Khi tác vụ nền xong, danh sách tải lại không gồm series: `src/components/jobs/TaskLogHost.tsx:49-54`.
