# ADR-0053: Hoạt hình 2D cho trẻ em — ảnh / video minh hoạ, bản đồ, nhân vật nhỏ, chuyển cảnh mượt, 4 loại nội dung

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người yêu cầu: chủ dự án (chat, 2026-12-09: "cần bổ sung thêm nếu chủ đề là giải mã cần có hình ảnh or video minh họa như ảnh đính kèm … kích cỡ các nhân vật nên nhỏ lại … nếu trong nội dung có nhắc đến vị trí địa lý thì background sẽ là map … chuyển cảnh cần có hiệu ứng chuyển cảnh mượt hơn … Các chủ đề cần được hỗ trợ gồm có chủ đề kể chuyện, dạy học … dạy đạo đức, lối sống") · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận** — chủ dự án duyệt trong chat, 2026-12-09 ("Duyệt ADR-0053"; 4 câu hỏi mở "theo recommend", câu 3 "theo cờ của kênh" — xem *Đã chốt* cuối file)
> Liên quan: [ADR-0032](0032-animation-2d.md) (hoạt hình 2D), [ADR-0043](0043-video-type-on-create.md) (ô Loại video; hoạt hình chỉ có Kiến thức), docs/ANIMATION-PLAN.md (A9 "ẢNH THẬT" — chốt 2026-12-03 là đạo cụ tuỳ chọn, mặc định tắt: ADR này thay quyết định đó), SPEC nhật ký 2026-12-09

## Bối cảnh

Hiện trạng đo trên code và job thật (2026-12-09):

| Yêu cầu | Hiện có | Thiếu |
|---|---|---|
| Ảnh / video minh hoạ khi giải mã | `puppet.py` đã vẽ được thẻ **ẢNH THẬT** (băng keo, chú thích, nguồn) và schema `animation.cards` có sẵn | Không có công cụ **lấy** ảnh: skill `animation_plan.md` ghi "Chưa có ảnh thì không thêm thẻ". Job 0049, 0050, 0051 (chim trĩ) có **0 thẻ** nên bé không biết chim trĩ trông thế nào. Không có thẻ video, không có thẻ chữ / sơ đồ ("Nước mưa + đá vôi → tan dần") |
| Nhân vật nhỏ hơn | `height_ratio: 0.36` (36 % chiều cao khung) ở mọi `puppet.json` | Ảnh mẫu: nhân vật khoảng **24 %** chiều cao, chừa nửa trên cho thẻ minh hoạ |
| Bản đồ khi nói tới địa danh | 5 phông vẽ sẵn (phòng, hang, thư viện, công viên, đồng tuyết) và nhãn chữ địa điểm | Không có phông bản đồ, ghim, đường đi |
| Chuyển cảnh mượt | Mỗi cảnh hiện / ẩn bằng `display` nên cắt cứng. 0049–0051 chỉ có **1 cảnh** (phông không đổi suốt video) | Hiệu ứng chuyển cảnh; nhiều cảnh hơn theo nội dung |
| Kể chuyện, dạy học, đạo đức / an toàn | Chỉ có Giải mã kiến thức có nguồn: series hoạt hình từ chối `mode != facts`, ADR-0043 trả 400 khi hoạt hình đi cùng `mode` | 3 loại nội dung mới, mỗi loại có quy tắc riêng |
| (phát hiện thêm) Đăng video cho trẻ | `services/publish/youtube.py` luôn gửi `selfDeclaredMadeForKids: false` | Video làm cho trẻ em phải khai "dành cho trẻ em" trên YouTube (luật COPPA, chính sách YouTube): kênh bị phạt nếu khai sai |

## Quyết định

Làm theo 6 bước, bước nào xong cũng dùng được ngay; K1 và K2 giải quyết đúng chỗ đau của 0049–0051.

### K1 — Nhân vật nhỏ hơn, chuyển cảnh mượt (chỉ sửa bộ dựng)
- `height_ratio` mặc định **0.36 → 0.24**. Nhân vật đứng ở 1/3 dưới khung, nửa trên dành cho thẻ minh hoạ / bản đồ, giống ảnh mẫu. Hàng nhóm (`GROUP_ROWS`) và chỗ đặt phụ đề tính lại theo cỡ mới. `characters[].scale` vẫn chỉnh được từng cảnh.
- **Chuyển cảnh:** `animation.scenes[].transition` = `fade` (mặc định) · `slide` · `zoom` · `wipe` · `cut`, mặc định dài 0,5 s. Hai cảnh chồng lên nhau trong lúc chuyển (GSAP trên timeline sẵn có), giọng đọc không bị dời. Thẻ, nhãn, phụ đề hiện và ẩn bằng mờ dần / trượt, không bật tắt đột ngột.
- Skill `animation_plan.md`: video 60 s nên có **3–5 cảnh** (đổi phông hoặc đổi thẻ minh hoạ theo ý), không để cả video 1 cảnh như 0049–0051.
- Job cũ giữ cỡ cũ cho tới khi dựng lại (bước đổi → các bước sau "chưa làm", như mọi sửa khác).

### K2 — Thẻ minh hoạ: ảnh thật, video ngắn, thẻ chữ
- **Công cụ mới** `services/media/commons.py`: tìm và tải ảnh / video từ **Wikimedia Commons** (API công khai, không cần key).
  - Chỉ nhận giấy phép **CC0, Public Domain, CC BY, CC BY-SA**; từ chối NC / ND / không rõ.
  - Ghi `credit` (tác giả · giấy phép · "Wikimedia Commons"), `source_url`, `license` vào thẻ.
  - Lưu file trong thư mục job (`media/`), qua `ArtifactStore`.
  - Video (đợt sau, K2b): đoạn ≤ 6 s, tắt tiếng, cắt và thu nhỏ bằng ffmpeg; chiếu trong khung thẻ như ảnh.
- **Thẻ chữ / sơ đồ** (`kind: "note"`): 1 dòng chữ lớn hoặc công thức như "Nước mưa + đá vôi → tan dần", không cần nguồn.
- **Bắt buộc với loại Giải mã:** mỗi con vật, đồ vật, địa danh được nhắc tới lần đầu phải có thẻ minh hoạ (QA chặn khi thiếu). Thay quyết định A9 "mặc định tắt".
- Bước mới `illustrate` (sau `script`, trước `animation_plan`, không cổng duyệt):
  - agent / model đề xuất từ khoá cho từng câu;
  - công cụ tải về;
  - QA kiểm giấy phép và ảnh mở được.
- Bước `animation_plan` (cổng duyệt): người duyệt **xem thẻ** và đổi / bỏ ảnh trên app trước khi dựng.

### K3 — Bản đồ khi nói tới địa danh
- Phông mới `map`: bản đồ phẳng vẽ từ dữ liệu **Natural Earth** (public domain, chép vào `library/animation/maps/` kèm nguồn, không tải lúc chạy). Có bản đồ Việt Nam (tỉnh) và thế giới (nước).
- Cảnh bản đồ: `"background": "map"`, `"map": {"places": [{"name": "Hang Sơn Đoòng", "lat": 17.456, "lon": 106.289}], "from": "vn"}`.
- Hiệu ứng:
  - bản đồ phóng từ cả nước (hoặc thế giới) tới vùng;
  - ghim rơi xuống, có nhãn tên;
  - nhiều địa danh thì vẽ đường đi nối các ghim;
  - nhân vật đứng nhỏ ở góc dưới.
- Toạ độ lấy từ research (có nguồn) hoặc bảng địa danh trong thư viện; QA chặn toạ độ ngoài khung bản đồ.

### K4 — Ô "Loại" trên màn /ui/anim (và màn Tạo video → Hoạt hình 2D)

| Loại | Ô chủ đề đổi thành | Research | Ghi chú |
|---|---|---|---|
| 🔍 **Giải mã** (hiện có) | "Câu hỏi nhân vật sẽ giải mã" | ≥ 5 fact có nguồn, như nay | Bắt buộc thẻ minh hoạ (K2), bản đồ khi có địa danh (K3) |
| 📖 **Kể chuyện** | "Ý tưởng truyện" | Không cần nguồn; bối cảnh truyện như Truyện ngắn lẻ (ADR-0043: logline, nhân vật = rối trong cast, beats, kết) | Kết có ý nghĩa nhẹ nhàng; không doạ, không bạo lực |
| ✏️ **Dạy học** | "Bài học" + ô chọn nhóm: chữ cái · chữ số / đếm · cộng trừ nhân chia · nhận biết (con vật, xe cộ, đồ vật, màu, hình) | Không cần nguồn cho chữ / số / phép tính; nhận biết con vật / xe cộ thì dùng ảnh thật (K2) | Được **nói với bé** ("Bé đếm cùng nhé: một, hai…") và có quãng dừng chờ bé trả lời. Được nhắc lại (lặp là cách học), khác quy tắc "không nói với người xem / không nhắc lại" của Giải mã. Thẻ chữ / số / phép tính lớn (K2 `note`) |
| 🌱 **Đạo đức & an toàn** | "Bài học sống" (vd "Qua đường phải nắm tay người lớn") | Quy tắc an toàn lấy từ nguồn chính thống (vd hướng dẫn an toàn giao thông cho trẻ), có nguồn | Tình huống → hậu quả nhẹ → cách làm đúng, nói rõ ràng; câu kết nhắc lại quy tắc. Không cảnh nguy hiểm đáng sợ |

- API: `POST /api/jobs` và `POST /api/series` nhận `mode` = `facts | story | lesson | values` khi `pipeline: animation` (bỏ chặn 400 / `mode != facts` của ADR-0043). `lesson` có thêm `lesson_kind`. Hợp đồng `libs/contracts` có version và test hai phía.
- Mỗi loại một skill kịch bản (`animation_script.md` có các biến thể `story` / `lesson` / `values`, chọn theo `brief.mode` như `story:` của shorts-viral) và QA riêng: `qa_animation` theo loại.
- Đối tượng mặc định khi chọn loại mới: "trẻ 3–8 tuổi và bố mẹ". Lời ngắn, từ dễ, nói chậm hơn (TTS giảm tốc nhẹ).

### K5 — Đăng video cho trẻ đúng luật
- Hồ sơ kênh (`library/channels/<id>/channel.json`) có cờ **`made_for_kids`** (mặc định `false`; chủ kênh bật trên app). Job của kênh có cờ bật đăng YouTube với **`selfDeclaredMadeForKids: true`**; YouTube khi đó tắt bình luận và quảng cáo cá nhân hoá. Caption của job thuộc kênh này **không** kêu gọi bình luận; dùng lời mời theo dõi / xem tiếp.
- Tạo job hoạt hình loại Kể chuyện / Dạy học / Đạo đức & an toàn vào kênh chưa bật cờ: app nhắc (không chặn) "Video cho trẻ em — kênh này chưa đánh dấu Dành cho trẻ em".
- Hộp *Đăng bài* hiện rõ "Dành cho trẻ em: Có" (người đăng thấy trước khi bấm).

### K6 — Series theo loại
- Series hoạt hình nhận cả 4 loại (Kể chuyện dùng `story_bible` của series truyện; Dạy học = giáo trình N bài nối nhau, vd chữ A → E).

## Hệ quả

- Video giải mã có hình thật của thứ đang nói tới, và bản đồ khi nói tới địa danh, như ảnh mẫu. Video cho bé có thêm 3 loại nội dung.
- Thêm 1 bước pipeline (`illustrate`) và 1 phông (`map`). Schema `animation` thêm `transition`, `map`, thẻ `video` / `note`, `license` → version mới; job cũ vẫn hợp lệ (trường mới đều tuỳ chọn).
- Tải ảnh / video từ Commons là IO mạng trong activity (idempotent: không tải lại file đã có). Profile `hosted` cũng được (không cần GPU / model local).
- Khác nguồn AI-film-studio (nguồn không có các thứ này): ghi "Khác biệt có chủ ý" trong docs/port/BASELINE.md; golden không đổi (job Kiến thức shorts-viral không bị ảnh hưởng).
- Không đổi: pipeline `shorts-viral`, LINE (tạo hoạt hình vẫn qua app), cổng duyệt, không tự đăng.

## Phương án đã cân nhắc

| | Nguồn ảnh minh hoạ | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Wikimedia Commons, lọc giấy phép | Ảnh thật, miễn phí, không key, giấy phép rõ để ghi nguồn | Một số con vật / đồ vật ít ảnh đẹp; video ít |
| B | Pexels / Pixabay | Ảnh và video đẹp, nhiều | Cần API key (thêm `.env`), giấy phép riêng của họ; vẫn có thể thêm sau như nguồn thứ 2 |
| C | Ảnh AI (Flux trên máy) | Luôn có ảnh | Không phải "ảnh thật": bé có thể thấy con vật sai hình dạng; cần GPU |

| | Bản đồ | Được | Mất |
|---|---|---|---|
| **A (đề xuất)** | Natural Earth chép vào thư viện, vẽ SVG | Không phụ thuộc mạng, không phí, public domain, style phẳng hợp hoạt hình | Chỉ tới mức tỉnh / nước, không đường phố |
| B | Ảnh bản đồ từ dịch vụ tile (OpenStreetMap…) | Chi tiết | Tải lúc chạy, điều khoản dùng tile, style không hợp hoạt hình |

## Đã chốt (2026-12-09, chủ dự án)

1. Cỡ nhân vật **0.24 cho mọi cảnh** (một cỡ thống nhất; cảnh cần to hơn vẫn đặt `characters[].scale`).
2. Thẻ **ảnh trước** ở K2; thẻ video ngắn làm ở đợt sau (K2b), cùng công cụ Commons.
3. **Dành cho trẻ em** trên YouTube **theo cờ của kênh** (`made_for_kids`, K5 đã ghi ở trên), không tự bật theo loại.
4. Thứ tự **K1 → K2 → K3 → K4 → K5 → K6**; K5 xong trước khi đăng video loại mới đầu tiên.
