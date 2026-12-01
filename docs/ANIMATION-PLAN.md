# Hoạt hình rối 2D (vector phẳng) bằng HyperFrames

Mục tiêu: làm video kiểu kênh "Hoạt Hình Giải Mã": nhân vật vector phẳng đứng trong phòng, đổi tư thế tay, mấp máy miệng
theo giọng đọc, thẻ **ẢNH THẬT** dán băng keo (có ghi nguồn), nhãn địa điểm, phụ đề. Nhân vật là **phiên bản 2D phẳng**
của bộ nhân vật 3D của bạn (Niblet, Clop, Noodle…): cùng dáng, màu, tính cách (đã chọn hướng 1).

Chạy hết trên máy, không cần GPU: HyperFrames (HeyGen, Apache-2.0) mở trang HTML trong Chrome chạy ẩn, tua từng khung
hình, ghép mp4 bằng FFmpeg. Cần Node ≥ 22.19 (máy: 22.23) + `chrome-headless-shell` (tải 1 lần).

## Thành phần

| Thành phần | Là gì | File |
|---|---|---|
| **Bộ rối nhân vật** | 1 SVG / nhân vật, chia lớp có tên: thân, đầu, tai, **mắt** (mở / chớp / vui / ngạc nhiên), **miệng** (đóng / hé / mở / tròn), **tay** theo tư thế (thả / vẫy / chỉ / giang), lông mày, má. + `puppet.json`: lớp nào là gì, tư thế, biểu cảm, bảng màu, điểm neo | `library/puppets/<id>/` |
| **Phông nền** | SVG phẳng: phòng, thư viện, công viên, hang… (đổi màu theo bảng màu của kênh) | `library/animation/backgrounds/` |
| **Kịch bản hoạt hình** | `animation.json` (schema `animation`): cảnh → phông, nhân vật (vị trí, quay trái / phải), câu thoại (ai nói, file giọng, tư thế, biểu cảm), thẻ ảnh thật (ảnh, chú thích, nguồn), nhãn, phụ đề | `projects/<job>/animation.json` |
| **Mấp máy miệng** | Theo âm tiết tiếng Việt (A8): mỗi tiếng → 1–4 dáng miệng; giờ từng tiếng từ Whisper, không có thì ước lượng từ giọng. Cũ (`anim.lipsync: level`): độ to theo từng khung (30 fps) → đóng / hé / mở. Giữ tối thiểu 2 khung cho khỏi giật. Chớp mắt tự động 3–5 s / lần | `services/media/viseme.py`, `services/media/puppet.py` |
| **Dựng trang** | `animation.json` → 1 trang HTML theo chuẩn HyperFrames: gốc `data-composition-id / data-width / data-height`, `<audio data-start …>` cho giọng, chuyển động bằng timeline GSAP dừng sẵn đăng ký ở `window.__timelines` (HyperFrames tua nó) | `services/media/puppet.py` |
| **Render** | `npx hyperframes render -c <trang> -o cảnh.mp4` (khổ dọc 1080×1920 cho Shorts, hoặc 1920×1080) | `scripts/anim.sh` |

AI (model chữ của studio) viết **`animation.json`** (chọn tư thế, biểu cảm, thẻ ảnh cho từng câu) — không viết HTML tự do,
để video luôn đúng khuôn và kiểm được bằng schema.

## Chức năng hoàn chỉnh (mục tiêu)

Tab mới **Làm hoạt hình 2D** trên web UI (`#/anim`, nhóm *Sáng tạo*), 3 phần:

1. **Nhân vật rối:** tạo bộ rối 2D phẳng **từ thư mục ảnh PROMPT** của bạn
   (`C:\Users\Administrator\Documents\AI\PROMPT`: 38 bảng thiết kế nhân vật). Xem từng nhân vật với mọi tư thế và biểu cảm,
   chọn giọng đọc, sửa ("mắt to hơn", "thêm khăn quàng đỏ") rồi làm lại, duyệt. Chỉ nhân vật **đã duyệt** mới vào phim.
2. **Phông nền:** thư viện phông phẳng (phòng, hang, thư viện, công viên, đồng tuyết…), mỗi phông có 2 khổ (dọc 9:16 và
   ngang 16:9), tạo thêm phông từ mô tả.
3. **Sản xuất:** nhập **chủ đề** → chọn **1 video** hoặc **series nhiều tập** → chọn dàn nhân vật, khổ, độ dài mỗi tập,
   engine → studio lập kế hoạch (duyệt), rồi làm từng tập: kịch bản hội thoại → phân cảnh hoạt hình → giọng từng nhân vật →
   dựng trang → render → caption. Xem trước từng tập ngay trên trang (tua được), sửa tư thế / biểu cảm / lời từng câu,
   render lại, đăng bài như video thường.

### Luồng một tập phim

```
chủ đề / tập của series
  → intake → (research: chỉ kiểu "giải mã" kiến thức) → proposal
  → script (HỘI THOẠI: mỗi câu có người nói = 1 nhân vật rối, cảm xúc, hành động)      [skill animation_script]
  → animation_plan (câu thoại → cảnh: phông, vị trí nhân vật, tư thế, biểu cảm, thẻ ảnh, nhãn) → animation.json
  → voices (TTS từng câu bằng giọng của nhân vật nói, services/media/tts)
  → compose (services/media/puppet.build → index.html)  → render (HyperFrames → final.mp4, + nhạc nền)  → package (caption)
```

Pipeline riêng `pipelines/animation.yaml`. Dùng lại cho mọi bước: checkpoint, duyệt (`line.gates`), engine (máy / API /
agent chat), phiên bản bước, làm lại bước sau (`services/orchestrator/invalidate.py`), tác vụ nền.

### Tạo nhân vật từ thư mục PROMPT

| Việc | Cách làm |
|---|---|
| Chọn thư mục | Ô đường dẫn ở tab (mặc định `anim.prompt_dir` trong `config/studio.yaml`). Đường dẫn Windows được đổi sang WSL bằng `libs.platform.platform.local_path`. API chỉ liệt kê **ảnh** trong đúng thư mục đó (không đọc file khác) |
| Đọc bảng thiết kế | Model có thị giác đọc ảnh: **tên** ("NIBLET"), câu tagline, tính cách, **bảng màu**, loài, đặc điểm, đoạn mô tả, "MẪU PROMPT" → bản nháp `library/characters/<id>/character.json` (+ đường dẫn bảng) |
| Vẽ bộ rối | Model viết **SVG theo hợp đồng lớp**: các lớp `eyes-*`, `mouth-*`, `arms-*`, `brows-*`, `head`, `breath`, khung 400×480, chân ở đáy. Gửi kèm bảng thiết kế, `puppet.json` mẫu, và SVG của Niblet làm ví dụ → `library/puppets/<id>/` |
| Kiểm tra (tự động) | `load_puppet` (đủ lớp) + **làm sạch SVG**: bỏ `<script>`, `on*=`, `<foreignObject>`, link ngoài, vì SVG được chèn thẳng vào trang render + đúng khung, màu trong bảng màu. Lỗi → model sửa (tối đa 3 lần) |
| Ảnh xem trước | `chrome-headless-shell` chụp **bảng rối**: mọi tư thế × biểu cảm × miệng → `preview.png` (giống bảng thiết kế, để so) |
| Duyệt | Trên UI: xem cạnh bảng gốc, ghi chú sửa → làm lại, chọn **giọng VieNeu** cho nhân vật (`voice` trong `character.json`), **Duyệt** |

Engine vẽ SVG: chọn như các bước sáng tạo khác. **Đề xuất: model API mạnh hoặc agent chat**, vì model Ollama nhỏ trên máy
vẽ SVG kém. Làm 1 nhân vật hoặc cả thư mục (tác vụ nền, từng nhân vật một, xem tiến độ).

### Series hoạt hình nhiều tập

Dùng lại **series truyện** (S5, `docs/SERIES-PLAN.md`): bối cảnh truyện (`story_bible`) + danh sách tập + tự chạy từng tập.
Thêm vào:
- **Dàn nhân vật** là các rối đã duyệt (tên, tính cách, giọng lấy từ `character.json`).
- **Phông chung** của series.
- **Kiểu dựng** `animation`: mỗi tập là 1 job chạy `pipelines/animation.yaml`.
- Kế hoạch series được QA thêm: chỉ dùng nhân vật và phông có thật, mỗi tập ≤ 4 nhân vật xuất hiện.

## Các bước

| Bước | Nội dung | Tiêu chí xong | Trạng thái |
|---|---|---|---|
| **A0** | Thử: rối **Niblet** bản phẳng + 1 phông phòng + 1 cảnh ~10 s (2 câu thoại giọng VieNeu, 1 thẻ ảnh, nhãn, phụ đề). Xem khung hình bằng Chrome; **bạn cài HyperFrames + Chrome ẩn rồi render** → xem mp4, đo thời gian | mp4 đúng, lint 0 lỗi | ✅ 2026-12-02 (kết quả bên dưới) |
| **A1** | **Bộ rối + phông:** hợp đồng lớp viết thành tài liệu (`library/puppets/README.md`). Thêm **tư thế**: nghĩ (tay chống cằm), reo (2 tay giơ), nhún vai, chống hông, che miệng. Thêm **biểu cảm**: giận, khóc, cười lớn, buồn ngủ, nghi ngờ. Thêm vào cảnh: nhân vật bước vào / ra (trượt, nhảy), nhún khi vui, run khi sợ. Bộ rối tay cho **Clop, Noodle, Summit, Biscuit** theo bảng thiết kế. **Phông**: hang (cho Niblet), thư viện, công viên, đồng tuyết (cho Frost), mỗi phông 9:16 + 16:9. Bảng rối xem trước (`preview.png`) | 5 nhân vật × đủ tư thế / biểu cảm, preview đúng; 5 phông × 2 khổ; cảnh 2 nhân vật nói qua lại render đúng | ✅ 2026-12-02 (kết quả bên dưới) |
| **A2** | **Tạo nhân vật từ thư mục PROMPT:** `services/media/puppet_make.py` (đọc bảng → `character.json`; vẽ SVG → kiểm tra / làm sạch / sửa lại; preview), tác vụ nền `anim_character`, CLI `./scripts/anim.sh character <ảnh> \| --all <thư mục>` | Thử với 5 bảng: ra rối đủ lớp, SVG sạch, nhận ra đúng nhân vật khi đặt cạnh bảng gốc | ✅ 2026-12-02 (kết quả bên dưới) |
| **A3** | **Kịch bản + phân cảnh:** `pipelines/animation.yaml`; skill `skills/directors/animation_script.md` (hội thoại có người nói + cảm xúc + hành động), `animation_plan.md` (câu → cảnh / phông / tư thế / biểu cảm / thẻ ảnh); schema `dialogue` (hoặc mở rộng `script`) + `animation`; QA: nhân vật / tư thế / biểu cảm / phông có thật, độ dài khớp mục tiêu, thẻ ảnh có nguồn http(s) | Chủ đề "vì sao hamster phồng má" → kịch bản 2 nhân vật + `animation.json` hợp lệ, QA đạt | ✅ 2026-12-02 (kết quả bên dưới) |
| **A4** | **Giọng + dựng + render:** bước voices (TTS từng câu theo giọng nhân vật, hash để chỉ đọc lại câu đổi), compose (`puppet.build`), render (HyperFrames, tác vụ nền, khoá CPU; nhạc nền từ thư viện / ACE-Step, giảm khi có thoại), `final.mp4` + caption như pipeline cũ. Nhiều cảnh nối liền (phông đổi, nhân vật vào / ra) | Video 60–90 s, 3 cảnh, 2 nhân vật, có nhạc nền: render một lệnh, đăng được | ✅ 2026-12-02 (kết quả bên dưới; caption chờ chọn kênh) |
| **A5** | **Series hoạt hình:** series truyện + dàn rối + kiểu dựng `animation`; tạo series từ chủ đề → kế hoạch N tập → duyệt → chạy từng tập (tự duyệt hoặc chờ duyệt) | Series 3 tập chạy tới 3 `final.mp4`, cùng dàn nhân vật, tập sau nối tập trước | 🔶 S09: tập 1 có `final.mp4`; tập 2 dừng vì hết quota Gemini (kiểm tra 2026-12-03, bên dưới) |
| **A6** | **Tab "Làm hoạt hình 2D":** route `/anim` trong `ui/js/routes.js`; view gồm *Nhân vật* (thư mục PROMPT → chọn ảnh → tạo; bảng rối cạnh bảng gốc; giọng; sửa / duyệt), *Phông*, *Sản xuất* (chủ đề, 1 video / series N tập, dàn nhân vật, khổ, độ dài, engine → tạo job / series, danh sách + tiến độ). API `/api/anim/*` có `guard` + test; tác vụ nền `anim_character`, `anim_render` | Toàn bộ luồng làm từ UI, không cần dòng lệnh | ✅ 2026-12-02 (kết quả bên dưới) |
| **A7** | **Xem + sửa từng tập:** trình xem trang (`index.html?t=`, thanh tua, phát cùng tiếng), danh sách câu thoại: đổi tư thế / biểu cảm / lời / người nói → dựng lại ngay (vài giây) → render lại; bước đổi → các bước sau "chưa làm" như các job khác | Sửa 1 câu → xem ngay → render lại không phải làm từ đầu | ✅ 2026-12-02 (kết quả bên dưới) |
| **A8** | **Miệng theo âm tiết tiếng Việt** (viseme) thay vì độ to | Mọi nhân vật có dáng miệng nói (ee / u / fv); trang dựng đổi miệng theo từng tiếng; có Whisper thì dùng giờ thật | ✅ 2026-12-03 code xong; chờ render thật (kết quả bên dưới) |
| A9 | ~~Thẻ ẢNH THẬT tuỳ chọn, mặc định tắt~~ — **thay bởi ADR-0053** (2026-12-09): thẻ minh hoạ bắt buộc với Giải mã, xem K2 | | thay bởi K2 |
| **K1** | [ADR-0053](adr/0053-kids-animation.md): nhân vật nhỏ (`height_ratio` 0.36 → 0.24, mọi cảnh) · chuyển cảnh `transition` fade / slide / zoom / wipe / cut (0,5 s, hai cảnh chồng nhau) · thẻ / nhãn hiện mờ dần · skill: 60 s = 3–5 cảnh | Khung hình: nhân vật ~24 % khung; giữa 2 cảnh có khung pha trộn, giọng không lệch | ✅ 2026-12-09 (code + test; chưa render video thật) |
| **K2** | Thẻ minh hoạ ảnh thật Wikimedia Commons (`services/media/commons.py`, lọc CC0 / PD / CC BY / CC BY-SA) + thẻ chữ `note`; bước `illustrate`; QA: Giải mã phải có hình cho con vật / đồ vật / địa danh nhắc lần đầu · K2b: thẻ video ≤ 6 s | Job chim trĩ làm lại có ảnh chim trĩ thật, ghi tác giả + giấy phép | ✅ 2026-12-09 code + test (chưa chạy với Commons thật). **K2b** ✅ 2026-12-09 code + test (chưa render thật): `show` có `"video": true` khi chuyển động là điều cần xem → phim Commons giấy phép tự do (bản chuyển mã 360–720 px), ffmpeg cắt ≤ 6 s, bỏ tiếng, h264 → `media/illustrations/<câu>.mp4` + khung cuối `.jpg`; không có phim tự do thì dùng ảnh. Thẻ phim chiếu trong khung thẻ bằng **lưới khung hình** (15 khung/giây, 640×480) mà timeline GSAP chuyển từng khung — không dùng `<video>` của HyperFrames (tài liệu không nói rõ video trong khung đang trượt / xoay), tua tới đâu cũng đúng khung, dừng ở khung cuối; nhãn "PHIM THẬT". QA chặn thẻ thiếu `video` / thiếu file, cảnh báo > 2 phim một video; nút **Phim khác** trên app. Khác ADR: không thêm stage `illustrate` vào pipeline (golden P-4 #10 đóng băng) — script ghi `show`, runner tải ảnh ở đầu bước Phân cảnh, QA phân cảnh chặn; đổi / bỏ ảnh trên app: ✅ 2026-12-09 — khối **Thẻ minh hoạ** ở trang Xem + sửa tập: mỗi thẻ có ảnh, tác giả · giấy phép, link nguồn; **Ảnh khác** (ảnh tự do khác trên Commons, theo từ khoá người gõ hoặc từ khoá cũ, không lấy lại ảnh đã đổi, lưu tên file mới), **Thành thẻ chữ**, **Bỏ thẻ** (`PUT /api/anim/jobs/<id>/card`); như sửa câu: phân cảnh được duyệt bởi người sửa, các bước sau về "chưa làm", bản cũ trong versions/; tải lại ảnh (làm lại bước) giữ lựa chọn của người |
| **K3** | Phông `map` (Natural Earth trong `library/animation/maps/`): phóng tới vùng, ghim, đường đi | Cảnh "Hang Sơn Đoòng" ghim đúng Quảng Bình | ✅ 2026-12-09 code + test với dữ liệu giả (dữ liệu thật tự tải lúc `./run.sh` / `docker compose up`, hoặc `uv run python -m services.media.maps ensure`; chưa render video thật). Một điểm = ghim; một vùng ("Tây Nhật Bản") = tâm + `area_km`, tô mảng đỏ nhạt. Bản đồ `vn` / `world`; Hoàng Sa, Trường Sa (Việt Nam) + Biển Đông vẽ từ code ở mọi bản đồ, khung nhìn cả nước luôn chứa hai quần đảo; không có ranh giới tỉnh (tỉnh đã sáp nhập 2025) |
| **K4** | Ô Loại trên /anim + Tạo video: Giải mã · Kể chuyện · Dạy học (chữ cái, chữ số, phép tính, nhận biết) · Đạo đức & an toàn; `mode` cho `pipeline: animation`; skill + QA theo loại | 1 video mỗi loại qua QA | ✅ 2026-12-09 code + test (chưa làm video thật mỗi loại). Ô **Loại video** + **Nhóm bài** trên /anim và Tạo video (loại Hoạt hình 2D) (series: K6); `brief.mode` story / lesson / values (+ `lesson_kind`) chỉ đi với `pipeline: animation` (`libs/contracts/kids.py`), người xem mặc định "trẻ 3–8 tuổi và bố mẹ"; mỗi loại có biến thể bước research / proposal / script (+ animation_plan cho Dạy học) trong `pipelines/animation.yaml` và skill riêng `skills/directors/kids_*.md` (`skill_extra`, đọc sau skill chung); research của Kể chuyện / Dạy học không cần nguồn (`research_brief.story` / `lesson`). QA: Dạy học được nói với bé nhưng chặn lời kêu gọi theo dõi / bình luận, chặn phép tính sai, cảnh báo khi không hỏi bé / dạy chưa đủ 2 lần / thiếu thẻ chữ; Đạo đức cảnh báo khi câu cuối không nhắc quy tắc; mọi loại cho bé cảnh báo từ đáng sợ. TTS chậm hơn: ✅ 2026-12-09 — Kể chuyện / Dạy học / Đạo đức đọc chậm ×0.9 (`kids.TEMPO`, ffmpeg atempo sau TTS, giữ cao độ, mọi engine), ước lượng độ dài kịch bản + ngân sách âm tiết tính cùng hệ số nên video không dài quá mục tiêu; Giải mã và job khác không đổi (hash giọng cũ giữ nguyên) |
| **K5** | Cờ kênh `made_for_kids` → YouTube `selfDeclaredMadeForKids`; caption kênh trẻ em không kêu gọi bình luận | Bản nháp đăng của kênh có cờ gửi `true` | ✅ 2026-12-09 code + test (chưa đăng thật). Ô **🧒 Dành cho trẻ em** trong hồ sơ kênh (chỉ chủ kênh bật, mặc định tắt; nhắc khi CTA của kênh còn nhắc bình luận) → bài YouTube gửi `selfDeclaredMadeForKids: true`, ghi `made_for_kids` vào `publish.json` (đổi giờ hẹn gửi lại đúng cờ); hộp Đăng bài + `publish.sh --dry-run` hiện "Dành cho trẻ em: Có"; QA caption chặn lời kêu gọi bình luận, prompt Caption dặn trước. Tạo hoạt hình loại cho bé vào kênh chưa đánh dấu: app nhắc, không chặn. Facebook / TikTok không có trường này qua API |
| **K6** | Series hoạt hình nhận cả 4 loại | Series Dạy học 3 bài chạy tới `final.mp4` | ✅ 2026-12-09 code + test (chưa chạy series thật tới `final.mp4`). Ô **Loại video** của /anim áp cho cả series: `settings.mode` facts · story · lesson · values (+ `settings.lesson_kind`), dạy học / đạo đức chỉ có ở hoạt hình, người xem mặc định "trẻ 3–8 tuổi và bố mẹ". **Kể chuyện** dùng `story_bible` (nhân vật = dàn rối, `look` tiếng Anh). **Dạy học** = giáo trình N bài nối nhau, không research chung: mỗi tập có `lesson` {goal, items} (sửa được trên trình sửa kế hoạch), QA kế hoạch chặn thiếu items / phép tính sai / gắn fact, cảnh báo dạy lại thứ đã dạy; research của từng bài studio tự viết từ giáo trình (`research_brief.lesson`, bước 1 ôn bài trước). **Đạo đức & an toàn** như series kiến thức (research chung có nguồn) + luật lập kế hoạch cho bé. Skill lập kế hoạch `skills/directors/series_kids.md`; mỗi tập có `brief.mode` (+ `lesson_kind`) nên chạy đúng biến thể bước + QA của K4; khối SERIES trong prompt của tập theo loại (không kêu gọi bình luận / theo dõi, goal không "Comment"). Series thường và series Giải mã: prompt / goal không đổi chữ |

### Kết quả A1 (2026-12-02)

- **Bộ chung** `services/media/puppet_kit.py` vẽ mắt (9 kiểu), lông mày (4), miệng (8), hiệu ứng (6) và tay (9 tư thế) theo rig của từng nhân vật.
  - Mỗi nhân vật chỉ cần `art.svg`: thân, đầu, tai, đuôi, đồ riêng.
  - Thêm 1 tư thế hoặc biểu cảm vào bộ chung là cả 5 nhân vật đều có.
- **5 nhân vật:**
  - Niblet được chuyển sang bộ chung.
  - Clop (lừa, giỏ mây), Noodle (thú ăn kiến, mõm dài, nơ đỏ), Summit (dê trắng, khăn cam), Biscuit (chó con, khăn xanh) làm theo bảng goc10 / goc20 / goc30 / goc5.
  - `preview.png` đã xem: đủ 9 tư thế, 11 biểu cảm, 8 miệng.
- **Dựng cảnh:**
  - biểu cảm có miệng khi im lặng và hiệu ứng;
  - `action` (nhún, nhảy, lắc, gật, nghiêng, run), xếp hàng để không chồng lên nhau;
  - `reactions` cho người nghe;
  - vào / ra cảnh (trái, phải, dưới, mờ, bật), có `enter_line` để tới đúng lúc câu bắt đầu;
  - tư thế hoặc biểu cảm sai tên sẽ báo lỗi, không lặng lẽ dùng mặc định.
- **5 phông vuông** (phòng, hang, thư viện, công viên, đồng tuyết):
  - mỗi phông là 1 file 1920×1920 dùng cho cả 9:16 và 16:9;
  - đã xem cả 2 khổ có nhân vật đứng.
- **Demo** `./scripts/anim.sh demo [--wide]` có 2 cảnh, 7 câu, mỗi nhân vật 1 giọng.
  - Cảnh hang: Niblet đang ngủ, Biscuit chạy vào gọi.
  - Cảnh công viên: Clop, Summit, rồi Noodle chạy vào.
  - Đã dựng bằng giọng giả và xem 18 khung hình ở cả 2 khổ.
  - `hyperframes lint` báo 0 lỗi, còn 3 cảnh báo chỉ ảnh hưởng trình chỉnh sửa của HyperFrames.
- **Render thật (bạn chạy):**
  - Cả 2 khổ đều ra mp4 dài 22,8 s, 30 fps, 1080×1920 và 1920×1080, có tiếng.
  - Giọng bắt đầu đúng lúc từng câu (đo chỗ im lặng).
  - Miệng chạy theo giọng (hé → mở → miệng của biểu cảm khi ngừng), xem từng khung.
  - Nhân vật vào cảnh, phản ứng, phụ đề và nhãn đều đúng lúc.
- **Sửa sau lần render:**
  - Phụ đề khổ 16:9 đè lên thân nhân vật, nay chuyển xuống dưới chân (89 %).
  - Tiếng −17,2 LUFS là nhỏ so với Shorts / Reels. Nay mỗi câu thoại được chỉnh về −14 LUFS, đỉnh giữ dưới −1 dB.
  - Miệng vẫn đọc file giọng gốc.
  - Render lại để có 2 sửa này: `./scripts/anim.sh render projects/_anim/demo/9x16` (và `…/16x9`). Không cần đọc giọng lại.

### Kết quả A2 (2026-12-02)

- **Công cụ** `services/media/puppet_make.py` và lệnh `./scripts/anim.sh character …`.
  - Cách vẽ ghi trong skill `skills/directors/puppet_make.md`.
  - Mỗi bảng thành một nhân vật **nháp** (`status: draft`) trong `library/puppets/<id>/`.
- **Khác kế hoạch ban đầu:**
  - Model không vẽ cả SVG nhiều lớp. Model chỉ vẽ `art.svg` (thân, đầu, tai, đuôi, phụ kiện) và đặt rig. Mắt, lông mày, miệng, hiệu ứng, tay lấy từ bộ chung của A1.
  - Nhờ vậy, nhân vật nào cũng đủ 9 tư thế, 11 biểu cảm, 8 miệng; model vẽ ít hơn nên ít sai hơn.
  - Phần đọc bảng (tên, tagline, loài, tính cách, đặc điểm, bảng màu) ghi thẳng vào `puppet.json`, không tách ra `library/characters/<id>/character.json`. Thư mục `library/characters/` đang dùng cho nhân vật ảnh AI (LoRA), tách riêng để khỏi lẫn.
- **Engine:**
  - `chat` (mặc định): agent trong chat đọc bảng, trả lời 2 khối FILE, rồi chạy `apply`.
  - `claude`: dùng `claude -p`, chỉ cho quyền đọc. Có tối đa 3 lượt sửa lỗi, sau đó 2 lượt tự xem `compare.png`.
  - Model local (Ollama / API qua local-ai-agent) chỉ nhận chữ, không xem được ảnh, nên không dùng cho bước này.
- **Kiểm tra tự động** sau mỗi câu trả lời:
  - làm sạch SVG: chỉ giữ hình và thuộc tính được phép; bỏ script, `on…`, `foreignObject`, `image`, link ngoài, `class`, `style`; đổi mọi id thành `<id>-…` để 2 nhân vật trên cùng một trang không trùng gradient;
  - kiểm tra schema;
  - kiểm tra rig: các điểm nằm trong khung, mắt trái ở bên trái, miệng dưới mắt, vai dưới mắt;
  - cảnh báo khi art.svg tự vẽ mắt, hoặc khi màu lệch xa bảng màu;
  - bộ chung dựng đủ lớp;
  - xuất `preview.png` và `compare.png` (bảng gốc đặt cạnh rối ở 4 dáng).
- **Không ghi đè nhân vật đã duyệt.** Bản nháp cũ được giữ ở `versions/<n>/`. Duyệt bằng `character-approve <id> --voice "…"`; lệnh này đòi phải có giọng.
- **Tác vụ nền** `anim_character`:
  - chỉ nhận **tên file** nằm trong thư mục PROMPT (`anim.prompt_dir`), không nhận đường dẫn từ trình duyệt;
  - ghi chú sửa được gộp thành 1 dòng, tối đa 300 ký tự.
- **Thử với 5 bảng mới** (agent chat vẽ):
  - **Frost** (goc25, tuần lộc, khăn đỏ, gạc);
  - **Truffle** (goc14, heo, khăn ca rô xanh, móng bùn);
  - **Ringo** (goc2, vượn cáo, đuôi khoang, mặt dây mặt trời);
  - **Zip** (goc15, khỉ sóc, mặt nạ trắng, vòng tay đỏ);
  - **Cloud** (goc8, alpaca, khăn len xanh – hồng).
- **Kết quả thử:**
  - Cả 5 qua kiểm tra ngay lượt đầu.
  - Xem `compare.png` thì 4/5 cần thêm 1 lượt sửa cho giống bảng hơn: Frost thêm vùng sáng quanh mắt; Truffle tai cụp ra ngoài; Zip nối đầu với thân và mõm nhỏ lại để thấy miệng; Cloud khăn sọc ngang.
  - Sau đó cả 5 nhận ra được khi đặt cạnh bảng gốc.
  - Cả 5 đang là **nháp**, chờ bạn chọn giọng và duyệt.
- **Chưa thử:** engine `claude`, vì máy này chưa có lệnh `claude`. Code đi cùng đường kiểm tra với chat; khi có CLI thì chạy `--engine claude` để thử.

### Kết quả A3 (2026-12-02)

- **Mỗi job chọn pipeline** qua `brief.pipeline`: `shorts-viral` (mặc định, job cũ giữ nguyên) hoặc `animation`. Brief thêm `cast` (nhân vật rối) và `aspect` (9:16 / 16:9).
  - Tạo job: `job new "…" --pipeline animation --cast niblet,biscuit [--aspect 16:9]`.
  - `job status` / `job next` / `stage.sh approve` / `releases` đọc pipeline của từng job.
  - **Runner LINE bỏ qua job hoạt hình** (`_blocked` → `pipeline`) tới A4. Vì vậy agent chat / `stage.sh` làm job hoạt hình.
- **`pipelines/animation.yaml`:** intake → research → proposal (cổng) → script (hội thoại, cổng) → animation_plan (cổng). A4 thêm voices → compose → render → package.
- **Kịch bản hội thoại = `script.json` mở rộng**, không tạo schema `dialogue` riêng. Lý do:
  - Mỗi section là 1 câu, thêm `who`, `emotion`, `pose`, `action`; script thêm `cast`.
  - Nhờ vậy dùng lại được `job fill` (thời gian), QA script (hook ≤ 5 s, nhịp gây tò mò, số liệu đúng research, avoid, thời lượng), và bước giọng (`assets/voice/<section>.wav`).
- **QA hội thoại** nằm trong `qa_script`, gồm các lỗi chặn:
  - cast có 2–4 nhân vật, đúng `brief.cast`, **đã duyệt**, có giọng;
  - câu nào cũng có `who` trong cast;
  - biểu cảm / tư thế có thật;
  - ai cũng nói ít nhất 1 câu.
  - Có cảnh báo khi 1 người nói hơn 3 câu liền.
- **QA phân cảnh** `uv run python -m services.qa.qa_animation <job>`:
  - schema, khổ đúng `brief.aspect`, phông có thật;
  - nhân vật trong cast, đã duyệt;
  - mỗi câu của script đúng 1 lần, đúng thứ tự, đúng người nói, audio là `assets/voice/<section>.wav`;
  - tư thế / biểu cảm (cả phản ứng) có thật, `enter_line` hợp lệ;
  - thẻ ảnh có `source_url` http(s), ảnh nằm trong thư mục job;
  - cảnh báo khi nhân vật đứng quá gần nhau hoặc sát mép.
- **Skill:** `skills/directors/animation_script.md` (vai hỏi / giải thích, bảng mặt–tay–hành động, nhịp qua lại) và `skills/directors/animation_plan.md` (chia cảnh, vị trí theo khổ, vào cảnh theo câu, phản ứng, thẻ ảnh).
- **Job 0031 "Vì sao hamster phồng má"** (Niblet + Biscuit, 9:16, 60 s):
  - intake ✅
  - research ✅: 10 fact đã mở trang kiểm, 0 link chết; avoid gồm "túi má dài tới hông", "chở 20–50 % cân nặng", "tên hamster đến từ động từ hamstern"
  - proposal ✅: bạn chọn góc a1 "Chiếc ba lô trong má"
  - script: 20 câu qua lại (Biscuit hỏi, Niblet giải thích), 59,3 s, **QA 100/100**, 0 lỗi chặn, hook 2,7 s, khoảng cách điểm gây tò mò tối đa 6,2 s; bạn đã duyệt
  - animation_plan: 2 cảnh (hang 10 câu → công viên 10 câu), Biscuit chạy vào, Niblet trồi lên, 12 lượt phản ứng; **QA 0 lỗi chặn**; bạn đã duyệt
  - đã dựng thử bằng giọng giả (dài theo thời lượng ước tính): trang chạy 62 s, xem 16 khung hình đúng phân cảnh
- **Thấy khi làm:**
  - Rối chưa có lớp **má phồng**, nên câu hook "má phồng to gấp đôi" chưa diễn được bằng hình.
  - Đề xuất: thêm biểu cảm riêng `stuffed` cho Niblet (2 túi má căng hai bên) ở A4.

### Kết quả A4 (2026-12-02)

- **Pipeline `animation` đủ 9 bước:** … → animation_plan → **voices** (bạn chạy) → **compose** (agent) → **render** (bạn chạy, cổng duyệt) → **package** (caption). Skill mới: `skills/directors/animation_voices.md`.
- **Giọng từng nhân vật** `./scripts/anim.sh voices <job>`:
  - mỗi câu đọc bằng `voice` của nhân vật nói;
  - hash (engine, giọng, lời) theo từng câu, nên chỉ đọc lại câu đổi lời hoặc nhân vật đổi giọng;
  - `timings.json` ghi `voices` {nhân vật: giọng}.
- **Dựng** `uv run python -m services.media.anim_job compose <job>`:
  - chạy QA phân cảnh, kiểm đủ giọng;
  - ra `build/anim/index.html`; mỗi câu được chỉnh về −14 LUFS (A1).
- **Render** `./scripts/anim.sh job-render <job> [--music <file>]`:
  1. dựng;
  2. HyperFrames → `build/anim/video.mp4`;
  3. nhạc nền: file của job, hoặc bài trong `library/music/`;
  4. sidechain cho nhạc nhỏ đi khi có thoại;
  5. đưa về −14 LUFS → `final.mp4` + `render_report.json` + `qa/sheet.jpg`.
  - Kiểm: khổ, thời lượng ±15 % của brief, 30 fps, 48 kHz, LUFS, true peak, khung đen / mất tiếng.
- **Nhạc và caption:**
  - Nhạc ghi ở `assets/music/choice.json`; checklist caption lấy giấy phép từ `library/music/<bài>.licence.json`.
  - Nhãn AI liệt kê giọng từng nhân vật và "hình hoạt hình 2D do AI vẽ".
- **Biểu cảm mới `stuffed`** (má phồng): 2 túi má căng hai bên mặt, màu `cheek_color` (mặc định màu mí). Có ở cả 10 nhân vật, bảng mẫu giờ có 12 biểu cảm.
- **Tác vụ nền cho UI (A6):**
  - `anim_voices` (khoá GPU);
  - `anim_render` (khoá theo job; tên nhạc chỉ nhận tên file).
  - Cả hai chỉ nhận job có pipeline `animation`.
- **Job 0031:**
  - Phân cảnh đổi thành **3 cảnh**: hang (câu 1–10) → công viên (11–16) → thư viện (17–20).
  - Niblet mở đầu với má phồng.
  - Bản 2 cảnh cũ được giữ trong `versions/`.
  - Dựng thử bằng giọng giả: 63,5 s.
- **Test:**
  - trộn nhạc trên video giả: −14 LUFS, true peak ≤ −1 dBTP, đúng khổ;
  - giọng giả: đúng giọng từng nhân vật, chỉ đọc lại câu đổi lời.
- **Chạy thật job 0031 (bạn chạy `voices` + `job-render`):**
  - **Giọng:** 20 câu, mất 11 s xử lý. Biscuit = Thùy Dung, Niblet = Trúc Ly. Tổng 57,3 s (ước tính 59,3 s).
  - **Render:** HyperFrames 36 s.
  - **`final.mp4`:** 66,3 s, 1080×1920, 30 fps, −14,0 LUFS, true peak −2 dBTP, 3 cảnh, 2 nhân vật, có nhạc nền. Mọi bước kiểm tra trong `render_report` đều đạt (không khung đen / mất tiếng / hình đứng yên, đúng định dạng đăng).
  - Em đã xem `qa/sheet.jpg`: đúng 3 cảnh, má phồng ở mở đầu, phụ đề không lỗi.
- **Sửa sau lần render:**
  - **Nhạc quá nhỏ:** ở khoảng lặng giữa 2 cảnh, nhạc chỉ −36,5 dB (dưới thoại 21 dB). Đã nâng mức nhạc −16 → −10 dB và trộn lại (`anim_job finish`, không cần render lại): giờ −30,5 dB ở khoảng lặng, video vẫn −14,0 LUFS.
  - **Lint HyperFrames `gsap_repeated_fromto_without_baseline`:** chuyển động lặp lại trên cùng một phần (nhảy, đổi tay, hiệu ứng) làm phần đó lệch nhẹ trước lần chạy đầu, ví dụ Biscuit thấp hơn khoảng 8 % lúc đang chạy vào. Đã thêm `immediateRender: false`. Có hiệu lực từ lần render sau.
  - **Caption:** viết xong 6 mục, QA chỉ còn lỗi thiếu hashtag kênh. Job tự nhận kênh mặc định `tre-em` (tâm lý trẻ / nuôi con), không hợp phim hoạt hình động vật, nên chờ bạn chọn kênh.
- **Kênh `hoat-hinh` "Hoạt hình"** (`library/channels/hoat-hinh/channel.json`):
  - người xem: học sinh / Gen Z 12–25 thích động vật;
  - giọng: hai bạn nói qua lại, fact có nguồn, đúng phạm vi;
  - không bao giờ: khuyên chăm sóc / chữa bệnh thú cưng, "mọi loài" khi nguồn nói vài loài, số không có nguồn;
  - hashtag kênh `#hoathinh #giaima`; nhạc mặc định là bài lofi trong thư viện.
  - `job new … --channel hoat-hinh` gắn kênh ngay khi tạo job (kênh không có thì báo lỗi).
  - Thử trên bản sao job 0031 với kênh này: QA caption đạt, QA script 100/100.

### Kết quả A5 (2026-12-02, code xong)

- **Runner LINE chạy được job hoạt hình** (trước đây bị chặn):
  - spec từng bước lấy theo pipeline của job;
  - `animation_plan` là bước sáng tạo (Claude / local-ai / agent chat), QA bằng `qa_animation`; lỗi thì gọi model lại kèm danh sách lỗi;
  - `voices` (khoá GPU), `compose`, `render` chạy `anim.sh` / `anim_job`;
  - `render` tự duyệt khi `render_report` đạt (không nằm trong `line.gates`), hoặc chờ duyệt nếu bạn thêm `render` vào `line.gates`.
  - Bước intake do model viết lại brief **không đổi được** `pipeline`, `cast`, `aspect`, `channel` (runner `BRIEF_FIXED`).
- **`services/orchestrator/invalidate.py` theo pipeline của từng job.** Sửa một bước của job hoạt hình đặt lại đúng các bước sau (phân cảnh, giọng, dựng, render, caption). Giọng / trang dựng / video cũ được cất vào `versions/`.
- **Series hoạt hình:**
  - cài đặt series có `pipeline: animation`, `cast` (2–4 nhân vật **đã duyệt**, có giọng), `aspect`;
  - hiện chỉ loại kiến thức có nguồn (facts);
  - prompt lập kế hoạch nói rõ "hoạt hình rối, mỗi tập là cuộc trò chuyện", kèm loài / tính cách của từng nhân vật;
  - mỗi tập tạo ra là job hoạt hình cùng dàn nhân vật, research lấy từ research chung của series, bài nhạc của series được giữ khi render;
  - API `POST /api/series` nhận `pipeline` / `cast` / `aspect`.
  - CLI:
    ```bash
    uv run python -m services.creative.series new "<chủ đề>" --episodes 3 --pipeline animation --cast niblet,biscuit --channel hoat-hinh
    ```
    rồi lập kế hoạch bằng `uv run python -m services.creative.series_plan <id> [--print-prompt | --answer <file>]`, duyệt bằng `uv run python -m services.creative.series approve <id>`.
- **Job 0031 chuyển sang kênh `hoat-hinh`** theo đúng quy tắc đổi kênh:
  - các bước sau Brief về "chưa làm", giọng / video cũ cất trong `versions/_stale-intake`;
  - đã làm lại research (link kiểm lại, 0 chết);
  - QA kịch bản 100/100 và QA phân cảnh 0 lỗi với kênh mới;
  - proposal chờ bạn duyệt lại.
- **Test:**
  - runner chạy trọn job hoạt hình (model giả): duyệt góc → kịch bản / phân cảnh / render tự duyệt → caption;
  - phân cảnh sai thì model được gọi lại kèm lỗi;
  - series hoạt hình: nhân vật nháp bị từ chối, tập 1 là job hoạt hình đúng dàn nhân vật, intake không làm mất pipeline.
- **Còn lại (tiêu chí A5):** chạy một series thật 3 tập tới 3 `final.mp4`.

### Kiểm tra A5 bằng series thật S09 (2026-12-03)

- **Tập 1 (#0032)** chạy hết 9 bước: `final.mp4` 61,9 s, 1080×1920, có tiếng. Kịch bản viết trước quyết định 2026-12-03, nên vẫn còn câu nói với người xem.
- **Tập 2 (#0033)** cùng dàn nhân vật (biscuit, niblet), cùng khổ 9:16 và kênh `hoat-hinh`. Phần tóm tắt nối đúng tập 1 ("Túi má hamster chỉ để chở đồ ăn về tổ").
  - Đang **dừng ở intake**: cả 3 tài khoản `gemini-3.5-flash` hết quota ngày (429, reset khoảng 15:00).
  - Series để `on_fail: pause`, nên tập 2 chờ bạn chạy tiếp, hoặc chọn model khác ở trang series.
- **Tập 3** đã có trong kế hoạch (tóm tắt nối tập 2).
- **Còn lại:** tập 2 và 3 chạy tới `final.mp4`. Không cần sửa code.

### Kết quả A8 (2026-12-03): miệng theo âm tiết tiếng Việt

- **`services/media/viseme.py`** đổi mỗi tiếng thành 1–4 dáng miệng:
  - đầu tiếng: m / b / p → khép môi, ph / v → `fv`, qu → `u`;
  - vần: a ă â → `open`, e ê i y → `ee`, o ô → `o`, u → `u`, ơ ư → `mid`; oa / uy… thì âm lướt trước, ai / ao… thì âm chính trước;
  - cuối tiếng: m / p → khép môi, n / t → `mid`.
  - Số được đọc thành chữ để đếm đúng số tiếng (25% → "hai mươi lăm phần trăm"); thẻ VieNeu như `[cười]` bị bỏ.
- **Giờ từng tiếng:**
  1. Whisper (`services/media/align.py`): bước `voices` cho Whisper nghe lại những câu vừa đọc (`assets/voice/words.json`). Whisper lỗi thì bước voices vẫn xong;
  2. không có Whisper: ước lượng từ chính giọng đọc. Khoảng lặng ≥ 0,12 s chia câu (khớp dấu phẩy / chấm nếu số đoạn bằng nhau); trong mỗi đoạn, chỗ cắt giữa hai tiếng là chỗ nhỏ tiếng nhất gần phần chia đều.
- **Thêm 3 dáng miệng** vào bộ chung (`puppet_kit.MOUTHS`): `ee`, `u`, `fv`. Cả 10 nhân vật có ngay, không phải vẽ lại.
  - Tiếng nhỏ mở ít hơn (`open` → `mid`). Mỗi dáng giữ ≥ 2 khung. Khép miệng khi giọng nghỉ giữa các từ.
  - Khung khép môi dùng miệng của biểu cảm như cũ.
- **Cấu hình** `anim.lipsync: syllable` (mặc định) | `level` (theo độ to như A0–A7). `STUDIO_LIPSYNC` ghi đè. Kết quả `compose` có `lipsync: {whisper | estimate | level: số câu}`.
- **Đã xem:**
  - bảng mẫu Niblet / Noodle với 11 dáng miệng;
  - dựng lại tập #0032 (ra thư mục tạm, không đụng job): 9 câu, khoảng 420 lần đổi miệng (theo độ to: khoảng 600), dùng đủ 7 dáng;
  - 18 khung của câu đầu: "Sao" mở → tròn, "túi" chu → bè, "má" khép → mở.
- **Test:** `tests/test_viseme.py` (đọc số, dáng từng tiếng, ước lượng giờ, chống giật, Whisper thắng ước lượng, tiếng nhỏ, trang dựng cả 3 chế độ).
- **Chưa làm:** render một tập thật để nghe và xem miệng khớp tiếng. Job cũ thì chạy `compose` + `job-render` lại để có miệng mới.

### Kết quả A6 + A7 (2026-12-02)

- **Tab "Làm hoạt hình 2D"** (`#/anim`, `ui/js/views/AnimView.js` + `ui/js/components/anim/`):
  - **Sản xuất:** chủ đề → 1 video (`POST /api/jobs` có `pipeline: animation`, `cast`, `aspect`; brief được ghi trước khi runner chạy bất kỳ bước nào) hoặc series (`POST /api/series`); chỉ chọn được nhân vật đã duyệt; danh sách tập + series hoạt hình.
  - **Nhân vật:** bảng mẫu, so với bảng gốc, giọng, duyệt; bảng thiết kế PROMPT → vẽ bằng Claude (tác vụ `anim_character`) hoặc agent chat (chép đề bài / dán câu trả lời).
  - **Phông:** 5 phông ở 2 khổ.
- **Xem + sửa một tập** (`#/anim/job/<id>`):
  - trang dựng chạy trong khung có giọng: `index.html?preview=1` có `window.__preview` (play / pause / seek, từng cảnh một, giọng theo thời gian). HyperFrames không dùng chế độ này;
  - mỗi câu sửa được người nói / lời / phụ đề / mặt / tay / hành động → `PUT /api/anim/jobs/<id>/lines` (`services/media/anim_edit.py`): sửa cả `script.json` lẫn `animation.json`, bản cũ vào `versions/`, kịch bản + phân cảnh tính là **người duyệt**, các bước sau "chưa làm";
  - chỉ đổi mặt / tay thì trang dựng lại ngay; đổi lời / người nói thì chỉ đọc lại giọng câu đó.
- **API mới** (đều có `guard`, test trong `tests/test_api.py`): `GET /api/anim`, `…/sheet/<tên>` (chỉ tên file trong thư mục PROMPT), `…/sheet/<tên>/prompt|answer`, `…/puppet/<id>/image/preview|compare`, `PUT …/puppet/<id>`, `…/background/<id>`, `GET|PUT /api/anim/jobs/<id>[/lines]`, `…/page/<file>`.
  - Trang dựng được phục vụ với CSP riêng: script của chính trang chạy được, còn `connect-src 'none'`, `form-action 'none'`, `frame-ancestors 'self'`.
  - File khác trong `build/anim` chỉ nhận các đuôi đã biết.
- **Đã xem trên trình duyệt** bằng gateway thử (cổng 8090, chỉ localhost, bản sao job 0031 trong thư mục tạm, không đụng gateway 8080 đang chạy):
  - 3 tab và màn sửa tập hiện đúng;
  - đã sửa 2 lỗi thấy khi xem: khung xem trước đo kích thước trước khi Tailwind áp kiểu (nay đo lại bằng ResizeObserver), và cột bảng thiết kế bị chật;
  - chế độ xem nhanh tua đúng cảnh ở 1 s / 13 s / 40 s / 60 s.
- **Cần chạy lại `./run.sh`** để gateway đang chạy có API và tab mới.

### Điều tra job 0032 (tập 1 của S09, 2026-12-03): kịch bản lâu và tốn token

- **Nguyên nhân chính là phía nhà cung cấp.** 8 lần gọi kịch bản đều lỗi: 3 tài khoản `gemini-3.5-flash` hết hạn mức ngày (429), `gemini-3.1-flash-lite` / `gemini-flash-latest` quá tải (503). Mỗi lần lỗi phải chờ 100–976 s mới nhận được lỗi.
- **Token không tốn ở kịch bản** (lần gọi lỗi không được tính). Token tốn ở phần lập kế hoạch S09: khoảng 13 lần gọi, mỗi lần 3–6 nghìn token, đó cũng là chỗ đốt hạn mức ngày.
- **Đã sửa 3 lỗi phía studio:**
  1. **Model API chờ tối đa `line.api_timeout_s` = 300 s** (trước là 1800 s của `local_timeout_s`, vốn dành cho Ollama), rồi chuyển sang model dự phòng.
  2. **Chỉnh độ dài kịch bản hội thoại** (`fit_script`): chỉ rút gọn câu quá dài, viết lại đúng giọng nhân vật nói câu đó. Không kéo dài câu ngắn, không gắn câu gây tò mò. Trước đây mỗi câu phản ứng ngắn có thể tốn thêm 1–2 lần gọi, mỗi vòng.
  3. **Prompt có hồ sơ dàn nhân vật** (`local_agent.cast_block`): tên, loài, tính cách, đặc điểm. Bước phân cảnh có thêm tư thế, biểu cảm của từng nhân vật và các phông có sẵn. Model API không mở được `puppet.json`.

### Quyết định 2026-12-03: hoạt hình là cảnh phim, không phải bài giảng chia vai

- **Vì sao:** job 0032 ra "Cùng tớ giải mã nha!", lời đố người xem, nhân vật nhắc lại fact của nhau, và câu cuối "Bình luận… Theo dõi… tập sau".
  - Nguyên nhân là chính luật của studio: skill bảo câu cuối là CTA theo `brief.goal`, kênh bảo "nhân vật mời comment", prompt series bắt "open_loop hỏi câu hỏi của tập sau".
- **Nhân vật chỉ nói với nhau.**
  - QA chặn câu nói với người xem (`qa_animation.TO_VIEWER`): các bạn, cả nhà, bình luận / comment, follow / theo dõi, đăng ký, tập sau / tập trước, dưới video, video này, xem tiếp, giải mã.
  - Lời mời comment / follow chỉ nằm ở caption (bước package).
- **`cta` = câu kết của cảnh** giữa các nhân vật (câu đùa, hẹn nhau).
- **`open_loop` của series:** một nhân vật tò mò và hỏi bạn mình đúng câu hỏi của tập sau, không nói "tập sau".
- **Thoại ngắn như thoại thật:** 1–2 câu con, QA cảnh báo khi một lượt thoại dài hơn 2 câu con; không nhắc lại điều bạn vừa nói; fact lộ ra qua tình huống.
- **Đã cập nhật:** `skills/directors/animation_script.md`, `pipelines/animation.yaml`, `services/creative/series.prompt_block` (tập hoạt hình), kênh `hoat-hinh` (tone, CTA chỉ ở caption, thêm từ cấm, bỏ "giải mã" khỏi từ nên dùng).
- Job 0031 (kịch bản viết tay có câu CTA ở cuối) sẽ phải viết lại câu kết khi tới bước kịch bản.

### Quyết định 2026-12-03 (tiếp): chấm kịch bản hoạt hình không theo khung Shorts

- Job hoạt hình (`brief.pipeline: animation` hoặc kịch bản có `cast`) **không** bị chấm:
  - cấu trúc hook → value → cta;
  - curiosity beat ≤ 8 s;
  - điểm hook;
  - 5 hook (`hook_options`).
  Các luật đó viết cho người dẫn nói với người xem.
- **Còn giữ** cho hoạt hình:
  - câu cuối là câu kết của cảnh (`cta`, chỉ cảnh báo);
  - câu đầu ≤ 5 s (chỉ cảnh báo);
  - thời lượng ±10 / 15 %; câu ngắn; nguồn / con số / `avoid`; phụ đề; từ kênh cấm;
  - mọi luật hội thoại (`who`, dàn nhân vật, không nói với người xem).
  - 15 điểm của curiosity beat không tính; điểm còn lại quy về thang 100 (ngưỡng 85 giữ nguyên).
- **Thời lượng hoạt hình có cả lúc vào / ra cảnh:** cộng 1,3 s cho mỗi khoảng 6 câu (`script_timing.scene_overhead`). Job #0032: ước lượng 57,6 s → 60,2 s (video thật 61,9 s).
- **Đề bài viết kịch bản hoạt hình** (`local_agent.dialogue_budget`): ngân sách âm tiết theo số câu thoại qua lại, không đòi `curiosity_beat` / `hook_options`. Gợi ý khi kịch bản ngắn: thêm lượt thoại, không phải "đặt beat".
- **Phụ đề luôn là lời của kịch bản** (job #0031, cảnh cuối lệch giọng):
  - kịch bản viết lại lúc 02:42, bước phân cảnh (`qwen3:4b`) được xem "BẢN HIỆN CÓ" của `animation.json` cũ và chép lại lời cũ của 4 câu cuối, gồm cả câu "Comment… follow";
  - giọng đọc lại theo kịch bản mới, nên phụ đề nói một đằng, giọng một nẻo. QA phân cảnh chỉ cảnh báo.
  - Đã sửa:
    1. `anim_job.compose` lấy phụ đề mỗi câu từ `script.json` (`script_text`);
    2. đề bài phân cảnh / scene plan không kèm bản cũ khi kịch bản mới hơn (như caption).
- **Video Shorts thường: không đổi luật nào** (test `test_a_cartoon_is_not_scored_like_a_shorts_narrator` kiểm cùng một kịch bản ở cả hai kiểu).

### Sửa sau 4 tập 0056–0059 (2026-12-09)

Xem lại 4 tập hoạt hình đầu tiên chạy thật, sửa 6 việc (đều có test, `make check` xanh 2026-12-09, image Docker đã dựng lại):

| # | Hiện tượng | Đã sửa |
|---|---|---|
| 1 | Video dài hơn ước tính (0056: 77 s cho 60 s): giọng VieNeu để im lặng ở hai đầu câu | `anim_job.voices` cắt im lặng hai đầu mỗi câu sau khi đọc (ngưỡng −45 dB, giữ 0,05 s đầu / 0,10 s cuối) — [ADR-0055](adr/0055-cartoon-line-length.md) |
| 2 | Ước tính độ dài vẫn thấp sau khi cắt | `cartoon_overhead` = khoảng nghỉ giữa cảnh + **0,3 s mỗi câu thoại** (đo 77 câu của 0056–0059), dùng ở `compute_fill` và đề bài kịch bản / phân cảnh của Local-AI ([ADR-0055](adr/0055-cartoon-line-length.md)); video người dẫn chuyện không đổi |
| 3 | 4 tập cùng một bài nhạc nền | `anim_job.music_file` chọn bài **ít job khác dùng nhất** trong thư viện (đếm `assets/music/choice.json`, hoà thì theo tên); thêm bài cho thư viện: `uv run python -m services.media.music --library <tên> --seconds 90 --caption "<mô tả tiếng Anh>"` (ACE-Step, người dùng chạy — [STUDIO-GUIDE §7.2](STUDIO-GUIDE.md)) |
| 4 | Trang dựng (`index.html`) bị HyperFrames lint báo lỗi vì đoạn script xem thử | Script xem thử tách ra `media/preview.js`, trang chỉ nạp nó khi mở với `?preview` (trình xem trên app); bản render không có |
| 5 | Series S13 (Dạy học cho bé) nhận đối tượng "Học sinh và Gen Z 12–25 tuổi" của kênh `hoat-hinh` | Series loại Kể chuyện / Dạy học / Đạo đức để trống ô Người xem → giữ **"trẻ 3–8 tuổi và bố mẹ"**; chỉ Giải mã lấy đối tượng của kênh (`series.check_settings`). Series đã tạo không tự đổi — sửa trên app |
| 6 | 0057 trượt QA thời lượng (73,88 s), bấm Chạy tiếp → render lại y hệt, trượt lần nữa | Chạy tiếp (app / LINE `resume #id`) của job trượt QA thời lượng ở bước video **không chạy lại**: báo độ dài + khoảng cần, chỉ tới cách sửa (Chấp nhận rủi ro · Đọc nhanh hơn · Viết lại kịch bản, LINE `cách sửa #id`). Lỗi khác chạy tiếp như cũ |
| 7 | 0059 dừng ngay bước đầu (`claude_auth`): engine mặc định là Claude, Claude Code trong Docker chưa đăng nhập | `/api/engines` thêm `claude.logged_in: false` khi CLI có mà chưa đăng nhập (`claude auth status`); bộ chọn Engine & model ghi "Claude — chưa đăng nhập" + dòng đỏ hướng dẫn (Local-AI / Agent chat, hoặc `docker compose exec gateway claude auth login`). Cách chọn engine mặc định **không đổi** (đổi = ADR mới) |
| 8 | Render / dựng của job này chờ 10 phút sau bước gọi model của job khác (0058 sau 0059) | Làn `model` thứ ba ([ADR-0054](adr/0054-model-lane.md)); form Sản xuất của /anim có bộ chọn Engine & model như Tạo video |

Token của 0059 bị đếm phồng (gọi stream rồi đếm lại cả lượt) là lỗi của local-ai-agent, sửa bên đó (`CHANGELOG.md` của local-ai-agent).

## Hoạt hình tiếng Anh (ADR-0062, 2026-12-10)

[ADR-0062](adr/0062-english-cartoon-and-story-dub.md): ô *Ngôn ngữ* ở form Tạo video (Loại = hoạt hình) và tab Sản xuất
(1 video; series tiếng Anh chưa làm) → `brief.language = "en"`.

| Phần | Làm gì |
|---|---|
| Giọng | mỗi nhân vật có `voice_en` (Kokoro) trong `puppet.json`, chọn ở tab *Nhân vật* (*Giọng tiếng Anh*); 11 nhân vật có sẵn đã điền đề xuất. Thiếu → `POST /api/jobs` trả 400, bước `voices` báo tên nhân vật. `anim.sh voices` cài gói Kokoro khi job là tiếng Anh |
| Khẩu hình | `viseme.py` nhánh tiếng Anh: đơn vị là **từ** (Whisper nghe theo từ), hình miệng theo chữ — nguyên âm (a mở, e i y dẹt, o tròn, u oo chu), phụ âm môi (m b p khép, f v ph răng, w qu chu), e câm cuối từ làm nguyên âm trước dài |
| Lời + chữ | khối "NGÔN NGỮ ĐẦU RA: ENGLISH" (ADR-0049) thêm bước `animation_plan`; bài *Dạy học* tiếng Anh dạy chữ cái A–Z / đếm one, two… / tên đồ vật tiếng Anh |
| Độ dài | ngân sách hội thoại tính **từ** (`tts.en.words_per_s`, × nhịp trẻ em) |

## Câu hỏi cần chốt

1. **Engine vẽ nhân vật SVG:** model API (Gemini / Claude trong local-ai-agent), hay agent chat (bạn dán prompt, studio
   nhận SVG)? Đề xuất: **cả hai** như các bước khác, mặc định agent chat vì không tốn API.
2. **Khổ mặc định:** dọc 9:16 (Shorts, như A0) hay ngang 16:9 (như video mẫu "Hoạt Hình Giải Mã")? Đề xuất: chọn theo
   kênh, mặc định 9:16.
3. **Nhân vật làm tay ở A1:** Niblet (có) + Clop, Noodle, Summit, Biscuit. Đổi người khác thì ghi lại.
4. **Thứ tự:** đề xuất A1 → A2 → A3 → A4 → A6 (phần Nhân vật + Sản xuất 1 video) → A5 → A7. Như vậy có video hoàn chỉnh
   sớm, rồi mới tới series.

## Giấy phép

- HyperFrames: Apache-2.0 (README: không phí theo lần render, không ngưỡng thương mại).
- GSAP (chạy trong trang): miễn phí kể cả thương mại theo "Standard No Charge License" của GSAP — không phải giấy phép mã
  nguồn mở; điều cấm chính là dùng trong sản phẩm cạnh tranh với công cụ dựng web của Webflow (không phải trường hợp
  này). Phần chuyển động gom trong `services/media/puppet.py`, đổi sang Web Animations API (sẵn trong trình duyệt) được nếu cần.
- Không dùng / không mở template, skill của OpenMontage (quy tắc 1, AGENTS.md).

## Kết quả A0 (2026-12-02)

- `./scripts/anim.sh install` trên WSL2: HyperFrames 0.10.9 + `chrome-headless-shell` 158. Chrome thiếu `libnss3`,
  `libnspr4` (WSL không có, `sudo` cần mật khẩu) → lệnh tự `apt-get download` 2 gói (1,5 MB, không cần sudo) vào
  `models/hyperframes/syslibs/`, render dùng qua `LD_LIBRARY_PATH`. HyperFrames chạy trong thư mục riêng (nó đọc `.env`
  ở thư mục làm việc — không cho nó đọc `.env` của studio). `doctor`: whisper-cpp / Kokoro / MusicGen là tuỳ chọn của
  HyperFrames, studio không dùng (Whisper, VieNeu, ACE-Step riêng).
- Render: `video.mp4` 9,33 s · 1080×1920 · 30 fps · H.264 + AAC · 1,9 MB · tiếng −16,6 LUFS. Hình giống hệt bản xem trước:
  vẫy tay / chỉ tay, mắt cười / mở to, miệng hé / mở theo giọng, thẻ ảnh trượt vào, phụ đề tiếng Việt.
- `hyperframes lint` lần 1: 3 lỗi đã sửa — `<audio>` cần `id` (không thì render câm), không tự bật / tắt `visibility` của
  phần tử `clip` (framework lo; bản xem trước `?t=` tự ẩn cảnh khác), font cần `@font-face` → chép **Be Vietnam Pro**
  (OFL, đủ dấu tiếng Việt, 400 / 700 / 800) vào `library/animation/fonts/`. Lint lần 2: 0 lỗi, 1 cảnh báo
  (`nested_structure_needs_subcomposition`: chỉ ảnh hưởng trình chỉnh timeline của HyperFrames Studio, không ảnh hưởng render).
