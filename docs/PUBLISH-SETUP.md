# Hướng dẫn tạo app đăng bài: YouTube · Facebook · TikTok (PB0)

Bước **PB0** của [PUBLISH-PLAN.md](PUBLISH-PLAN.md). Anh/chị làm trên trình duyệt, không cần cài gì, không chạy lệnh nào.

> Xem trên web UI: **Hệ thống → Hướng dẫn tạo app đăng bài** (`http://127.0.0.1:8080/ui/#/publish-setup`) — cùng nội dung file này, kèm trạng thái máy (thiếu mã app nào, đã kết nối chưa), các giá trị cần dán có nút Chép, và nút tải `site.zip` / icon.

## Vì sao phải "tạo app"

Cả 3 nền tảng chỉ nhận video qua API từ một chương trình **đã đăng ký**. "Tạo app" là đăng ký studio với từng nền tảng
để nhận 2 mã: *client id* và *client secret*. Sau đó (bước PB2–PB4) anh/chị đăng nhập 1 lần, studio nhận token và tự đăng.

- App chỉ của anh/chị, không công khai, không ai khác dùng được. Cả 3 đều **miễn phí**.
- Mã nhận được là **bí mật**: chỉ dán vào file `.env`, không dán vào chat, LINE, commit, ảnh chụp màn hình gửi người khác.

| Nền tảng | Làm ở đâu | Mất bao lâu | Điền vào `.env` | Cần chờ duyệt? |
|---|---|---|---|---|
| YouTube | Google Cloud Console | ~10 phút (+ ~10 phút mục 0) | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` | Không |
| Facebook Page | Meta for Developers | ~15 phút | `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET`, `FACEBOOK_PAGE_ID` | Không (app ở chế độ Development, anh/chị là admin) |
| TikTok | TikTok for Developers | ~20 phút + thời gian duyệt | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` | **Có** — thử trong sandbox trước, đăng thật cần qua *App review* (mục 3.3) |

**Cần có sẵn:**
1. Tài khoản Google đang quản lý kênh YouTube.
2. Tài khoản Facebook là **admin** của Page.
3. Tài khoản TikTok.
4. Địa chỉ public (VS Code → Ports, cổng 8081 Public, dán ở UI → Trạng thái — đã có từ lúc cài LINE): TikTok bắt địa chỉ HTTPS.

Ba biến `YOUTUBE_REFRESH_TOKEN`, `FACEBOOK_PAGE_TOKEN`, `TIKTOK_REFRESH_TOKEN` **để trống**. Studio tự ghi khi anh/chị bấm
*Kết nối* (mục 4).

---

## 0. Trang chủ + chính sách bảo mật (làm trước, dùng chung cho Google và TikTok)

Google cần 2 địa chỉ công khai mới cho chuyển app sang *In production*: **trang chủ** và **chính sách bảo mật**. TikTok
cần thêm **điều khoản sử dụng** khi gửi duyệt. Studio chạy trên máy nên không có website, vì vậy ta đăng 3 trang tĩnh
miễn phí bằng **GitHub Pages**. Nội dung đã soạn sẵn ở thư mục [site/](../site/) của dự án:
- `index.html`: trang chủ;
- `privacy.html`: chính sách bảo mật, có đoạn *Limited Use* mà Google yêu cầu;
- `terms.html`: điều khoản sử dụng;
- `data-deletion.html`: hướng dẫn xoá dữ liệu (Facebook bắt buộc);
- `app-icon-1024.png`: icon app 1024×1024 cho Facebook và TikTok. Không cần tải lên repo, nhưng có tải cũng không sao;
- `style.css`: định dạng chung.

Mỗi trang viết bằng tiếng Anh cho người duyệt của nền tảng, kèm bản tiếng Việt ở cuối.

1. **Email liên hệ** đã điền sẵn trong 3 file `.html` (email của chủ studio, hiện **công khai** trên trang). Muốn đổi thì
   sửa tất cả các chỗ `mailto:` trong 3 file.
2. **Tạo repo:** https://github.com → **New repository**.
   - Tên `ai-film-studio-site`, chọn **Public** (GitHub Pages miễn phí cần repo public; 3 trang này không có gì bí mật).
   - Bấm **Create repository**.
3. **Tải file lên:** trong repo mới → **uploading an existing file** → kéo **5 file** bên trong `site/` vào (kéo các file,
   **không** kéo cả thư mục `site/`) → **Commit changes**. Trang đầu repo phải thấy `index.html`, `privacy.html`, `terms.html`,
   `data-deletion.html`, `style.css` nằm ngay ở gốc. Nằm trong thư mục con `site/` thì mọi link ở bước 5 bị 404.
4. **Bật Pages:** **Settings → Pages** → *Source*: **Deploy from a branch** → branch `main`, thư mục `/ (root)` → **Save**.
   Chờ 1–2 phút tới khi đầu trang hiện *"Your site is live at https://manhph81.github.io/ai-film-studio-site/"*.
5. **Kiểm tra:** mở được cả 4 địa chỉ dưới đây (tài khoản GitHub `manhph81`) là xong. Đây là các địa chỉ dùng ở bước 1.4, 2.5 và 3.1.

   | Trang | Địa chỉ |
   |---|---|
   | Trang chủ | `https://manhph81.github.io/ai-film-studio-site/` |
   | Chính sách bảo mật | `https://manhph81.github.io/ai-film-studio-site/privacy.html` |
   | Điều khoản | `https://manhph81.github.io/ai-film-studio-site/terms.html` |
   | Hướng dẫn xoá dữ liệu | `https://manhph81.github.io/ai-film-studio-site/data-deletion.html` |

   > Dùng địa chỉ **`github.io`** (trang web), **không** dùng `github.com/manhph81/ai-film-studio-site/…`. Đó là trang của
   > repo: đường dẫn `…/privacy.html` bị 404, còn `…/blob/main/privacy.html` chỉ hiện mã HTML, Google và TikTok không nhận.

## 1. YouTube — Google Cloud Console

1. **Tạo project**
   - Mở https://console.cloud.google.com, đăng nhập bằng tài khoản Google của kênh.
   - Bấm ô chọn project ở thanh trên cùng → **New project** → tên `ai-film-studio` → **Create**.
   - Chọn project vừa tạo.
2. **Bật API:** menu ☰ → **APIs & Services → Library** → tìm **YouTube Data API v3** → **Enable**.
3. **Màn đồng ý (consent screen):** menu ☰ → **Google Auth Platform** (tên cũ *OAuth consent screen*) → **Get started**.
   - App name: `AI Film Studio`. User support email: email của anh/chị.
   - Audience: **External**.
   - Contact information: email của anh/chị → đồng ý chính sách → **Create**.
4. **Branding** (bắt buộc trước khi Publish ở bước 7): mục **Branding**, điền các ô sau rồi bấm **Save**.
   - *App name*: `AI Film Studio`. *User support email*: email của anh/chị.
   - *App logo*: **để trống**, kể cả khi đã có `site/app-icon-1024.png`. Tải logo lên thì Google bắt xác minh app trước khi dùng.
   - *App domain*, dùng 3 địa chỉ ở mục 0 — gõ **đủ cả `https://`**, không chép kèm dấu `` ` `` hay khoảng trắng:
     - *Application home page*: `https://manhph81.github.io/ai-film-studio-site/`
     - *Application privacy policy link*: `https://manhph81.github.io/ai-film-studio-site/privacy.html`
     - *Application terms of service link*: `https://manhph81.github.io/ai-film-studio-site/terms.html`
   - *Authorized domains* → **Add domain** → `manhph81.github.io` (không có `https://`, không có `/ai-film-studio-site`).
   - *Developer contact information*: email của anh/chị.
5. **Quyền:** mục **Data access** → **Add or remove scopes** → dán `https://www.googleapis.com/auth/youtube` → **Update** →
   **Save**. Quyền này đủ để tải video lên, hẹn giờ, tạo danh sách phát và sửa mô tả.
6. **Tạo client:** mục **Clients** → **Create client**.
   - Application type: **Desktop app**, Name: `studio` → **Create**.
   - Hộp thoại hiện **Client ID** và **Client secret** → chép vào `.env` (mục 4). Có thể bấm *Download JSON* để giữ bản
     dự phòng, nhưng **đừng** để file đó trong thư mục dự án.
7. **Chuyển sang In production:** mục **Audience** → *Publishing status* → **Publish app** → **Confirm**.
   > Rất quan trọng. Để *Testing* thì cứ **7 ngày** token hết hạn, phải đăng nhập lại.
   > Google sẽ ghi app *chưa được xác minh* hoặc *Needs verification*. Với app chỉ mình anh/chị dùng thì không sao (app chưa
   > xác minh dùng được tối đa 100 tài khoản). **Không** bấm *Prepare for verification* / gửi xác minh.
   > Báo lỗi *"Valid app name, support email, homepage url, and privacy policy url are required…"* là do chưa làm bước 4.

**Xong khi:** project có *YouTube Data API v3 · Enabled*, Audience ghi **In production**, `.env` có 2 biến YouTube.

**Lúc đăng nhập (bước Kết nối):**
- Google hiện *"Google hasn't verified this app"* → bấm **Advanced** → **Go to AI Film Studio (unsafe)** → **Continue**.
- Tài khoản có nhiều kênh → chọn đúng kênh muốn đăng.

---

## 2. Facebook Page — Meta for Developers

Meta đổi giao diện khá thường xuyên. Tên mục dưới đây theo giao diện **tiếng Việt** (2026-11), tên tiếng Anh để trong
ngoặc. Menu bên trái của app trông như sau:

```text
[AI Film Studio ▾]
  Bảng điều khiển                 (Dashboard)
  Hành động cần thực hiện         (Required actions)
  Trường hợp sử dụng              (Use cases)            ← bước 3
  Đăng nhập bằng Facebook ▾       (Facebook Login)       ← bước 4
  Xét duyệt ▾                     (Review)               ← KHÔNG dùng
  Đăng            [Chưa đăng]     (Publish)              ← KHÔNG bấm, giữ "Chưa đăng"
  Cài đặt ứng dụng ▾              (App settings)
     Thông tin cơ bản             (Basic)                ← bước 5
     Nâng cao                     (Advanced)             ← không cần sửa gì
  Vai trò trong ứng dụng ▾        (App roles)
  Hộp thư thông báo               (Alerts inbox)
```

1. **Tài khoản nhà phát triển**
   - Mở https://developers.facebook.com, đăng nhập bằng tài khoản Facebook là admin của Page.
   - Lần đầu: **Bắt đầu** (*Get started*) → xác minh số điện thoại / email theo hướng dẫn.
2. **Tạo app:** **Ứng dụng của tôi** (*My Apps*) → **Tạo ứng dụng** (*Create app*).
   - Tên ứng dụng `AI Film Studio`, email liên hệ.
   - Trường hợp sử dụng: chọn **Quản lý mọi thứ trên Trang** (*Manage everything on your Page*).
   - Danh mục doanh nghiệp (*Business portfolio*): chọn **chưa kết nối** (*I don't want to connect a business portfolio
     yet*) → **Tiếp** → **Tạo ứng dụng**.
   - App mới có trạng thái **Chưa đăng** (mục *Đăng* ở menu trái). Trạng thái này chính là *Development mode*: anh/chị là
     admin của app nên dùng được mọi quyền với Page của mình, **không cần** Xét duyệt.
3. **Quyền của trường hợp sử dụng:**
   - Menu trái → **Trường hợp sử dụng** → dòng *Quản lý mọi thứ trên Trang* → **Tùy chỉnh** (*Customize*).
   - Mục **Quyền và tính năng** (*Permissions and features*), bấm **Thêm** (*Add*) cho 3 quyền:
     `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`.
   - Quyền nào đã ghi *Sẵn sàng thử nghiệm* (*Ready for testing*) là được.
4. **Địa chỉ chuyển hướng (redirect):**
   - Menu trái → **Đăng nhập bằng Facebook** → **Cài đặt** (*Settings*). Một số app thấy mục này ngay trong trang Tùy chỉnh
     của bước 3.
   - Ô **URI chuyển hướng OAuth hợp lệ** (*Valid OAuth Redirect URIs*) dán:
     `http://localhost:8080/api/publish/oauth/facebook/callback` → **Lưu thay đổi**.
   - Các công tắc cùng trang. Studio tự dựng luồng đăng nhập qua trình duyệt, **không** dùng JavaScript SDK:

     | Công tắc | Đặt |
     |---|---|
     | Đăng nhập OAuth ứng dụng khách (*Client OAuth login*) | **Có** |
     | Đăng nhập OAuth trên web (*Web OAuth login*) | **Có** |
     | Bắt buộc HTTPS (*Enforce HTTPS*) | **Có** (`localhost` vẫn được khi app chưa đăng) |
     | Dùng chế độ nghiêm ngặt cho URI chuyển hướng (*Use strict mode for redirect URIs*) | **Có** |
     | Đăng nhập OAuth nhúng trình duyệt (*Embedded browser OAuth login*) | Không |
     | Đăng nhập từ thiết bị (*Login from devices*) | Không |
     | Đăng nhập bằng JavaScript SDK (*Login with the JavaScript SDK*) | **Không**, ô *Miền được phép cho JavaScript SDK* để trống |
   - Meta chỉ cho `localhost` (không cho `127.0.0.1`), và chỉ khi app *Chưa đăng*. Ô này báo lỗi HTTPS thì cứ để trống: khi
     app chưa đăng, `localhost` được tự cho phép.
5. **Thông tin cơ bản:** menu trái → **Cài đặt ứng dụng → Thông tin cơ bản** (*Basic*). **Không phải** trang *Nâng cao*.
   - Chép **ID ứng dụng** (*App ID*) → `FACEBOOK_APP_ID`.
   - **Khóa bí mật của ứng dụng** (*App secret*) → bấm **Hiển thị** (nhập lại mật khẩu) → chép vào `FACEBOOK_APP_SECRET`.
   - Điền các ô sau (Meta bắt buộc, kể cả khi app chưa đăng), gõ đủ `https://`:

     | Ô | Giá trị |
     |---|---|
     | URL chính sách quyền riêng tư (*Privacy Policy URL*) | `https://manhph81.github.io/ai-film-studio-site/privacy.html` |
     | URL điều khoản dịch vụ (*Terms of Service URL*) | `https://manhph81.github.io/ai-film-studio-site/terms.html` |
     | Xóa dữ liệu người dùng (*User data deletion*) | chọn **URL hướng dẫn xóa dữ liệu** (*Data deletion instructions URL*) → `https://manhph81.github.io/ai-film-studio-site/data-deletion.html` |
     | Biểu tượng ứng dụng 1024 × 1024 (*App icon*) | tải lên [site/app-icon-1024.png](../site/app-icon-1024.png) |
     | Hạng mục (*Category*) | chọn gần nhất, ví dụ *Doanh nghiệp và Trang* |

   - Kéo xuống cuối → **Lưu thay đổi** (*Save changes*).
6. **Lấy Page ID:**
   - Mở Page trên Facebook → **Giới thiệu** (*About*) → **Tính minh bạch của Trang** (*Page transparency*) → dãy số *ID Trang*.
   - Hoặc: Meta Business Suite → **Cài đặt** → **Tài sản doanh nghiệp** → chọn Page.
   - Điền vào `FACEBOOK_PAGE_ID`.

**Xong khi:**
- mục *Đăng* vẫn ghi **Chưa đăng**;
- trường hợp sử dụng Page có đủ 3 quyền trên;
- có URI chuyển hướng;
- trang *Thông tin cơ bản* lưu được, không báo thiếu ô nào;
- `.env` có 3 biến Facebook.

**Lưu ý**
- **Đừng bấm "Đăng"** (*Publish*, trước gọi là chuyển sang *Live*): app đã đăng thì Meta bắt Xét duyệt cho mọi quyền của Page.
- Trang **Nâng cao** không cần sửa gì. Ô **Mã ứng dụng** ở đó là *client token*, dùng cho app điện thoại; studio không dùng.
  Đừng chụp màn hình trang *Thông tin cơ bản* lúc đang hiện **Khóa bí mật** gửi cho ai. Lỡ gửi rồi thì bấm **Đặt lại**
  (*Reset*) để đổi khóa, và cập nhật `.env`.
- Studio đổi token đăng nhập thành **Page token dài hạn**, nên không cần đăng nhập lại định kỳ. Đổi mật khẩu Facebook hoặc
  gỡ quyền app thì token mất hiệu lực → bấm *Kết nối* lại.
- API chỉ đăng lên **Page**, không đăng lên trang cá nhân. Nhãn AI của Reels bật tay trong Meta Business Suite (checklist
  sẽ nhắc).

---

## 3. TikTok — TikTok for Developers

TikTok có 3 mức. Phần này làm mức 1; mức 2 làm sau khi studio đẩy thử được video trong sandbox.

| Mức | Được làm gì | Khi nào |
|---|---|---|
| 1. Sandbox | Thử kết nối + tải video với tài khoản của anh/chị (≤ 10 tài khoản thử). Không đăng công khai được | Bây giờ (PB0) → thử ở PB4 |
| 2. App review → Production | Đẩy video vào **hộp nháp** TikTok, anh/chị bấm đăng công khai trong app (đã chốt Q3) | Sau PB4 |
| 3. Audit Direct Post | Studio đăng thẳng công khai + tự bật nhãn AI (`is_aigc`), series tự đăng TikTok thật sự tự động | PB6 |

### 3.1 Tạo app
1. Mở https://developers.tiktok.com → **Log in** bằng tài khoản TikTok. Lần đầu: đồng ý điều khoản nhà phát triển.
2. Góc trên phải → **Manage apps** (hoặc *Developer portal → Apps*) → **Connect an app** / **Create app**. Chọn
   **Individual** nếu được hỏi tạo cho cá nhân hay tổ chức.
3. Thông tin app:
   - Tên `AI Film Studio`.
   - Icon: [site/app-icon-1024.png](../site/app-icon-1024.png) (PNG 1024×1024, dùng chung với Facebook).
   - Category, mô tả ngắn: "Đăng video ngắn do studio của tôi sản xuất lên tài khoản TikTok của tôi".
   - **Terms of Service URL**: `https://manhph81.github.io/ai-film-studio-site/terms.html` · **Privacy Policy URL**: `https://manhph81.github.io/ai-film-studio-site/privacy.html`.
4. **Platforms:** chọn **Web**, *Website URL* = trang chủ ở mục 0 (`https://manhph81.github.io/ai-film-studio-site/`).
   **Xác minh URL** (*Verify URL properties*). TikTok báo *"This URL is not verified"* tới khi anh/chị chứng minh mình sở
   hữu địa chỉ đó. GitHub Pages không sửa được DNS, nên dùng cách **URL prefix** (tải file chữ ký lên):
   1. Bấm **Verify URL properties** → chọn **URL prefix** (không chọn *Domain*).
   2. Nhập đúng `https://manhph81.github.io/ai-film-studio-site/`: có `https://`, có `/` ở cuối. Một prefix này phủ cả trang chủ, `terms.html` và `privacy.html`, vì
      TikTok so khớp theo chuỗi đầu.
   3. Bấm **Download** file chữ ký (dạng `tiktok…txt`). **Không đổi tên, không sửa nội dung.**
   4. Tải file đó lên **gốc** repo `ai-film-studio-site` (cùng chỗ với `index.html`) → **Commit changes**. Chờ khoảng 1 phút
      rồi mở `https://manhph81.github.io/ai-film-studio-site/<tên-file>.txt`: phải hiện đúng một dòng chữ ký.
   5. Quay lại TikTok → **Verify**. Thành công → các ô URL hết báo lỗi.
   - Có thể chép file chữ ký vào thư mục `site/` của dự án để giữ bản sao. File này không phải bí mật.
   - Redirect URI ở bước 5 (địa chỉ public VS Code) mà cũng bị đòi xác minh thì báo agent: gateway sẽ phục vụ file chữ ký
     trên cổng public (thêm ở PB4). Giữ cổng 8081 Public lúc bấm *Verify*.
5. **Add products:**
   - **Login Kit**: ô **Redirect URI** (Web) dán `<địa chỉ public>/publish/oauth/tiktok/callback` (vd `https://xxxx-8081.asse.devtunnels.ms/publish/oauth/tiktok/callback`).
   - **Content Posting API**: để **tắt** *Direct Post* (bật ở mức 3).
6. **Scopes:** kiểm có `user.info.basic` và `video.upload`. Chưa xin `video.publish`.
7. **Save** (chưa bấm *Submit for review*).

### 3.2 Sandbox
1. Trong app → nút chuyển **Production / Sandbox** ở đầu trang → **Sandbox** → **Create sandbox** → tên `studio-test`.
2. Sandbox có cấu hình riêng → kiểm lại Login Kit (Redirect URI) và Content Posting API đã có trong sandbox, thiếu thì thêm
   như 3.1.
3. **Sandbox settings → Target users** → **Add account** → đăng nhập tài khoản TikTok sẽ đăng video → đồng ý.
4. Sandbox **cũng bắt xác minh URL** như bước 3.1.4. Dùng lại đúng file chữ ký đã tải lên GitHub Pages nếu TikTok cho
   dùng chung. Nếu sandbox đưa file chữ ký khác thì tải thêm file đó lên gốc repo (2 file cùng nằm được), rồi bấm
   **Verify**.
5. Lấy mã: trang **App details / Credentials** của **sandbox** → chép **Client key** và **Client secret** vào `.env`.
   > Sandbox và Production có **cặp mã khác nhau**. Lên Production (3.3) thì thay 2 giá trị này bằng mã Production.

**Xong khi:** có sandbox, tài khoản của anh/chị nằm trong *Target users*, `.env` có 2 biến TikTok (mã sandbox).

### 3.3 Lên Production (làm sau PB4, agent chuẩn bị cùng)
TikTok yêu cầu:
- 2 trang công khai **Privacy Policy** và **Terms of Service**: đã có từ mục 0.
- **Video demo** quay màn hình: kết nối tài khoản → chọn video → đẩy vào hộp nháp → mở app TikTok thấy video.
- Mô tả cách dùng từng scope.

Gửi: chuyển về **Production** → điền đủ → **Submit for review**. Thời gian duyệt do TikTok quyết định (thường vài ngày tới
vài tuần). Bị từ chối thì gửi lại lý do cho agent.

---

## 4. Kết nối tài khoản — màn *Trạng thái & cấu hình*

**Trước khi kết nối:** dán 7 mã app vừa lấy ở mục 1–3 vào `.env` ở thư mục dự án (tên biến đã có sẵn trong
`.env.example`), mỗi dòng `TÊN=giá_trị`, không ngoặc kép, không khoảng trắng quanh `=`:

```bash
YOUTUBE_CLIENT_ID=
YOUTUBE_CLIENT_SECRET=
FACEBOOK_APP_ID=
FACEBOOK_APP_SECRET=
FACEBOOK_PAGE_ID=
TIKTOK_CLIENT_KEY=
TIKTOK_CLIENT_SECRET=
```

Rồi đặt quyền chỉ mình đọc được và khởi động lại studio (macOS và WSL2 như nhau):

```bash
chmod 600 .env && ./run.sh
```

**Kết nối** (làm 1 lần cho mỗi nền tảng):
1. Mở web UI `http://127.0.0.1:8080/ui/` → menu **Trạng thái & cấu hình** → thẻ **Tài khoản đăng bài**. Nền tảng nào còn
   thiếu mã app thì thẻ ghi rõ tên biến còn thiếu, nút *Kết nối* chưa bấm được.
2. Bấm **Kết nối** ở từng nền tảng → trang đăng nhập mở ở tab mới:
   - **YouTube:** đăng nhập Google của kênh → *Cho phép*. Gặp *"Google hasn't verified this app"* → **Advanced** →
     **Go to AI Film Studio (unsafe)** → **Continue**. Tài khoản có nhiều kênh thì chọn đúng kênh.
   - **Facebook:** đăng nhập tài khoản là admin Page → tick **đúng Page** (`FACEBOOK_PAGE_ID`) → tiếp tục.
   - **TikTok:** cần `./run.sh` đang chạy và cổng 8081 đang Public (TikTok quay về `<địa chỉ public>`). App còn ở sandbox thì
     tài khoản phải nằm trong *Target users* (mục 3.2).
3. Đăng nhập xong, tab báo **"✓ Đã kết nối"** → đóng tab. Thẻ trên màn *Trạng thái & cấu hình* tự hiện tên kênh / Page /
   tài khoản. Lỗi thì thẻ ghi lý do ngay dưới tên nền tảng.
4. Studio tự ghi token vào `.env` (`YOUTUBE_REFRESH_TOKEN`, `FACEBOOK_PAGE_TOKEN`, `TIKTOK_REFRESH_TOKEN`) — không sửa tay
   3 dòng này. **Kết nối lại** khi token hết hiệu lực (đổi mật khẩu, gỡ quyền app…); **Ngắt** để xoá token khỏi máy.

Khung **Máy này** ở đầu trang hướng dẫn (*Hướng dẫn tạo app đăng bài*) cho biết nền tảng nào còn thiếu mã app / chưa kết
nối. Kết nối xong cả 3 thì đăng bài bằng nút **Đăng** trên thẻ video.

## 4b. Dùng trên cả macOS và WSL2

**Tạo app 1 lần, dùng chung cho mọi máy.** Không tạo app riêng cho từng máy.
- **Google, "Desktop app":** là loại client cho chương trình chạy trên máy người dùng, đăng nhập bằng địa chỉ
  `http://127.0.0.1`. Không có nghĩa là "chỉ Windows": cùng một Client ID / secret chạy được trên macOS, WSL2, Linux.
- **Facebook:** địa chỉ `localhost` giống nhau trên mọi máy → không phải thêm gì.
- **WSL2:** trình duyệt mở trên Windows vẫn quay về được `127.0.0.1` / `localhost` của WSL2, vì WSL2 mặc định chuyển cổng
  localhost từ Windows vào. Nếu đăng nhập xong mà trình duyệt báo *không kết nối được*, kiểm tra file
  `%UserProfile%\.wslconfig` không có dòng `localhostForwarding=false`.
- **TikTok:** địa chỉ quay về là địa chỉ public VS Code của máy đó. Địa chỉ **đổi** (VS Code tạo lại forward) hoặc dùng 2 máy
  → thêm Redirect URI mới ở Login Kit (TikTok cho khai nhiều) trước khi bấm *Kết nối TikTok*. Token đã kết nối vẫn dùng được khi địa chỉ đổi.

**Cách làm:**
1. Chép 7 mã app (`*_CLIENT_ID`, `*_SECRET`, `FACEBOOK_APP_ID`, `FACEBOOK_PAGE_ID`, `TIKTOK_CLIENT_KEY`…) vào `.env` của
   từng máy. Chép bằng tay hoặc qua trình quản lý mật khẩu, không gửi qua chat / LINE.
2. **Chỉ 1 máy là "máy đăng bài"**: bấm *Kết nối* (token ghi vào `.env`) **trên đúng 1 máy**. Máy kia để trống 3 biến
   `*_TOKEN`, nên không đăng được. Lý do:
   - Lịch sử đăng (`projects/<job>/publish.json`) nằm riêng trên từng máy. Hai máy cùng kết nối thì series tự đăng có thể
     đăng **trùng** mỗi tập 2 lần.
   - Quota YouTube tính chung cho cả project, không chia theo máy.
3. Muốn đổi máy đăng bài: trên máy cũ bấm *Ngắt kết nối*, rồi trên máy mới bấm *Kết nối*.

## 5. Điểm còn phải xác minh bằng lần thử thật

Tài liệu của các nền tảng không thống nhất ở mấy điểm này. Kết quả thử ghi vào mục 2 của [PUBLISH-PLAN.md](PUBLISH-PLAN.md).
1. ~~YouTube: project **chưa xác minh** có còn bị khoá video ở chế độ riêng tư không?~~ **Đã xác minh 2026-11-25: không bị khoá** — series S08 tập 1 (hẹn `publishAt` 14:00) tự công khai đúng giờ.
2. YouTube: 1 lần tải tốn bao nhiêu quota (≈ 1.600 hay ≈ 100)? Xem ở Google Cloud → *APIs & Services → YouTube Data API v3
   → Quotas*.
3. Facebook: Reels qua API dài tối đa bao nhiêu giây (60 hay 90)? Hẹn giờ được xa tối đa bao lâu (29 hay 30 ngày)?
4. Facebook: Page token có thật sự không hết hạn? Kiểm ở https://developers.facebook.com/tools/debug/accesstoken (dán token
   do anh/chị tự mở xem trên máy, **không** gửi cho ai).
5. TikTok: sandbox có cho đẩy vào hộp nháp không? App review có đủ để hộp nháp đăng công khai được, hay phải audit?
