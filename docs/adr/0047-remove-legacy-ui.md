# ADR-0047: Xoá `ui/` cũ — `/ui/` chỉ còn app Expo (PLAN U5)

> Ngày: 2026-12-07 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Đề xuất** — việc xoá đã được chủ dự án quyết trong chat 2026-12-07 ("skip nghiệm thu android, duyệt P-8 xóa ui cũ", SPEC nhật ký); ADR này chốt **cách xoá** và danh sách test bỏ (AGENTS.md quy tắc 13)
> 2026-12-07 sau đó: chủ dự án **tạm giữ `ui/` cũ để test** ("U5 tạm thời để nguyên để test") — ADR chờ tới khi chủ dự án bảo xoá
> Làm nốt [ADR-0010](0010-expo-app-web-mobile.md) §4 ("`ui/` cũ giữ tới P-8") — không đổi quyết định nào của 0010.

## Bối cảnh

- P-8 đạt trên web (18/18 màn, Jest, E2E Playwright `make app-e2e` xanh 2026-12-07); Android và iOS nghiệm thu riêng, không chặn (SPEC nhật ký 2026-12-07).
- `ui/` cũ (86 file chép ở G2 từ baseline) vẫn được phục vụ: ở `/ui/` khi `DUTI_UI_APP` trống / `legacy` (mặc định của `local`!), luôn ở `/ui-legacy/`. Docker (`compose`) đã mặc định `expo`.
- Thứ đang dựa vào `ui/` cũ:
  - **bff**: `ui_app()` / `DUTI_UI_APP`, route `/ui-legacy/`, nhánh `legacy_file` cho trang UI; `ui_version()` (trường `ui_version` của `GET /api/status`) quét `ui/js/**`.
  - **Test chép từ nguồn**: `tests/bff/test_ui.py::test_ui_served_locally_only`, `::test_ui_modules_parse_and_unit` (chạy `tests/ui/unit.mjs`, 544 assert trên module của `ui/js`), `tests/bff/test_api.py::test_ui_version_follows_the_newest_ui_file`, `::test_ui_loads_no_third_party_script`.
  - **Port 1:1**: `test_port_parity.test_static_files_match_baseline` so `ui/*` với baseline; golden P-2 có 4 lần gọi `GET /ui`, `GET /ui/`, `GET /ui/js/routes.js` (cả cổng public).
  - **Deploy cũ**: `scripts/ui_deploy.sh`, `deploy/vercel-ui/{build.sh,vercel.json}`, `vercel.json` + `.vercelignore` ở gốc repo (Vercel Git build của `ui/`). Đã có thay thế: `scripts/app_deploy.sh` (deploy preview thật đạt 2026-12-07).
  - Tài liệu: AGENTS.md quy tắc 10 (mục *`ui/` cũ (tới P-8)*), `.env.example` (`DUTI_UI_APP`), COMMANDS, README, MAP, UI-PLAN.

## Phương án đã cân nhắc

| | Cách làm | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | **Xoá hẳn** `ui/`, `/ui-legacy/`, `DUTI_UI_APP`, deploy cũ; `/ui/` luôn là bản dựng `apps/app/dist` (không có bản dựng → trang 503 chỉ cách `make app-web`). Test chép từ nguồn của `ui/` cũ bỏ (danh sách dưới), phần còn giá trị chuyển sang test của app | Một UI, một đường deploy, không còn mặc định `legacy` ở `local`; đúng ADR-0010 | Hết đường lùi về UI cũ (vẫn lấy lại được từ git / baseline) |
| B | Đổi mặc định sang `expo`, giữ `ui/` ở `/ui-legacy/` thêm một thời gian | Có đường lùi | Hai UI cùng sống, test cũ vẫn phải giữ xanh, ngược với quyết định "xoá ui cũ" |

## Quyết định

**A** (chờ duyệt).

## Hệ quả

1. **Xoá**: `ui/` (86 file), `tests/ui/unit.mjs`, `scripts/ui_deploy.sh`, `deploy/vercel-ui/build.sh`, `deploy/vercel-ui/vercel.json`, `vercel.json` + `.vercelignore` ở gốc. **Giữ** `deploy/vercel-ui/api/proxy.js` + `tests/ui/proxy.mjs` (`tools/app_vercel.py` dùng proxy này).
2. **bff** (`services/bff/api.py`):
   - `/ui/` = bản dựng Expo, luôn; bỏ `ui_app()`, `DUTI_UI_APP`, `/ui-legacy/`. Thiếu `apps/app/dist` → `503` + hướng dẫn `make app-web`.
   - Game của `apps/game/` vẫn ở `/ui/duti_pain.html`, `/ui/games/…`, sandbox CSP như cũ.
   - Endpoint và hình JSON không đổi (P-2): `ui_version` của `GET /api/status` = lúc dựng mới nhất của `apps/app/dist` (tab mở bản cũ vẫn biết có bản mới).
3. **Test bỏ** (quy tắc 13), mỗi cái có thay thế:

   | Test chép từ nguồn | Vì sao bỏ | Thay bằng |
   |---|---|---|
   | `test_ui.py::test_ui_served_locally_only` | assert HTML của `ui/index.html` | viết lại cùng tên trên bản dựng Expo giả: chỉ local, `/` → `/ui/`, qua tunnel → `/remote/login`, chặn `..` |
   | `test_ui.py::test_ui_modules_parse_and_unit` (`unit.mjs`) | kiểm module JS của `ui/js` | Jest (`apps/app`, 220+ test) + E2E Playwright |
   | `test_api.py::test_ui_version_follows_the_newest_ui_file` | quét `ui/js` | cùng tên, theo file của `apps/app/dist` |
   | `test_api.py::test_ui_loads_no_third_party_script` | đọc `ui/index.html`, `ui/vendor/` | cùng ý cho bản Expo: không `<script src="http…">` trong trang dựng (quy tắc 10) — `tests/bff/test_ui_app.py` |
4. **Port 1:1**:
   - `tools/port/layout.py` thêm `STATIC_REMOVED` (các file `ui/*` của baseline). Parity kiểm chúng **không còn**. `port-delta` báo thay đổi của nguồn ở `ui/*` là "đã bỏ ở đích (ADR-0047)".
   - `docs/port/BASELINE.md` thêm một dòng *Khác biệt có chủ ý*.
   - Golden P-2: 4 lần gọi `/ui…` vào `KNOWN` / khác biệt có chủ ý của `tools/parity/golden_api.py` (đích trả trang Expo, không phải `ui/index.html`).
5. **Tài liệu**: AGENTS.md bỏ mục *`ui/` cũ (tới P-8)* của quy tắc 10 và dòng lệnh `ui_deploy.sh`. `.env.example` bỏ `DUTI_UI_APP` (tên thêm ở đích, không thuộc baseline). Sửa COMMANDS (qua `STATIC_PATCHES`), MAP, PLAN U5, COVERAGE (UI-001…018 → đã thay).
6. Máy đang chạy với `DUTI_UI_APP=legacy` trong `.env`: biến bị bỏ qua, gateway cảnh báo một lần lúc khởi động.
