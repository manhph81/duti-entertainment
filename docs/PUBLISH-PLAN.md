# Kế hoạch: đăng video lên TikTok · Facebook Reels · YouTube Shorts

Trạng thái: **PB0–PB1 xong · PB2–PB5, PB7, PB8 code xong, chờ đăng thử thật** (2026-11-25; TikTok ở mức sandbox). Khác kế hoạch ở PB5: form đăng là **hộp thoại Đăng bài** (nút Đăng trên thẻ video / nút Đăng bài trên bảng job), không phải một ô trong tiến trình; LINE `đăng …` chưa làm · quyết định ở mục 10 · mục 7 *Series tự đăng* thêm theo yêu cầu 2026-11-24. Liên quan: `studio/captions.py`, `studio/releases.py`,
`studio/fixes.py` (`platforms.max_s`), `gateway/tasks.py`, `gateway/api.py`, `ui/js/components/job/*`, README §1 + §5 (đã ghi phần đăng bài, 2026-11-25).

## 1. Mục tiêu và phạm vi

Job đã phát hành (`final.mp4` + `captions.md`) → bấm **Đăng** trên web UI (hoặc lệnh LINE) → studio tải video lên từng nền
tảng với caption/hashtag đã chọn, bật nhãn AI, rồi lưu link bài đăng vào job.

| Trong phạm vi | Ngoài phạm vi (làm sau) |
|---|---|
| 1 tài khoản mỗi nền tảng: 1 kênh YouTube, 1 **Facebook Page**, 1 tài khoản TikTok | Nhiều tài khoản / nhiều khách hàng |
| Đăng ngay, chọn quyền xem (công khai / riêng tư…) · hẹn giờ đăng | Đăng lại video cũ theo lịch định kỳ |
| **Series tự đăng**: lên lịch các tập cách nhau 3 giờ, YouTube có danh sách phát của series (mục 7) | Danh sách phát Facebook / TikTok (API không có) |
| Chọn 1 trong 5 caption có sẵn ở `captions.md`, sửa tay được trước khi đăng | Model viết lại caption lúc đăng |
| Bật nhãn AI tự động ở nơi API có hỗ trợ | Instagram Reels, Facebook trang cá nhân (API không hỗ trợ) |
| Lưu link + trạng thái từng bài vào job | Đo view / like (bước *measure*) |

**Nguyên tắc:** đăng bài là việc **ra ngoài, không rút lại được** → cần người cho phép:
- **Job lẻ:** người bấm xác nhận mỗi lần đăng, kể cả job ở chế độ tự duyệt (`studio/auto_approve.py` **không** bao giờ đăng
  thay người).
- **Series:** người bật *Tự đăng* cho series đó **1 lần** (ghi `enabled_by: human` + thời điểm) = cho phép đăng mọi tập của
  series theo lịch. Model, tự duyệt hay lệnh không có nút xác nhận đều **không** bật được. Kiểm tra trước khi đăng (mục 4)
  vẫn chạy cho từng tập; tập nào không đạt thì không đăng.

## 2. Hiện trạng các nền tảng (đã tra 2026-11-24 — kiểm lại ở PB0)

| | YouTube Shorts | Facebook Reels | TikTok |
|---|---|---|---|
| API | Data API v3 `videos.insert` (resumable upload) | Graph API `/{page-id}/video_reels`: `start` → tải lên `rupload.facebook.com` → `finish` | Content Posting API: `creator_info/query` → `video/init` (FILE_UPLOAD, chia chunk) → `status/fetch` |
| Đăng nhập | OAuth 2.0, client loại *Desktop*, redirect `http://127.0.0.1:<port>` | Facebook Login → user token → **Page token** dài hạn; quyền `pages_manage_posts`, `pages_read_engagement`, `pages_show_list` | Login Kit OAuth, quyền `video.publish` (đăng thẳng) hoặc `video.upload` (đẩy vào hộp nháp); redirect phải là HTTPS đã đăng ký → dùng domain ngrok sẵn có |
| Đăng ở đâu | Kênh của tài khoản | **Chỉ Page**, không đăng lên trang cá nhân | Tài khoản đã đăng nhập |
| Hẹn giờ | Có: `status.privacyStatus = private` + `status.publishAt` → YouTube tự công khai đúng giờ (máy tắt cũng được) | Có: `video_state = SCHEDULED` + `scheduled_publish_time` (≥ 10 phút, tối đa ~29–30 ngày — nguồn chưa thống nhất) | **Không có** qua API → studio tự đăng đúng giờ (máy phải bật) |
| Danh sách phát | Có: `playlists.insert`, `playlistItems.insert` (≈ 50 đơn vị mỗi lần) | Không có cho Reels | Không có (chỉ tạo trong app) |
| Giới hạn | Quota mặc định 10.000 đơn vị/ngày/project, reset 0h giờ Thái Bình Dương. Giá 1 lần tải: trước 12/2025 ≈ 1.600 đơn vị (~6 video/ngày); blog bên thứ ba ghi đã giảm còn ~100 (thậm chí 1) → chưa xác nhận, để thành config `publish.youtube.upload_units` và đo ở PB0 | 30 bài qua API / 24h / Page | Client **chưa audit**: chỉ đăng `SELF_ONLY` (riêng tư), tài khoản phải để riêng tư, tối đa 5 người dùng/24h. Muốn công khai → nộp **audit** |
| Nhãn AI | `status.containsSyntheticMedia = true` | Chưa thấy trường trong API → giữ mục checklist tay | `post_info.is_aigc = true` |
| Rủi ro cần xác minh | Tài liệu cũ: project chưa xác minh (tạo sau 28/7/2020) chỉ đăng được **riêng tư**; bản hiện tại ghi không còn giới hạn → thử thật ở PB0. OAuth app để *Testing* thì refresh token **hết hạn sau 7 ngày** → chuyển *In production* (không cần xác minh khi chỉ mình dùng) | Thời lượng tối đa qua API chưa có số chính thức (bên thứ ba ghi 3–60s / 90s); config đang để `reels: 90` | Hướng dẫn UX bắt buộc khi audit: hiện tên tài khoản, người dùng **tự chọn** quyền xem (không đặt sẵn), các nút tắt comment/duet/stitch, khai báo nội dung thương mại, câu đồng ý "Music Usage Confirmation" |

Hệ quả cho thứ tự làm: **YouTube trước** (mở nhất) → **Facebook** (app ở chế độ Development là đủ, vì người dùng là admin của
app và Page) → **TikTok sau cùng** (giai đoạn đầu chỉ đăng riêng tư; công khai phụ thuộc audit — mất vài tuần, người dùng làm).

## 3. Kiến trúc

### 3.1 Không thêm stage vào pipeline
`publish` **không** là stage trong `pipelines/shorts-viral.yaml`: `releases.all_done()` cần mọi stage `completed`, nếu thêm stage
thì job chưa đăng sẽ không bao giờ "xong", và sửa 1 bước sẽ reset luôn trạng thái đăng. Thay vào đó đăng là **hành động trên
bản phát hành**: mỗi bài đăng gắn với `release` v (video nào đã lên mạng là biết chính xác).

### 3.2 Module mới
```text
studio/publish/
  __init__.py     registry: PUBLISHERS = {"youtube": …, "facebook": …, "tiktok": …}; ánh xạ với key captions (shorts / reels / tiktok)
  draft.py        Post từ captions.md (studio/captions.parse): tiêu đề, caption số i (1–5), hashtag, mô tả YouTube, nhãn AI
  preflight.py    kiểm tra trước khi đăng (mục 4) → {ok, blocks, warnings}
  record.py       projects/<job>/publish.json — ghi atomic như releases._save
  tokens.py       đọc / làm mới OAuth token, ghi token dài hạn vào .env (mục 5)
  http.py         httpx client chung: timeout, retry 429/5xx có backoff, không log header Authorization
  oauth.py        PKCE (YouTube) + state + server loopback 127.0.0.1 (một lần) cho đăng nhập trên máy
  state.py        <data_dir>/_publish/: accounts.json (kênh nào đã kết nối) · quota.json (quota YouTube theo ngày)
  run.py          đăng thật: tạo / tải tiếp dòng publish.json, gọi upload, đọc trạng thái — mọi nơi gọi chung
  connect.py      kết nối từ UI / terminal khi gateway chạy: state 1 lần dùng (pending.json, 10 phút), nhận redirect, kết quả
  schedule.py     PB7: bài TikTok tới giờ (due) · lỡ giờ > 1 giờ thì không đăng (miss) · bài YouTube/Facebook quá giờ cần hỏi lại
  youtube.py · facebook.py · tiktok.py   cùng giao diện: problems(post) · preview(post) · upload(…) (PB2–PB4)
studio/tools/publish.py   CLI: publish <job> --to youtube,facebook,tiktok [--caption 2] [--privacy …] [--dry-run] · status <job> · connect <nền tảng>
scripts/publish.sh        gọi CLI (POSIX, set -euo pipefail)
schemas/publish.schema.json
```
- Chỉ thêm 1 dependency: **`httpx`** (gọi REST trực tiếp, test bằng `httpx.MockTransport`). Không dùng SDK Google/Meta/TikTok
  để giữ nhẹ và giống nhau giữa 3 nền tảng.
- Mọi đường dẫn bằng `pathlib`, không có gì khác nhau giữa macOS và WSL2 (chỉ là HTTP).

### 3.3 `projects/<job>/publish.json`
```json
{"posts": [
  {"platform": "youtube", "release": 1, "state": "published", "remote_id": "abc", "url": "https://youtube.com/shorts/abc",
   "privacy": "public", "caption": 2, "text": "…bản đã gửi…", "ai_label": true,
   "at": "2026-11-25T09:00:00", "by": "human", "upload": {"session": "…resumable URI…", "offset": 0}, "error": null}
]}
```
- `state`: `uploading` → `processing` → `published` | `failed`. Mỗi lần đăng thêm 1 dòng, không ghi đè.
- **Chống đăng trùng:** đã có bài `published` / `processing` của cùng nền tảng + cùng release → từ chối, trừ khi người dùng
  bấm "Đăng lại" (cờ `--again`, ghi rõ trong record).
- Đăng dở (mất mạng, tắt máy) → chạy lại sẽ **tiếp tục** từ `upload.session/offset` (YouTube resumable, Facebook offset,
  TikTok chunk), không tải lại từ đầu, không tạo bài thứ hai.
- Có bản nháp v2 mà v1 đã đăng → UI ghi "v1 đã đăng ở YouTube"; đăng v2 là bài **mới** (nền tảng không cho thay video).
- `publish.json` **không** nằm trong `releases.SNAPSHOT` (bài đã đăng không bị "huỷ nháp" xoá).

## 4. Kiểm tra trước khi đăng (`preflight.py`)

| Kiểm tra | Mức |
|---|---|
| Job có bản phát hành; đăng **bản phát hành hiện tại** (không đăng bản nháp) | chặn |
| `render_report.passed`, file `final.mp4` tồn tại và khớp thông số (1080×1920) | chặn |
| Độ dài ≤ `platforms.max_s` của nền tảng (dùng lại `studio/fixes.platforms`) | chặn nền tảng đó |
| `qa/captions_review.json` đạt; tiêu đề YouTube ≤ 100 ký tự (giới hạn API; 60 là quy tắc nội dung riêng) | chặn |
| Nền tảng đã kết nối, token còn hạn / làm mới được; còn quota (YouTube đơn vị/ngày, Facebook 30/24h) | chặn |
| **Checklist trước khi đăng** trong `captions.md`: mọi ô phải được người dùng tick trên UI (giấy phép nhạc, kiểm chứng nguồn…). Trừ 2 mục làm *lúc / sau khi* đăng, không tick trước (2026-11-25): *Bật nhãn nội dung AI* — YouTube / TikTok đăng thẳng studio tự bật qua API, TikTok hộp nháp bật trong app lúc bấm đăng, Facebook bật tay sau khi đăng — và *Ghim comment nguồn* → hộp thoại hiện ở khung *Nhãn nội dung AI* + *Sau khi đăng* (`preflight.split_checklist`) | chặn |
| TikTok chưa audit → chỉ được đẩy vào hộp nháp (Q3); chế độ Direct Post khi chưa audit → chặn trước khi gọi `init` | chặn TikTok |
| Facebook không có trường nhãn AI → nhắc bật tay trong Meta Business Suite (cảnh báo + mục *Sau khi đăng* + ghi chú trên bài đã đăng) | cảnh báo |
| Fact thiếu link, caption trùng hashtag giữa nền tảng (từ QA caption) | cảnh báo |

## 5. Đăng nhập và lưu token

- **Thông tin app** (cố định, người dùng tạo ở console) → `.env`, thêm tên biến vào `.env.example`:
  `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET`, `FACEBOOK_PAGE_ID`,
  `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`.
- **Token OAuth cũng nằm trong `.env`** (chốt Q2, 2026-11-24 — giữ nguyên quy tắc 5 của AGENTS.md). Chỉ lưu token dài hạn:
  `YOUTUBE_REFRESH_TOKEN`, `FACEBOOK_PAGE_TOKEN`, `TIKTOK_REFRESH_TOKEN` (tên biến thêm vào `.env.example`, để trống).
  Access token ngắn hạn (YouTube 1 giờ, TikTok 2 giờ) **chỉ giữ trong bộ nhớ**, mỗi lần đăng tự đổi từ refresh token.
  - Đọc bằng `studio.env.get_secret` như các key khác (không chép vào `os.environ`, không thêm vào `MACHINE_KEYS`).
  - `studio/publish/tokens.py` là **nơi duy nhất ghi vào `.env`**: chỉ thay đúng dòng `TÊN=` của 3 biến trên (chưa có thì
    thêm cuối file), giữ nguyên mọi dòng / chú thích khác, ghi ra file tạm cùng thư mục rồi `os.replace` (không bao giờ còn
    nửa file), khoá file để tác vụ đăng và gateway không ghi cùng lúc, đặt quyền `0600`.
  - Ghi khi: kết nối xong · TikTok trả refresh token mới lúc làm mới · *Ngắt kết nối* (xoá giá trị).
  - API / UI / LINE / log chỉ thấy *đã kết nối · tài khoản nào · hết hạn lúc nào*, không bao giờ thấy token; lỗi HTTP được
    ghi log sau khi xoá header `Authorization` và tham số `access_token`. Test: grep log + `publish.json` không có token.
- **Luồng kết nối** (Hệ thống → *Tài khoản đăng bài* → Kết nối):
  - YouTube: redirect về `http://127.0.0.1:<cổng>/api/publish/oauth/youtube/callback`; Facebook:
    `http://localhost:8080/api/publish/oauth/facebook/callback` (Meta chỉ cho `localhost`, chỉ ở Development mode). Chỉ local.
  - TikTok: redirect phải HTTPS → `<địa chỉ public>/publish/oauth/tiktok/callback` (VS Code → Ports, cổng 8081 — `studio/public_url.py`; trước 2026-11-25 là ngrok). Đây là route **công khai** duy
    nhất mới thêm: chỉ nhận `code` + `state`; `state` ngẫu nhiên, dùng 1 lần, hết hạn 10 phút. Không có state hợp lệ → 400
    và **không ghi gì** (một request lạ không làm hỏng lần đăng nhập đang chờ). *Không có PKCE* (chốt 2026-11-25): Login Kit
    for Web của TikTok chỉ mô tả PKCE cho app Desktop / mobile; app web đổi `code` bằng `client_secret` nằm trên máy này, nên
    `code` lộ ra (qua tunnel) cũng không đổi được token. YouTube (client Desktop) và chỉ YouTube dùng PKCE. Đã đối chiếu tài liệu TikTok ngày 2026-11-25: trang *Login Kit for Web*
    không có `code_challenge`; trang lấy token ghi `code_verifier` "Required for mobile and desktop apps" (bắt buộc với app
    mobile và desktop); PKCE (hex SHA256) chỉ nằm ở trang *Login Kit for Desktop*.
  - Facebook: đổi user token → token dài hạn (60 ngày) → lấy **Page token** (không hết hạn khi lấy từ token dài hạn).
  - TikTok: access token 2 giờ, refresh token 180 ngày và **đổi mới mỗi lần làm mới** (tài liệu TikTok
    `oauth-user-access-token-management`, kiểm 2026-11-25) → `tiktok.access_token` làm mới dưới khoá file và ghi token mới
    vào `.env`; không kết nối lại trong 180 ngày thì phải kết nối lại.
- Token hết hạn / bị thu hồi → bài chuyển `failed` với lý do "cần kết nối lại", UI hiện nút Kết nối.

## 6. Giao diện, API, LINE

**Bước "Đăng" trong bảng job** (sau Caption, chỉ hiện khi có bản phát hành — không phải ô của pipeline):
```text
┌ Đăng bản v1 · 58s · 1080×1920
├ [✓] YouTube Shorts  @kenh-abc   Tiêu đề: (1–5 ▾) [sửa]   Mô tả ▾   Quyền xem: (chọn ▾)   Nhãn AI: bật (tự động)
├ [✓] Facebook Reels  Page "…"    Caption: (1–5 ▾) [sửa]   + hashtag                       Nhãn AI: bật tay ⚠
├ [ ] TikTok          @user       Caption: (1–5 ▾) [sửa]   Quyền xem: (bắt buộc chọn)  [ ] tắt comment/duet/stitch
│                                 [ ] nội dung thương mại   Nhãn AI: bật (is_aigc)   ⚠ chưa audit → chỉ riêng tư
├ Checklist trước khi đăng (lấy từ captions.md) — tick đủ mới bấm được
└ [Đăng 2 nền tảng…] → hộp xác nhận ghi rõ nội dung sẽ gửi → tác vụ nền → trạng thái từng nền tảng + link
```
- **YouTube — hình thu nhỏ + danh sách phát (đã làm, 2026-11-25):** hình thu nhỏ = ảnh cảnh của bản phát hành
  (`assets/images/<cảnh>`, mặc định `s01` — `publish.youtube.thumbnail`), gửi bằng `thumbnails.set` (JPEG ≤ 2 MB, 50 đơn vị;
  kênh phải được bật ảnh thu nhỏ tuỳ chỉnh — xác minh số điện thoại). Danh sách phát: hộp thoại đọc các danh sách của kênh
  (`GET /api/publish/youtube/playlists`, `playlists.list` 1 đơn vị / trang) để chọn, hoặc *Tạo mới* (`playlists.insert`,
  quyền xem = quyền xem của video) → `playlistItems.insert` (50 + 50 đơn vị). Ghi trong `publish.json` (`thumbnail_set`,
  `playlist.added`; mã danh sách mới lưu trước khi thêm video → chạy lại không tạo trùng). Lỗi phần này không làm hỏng bài.
  Facebook Reels / TikTok: chưa đặt ảnh bìa qua API (TikTok hộp nháp chọn ảnh bìa trong app).
- Component (đã làm, PB5): **hộp thoại** `ui/js/components/publish/PublishDialog.js` (nút *Đăng* trên thẻ video / *Đăng bài*
  trên bảng job) + `SchedulePicker.js`, và `ui/js/components/publish/AccountsCard.js` (trang Trạng thái). Gọi API qua `ui/js/api.js`.
- **API** (`gateway/api.py`, mọi route có `dependencies=[Depends(guard)]`, test trong `tests/test_api.py`):
  `GET /api/publish/accounts` · `POST /api/publish/connect/{platform}` (trả URL đăng nhập) · `POST /api/publish/disconnect/{platform}`
  · `POST /api/jobs/{id}/post/check` (bản nháp bài + preflight + lịch sử, không gửi gì) · `POST /api/jobs/{id}/post/refresh`
  · `POST /api/jobs/{id}/post/{post_id}/cancel` · `…/reschedule`. Đăng thật = tác vụ nền `publish` (`POST /api/tasks`).
  Không dùng `/api/jobs/{id}/publish` như bản kế hoạch đầu: route đó đã là *phát hành bản nháp* (`studio/releases.py`).
  Callback đăng nhập không có `guard` (redirect từ site khác, không mang cookie): Facebook `/api/publish/oauth/facebook/callback`
  chỉ nhận từ máy này; TikTok `/publish/oauth/tiktok/callback` công khai, giữ bằng `state`. YouTube dùng server loopback riêng.
  Các route gọi nền tảng ngay trong request (làm mới, ngắt, huỷ / đổi giờ hẹn) chạy ở chế độ *tương tác* của
  `studio/publish/http.py`: không thử lại, timeout ngắn — không treo nút nhiều phút.
- **Tác vụ nền**: `@kind("publish")` trong `gateway/tasks.py`, `gpu=False`, gắn `job_id` (không chạy song song tác vụ khác của job); argv dựng từ tham số
  đã kiểm (nền tảng thuộc danh sách trắng, số caption 1–5, quyền xem thuộc enum). Caption sửa tay được ghi vào file tạm
  `<data_dir>/_publish/edits/` rồi truyền đường dẫn, không đưa chữ vào argv; CLI đọc xong thì xoá file đó.
- Khi đang đăng: lệnh sửa / làm lại bước trên job bị từ chối (như tác vụ khác).
- **LINE** (`gateway/commands.py`): `đăng 0002` → Flex tóm tắt (nền tảng, caption 1, quyền xem mặc định từ config, checklist)
  + nút **Xác nhận đăng** / **Huỷ**; postback xác nhận đi qua `Runner.handle()`. Xong → push link từng nền tảng.
- `config/studio.yaml` thêm:
  ```yaml
  publish:
    platforms: [youtube, facebook, tiktok]   # nền tảng được chọn sẵn
    privacy: {youtube: private, tiktok: null} # TikTok: null = bắt người dùng chọn (UX guideline)
    caption: 1                               # caption chọn sẵn
  ```

## 7. Series tự đăng: lịch cách nhau 3 giờ + danh sách phát YouTube

### 7.1 Cài đặt (`series.json` → `settings.publish`, thêm vào `schemas/series.schema.json`)
```json
"publish": {"auto": true, "platforms": ["youtube", "facebook", "tiktok"], "start": "2026-11-26T19:00:00+07:00",
            "interval_h": 3, "when": "all_done", "playlist": true, "privacy": "public",
            "enabled_by": "human", "enabled_at": "2026-11-24T10:00:00"}
```
- Form *Tạo series* thêm mục **Tự đăng bài** (tắt mặc định): nền tảng · giờ đăng tập 1 · cách nhau (mặc định **3 giờ**) ·
  tạo danh sách phát YouTube (bật mặc định). Bật lên → hiện ngay bảng lịch dự kiến (tập 1 19:00, tập 2 22:00, tập 3 01:00…).
- Có duyệt kế hoạch series (`review_plan`) → màn duyệt hiện cả lịch đăng; duyệt kế hoạch = duyệt lịch.
- Đổi được khi đang chạy (giờ bắt đầu, khoảng cách, nền tảng) — chỉ áp dụng cho tập **chưa lên lịch**.
- Múi giờ: `publish.timezone: Asia/Ho_Chi_Minh` trong `config/studio.yaml`; gửi API bằng giờ UTC.

### 7.2 Tính lịch
- `slot(k) = start + (k − 1) × interval_h`. `start` trống = lúc bắt đầu lên lịch + 30 phút, làm tròn lên giờ chẵn.
- `when` = lúc nào bắt đầu lên lịch:
  - `all_done` (đề xuất mặc định): chờ **cả series** phát hành xong mới lên lịch hết một lượt. Không bao giờ có lỗ hổng giữa
    các tập, còn kịp sửa tập lỗi trước khi bất kỳ tập nào lên mạng.
  - `rolling`: tập nào phát hành xong thì lên lịch tập đó. Đăng sớm hơn, nhưng làm 1 tập có thể lâu hơn 3 giờ (ảnh + render
    trên máy) → các tập sau sẽ liên tục bị dời.
- **Luôn đúng thứ tự:** tập k không bao giờ phát trước tập k − 1. Tập k sẵn sàng muộn hơn `slot(k) − 15 phút` → `slot(k)` =
  bây giờ + 15 phút (làm tròn), các tập sau dời theo, **giữ khoảng cách 3 giờ**.
- Series tạm dừng (tập lỗi): tập đã lên lịch giữ nguyên; tập chưa lên lịch chờ, chạy lại thì tính lại lịch từ tập đó.

### 7.3 Từng nền tảng
| | YouTube | Facebook | TikTok |
|---|---|---|---|
| Lên lịch | Tải lên ngay khi tới lượt, `private` + `publishAt = slot` → YouTube tự công khai | Tải lên ngay, `SCHEDULED` + `scheduled_publish_time = slot` | Runner giữ hàng đợi, **tới giờ mới đăng** → máy + gateway phải bật lúc đó. Máy tắt mà lỡ giờ: trễ ≤ 1 giờ → đăng ngay khi bật lại; trễ hơn → dời các tập TikTok còn lại + báo LINE |
| Danh sách phát | Tạo **1 lần** khi lên lịch tập đầu: tiêu đề = tiêu đề series, mô tả = chủ đề + hashtag series, công khai. Mỗi tập → `playlistItems.insert` với `position = n − 1`. Tập chưa tới giờ nằm sẵn trong danh sách nhưng người xem chưa thấy | — (chỉ hashtag series + "Phần k/N" trong caption) | — (checklist nhắc tạo playlist trong app sau tập 1) |
| Link phần trước / sau | Mô tả tập k: link tập k − 1 + link danh sách phát (thay dòng "(dán link khi đăng)" của caption series). Tập k + 1 lên lịch xong → `videos.update` thêm "Phần tiếp" vào mô tả tập k | Link tập trước | Không (TikTok không cho link) |
| Khi chưa audit | PB0 xác nhận project bị khoá riêng tư → `publishAt` vô tác dụng → tắt tự đăng YouTube tới khi audit xong | Development mode là đủ | Theo Q3: tới giờ đẩy vào **hộp nháp** + LINE nhắc "bấm đăng tập k" — chưa thật sự tự động cho tới khi audit (PB6) |
| Quota | Ghi sổ đơn vị đã dùng theo ngày Thái Bình Dương (`_publish/quota.json`); hết quota → chờ reset; nếu vì vậy lỡ slot → dời như 7.2 | 30 bài / 24h / Page | Giới hạn bài/ngày của creator (đọc từ `creator_info`) |

**Job lẻ (PB7, đã làm):** TikTok hẹn giờ chờ trong `publish.json` (`scheduled`); gateway đăng đúng giờ (`gateway/publish_tick.py`). Máy / gateway tắt lúc đó: trễ ≤ 1 giờ → đăng ngay khi bật lại; trễ hơn → **không đăng**, bài `failed` "lỡ giờ hẹn" + báo LINE, người dùng hẹn lại (đăng trễ hàng giờ không phải điều đã chọn). *Dời các tập còn lại* ở bảng trên chỉ áp cho series (PB8). Lần tải dở chỉ được tải tiếp đúng như lúc bắt đầu (cùng giờ hẹn hoặc cùng "đăng ngay").

### 7.4 Dữ liệu và luồng chạy
- `projects/_series/<sid>/publish.json`: `{"playlist": {"youtube": {"id", "url"}}, "slots": [{"n", "job", "at", "shifted_from"}]}`
  — chỉ lưu **lịch + danh sách phát**. Bài đăng thật của từng tập vẫn nằm ở `projects/<job>/publish.json` (mục 3.3, thêm
  trạng thái `scheduled` và trường `publish_at`) → không có hai nơi cùng ghi một sự thật.
- `gateway/series_publish.py`, gọi từ tick của runner (như `gateway/series_run.tick`):
  1. Series có `publish.auto` và đủ điều kiện `when` → tính / dời lịch → ghi `slots`.
  2. Mỗi tập tới lượt: kiểm tra trước khi đăng (mục 4, bỏ yêu cầu tick checklist trên UI — người đã cho phép khi bật tự đăng,
     checklist được đưa vào màn bật *Tự đăng*) → tạo tác vụ `publish` (YouTube / Facebook: tải lên kèm giờ hẹn; TikTok: chỉ
     khi tới giờ).
  3. Tập không đạt kiểm tra hoặc đăng lỗi (đã thử lại 3 lần, có giãn cách) → **dừng tự đăng của series** (không dừng sản
     xuất), các tập sau không đăng (giữ thứ tự), LINE báo lý do + nút *Thử lại* / *Bỏ qua tập này*.
- LINE: mỗi tập lên lịch xong → "Tập 2/5 · YouTube 22:00 · Facebook 22:00 · TikTok 22:00 (studio tự đăng)"; tới giờ phát →
  link; xong cả series → link danh sách phát.

**Đã làm (2026-11-25), bổ sung cho 7.4:**
- **Tải lên bị ngắt** (gateway khởi động lại, máy ngủ, tác vụ bị huỷ) → tick gửi lại tập đó, tối đa 2 lần
  (`gateway/series_publish.RESUME_TRIES`); tác vụ *tải tiếp* đúng lần cũ (`studio/series_publish._resume_cut`): YouTube /
  Facebook giữ giờ hẹn của lần đó nếu còn ≥ 15 phút, đã quá giờ thì bản dở bị đánh dấu lỗi (chưa có gì lên mạng) và tập
  được đăng lại cho giờ mới; TikTok đang gửi đúng giờ thì gửi tiếp ngay. Vẫn ngắt → dừng tự đăng + báo LINE. Job lẻ:
  bài TikTok bị ngắt lúc đang gửi đúng giờ được gửi lại tương tự (`gateway/publish_tick.py`).
- **Hết quota YouTube** khi lên lịch một tập → **không** dừng series: tập chờ tới 0h giờ Thái Bình Dương rồi tick tự gửi
  lại, các tập sau dời theo 7.2 (`series_publish.json` → `wait_quota`; khung Lịch đăng ghi ⏳).

### 7.5 Dừng, huỷ, sửa tập đã lên lịch
- **Dừng tự đăng** (trang Series, LINE `series S01 dừng đăng`): bài đã lên lịch chưa phát → hỏi *Giữ lịch* / *Huỷ lịch*.
  Huỷ lịch: YouTube bỏ `publishAt` (video ở lại riêng tư), Facebook chuyển về bản nháp, TikTok rút khỏi hàng đợi.
- **Huỷ series** → hỏi huỷ các lịch chưa phát (có xác nhận).
- **Sửa tập đã lên lịch nhưng chưa phát** (bản nháp v2 được phát hành): đề xuất *Thay bài đã lên lịch* = xoá bài cũ trên nền
  tảng + đăng v2 đúng giờ cũ, giữ vị trí trong danh sách phát. Có xoá ra ngoài → luôn hỏi xác nhận. Tập **đã phát** thì không
  tự làm gì, chỉ ghi "v1 đang trên mạng".

### 7.6 UI
- Trang *Series* → khung **Lịch đăng**: bảng tập × nền tảng (giờ · *chờ video* / *đã lên lịch* / *đã phát* / *lỗi* · link),
  link danh sách phát, nút *Dừng tự đăng* / *Huỷ lịch*, giờ bị dời có ghi giờ cũ.
- Bảng job của tập: bước *Đăng* hiện "Tự đăng theo series S01 · 22:00" thay cho form đăng tay.
- Component: `ui/js/components/series/PublishSchedule.js`; API `GET/PUT /api/series/{sid}/publish`,
  `POST /api/series/{sid}/publish/{pause|resume|cancel}` (có `guard`, test trong `tests/test_api.py`).

## 7b. Tự đăng chọn lúc tạo video ([ADR-0036](adr/0036-auto-publish-on-create.md), 2026-12-06)

- Form tạo video / hoạt hình: `POST /api/jobs` nhận `publish_auto: {platforms, privacy?, at?}` → `projects/<job>/publish_auto.json`
  (schema `publish_auto`, `enabled_by: human`, `source: app`). LINE / agent không bật được.
- Gateway (cùng nhịp PB7 / PB8, `services/orchestrator/auto_publish.py`): job chưa xong → chờ; xong mà bản cuối chưa được người
  duyệt → `awaiting_approval` + báo LINE 1 lần; người bấm **Duyệt & đăng** (`POST /api/jobs/{id}/publish-auto/approve`) → preflight
  (`confirmed=True`) → tác vụ `publish` với đúng tham số của hộp Đăng bài → `started`; preflight chặn → `blocked` + báo LINE.
- API: `GET` / `PUT` / `DELETE /api/jobs/{id}/publish-auto`, `POST …/approve` (409 khi job chưa xong). App: ô trong form tạo,
  khung *Tự đăng* ở trang video và trang *Xem + sửa* tập hoạt hình.
- Series: ô *Tự đăng các tập* ở form tạo gọi `PUT /api/series/{sid}/publish` (mục 7) ngay sau khi tạo — không đổi PB8.

## 8. Các bước làm

| # | Việc | Ai | Xong khi |
|---|---|---|---|
| PB0 | Tạo app: Google Cloud (bật YouTube Data API, OAuth *Desktop*, chuyển *In production*), Meta for Developers (app + Page, Development mode), TikTok for Developers (app + Content Posting API + Login Kit, sandbox). Điền `.env`. Hướng dẫn từng bước viết ở `docs/PUBLISH-SETUP.md` | **Người dùng** (agent viết hướng dẫn) | 3 app có client id/secret; quyết định mục 10 đã chốt |
| PB1 | Khung chung: `studio/publish/` (base, draft, preflight, record, tokens, http), `schemas/publish.schema.json`, CLI `publish.sh --dry-run`, test bằng MockTransport | Agent | `--dry-run` in đúng nội dung sẽ gửi cho cả 3; `make check` xanh |
| PB2 | YouTube: OAuth loopback, resumable upload + tiếp tục khi đứt, `containsSyntheticMedia`, `selfDeclaredMadeForKids=false` (kênh có cờ `made_for_kids` gửi `true` — ADR-0053 K5), lấy `processingDetails` | Agent → người dùng thử 1 video **riêng tư** | Video lên kênh đúng tiêu đề/mô tả, có nhãn AI; xác minh câu hỏi "project chưa xác minh có bị khoá riêng tư không" |
| PB3 | Facebook Page Reels: đăng nhập → Page token dài hạn, 3 pha upload, tiếp tục theo offset, đọc trạng thái xử lý | Agent → người dùng thử | 1 Reel lên Page; xác minh giới hạn thời lượng thật → sửa `platforms.max_s.reels` |
| PB4 | TikTok: OAuth qua ngrok (state dùng 1 lần; không PKCE — xem §5), đẩy vào hộp nháp (`inbox/video/init` chunk → `status/fetch`); chuẩn bị sẵn Direct Post (`creator_info`, `is_aigc`, đủ phần UX guideline) để bật sau audit | Agent → người dùng thử | 1 video vào hộp nháp TikTok, bấm đăng công khai được trong app (Q3) |
| PB5 | UI (hộp thoại PublishDialog, AccountsCard), API, tác vụ `publish`, lệnh LINE, `tests/test_api.py` + `tests/test_ui.py` | Agent | Đăng 3 nền tảng từ UI và từ LINE; job đăng dở resume được |
| PB6 | Nộp audit TikTok (cần: chính sách bảo mật + điều khoản có URL, video demo luồng đăng) | **Người dùng** (agent soạn nội dung) | TikTok đăng công khai được |
| PB7 | Hẹn giờ đăng cho job lẻ: YouTube `publishAt`, Facebook `SCHEDULED`, TikTok hàng đợi của runner (`state: scheduled`); dời / huỷ lịch | Agent | Test bằng đồng hồ giả: đăng đúng giờ, máy tắt lỡ giờ xử lý đúng 7.3 |
|  | ↳ Đã làm (2026-11-25): TikTok chờ trong `publish.json` (`scheduled`), `gateway/publish_tick.py` (30 giây/lần) chạy tác vụ `publish_due` đúng giờ; trễ > 1 giờ (máy tắt) → không đăng, báo LINE. Huỷ hẹn: YouTube bỏ `publishAt` (video ở lại riêng tư), Facebook xoá Reel hẹn giờ, TikTok rút khỏi hàng chờ. Đổi giờ: YouTube (`videos.update`), TikTok; Facebook phải huỷ rồi hẹn lại. UI: bộ chọn giờ (gõ tự do · lịch + giờ · mốc nhanh) | | |
| PB8 | Series tự đăng (mục 7): `settings.publish` + schema, tính / dời lịch, danh sách phát YouTube + link phần trước / sau, `gateway/series_publish.py`, khung *Lịch đăng*, LINE | Agent → người dùng chạy 1 series 3 tập thật | 3 tập lên lịch cách 3 giờ, đúng thứ tự, nằm trong 1 danh sách phát |
|  | ↳ Đã làm (2026-11-25): `studio/series_publish.py` (cài đặt, tính / dời lịch, đăng 1 tập, link phần trước / tiếp, dừng / tiếp tục / thử lại / bỏ qua / huỷ lịch) · `gateway/series_publish.py` (30 giây/lần: lên lịch tập kế tiếp, dừng khi tập lỗi) · tác vụ `series_publish` → `publish.sh series-post` · API `/api/series/<sid>/publish` · khung *Lịch đăng* trên trang Series. Khác §7: bật / cài đặt ở trang Series (không ở form Tạo series); TikTok lỡ giờ → dừng cả series (không dời riêng TikTok); tập lỗi → dừng, người chọn Thử lại / Bỏ qua | | |

Cập nhật tài liệu cùng lúc: README §1 + §5 (bỏ "làm sau" ở dòng publish), MAP.md, `docs/COMMANDS.md` (mục mới
`publish.sh`), `.env.example`, SPEC.md (thêm tiêu chí nghiệm thu mục 9), PLAN.md.

## 9. Tiêu chí nghiệm thu
1. Từ 1 job đã phát hành, đăng được lên cả 3 nền tảng bằng UI; mỗi bài có đúng caption đã chọn, link lưu trong `publish.json`
   hợp lệ theo schema.
2. Nhãn AI bật tự động trên YouTube và TikTok; Facebook có nhắc bật tay.
3. Không bao giờ đăng khi chưa có người bấm xác nhận (test: job tự duyệt chạy hết pipeline → không có request nào ra ngoài).
4. Ngắt giữa lúc tải lên rồi chạy lại → tiếp tục, không tạo bài trùng.
5. Không token nào xuất hiện trong log, API, LINE, `publish.json` (test grep log sau khi chạy test).
6. `make check` xanh trên macOS và WSL2 (không gọi mạng thật trong test).
7. Series 5 tập giả lập, bật tự đăng: YouTube nhận 5 video `private` + `publishAt` cách nhau đúng 3 giờ theo thứ tự, cùng
   1 danh sách phát đúng vị trí 1–5, mô tả có link phần trước / sau; Facebook 5 bài `SCHEDULED` cùng giờ; TikTok được runner
   đăng đúng giờ (đồng hồ giả).
8. Tập 3 sẵn sàng trễ → tập 3–5 dời, vẫn đúng thứ tự và cách 3 giờ. Tập 3 lỗi → tập 4–5 không đăng, LINE báo.
9. Series không bật tự đăng, hoặc `enabled_by` không phải người → không có request nào ra ngoài.

## 10. Đã chốt (2026-11-24)
| # | Câu hỏi | Chốt |
|---|---|---|
| Q1 | 3 nền tảng, có Facebook Page chưa | TikTok · Facebook Reels (**Page, đã có**) · YouTube Shorts |
| Q2 | Lưu token OAuth ở đâu | **`.env`** (mục 5) — không tạo file token riêng, quy tắc 5 giữ nguyên |
| Q3 | TikTok trong lúc chờ audit | **Hộp nháp** (`video.upload`, `/v2/post/publish/inbox/video/init/`): người dùng bấm đăng trong app, công khai được ngay (xác minh ở PB0 là luồng này không bị giới hạn audit). Nhãn AI bật trong app (checklist nhắc). Direct Post (`video.publish`, `is_aigc`) bật sau khi audit xong (PB6) |
| Q4 | Quyền xem mặc định YouTube của job lẻ | Riêng tư trong 2 tuần đầu (`publish.privacy.youtube: private`), sau đó đổi config |
| Q5 | Lịch đăng | Có: hẹn giờ job lẻ (PB7) + series tự đăng cách nhau 3 giờ, YouTube có danh sách phát (PB8) |
| Q6 | Lúc bắt đầu lên lịch series | `all_done`: chờ cả series xong rồi lên lịch một lượt (`rolling` vẫn chọn được trong form) |
| Q7 | Ban đêm | **Giữ đều 3 giờ cả đêm** (tập 3 lúc 01:00) — không có khung giờ nghỉ |
| Q8 | Giờ giữa các nền tảng | Cùng giờ với YouTube |
| Q9 | Quyền xem khi series tự đăng | Công khai đúng giờ hẹn (ghi đè Q4 cho series) |
