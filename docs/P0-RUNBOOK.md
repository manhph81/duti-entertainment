# P0 Runbook — Việc anh/chị tự chạy

> Bảng lệnh đầy đủ có ví dụ (mọi giai đoạn): [COMMANDS.md](COMMANDS.md)

Các bước **chạy lâu** (cài đặt, tải model, gen asset, render) do anh/chị chạy trên máy, theo [AGENTS.md quy tắc 2](../AGENTS.md#2-lệnh-chạy-lâu--giao-cho-người-dùng-chạy).

Quy trình làm việc giữa hai bên:

```text
Agent đưa lệnh ──▶ Anh/chị chạy ──▶ Anh/chị báo "xong bước N" (+ dán output) ──▶ Agent kiểm tra output ──▶ bước tiếp
```

Mỗi bước có 3 phần:
- 🛠️ **Chạy**: các lệnh cần chạy;
- ✅ **Thành công khi**: kết quả cần thấy;
- 📣 **Báo lại**: những gì cần dán lại cho agent.

---

## Bước 1 — Chuẩn bị môi trường

Script `scripts/tts_test.sh` **tự kiểm tra và tự cài** những gì còn thiếu:
- **ffmpeg:** dùng `brew` trên macOS, `apt` trên WSL2;
- **uv:** công cụ quản lý Python;
- **dependency của dự án.**

Script cũng tự nhận biết máy có GPU NVIDIA hay không.

### macOS

Chỉ cần có sẵn [Homebrew](https://brew.sh). Sau đó chạy:

```bash
cd ~/ai-workspace/projects/AI-film-studio && ./scripts/tts_test.sh --check-only
```

### Windows + WSL2 (làm 1 lần)

1. Mở PowerShell (Admin), cài Ubuntu rồi khởi động lại máy:

   ```powershell
   wsl --install -d Ubuntu-24.04
   ```

2. Mở Windows Terminal, vào tab **Ubuntu**. **Clone repo vào thư mục home của Ubuntu**, không clone vào `/mnt/c/...`:

   ```bash
   sudo apt update && sudo apt install -y git make && cd ~ && git clone <url-repo-ai-workspace> ai-workspace
   ```

3. Nếu máy có GPU NVIDIA: cài driver NVIDIA **trên Windows**. Không cài driver trong Ubuntu.

4. Chạy script. Script sẽ hỏi mật khẩu sudo khi cần cài ffmpeg.

   ```bash
   cd ~/ai-workspace/projects/AI-film-studio && ./scripts/tts_test.sh --check-only
   ```

✅ **Thành công khi** script in `✔ Môi trường sẵn sàng`, đồng thời:
- `ffmpeg` hiện số phiên bản;
- `platform` là `macos` hoặc `wsl`;
- trên WSL2, không có cảnh báo `/mnt/`.

📣 **Báo lại:** dán output của script. Script cũng tự lưu log vào `projects/_tts_ab/run.log`.

---

## Bước 2 — A/B test giọng đọc tiếng Việt

Cả hai engine đọc cùng một đoạn văn trong [context/tts_sample_vi.txt](../context/tts_sample_vi.txt), khoảng 30 giây. **Lần chạy đầu sẽ tải model**, mỗi engine vài trăm MB tới khoảng 900 MB, mất 5–15 phút.

🛠️ **Chạy:**

```bash
./scripts/tts_test.sh
```

Script tự làm các việc sau:
- chạy Bước 1 lại một lần (nhanh, vì mọi thứ đã có);
- chạy VieNeu-TTS (dùng CUDA nếu WSL2 có GPU), rồi chạy ZeroTTS;
- dùng `ffprobe` kiểm tra nhanh từng file wav;
- in nội dung `result.json`;
- mở thư mục kết quả: Finder trên macOS, Explorer trên WSL2.

Các tùy chọn khác:

```bash
./scripts/tts_test.sh --list-voices vieneu        # xem danh sách giọng
./scripts/tts_test.sh vieneu --voice "<tên giọng>" # thử một giọng khác
./scripts/tts_test.sh zerotts                     # chỉ chạy lại ZeroTTS
```

✅ **Thành công khi** mỗi engine in `✔ … xong`, và cuối output có `📣 Báo lại cho agent`.

📣 **Báo lại:**
- Dán output, hoặc chỉ phần `result.json`.
- Cho điểm từng file, thang 1–5, ở ba tiêu chí: tự nhiên · đúng dấu · nhịp đọc.
- Nếu có lỗi: gửi file `projects/_tts_ab/run.log`.

> **Lỗi đã gặp: `External data path escapes model directory`** (VieNeu, 2026-11-13)
> - **Nguyên nhân:** onnxruntime 1.31 chặn file `.data` nằm ngoài thư mục model. Cache mặc định của Hugging Face lại lưu file dạng symlink trỏ sang `blobs/`, nên bị chặn.
> - **Cách sửa:** `tts_ab.py` giờ dùng cache riêng `models/hf-cache/` chứa file thật (`HF_HUB_DISABLE_SYMLINKS=1`). Model đã tải trước đó trong `~/.cache/huggingface` được copy sang dùng lại, không phải tải lại. Thư mục `models/` đã được gitignore.

> **Vì sao không dùng Docker ở P0?**
> - **`uv` đã cô lập môi trường:** mỗi engine chạy trong môi trường riêng, nên không cần thêm Docker.
> - **Mac M1 16 GB:** Docker Desktop chiếm thêm 2–4 GB RAM, và image có thể là bản amd64 phải chạy giả lập rất chậm.
> - **WSL2:** muốn Docker dùng được GPU thì phải cài thêm NVIDIA Container Toolkit.
>
> Docker sẽ được cân nhắc lại khi đóng gói gateway ở P3/P4.

---

## Bước 3 — Video thử nghiệm đầu tiên (job `0001`)

| Stage | Ai làm | Trạng thái |
|---|---|---|
| intake → research → proposal → script → scene_plan | Agent, trong chat (anh/chị duyệt) | ✅ |
| assets: giọng đọc | Agent chạy thử (nhanh, ~30s) | ✅ 57.2s giọng |
| assets: ảnh AI, stock, nhạc | **Anh/chị chạy** — Bước 3a | ⬜ |
| edit + compose (render) | Agent viết tool ✅ (preview 9s đã chạy thử) → **anh/chị chạy render** — Bước 3b | ⬜ |
| Kiểm tra output, package | Agent | ⬜ |

### Bước 3a — Tạo asset (`scripts/assets.sh`)

> **Cập nhật 2026-11-13:** Pexels đang **tạm ngừng cấp API key mới**. Vì vậy 3 cảnh stock của job 0001 (s02, s06, s09) đã đổi sang ảnh AI. Job 0001 giờ có **12 ảnh AI + 1 thẻ số**, không cần key nào. Bước stock sẽ tự bỏ qua khi scene plan không có cảnh `stock_video`.

**Chạy** trong thư mục `AI-film-studio`:

```bash
./scripts/assets.sh 0001
```

Script làm lần lượt các bước sau. Bước nào đã có file thì bỏ qua, nên chạy lại bao nhiêu lần cũng an toàn.

| Bước | Công cụ | Lần đầu | Ghi chú |
|---|---|---|---|
| 1/4 Giọng đọc | VieNeu | ~30s | Đã có, sẽ bỏ qua |
| 2/4 Ảnh AI (12 cảnh) | mflux + Z-Image-Turbo 4-bit, 720×1280 | Tải model vài GB, sau đó **mỗi ảnh có thể 1–5 phút** trên M1 | Chạy được trên macOS Apple Silicon. Trên WSL2 cần GPU NVIDIA (chưa thử) |
| 3/4 Stock | Pexels API | — | Job 0001 không có cảnh stock → tự bỏ qua |
| 4/4 Nhạc nền | ACE-Step 1.5 turbo, không lời, ~63s | Clone repo + cài PyTorch + tải model, **10–30 phút** | Có thể bỏ qua, xem bên dưới |

Các lệnh tiện dùng:

```bash
./scripts/assets.sh 0001 --only images                     # chỉ làm ảnh
./scripts/assets.sh 0001 --only images --scenes s01,s08 --force   # làm lại 2 ảnh chưa ưng
./scripts/assets.sh 0001 --skip music                      # bỏ qua bước nhạc
```

> **Sự cố đã gặp ở bước ảnh (2026-11-13):**
> - **Lỗi `ValueError: unknown file extension: .png` ở s07:** môi trường tạm của `uv tool run` (thư mục trong `~/.cache/uv/archive-v0/`) bị xóa ngay giữa lúc đang chạy, nên PIL mất plugin PNG khi lưu ảnh. **Cách sửa:** mflux giờ cài vào venv cố định `models/venvs/mflux` (mflux 0.24.0), nằm ngoài cache của uv.
> - **Chậm, khoảng 11–15 phút mỗi ảnh** (75–100 s/step, 720×1280, `--low-ram`). **Cách sửa:** bỏ `--low-ram` (bộ nhớ đỉnh chỉ 4.3 GB), thêm `--compute-precision float16` (vì M1 không hỗ trợ bf16), và hạ kích thước xuống 576×1024. Nếu thiếu RAM thì bật lại bằng `IMAGE_LOW_RAM=1 ./scripts/assets.sh …`.
> - **Không bị mất gì:** s01, s03, s05 (720×1280) đã xong và được giữ lại. Model 5.5 GB nằm trong `models/hf-cache`, không phải tải lại.

#### Nhạc nền: AI tạo hay nhạc có sẵn?

Khi tới bước nhạc, `assets.sh` sẽ **hỏi**:

```text
  Chọn nguồn nhạc nền:
    1) AI tạo nhạc (ACE-Step 1.5, local — lần đầu tải ~10 GB, có thể vài giờ)
    2) Nhạc có sẵn (file bạn tự thêm → chọn đoạn, nghe thử, cắt cho vừa video)
  Chọn [1/2] — không chọn trong 10s sẽ dùng 1 (AI tạo nhạc):
```

- **Không chọn trong 10 giây**, chỉ bấm Enter, hoặc chạy tự động không có bàn phím: script dùng **1 (AI tạo nhạc)**.
- **Nếu job đã có sẵn file nhạc** (`music.wav` hoặc `music.mp3`), chế độ AI sẽ **giữ nguyên file đó**, không tạo bài mới (tránh tải 10 GB). Muốn AI tạo bài mới thì thêm `--force`.
- **Đổi mặc định hoặc thời gian chờ:** sửa trong `config/studio.yaml`:

  ```yaml
  music:
    default_source: ai      # ai | file
    choice_timeout_s: 10
  ```

Nếu chọn **2. Nhạc có sẵn**, script làm lần lượt:
1. **Tìm file nhạc** trong `projects/<job>/assets/music/`. Nếu chưa có, script sẽ hỏi. Anh/chị chỉ cần **kéo thả file từ Finder/Explorer vào Terminal** rồi Enter.
2. **Hỏi đoạn cần cắt:**
   - `Bắt đầu từ phút nào?`, ví dụ `0:30` hoặc `45s`.
   - `Độ dài?`: Enter để dùng đúng độ dài video (60.5s với job 0001).
3. **Cắt nhạc:**
   - Tự fade-in 0.5s và fade-out 2s.
   - Lưu thành `assets/music/music.wav`.
   - **File gốc được giữ lại** ở `assets/music/music_source.*`.
4. **Phát thử 20 giây đầu.**
   - macOS dùng `afplay`.
   - WSL2 mở bằng trình phát của Windows.
5. **Hỏi `Nhạc ổn chưa?`:**
   - `y`: dùng đoạn này và chạy tiếp.
   - `n`: chọn lại đoạn khác.
   - `q`: bỏ qua, cắt sau.

**Job 0001 hiện tại:** đang dùng file nhạc anh/chị thêm (`music.mp3`, dài 2:07.5) và **chưa được cắt**. Cách 1, chạy lại riêng bước nhạc rồi chọn **2**:

```bash
./scripts/assets.sh 0001 --only music
```

Cách 2, cắt trực tiếp bằng `scripts/music_cut.sh`, không cần qua menu:

```bash
./scripts/music_cut.sh 0001                          # từ 0:00, dài bằng video
./scripts/music_cut.sh 0001 --from 0:45              # bắt đầu từ phút 0:45
./scripts/music_cut.sh 0001 --from 1:10 --length 1:02
./scripts/music_cut.sh 0001 --src ~/Downloads/bai-khac.mp3 --from 30s   # đổi sang bài khác
```

- **Cách ghi thời gian:** `90`, `1:30`, `1m30s` hoặc `45s`.
- **Cắt nhiều lần được:** lần nào cũng cắt từ file gốc.
- **Nếu đoạn cắt ngắn hơn video:** script cảnh báo `⚠ Nhạc ngắn hơn video` và trả mã 2.
- **Để AI tạo nhạc thay thế:** `./scripts/assets.sh 0001 --only music --music ai`.
- **Ghi nguồn nhạc:** nhớ ghi lại nguồn và giấy phép của bài nhạc để đưa vào caption khi đăng.


✅ **Thành công khi** cuối output có `✅ Đủ asset — chờ duyệt contact sheet` và file `projects/0001/assets/contact_sheet.jpg` tự mở ra.

📣 **Báo lại:** gõ `xong assets 0001`, kèm nhận xét ảnh nào chưa ưng (theo số cảnh). Nếu lỗi: gửi `projects/0001/assets/run.log`.

Agent sẽ kiểm tra `asset_manifest.json`, độ phân giải ảnh, độ dài stock so với cảnh, độ dài nhạc. Sau đó agent viết tool edit/compose và đưa lệnh render.

### Bước 3b — Render (`scripts/render.sh`)

**Chỉ chạy sau khi `assets.sh` báo `✅ Đủ asset`**, và không chạy song song với bước tạo ảnh: cả hai đều dùng nhiều CPU/GPU nên sẽ làm chậm nhau.

```bash
./scripts/render.sh 0001 --preview 15   # tùy chọn: xem trước 15 giây đầu (~1–2 phút)
./scripts/render.sh 0001                # render final.mp4 (ước tính 5–10 phút trên M1)
```

Script làm lần lượt:
1. Cập nhật `asset_manifest.json`.
2. Tạo `edit_decisions.json` theo thời lượng **thật** của giọng đọc: 60.5s, gồm 13 clip, 59 dòng phụ đề, 11 tiêu đề.
3. Render từng cảnh, có zoom/pan cho ảnh tĩnh.
4. Ghép phụ đề và tiêu đề (vẽ bằng Pillow, nằm trong vùng an toàn của TikTok/Reels/Shorts).
5. Trộn giọng đọc với nhạc. Nhạc giảm −12 dB và tự hạ thêm khi có giọng đọc (sidechain), rồi chuẩn hóa loudness về **−14 LUFS**.
6. QA tự động.

Nếu nhạc có sẵn **chưa được cắt**, `render.sh` sẽ cảnh báo và hỏi có muốn cắt ngay không.

✅ **Thành công khi** in `✅ final.mp4` và tất cả các dòng QA đều `✔`:
- 1080×1920;
- 54–66s;
- 48 kHz;
- −14 ±1.5 LUFS;
- true peak ≤ −1 dBTP.

`final.mp4` sẽ tự mở.

📣 **Báo lại:** gõ `xong render 0001`. Agent sẽ xem `render_report.json` và các frame trong `qa/`, sau đó làm bước package (caption/hashtag).

## Bước 4 — Kiểm tra trên Windows + WSL2

Mục tiêu: xác nhận cùng codebase chạy được trên WSL2, tức tiêu chí SPEC #1–2. Chỉ cần **1 script**, chạy xong sẽ ra báo cáo PASS/FAIL.

### 4.1. Cài WSL2 + Ubuntu (làm 1 lần, trên Windows)

1. Mở **PowerShell (Run as Administrator)**:
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
2. Khởi động lại máy. Mở **Ubuntu** từ Start menu, đặt username và mật khẩu cho Linux.
3. (Có GPU NVIDIA) Cài **driver NVIDIA bản mới cho Windows**. **Không** cài driver trong Ubuntu.

### 4.2. Lấy code về Ubuntu

Trong tab **Ubuntu** của Windows Terminal:

```bash
sudo apt update && sudo apt install -y git make curl
```

```bash
git config --global core.autocrlf false
```

```bash
cd ~ && git clone -b ai-film-studio https://github.com/manhph81/ai-workspace.git
```

- Lệnh `core.autocrlf false` phải chạy **trước khi clone**, để file `.sh` giữ xuống dòng LF.
- **Clone vào `~`** (thư mục home của Ubuntu), **không** clone vào `/mnt/c/...`.
- Nếu repo private, git sẽ hỏi đăng nhập GitHub. Anh/chị tự nhập (Personal Access Token), hoặc cài `gh` rồi chạy `gh auth login`.
- Thư mục `models/` và `projects/` không có trong git. Script kiểm tra không cần chúng.

### 4.3. Chạy kiểm tra

```bash
cd ~/ai-workspace/projects/AI-film-studio && ./scripts/wsl_check.sh
```

Lần đầu mất khoảng 3–5 phút. Script **tự cài** những gì còn thiếu: ffmpeg, uv, font tiếng Việt DejaVu. Script sẽ hỏi mật khẩu sudo khi cần.

Script kiểm tra lần lượt 10 mục:

| # | Mục | Ý nghĩa |
|---|---|---|
| 1 | Môi trường | ffmpeg, uv, `uv sync` |
| 2 | Nền tảng | Phải là `wsl` |
| 3 | Vị trí repo | Không nằm trong `/mnt/*` |
| 4 | Xuống dòng LF | Không có CRLF trong script |
| 5 | Font tiếng Việt | Font cho phụ đề |
| 6 | ffmpeg filters | Có đủ zoompan, overlay, sidechaincompress, loudnorm… |
| 7 | pytest + schemas | `make check` |
| 8 | Đường dẫn Windows | Tạo được `\\wsl.localhost\...`, có `explorer.exe` |
| 9 | GPU | Thông tin |
| 10 | **Smoke render** | Dựng thử video 7s bằng asset giả: kiểm tra ffmpeg 6.1, font, phụ đề, mix âm thanh, loudness |

Thêm `--with-tts` để chạy thử luôn giọng đọc VieNeu. Lần này sẽ tải model khoảng 1 GB, mất thêm 5–15 phút. Nếu có GPU thì dùng CUDA.

```bash
./scripts/wsl_check.sh --with-tts
```

✅ **Thành công khi** dòng cuối báo `TỔNG: N PASS · 0 FAIL`.

📣 **Báo lại:** dán nội dung file `projects/_wsl_check/report.txt`. Đường dẫn bên Windows được in ở cuối output.

> Đã chạy thử script này trên macOS (8 PASS) và trên Ubuntu 24.04 trong container (ffmpeg 6.1.1, 8 PASS), nhưng **chưa** chạy trên WSL2 thật. Các mục 2 và 8 (`wsl`, `explorer.exe`) chỉ kiểm tra được trên máy Windows.

## Ghi chép đo đạc (điền dần)

Bảng này dùng để chốt số video/ngày — `STUDIO_MAX_VIDEOS_PER_DAY` trong `.env` ([README §7.4](../README.md#74-năng-lực-sản-xuất-mỗi-ngày)).

| Job | Nền tảng | Stage | Thời gian | Token Claude | Chi phí $ | Ghi chú |
|---|---|---|---|---|---|---|
| 0001 | macOS M1 16 GB | assets/tts | 19s xử lý (57.2s giọng) | — | $0 | VieNeu CPU |
| 0001 | macOS M1 16 GB | assets/images (cũ) | 650–710s/ảnh (71–100 s/step) | — | $0 | 720×1280, bf16, `--low-ram`; ảnh đầu +25 phút tải model |
| 0001 | macOS M1 16 GB | assets/images (mới) | **308s/ảnh (31.5 s/step)** | — | $0 | 576×1024, float16, không low-ram · peak 4.36 GB · nhanh ~2.3× |
| 0001 | macOS M1 16 GB | edit + compose (render final) | **103s** | — | $0 | 13 clip, 59 phụ đề; QA đạt: 60.5s, −14.3 LUFS, −1.4 dBTP |
| 0001 | macOS M1 16 GB | **Tổng thời gian máy** | **≈ 75–90 phút/video** | chưa đo | **$0** | Ảnh AI chiếm ~90%: 9 ảnh mới trung bình 427s (308–607s, chậm hơn khi chạy song song preview/render). Token Claude chưa đo tự động |
