# ADR-0034: Quản lý state của app Expo — axios (gọi `/api`) + TanStack Query (dữ liệu server) + Zustand (state phía app); phân trang, skeleton, SSG + CSR

> Ngày: 2026-12-06 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt 2026-12-06** ("Duyệt, làm U0") · yêu cầu 2026-12-06 ("U0 dùng Expo nhưng cần quản lý state rõ ràng dùng axios + tanstack query + zustand"; bổ sung cùng ngày: "các table cần pagination, cơ chế skeleton screen, phần nào SSR / CSR rõ ràng")
> Bổ sung [ADR-0010](0010-expo-app-web-mobile.md) §1 (chưa nói cách quản lý state). Không đổi phần nào đã chốt của ADR-0010.

## Bối cảnh

- ADR-0010 chốt một app Expo (`apps/app/`) cho web + iOS + Android, mọi gọi `/api` nằm trong `apps/app/src/api/`, kiểu dữ liệu sinh từ `libs/contracts`. ADR đó **không nói** state được giữ ở đâu, cache ra sao, làm mới thế nào.
- `ui/` cũ (nguồn) tự làm mọi thứ bằng tay:
  - `ui/js/api.js`: `fetch` + cookie `studio_token` (lấy ở `GET /api/session`); gặp 401 (gateway khởi động lại → token mới) thì mở lại phiên **một lần** rồi gọi lại; tải file `PUT` `application/octet-stream`.
  - `ui/js/store.js`: một object + `subscribe()` giữ `status` (`GET /api/status`), `statusError`, `counts` (số job mỗi tab), `theme` (localStorage).
  - Làm mới bằng `setInterval` rải trong từng view: status 5 s, số job 15 s, dashboard 10 s, nhân vật / series / beat hỏi lại trong lúc tác vụ nền còn chạy; mỗi view tự giữ dữ liệu riêng và tự tránh "poll xoá chữ đang gõ".
- Khi viết lại 17–18 màn trên 3 nền tảng, nếu mỗi màn lại tự `useEffect` + `setInterval` + `useState` thì sẽ lặp code, dễ lệch giữa các màn (dữ liệu cũ, gọi trùng, quên dừng poll), và khó test.
- Mobile thêm: device token (`Authorization: Bearer`, lưu `expo-secure-store`), mạng chập chờn, app vào nền / ra lại.

## Quyết định

Tách state làm **ba lớp**, mỗi lớp một thư viện, mỗi lớp một thư mục; không lớp nào làm việc của lớp khác.

### 1. axios — lớp gọi HTTP (`apps/app/src/api/`)

- **Một** instance duy nhất `apps/app/src/api/client.ts`:
  - `baseURL`: web = cùng origin (`/api`); native = địa chỉ public đã ghép thiết bị (đọc từ store phiên, không hard-code).
  - Web: `withCredentials` (cookie `studio_token` như `ui/` cũ). Native: interceptor gắn `Authorization: Bearer <device token>` đọc từ `expo-secure-store`.
  - Interceptor phản hồi: **401 → mở lại phiên một lần rồi gọi lại** (giữ hành vi `ui/js/api.js`); lần thứ hai vẫn 401 → báo store phiên "hết phiên".
  - Lỗi chuẩn hoá thành `ApiError { status, code, detail }` (ví dụ `code = "feature_disabled"` cho 409 của ADR-0011, `"budget_exceeded"`…), màn hình chỉ xử lý `ApiError`.
  - Tải file: `PUT` `application/octet-stream` + `onUploadProgress`.
  - Không log header `Authorization`, cookie, token (AGENTS.md quy tắc 8); không gắn token vào URL.
- Mỗi nhóm endpoint một file hàm có kiểu: `src/api/jobs.ts`, `series.ts`, `beat.ts`, `anim.ts`… Hàm nhận / trả kiểu sinh từ `libs/contracts` (`src/api/types.gen.ts`), giữ đúng path / method của BASELINE-INVENTORY (parity P-2).
- **Chỉ `src/api/` được import `axios`** — chặn bằng ESLint `no-restricted-imports` (chạy trong `make check`).

### 2. TanStack Query — mọi dữ liệu đến từ server (`apps/app/src/queries/`)

- Mọi thứ đọc từ `/api` (job, sự kiện, status, capabilities, series, nhân vật, beat, kênh, tác vụ…) là **server state**: chỉ sống trong cache của TanStack Query, **không** chép sang Zustand.
- Khoá query đặt ở một chỗ: `src/queries/keys.ts` (factory, ví dụ `keys.jobs.detail(id)`), hook theo nhóm: `useJob(id)`, `useJobs(tab)`, `useStatus()`, `useCapabilities()`…
- Thay `setInterval` của `ui/` cũ bằng `refetchInterval`, **giữ nhịp của nguồn**: status 5 s, số job 15 s, dashboard 10 s; màn chờ tác vụ nền (`series_plan`, LoRA, beat…) dùng `refetchInterval` có điều kiện — chỉ hỏi khi tác vụ còn chạy, dừng khi xong.
- Mobile: nối `focusManager` với `AppState` (ra lại app → làm mới), `onlineManager` với `@react-native-community/netinfo`; khi app ở nền không poll.
- Ghi dữ liệu = `useMutation`; xong thì `invalidateQueries` đúng khoá (ví dụ duyệt stage → `keys.jobs.detail(id)` + `keys.jobs.list`). Không cập nhật lạc quan cho hành động trên job (đi qua façade `handle()`, server là nguồn thật) — chỉ dùng cho thao tác thuần giao diện nếu cần.
- Form sửa (Script / ScenePlan editor, cấu hình…) giữ bản nháp trong state cục bộ của form; poll nền không ghi đè chữ đang gõ (giữ quy tắc của `SystemView` / `CharactersView` cũ).
- Không lưu cache query xuống đĩa ở U0 (dữ liệu job thay đổi liên tục; tránh hiện số liệu cũ). Có cần thì ADR sau.

### 3. Zustand — state chỉ của app (`apps/app/src/stores/`)

Chỉ những gì **server không có**:
- `session`: đã có phiên chưa, chế độ (web cùng máy / remote / thiết bị đã ghép), địa chỉ gateway của thiết bị, cờ "hết phiên" — **không** giữ token (token chỉ ở `expo-secure-store` / cookie).
- `ui`: theme (thay `localStorage 'studio-theme'`, mặc định `dark` như cũ), drawer job đang mở, bộ lọc / tab đang chọn, trạng thái sidebar.
- State tạm của tính năng chạy trên máy người dùng: ghi âm karaoke (đang ghi, mức âm, thiết bị), tiến độ tải file.
- Lưu xuống máy chỉ cho `ui` (qua `persist` + AsyncStorage / localStorage); `session` và mọi thứ nhạy cảm không `persist`.
- Mỗi store một file, đọc bằng selector (`useUi((s) => s.theme)`) để tránh render thừa.

### 4. Phân trang (bổ sung 2026-12-06, chủ dự án yêu cầu)

Nguyên tắc: danh sách **lớn dần theo thời gian** thì phải phân trang; **không đổi hình JSON của `/api`** (parity P-2) — chỗ nào API đã có tham số trang thì dùng ở server, chỗ chưa có thì phân trang ở app trên dữ liệu của một lần gọi.

| Màn / bảng | Endpoint | Cách phân trang | Ghi chú |
|---|---|---|---|
| Video của tôi (lưới / bảng job) | `GET /api/jobs?view&q&page&size&series&channel` | **Server** (`items`, `total`, `page`, `pages` có sẵn) | Cỡ trang 25 / 50 / 100, mặc định 50 (như `ui/js/components/Pagination.js`); bộ lọc + trang nằm trên URL (search params của Expo Router), tải lại / chia sẻ link giữ nguyên như `VideosView` cũ; web = nút trang, mobile = cuộn vô hạn (`useInfiniteQuery` theo `page`) |
| Hàng đợi: danh sách job | `GET /api/jobs?size=200` | Server, một trang 200 (như nguồn) | Job đang chạy / chờ ít; quá 200 thì hiện "Xem tất cả ở Video của tôi" |
| Hàng đợi / Dashboard: sự kiện | `GET /api/events?limit&job` | Server theo `limit` (tối đa 500) | "Xem thêm" tăng `limit` 200 → 500; Dashboard giữ 15 dòng |
| Tác vụ nền | `GET /api/tasks?limit&job` | Server theo `limit` (tối đa 200) | Hàng đợi giữ 20 dòng như nguồn, "Xem thêm" tăng `limit` |
| Lịch sử hát | `GET /api/beat-history?day_from&day_to&singer` | Lọc theo ngày ở server, **trang ở app** | Mặc định 7 ngày gần nhất |
| Danh sách bài beat, thư viện nhạc, nhân vật, kho giọng, kênh, series, lịch đăng của series, rối hoạt hình | `/api/beat`, `/api/music`, `/api/characters`, `/api/voices`, `/api/channels`, `/api/series`, `/api/series/{sid}/publish`, `/api/anim` | **Trang ở app** (cỡ trang như trên) + danh sách ảo hoá (`@shopify/flash-list` trên native, chỉ vẽ phần nhìn thấy trên web) | API trả cả danh sách như nguồn |
| Không phân trang | drawer job (bước, phiên bản), status, cấu hình, tài khoản đăng bài, lời bài hát | — | Dữ liệu nhỏ, cố định |

- Thành phần dùng chung: `DataTable` (web: bảng; native: hàng trong FlashList) + `Pagination` (nút trang, chọn cỡ trang, tổng số) trong `src/components/data/`; mọi bảng trên dùng hai thành phần này, không tự viết.
- Đổi trang / bộ lọc: `placeholderData: keepPreviousData` (bảng giữ trang cũ, mờ đi, không nháy về skeleton) và tải trước trang kế (`prefetchQuery`).
- Khi một danh sách "trang ở app" vượt ~500 mục hoặc phản hồi > 1 MB (đo bằng test E2E với dữ liệu fixture lớn) → thêm tham số `page` / `size` **tuỳ chọn** vào endpoint đó bằng ADR mới (không truyền thì trả như cũ để giữ parity).

### 5. Skeleton screen (bổ sung 2026-12-06)

- Mỗi màn có một `<Tên>Skeleton` cùng bố cục với màn thật (thẻ, hàng bảng, khung video, drawer), ghép từ các mẩu chung `Skeleton`, `SkeletonText`, `SkeletonRow`, `SkeletonCard` trong `src/components/skeleton/` (NativeWind + `Animated` có sẵn của React Native, chạy được cả web lẫn native, không thêm thư viện).
- **Khi nào hiện:**
  - `isPending` (chưa có dữ liệu trong cache) → skeleton của màn / của khối đó.
  - Làm mới nền (`isFetching` khi đã có dữ liệu, poll 5 / 10 / 15 s) → **không** skeleton; chỉ một vạch tiến độ nhỏ ở Topbar.
  - Đổi trang / bộ lọc → giữ dữ liệu cũ mờ đi (mục 4), không skeleton.
  - Hiện skeleton sau **150 ms** (gateway chạy trên máy thường trả nhanh hơn → không nháy); đã hiện thì giữ tối thiểu 300 ms.
- Skeleton theo **khối**, không theo cả trang: Dashboard có 4 thẻ số liệu + danh sách job + sự kiện, khối nào có dữ liệu trước thì hiện trước.
- Lỗi, rỗng, mất kết nối gateway là ba trạng thái khác skeleton: lỗi → thẻ lỗi có nút thử lại; rỗng → hướng dẫn tạo mới; gateway mất → banner chung (giống `statusError` cũ), giữ dữ liệu cũ trên màn.
- Tôn trọng "giảm chuyển động" (`prefers-reduced-motion` / `AccessibilityInfo.isReduceMotionEnabled`): skeleton đứng yên, không nhấp nháy. Skeleton có `accessibilityLabel="Đang tải"`, phần tử bên trong ẩn với trình đọc màn hình.
- Test: mỗi màn có test "đang tải → skeleton, có dữ liệu → nội dung, làm mới nền → không skeleton".

### 6. SSR / SSG / CSR — phần nào ở đâu (bổ sung 2026-12-06)

Ràng buộc: dữ liệu `/api` là **riêng tư** (token / cookie trên gateway của máy studio, ADR-0002), `bff` (Python) phục vụ bản `expo export -p web` tĩnh ở `/ui/` và Vercel phục vụ cùng bản tĩnh (ADR-0010 §2), image Docker chỉ có Python (ADR-0015, AGENTS.md quy tắc 12).

**Quyết định: không SSR lúc chạy (không có server Node render trang). Web dùng render tĩnh lúc build (SSG, Expo Router `web.output: "static"`) cho khung + skeleton; mọi dữ liệu lấy ở phía client (CSR) qua TanStack Query. Native luôn là CSR.**

| Phần | Web | iOS / Android | Lý do |
|---|---|---|---|
| Khung app (Sidebar, Topbar, layout route) + skeleton của từng màn | **SSG** lúc build: HTML có sẵn khung + skeleton, trình duyệt vẽ ngay trước khi tải JS, rồi hydrate | Có sẵn trong bundle; giữ `expo-splash-screen` tới khi font + phiên sẵn sàng, rồi hiện khung + skeleton | Lần vẽ đầu không trắng trang, không phụ thuộc dữ liệu |
| Trang đăng nhập / mở phiên, trang ghép thiết bị | SSG + CSR (form chạy ở client) | CSR | Không có dữ liệu riêng tư lúc render |
| Mọi màn dữ liệu: Dashboard, Video, Hàng đợi, drawer job, Tạo video, Series, Nhân vật, Kênh, Giọng, Nhạc, Trạng thái, Tách beat, Karaoke, Hoạt hình, Hướng dẫn đăng bài | Khung SSG, **dữ liệu CSR** | CSR | Dữ liệu riêng tư, cần token; đổi liên tục (poll) — render ở server chỉ cũ ngay sau đó |
| Route động (`/videos/[id]`, `/series/[sid]`, `/beat/[id]/sing`, `/anim/...`) | SSG một mẫu cho mỗi route động (khung + skeleton), `bff` / Vercel trả mẫu đó cho mọi id; id đọc ở client | CSR | Không biết trước id lúc build |
| Trang do server Python tự sinh: trang hoạt hình đã dựng (EP-117), `lyrics.lrc`, file media | Giữ nguyên như nguồn, ngoài app | Mở trong WebView / trình phát | Đã có, parity P-2 |
| Game Duti Paint | Trang HTML tĩnh riêng (iframe sandbox) | WebView | ADR-0010 §2 |

- Code chạy lúc build SSG không được đụng `window`, `localStorage`, `expo-secure-store`, gọi `/api`; theme mặc định `dark` như nguồn, đọc theme đã lưu sau khi mount (tránh lệch hydrate) — lint + test build kiểm.
- Trải nghiệm: chia code theo route trên web khi Expo Router hỗ trợ ổn định (đo trước khi bật); E2E Playwright kiểm HTML ban đầu của mỗi route đã chứa khung + skeleton (trước khi JS chạy) và không có dữ liệu riêng tư nào trong HTML tĩnh.
- Muốn SSR thật sau này (ví dụ có trang công khai cần SEO) → ADR mới: cần runtime Node cạnh Python, server phải cầm token người dùng để lấy dữ liệu, thêm một service + image.

### 7. Quy tắc và kiểm

- Màn hình (`apps/app/app/**`) và component chỉ dùng hook của `src/queries/` và `src/stores/`; không gọi `axios`, không `fetch`, không `setInterval` để lấy dữ liệu — ESLint chặn (`no-restricted-imports`, `no-restricted-globals` cho `fetch` ngoài `src/api/`).
- Test (Jest + RN Testing Library, ADR-0010 §5): mỗi test tạo `QueryClient` mới (`retry: false`), giả HTTP ở tầng axios (`axios-mock-adapter`), không gọi gateway thật; store Zustand reset giữa các test. Có test cho interceptor 401 (mở lại phiên đúng một lần) và cho việc token không xuất hiện trong log.
- Phiên bản khoá trong lockfile, `npm audit` + kiểm license trong CI như ADR-0010 §2 (axios, TanStack Query, Zustand, axios-mock-adapter đều MIT).
- Cập nhật theo khi duyệt: AGENTS.md quy tắc 10 (thêm một dòng về ba lớp), PLAN U0, MAP (`apps/app/src/{api,queries,stores}`), README phần UI.

## Hệ quả

- (+) Mỗi loại state có một chỗ, một cách: màn hình mới chỉ viết hook + giao diện; poll, cache, làm mới khi ra lại app, khử gọi trùng do TanStack Query lo.
- (+) Hành vi `ui/` cũ (401 mở lại phiên một lần, nhịp poll, không xoá chữ đang gõ) được viết **một lần** ở lớp chung thay vì rải trong 17 view — dễ đối chiếu COVERAGE / P-8.
- (+) Test đơn giản: giả axios một chỗ, không cần giả `fetch` toàn cục.
- (−) Ba thư viện thêm vào bundle (axios ~14 kB gz, TanStack Query ~13 kB gz, Zustand ~1 kB gz) và thêm bề mặt chuỗi cung ứng npm → giữ lockfile + audit.
- (−) axios trùng chức năng với `fetch` có sẵn; chọn vì interceptor (401, Bearer, chuẩn hoá lỗi) và tiến độ tải file gọn hơn, đồng nhất trên web / native.
- (−) Phải giữ kỷ luật "server state không vào Zustand" — có lint import và review, không tự động kiểm được hết.
- (+) Phân trang không đổi API → golden P-2 giữ nguyên; bảng nào lớn quá mới mở rộng API bằng tham số tuỳ chọn.
- (+) Web vẽ khung + skeleton ngay từ HTML tĩnh, không cần server Node; native vẽ skeleton ngay sau splash.
- (−) SSG đòi kỷ luật "không đụng API trình duyệt lúc build" và `bff` / Vercel phải trả đúng mẫu HTML cho route động (thêm bảng ánh xạ + test).
- (−) Mỗi màn thêm một skeleton phải giữ khớp bố cục khi màn đổi.

## Phương án đã cân nhắc

- **`fetch` + TanStack Query + Zustand:** bớt một dependency; nhưng interceptor, tiến độ tải file và chuẩn hoá lỗi phải tự viết. Chủ dự án chọn axios.
- **Redux Toolkit + RTK Query:** đủ cả hai lớp trong một thư viện, nhưng nhiều boilerplate hơn cho app cỡ này.
- **SWR thay TanStack Query:** nhẹ hơn, nhưng mutation / invalidate và `focusManager` / `onlineManager` cho React Native kém hơn.
- **Chỉ React Context + `useState`** (giống `store.js` cũ): ít phụ thuộc nhất, nhưng quay lại đúng vấn đề poll / cache rải rác.
- **Chọn: axios + TanStack Query + Zustand**, mỗi lớp một thư mục, có lint chặn đi tắt.
- **Phân trang server cho mọi danh sách ngay từ U0:** đồng nhất hơn nhưng đổi hình JSON của 8 endpoint (phá parity P-2, cần sửa golden); để sau, theo ngưỡng đo được.
- **SSR thật (Expo Router `output: "server"` / Next.js):** HTML có dữ liệu ngay, nhưng cần runtime Node trong image, server cầm token người dùng, và dữ liệu poll liên tục nên lợi ích nhỏ. Không chọn.
- **CSR thuần (`output: "single"`):** đơn giản nhất nhưng trang trắng tới khi JS tải xong. Không chọn.
- **Spinner thay skeleton:** dễ làm, nhưng nhảy bố cục khi dữ liệu về. Không chọn.
