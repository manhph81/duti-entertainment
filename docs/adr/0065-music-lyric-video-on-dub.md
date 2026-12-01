# ADR-0065: Lồng nhạc + chạy lyric trên màn `/dub` (nền video hoặc ảnh, nhiều mẫu hiển thị)

> Ngày: 2026-12-21 · Người quyết định: Chủ dự án (đã duyệt 2026-12-21) · Người soạn: Agent
> Trạng thái: **Chấp nhận**

## Bối cảnh

Màn `/ui/dub?tab=tao` hiện chỉ phục vụ `story-dub` ([ADR-0059](0059-story-dub-on-youtube-video.md)): đọc nguyên văn một truyện viết sẵn bằng giọng AI trên nền video đã tách bỏ lời gốc, kèm phụ đề karaoke mặc định ở đáy màn hình.

Nhu cầu mới: trên cùng màn `/dub?tab=tao`, người dùng muốn tạo nhanh **video nhạc có lời chạy (lyric video)** (kiểu video chill/lofi/TikTok/Reels), với các yêu cầu:
1. **Nhạc có lời** là âm thanh chính (không có giọng AI đọc truyện).
2. **Nền linh hoạt**: dùng **video** (link YouTube/Reel, bài Tách beat, hoặc video tải lên từ máy) **hoặc 1 ảnh tĩnh** (có tuỳ chọn làm tối nền và chuyển động zoom/pan nhẹ).
3. **Nhiều mẫu hiển thị lyrics**: hỗ trợ nhiều phong cách ngoài karaoke tô vàng mặc định, đặc biệt có kiểu chữ trắng hiện dần từng từ ở vùng giữa-trái trên nền tối (như video mẫu `mau.mp4`), kiểu Apple Music/Spotify 3 dòng cuộn, kiểu Pop giữa màn hình, kiểu Minimalist có hộp nền mờ, cùng tuỳ chọn bỏ dấu tiếng Việt.

Trong codebase đã có sẵn các thành phần tái sử dụng được:
- `services/beat/lyrics.py`: parse `.vtt`/`.lrc`, `auto_words()` lấy mốc từng từ từ YouTube, và `align()` khớp lời bài hát với Whisper (không phân biệt dấu).
- `services/media/dub_render.py`: dựng khung `9:16` / `16:9` (`blur` / `crop`), lặp/cắt clip mượt (`plan_fit`, `xfade`), và đốt phụ đề `.ass` qua `ffmpeg` + `libass`.

## Quyết định

1. **Mở rộng màn `/dub?tab=tao` với 2 chế độ (không tạo màn mới)**:
   - Thêm bộ chuyển chế độ ở đầu form `DubForm`: **Lồng tiếng truyện** (`story`, giữ nguyên như ADR-0059/0061/0062) và **Lồng nhạc & Lyric** (`music_lyric`).
   - Khi chọn `music_lyric`: ẩn khối Truyện, Ngôn ngữ đọc, Giọng đọc AI; hiện khối **Nền (Video hoặc Ảnh)**, **Nhạc & Lời bài hát**, và **Mẫu hiển thị Lyrics**.

2. **Pipeline mới `music-lyric` (`pipelines/music-lyric.yaml`)**:
   - Dùng chung cơ chế Orchestrator + Temporal hiện có (`tool:` trong manifest, không đổi workflow code), bỏ qua bước `lines` và `voices`:
     1. `source`: chuẩn bị nền (tải video hoặc nhận file ảnh/video upload) và file nhạc (từ `library/music/`, file upload, hoặc audio gốc của YouTube/Tách beat — giữ nguyên lời hát).
     2. `align` (**gate: true**): nếu có `.lrc`/`.srt` thì parse mốc thời gian trực tiếp; nếu chỉ có lời thuần hoặc chưa có lời → tách vocal tạm bằng Demucs (khi nhạc dày) + chạy Whisper rồi khớp bằng `services/beat/lyrics.py` (`align`). Người dùng duyệt/chỉnh lại lời và mốc thời gian trên trang job trước khi render.
     3. `render` (**gate: true**): render nền ảnh (`-loop 1` + tuỳ chọn `zoompan` chậm + lớp phủ tối nền) hoặc nền video (`plan_fit` cắt/lặp theo độ dài bài nhạc, tắt tiếng gốc của video nếu dùng nhạc riêng), chuẩn hoá âm thanh `-14 LUFS`, và đốt phụ đề `.ass` theo mẫu đã chọn.
     4. `package`: sinh caption + checklist nhãn nguồn nhạc/video theo quy tắc hiện hành (tắt hẳn Tự đăng nếu nguồn nền là `private`).

3. **Các mẫu hiển thị Lyrics (preset `.ass` trong `services/media/dub_render.py` / `lyric_styles.py`)**:
   - `typewriter_left`: căn giữa-trái (`Alignment=4`), chữ trắng mảnh có bóng mềm, ẩn trước rồi hiện dần từng từ theo nhịp (`\alpha&HFF&` → `\t(..., \alpha&H00&)`), 1–2 dòng ngắn (giống video mẫu `mau.mp4`).
   - `karaoke_amber`: mẫu karaoke tô màu vàng hổ phách (`\kf`) ở vùng an toàn phía dưới (mặc định của `story-dub`).
   - `scroll_3line`: 3 lớp ASS ở giữa màn hình — dòng đã hát mờ 45%, dòng đang hát sáng 100% + hơi to hơn, dòng sắp hát mờ 45%.
   - `pop_center`: căn giữa tâm (`Alignment=5`), cụm 2–5 từ đậm phóng nhẹ khi xuất hiện (`\fscx85\fscy85\t(0,120,\fscx100\fscy100)`), từ đang hát đổi màu nổi bật.
   - `minimal_box`: căn dưới vùng an toàn, nền đen bán trong suốt nhẹ sau chữ (`BorderStyle=3`), dễ đọc trên nền sáng.
   - Kèm tuỳ chọn `strip_accents` (bỏ dấu tiếng Việt), `overlay_dim` (độ tối nền `0–60%`), và `ken_burns` (zoom chậm khi nền là ảnh).

4. **Upload tài sản nền & nhạc qua BFF (`guard` + giới hạn an toàn)**:
   - Thêm endpoint upload file cho job `music-lyric` (ảnh `.jpg/.png/.webp`, video `.mp4/.mov/.webm`, nhạc `.mp3/.wav/.m4a/.flac/.ogg`, lời `.lrc/.srt/.txt`) vào thư mục đầu vào của job; kiểm tra đuôi file, kích thước tối đa và không nhận đường dẫn hệ thống tự do.

## Hệ quả

- **Contract & Schema**: cập nhật `schemas/brief.schema.json`, `libs/contracts/dub.py` (hoặc thêm `libs/contracts/music_lyric.py`), và sinh lại kiểu TS cho app (`make app-types`).
- **Media**: tách phần dựng ASS thành bảng preset dùng chung, bổ sung nhánh render nền ảnh tĩnh trong `services/media/dub_render.py`, giữ nguyên hành vi cũ của `story-dub`.
- **UI & Test**: cập nhật `DubForm.tsx`, `DubSteps.tsx`, `apps/app/COVERAGE.md`, và bổ sung test cho `contracts`, `media` (ffmpeg filter + sinh ASS cho 5 preset), `bff` (upload + tạo job), và `app` (Jest).
- **Quá trình chạy nặng**: bước `align` (Demucs/Whisper) và `render` vẫn là tác vụ native/GPU qua `gpu-lock`, tuân thủ quy tắc chạy lệnh lâu.

## Phương án đã cân nhắc

1. **Tạo một màn hoàn toàn mới (ví dụ `/lyric-video`)**:
   - *Bỏ qua*: trùng lặp phần lớn form nguồn video/Tách beat, khung hình `9:16`/`16:9`, chọn nhạc thư viện, kênh, tự duyệt, tự đăng đã có sẵn ở `/dub?tab=tao`. Gộp làm 2 chế độ trên `/dub?tab=tao` giúp người dùng có một điểm vào thống nhất và tái sử dụng tối đa code UI + BFF.
2. **Render lyrics bằng HTML/HyperFrames (GSAP) giống hoạt hình 2D**:
   - *Chưa chọn cho giai đoạn đầu*: `ffmpeg` + `libass` nhẹ hơn nhiều, chạy được ở mọi profile không cần trình duyệt ẩn, và đã có sẵn hạ tầng trong `dub_render.py`. Có thể bổ sung preset HyperFrames sau nếu cần hiệu ứng phức tạp hơn ASS.
