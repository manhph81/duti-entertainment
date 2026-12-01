# ADR-0010: Một app Expo (React Native) cho iOS, Android và web — thay phần UI của ADR-0003

> Ngày: 2026-12-01 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án quyết: app mobile bằng Expo và đổi luôn web UI sang React Native cho đồng bộ.
> Thay một phần [ADR-0003](0003-stack-python-vanilla-ui.md): phần *UI JS thuần không build*. Phần *Python 3.11 + FastAPI* của ADR-0003 giữ nguyên.

## Bối cảnh

- Chủ studio muốn dùng **toàn bộ** Duti Entertainment trên điện thoại (iOS + Android) **và** trên web, với cùng một giao diện và cùng một bộ code.
- Nguồn (AI-film-studio @ `aa7dd88`) có web UI JS thuần: `ui/`, 9.7k dòng, 17 màn (BASELINE-INVENTORY nhóm UI), component trong `ui/js/components/`, test `tests/ui/unit.mjs`. Bản Vercel `deploy/vercel-ui` đưa `/api/*` + `/remote/*` qua tunnel 8080 về gateway trên máy.
- Bản nháp đầu của ADR này đề xuất app mobile hybrid (native + WebView bọc `ui/` cũ) và để web UI JS thuần. Chủ dự án chọn **một codebase React Native cho cả web lẫn mobile** (trước đó là phương án C).
- Ràng buộc kế thừa: studio vẫn chạy trên máy local ([ADR-0002](0002-local-first-profile.md)); cổng 8080 chỉ mở từ xa khi có `STUDIO_REMOTE_PASSWORD`; cổng public 8081 không bao giờ có `/api`; không tải script từ CDN lúc chạy.
- Phiên remote hiện tại (cookie `studio_remote`, SameSite=Strict, khoá theo tiến trình, kiểm `Origin`) hợp với trình duyệt nhưng **không hợp với app native**.

## Quyết định

### 1. Một app, ba nền tảng

- **`apps/app/`**: Expo SDK (React Native, TypeScript, Expo Router), build ra **iOS, Android và web** (React Native Web). Mỗi route của `ui/js/routes.js` cũ có 1 route Expo Router tương ứng; giữ cùng tên đường (`/dashboard`, `/create`, `/series`, …, `/beat/[id]/sing`).
- Giao diện: NativeWind (Tailwind cho React Native) + `lucide-react-native`, nên giao diện mới gần với `ui/` cũ (Tailwind + lucide).
- Code dành riêng cho từng nền tảng chỉ nằm trong file `*.web.tsx` / `*.native.tsx`, giống quy tắc gom khác biệt nền tảng của `libs/platform`.
- Mọi gọi `/api` nằm trong 1 client (`apps/app/src/api/`). Kiểu dữ liệu sinh từ `libs/contracts`, để app và `bff` dùng chung 1 hợp đồng. Hành động trên job vẫn đi qua `POST /api/jobs/{id}/action` → façade `handle()` dùng chung với LINE.

### 2. Web

- `npx expo export -p web` ra bản tĩnh. `bff` phục vụ bản này ở **`/ui/`** (cùng origin với `/api`, cookie / token như cũ); bản Vercel (`deploy/vercel-ui`) deploy cùng bản build đó.
- **Không CDN lúc chạy:** bundle tự chứa mọi thư viện; phiên bản khoá trong lockfile; quét license + `npm audit` trong CI.
- Game Duti Paint vẫn là trang HTML riêng, chạy sandbox như cũ: web nhúng iframe, mobile dùng WebView.

### 3. Mobile

- **Thông báo đẩy** qua Expo push: kênh mới của service `notify`, song song LINE, cùng quy tắc ít tin (1 tin mỗi cổng + 1 tin kết thúc).
- **Ghép thiết bị** (thêm vào `bff`):
  - Trên app ở máy (Trạng thái → *Thiết bị*) bấm *Thêm thiết bị* → hiện QR gồm địa chỉ public + mã ghép dùng 1 lần, hết hạn 5 phút.
  - App quét QR → nhận **device token**, lưu ở `expo-secure-store`. Gateway chỉ giữ hash, kèm tên thiết bị, lần dùng cuối và nút *Thu hồi*.
  - App gửi `Authorization: Bearer` cho `/api/*` và file media.
  - Chỉ ghép được khi đã bật `STUDIO_REMOTE_PASSWORD`; nhập sai mã bị giới hạn như remote login; endpoint mới có `guard` + test.
- **Kết nối tài khoản đăng bài** (OAuth YouTube loopback trên máy studio): bấm *Kết nối* trên bản web ở máy; mobile chỉ xem trạng thái.
- **Phát hành nội bộ:** Android APK qua EAS internal distribution; iOS qua TestFlight (cần Apple Developer Program); cập nhật JS bằng EAS Update. Build EAS, cài Xcode / Android SDK = lệnh chạy lâu → **người dùng chạy** (AGENTS.md quy tắc 3). Build iOS local cần macOS; trên WSL2 dùng EAS Build (cloud) hoặc chỉ build Android local.

### 4. Chuyển đổi an toàn (strangler cho UI)

- **G2** của PLAN vẫn chép `ui/` cũ nguyên vẹn, làm baseline và để chứng minh `/api` không đổi (parity P-2).
- App mới làm theo **track UI (U0–U5 trong PLAN)**, chạy song song G3–G5 vì `/api` giữ nguyên path. Trong lúc chuyển, `bff` phục vụ app mới ở `/ui/` và `ui/` cũ ở `/ui-legacy/` để so sánh từng màn.
- `ui/` cũ chỉ bị xoá khi đạt **P-8** (SPEC): đủ 17/17 màn, mọi hành vi trong bảng phủ chức năng `apps/app/COVERAGE.md` có test, chủ dự án duyệt trên web + iOS + Android.

### 5. Kiểm thử

- Unit / component: Jest + React Native Testing Library. Hành vi đang được `tests/ui/unit.mjs` kiểm phải có test tương ứng; giữ tên để truy vết.
- E2E web: Playwright trên bản export, chạy với `bff` dùng dữ liệu fixture. E2E mobile: Maestro (tuỳ chọn, người dùng chạy trên máy thật / máy ảo).
- `make check` thêm: typecheck + lint + test của `apps/app`. Node / npm chỉ cần cho thư mục này.

## Hệ quả

- (+) Một bộ code, một trải nghiệm cho web + iOS + Android; thêm thông báo đẩy native, không tốn quota push của LINE OA.
- (−) **Viết lại ~9.7k dòng UI** cùng test của nó: khối lượng lớn nhất ngoài phần orchestrator.
- (−) Có bước build (Metro / Expo export) và toolchain Node / TypeScript; quy tắc *UI không build* của nguồn không còn.
- (−) Một số tính năng DOM phải làm riêng cho web (`*.web.tsx`): kéo thả tải file, xem diff khi sửa bước, render markdown hướng dẫn, ghi âm karaoke trên trình duyệt (MediaRecorder), iframe game.
- (−) Thêm bề mặt bảo mật: device token, push token, lockfile npm. Phải mở rộng README §8 và mô hình đe doạ: mất điện thoại → thu hồi token trên máy.
- (−) Khi máy studio tắt hoặc tunnel đổi địa chỉ, app trên điện thoại không dùng được (giống web từ xa) và phải báo rõ.
- Cập nhật theo: AGENTS.md quy tắc 10, SPEC (P-2 sửa, thêm P-8), PLAN (track UI), README §1, §2, §4, §6, §8, §9, MAP.

## Phương án đã cân nhắc

- **Hybrid** (bản nháp đầu của ADR này): app mobile native + WebView bọc `ui/` cũ, web giữ JS thuần. Đủ chức năng sớm nhất nhưng có 2 bộ UI; chủ dự án không chọn.
- **Native toàn bộ chỉ cho mobile, web giữ JS thuần:** vẫn là 2 bộ UI và logic hiển thị bị viết trùng.
- **Chỉ WebView / PWA:** không có push native trên iOS ổn định, micro / video kém.
- **Chọn: một app Expo cho cả 3 nền tảng**, chuyển đổi theo kiểu strangler để không mất parity.
