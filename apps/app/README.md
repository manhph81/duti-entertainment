# apps/app — app Duti (Expo: web + iOS + Android)

Quyết định: [ADR-0010](../../docs/adr/0010-expo-app-web-mobile.md) (một app cho 3 nền tảng) · [ADR-0034](../../docs/adr/0034-app-state-management.md) (state ba lớp, phân trang, skeleton, SSG + CSR). Quy tắc: [AGENTS.md](../../AGENTS.md) quy tắc 10. Phủ màn so với `ui/` cũ: [COVERAGE.md](COVERAGE.md).

## Bố cục

| Thư mục | Lớp | Được làm gì |
|---|---|---|
| `app/` | route Expo Router (cùng tên đường với `ui/js/routes.js`) | chỉ dùng hook của `src/queries/` + `src/stores/`; không `axios` / `fetch` / `setInterval` (ESLint chặn) |
| `src/api/` | **axios** — client duy nhất (`client.ts`), hàm theo nhóm endpoint, kiểu: `types.gen.ts` (sinh bởi `make app-types`) + `types.ts` (hình phản hồi viết tay) | duy nhất chỗ import `axios` |
| `src/queries/` | **TanStack Query** — khoá (`keys.ts`), nhịp poll (`intervals.ts`), hook | mọi dữ liệu từ server |
| `src/stores/` | **Zustand** — `session` (không token), `ui` (theme…) | state chỉ của app |
| `src/components/skeleton/` · `data/` · `shell/` | skeleton theo khối · `DataTable` + `Pagination` · Sidebar / Topbar / banner | dùng chung mọi màn |
| `src/lib/` | khác biệt nền tảng (`*.native.ts` / `*.ts`), ví dụ device token trong `expo-secure-store` | |

## Lệnh

Từ thư mục gốc repo (WSL2 / macOS):

```bash
make app-setup   # lần đầu: npm install + npx expo install --fix (tải nhiều → người dùng chạy) — commit package-lock.json
make app-check   # typecheck + ESLint + Jest + npm audit (nằm trong make check)
make app-types   # sinh lại src/api/types.gen.ts khi schema / body của bff đổi (test báo nếu quên)
make app-web     # xuất bản web tĩnh → apps/app/dist
```

Xem bản web qua gateway: `make app-web`, đặt `DUTI_UI_APP=expo` trong `.env`, chạy lại `./run.sh` → `http://127.0.0.1:8080/ui/` là app mới, `http://127.0.0.1:8080/ui-legacy/` là `ui/` cũ. Không đặt biến (mặc định `legacy`) hoặc chưa có `dist/` → `/ui/` vẫn là `ui/` cũ.

Chạy dev server có hot reload: `cd apps/app && npm run web` (cổng 8082 — không dùng 8081, đó là cổng public của studio). Dev server khác origin với gateway nên `/api` cần phiên; dùng bản `make app-web` để thử đầy đủ.
