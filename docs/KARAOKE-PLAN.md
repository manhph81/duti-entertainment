# Karaoke: video gốc → video beat → hát → chấm điểm

Mở rộng tab **Tách beat** ([BEAT-PLAN.md](BEAT-PLAN.md)). Từ 1 link YouTube:

1. Tải **video gốc** (mp4).
2. Tách beat như bây giờ, rồi ghép thành **video karaoke**: hình của video gốc, tiếng là beat (không lời).
3. Hát theo video karaoke ngay trên trang (micro của trình duyệt), có thể hát nhiều lần.
4. **Chấm điểm** mỗi lần hát bằng cách so với **giọng ca sĩ gốc**, tức phần lời Demucs đã tách ra (`removed`). Phần đó
   lấy từ chính video gốc.

Chạy hết trên máy này. Không cần cài thêm gì: venv tách beat đã có librosa (đo cao độ), yt-dlp (tải video),
ffmpeg (ghép). Whisper của studio (`models/venvs/whisper`) dùng cho lời bài hát nếu cần (K5).

## Luồng trên UI

```
Dán link ─► [Lấy video] ─► video.mp4 + source.mp3 (nhạc lấy từ video, không tải 2 lần)
                         └► [Tách beat] ─► beat.mp3 + removed.mp3 (giọng gốc) + karaoke.mp4 (hình gốc + beat)
                                                     │
                     [🎤 Hát] ── phát karaoke.mp4, thu micro ──► takes/<n>.webm ─► [chấm điểm] ─► điểm + biểu đồ
```

Thẻ của mỗi bài có thêm 3 nút xem: **Video gốc** · **Video karaoke** · **Các lần hát** (điểm, nghe lại, tải về).

## Chấm điểm (K4)

So **giọng của bạn** với **giọng gốc** (`removed.wav`) theo từng khung 10 ms. Đo cao độ bằng `librosa.pyin`.
Thang điểm 0–100 gồm 3 phần:

| Phần | Cách tính | Trọng số |
|---|---|---|
| **Cao độ** (nhân với tỉ lệ *đủ bài* khi cộng tổng: bỏ 1/3 bài thì phần cao độ cũng mất 1/3) | Những chỗ cả hai cùng đang hát: lệch bao nhiêu cent so với giọng gốc. Hát thấp / cao hơn đúng 1 quãng tám vẫn tính là đúng, vì nam hát bài nữ hay ngược lại. ≤ 50 cent = trọn điểm, ≥ 200 cent = 0 | 60 % |
| **Nhịp** | Bắt đầu / dứt câu có khớp giọng gốc không (cho lệch ± 0,3 giây) | 25 % |
| **Đủ bài** | Thời gian giọng gốc có hát mà bạn cũng hát (± 0,3 giây). Tính theo thời gian chứ không theo câu, vì rap ít chỗ nghỉ | 15 % |

- **Độ trễ:** micro và loa luôn trễ vài trăm ms. Trước khi chấm, tự dò độ lệch (tối đa ±1 giây) bằng cách so đường
  năng lượng 2 giọng rồi bù vào.
- **Kết quả:** tổng điểm + 3 điểm thành phần + biểu đồ 2 đường cao độ (gốc / của bạn) + những đoạn lệch nhiều nhất
  (vd "0:42–0:51 thấp hơn ~1 cung").
- **Giới hạn cần nói rõ trên UI:**
  - **Bài rap / nói:** trên trang hát có ô **Chấm cao độ**, bỏ chọn thì chỉ chấm *nhịp + đủ bài* (60 % / 40 %), rồi bấm
    *Chấm lại*. Không tự đoán: đo trên 2 bài thật, bài rap có autotune ("Ngã 3 Nghị Lực") lại giữ nốt đều hơn bài hát
    pop ("Mưa Đá 2.0"), nên kiểu đoán "ít nốt giữ = rap" sai.
  - Giọng gốc là bản Demucs tách ra. Có bè, hợp xướng thì đường cao độ gốc bị nhiễu, điểm kém chính xác.
  - **Phải đeo tai nghe:** loa ngoài lọt vào micro thì cả beat bị tính là giọng của bạn.

## Thu âm trong trình duyệt (K3)

- **Nghe giọng mình khi hát** (như dàn karaoke): micro → tai nghe qua Web Audio (`AudioContext` độ trễ thấp), có thanh
  **Giọng**, **Vang** (echo 120 ms kiểu karaoke), **Nhạc**; nút **Thử micro** để nghe và chỉnh trước khi hát (không thu; bấm **Bắt đầu hát** là tự tắt thử micro, nút bị khoá lúc đang hát, dừng hát thì micro tắt).
  Cài đặt nhớ theo trình duyệt. Vang chỉ để nghe: bản thu gửi đi chấm là tiếng micro thô. Trang hiện độ trễ nghe lại;
  tai nghe **Bluetooth** trễ 150–250 ms (nghe giọng mình bị dội), nên dùng tai nghe có dây. Không đeo tai nghe thì tắt ô
  *Nghe giọng mình*, không loa sẽ hú.

- `getUserMedia` + `MediaRecorder` (webm/opus), tắt xử lý giọng nói của trình duyệt: `echoCancellation: false`,
  `noiseSuppression: false`, `autoGainControl: false`. Mấy bộ lọc này làm méo cao độ.
- **Micro chỉ chạy trên trang an toàn:** `http://127.0.0.1:8080` trên máy này, hoặc địa chỉ **https** của tunnel.
  Mở bằng **IP LAN `http://192.168.x.x`** (điện thoại cùng Wi-Fi) thì trình duyệt **chặn micro**. Trường hợp đó, trang
  hiện hướng dẫn và nút *Tải bản thu lên* (ghi âm bằng app khác rồi gửi file).
- Bắt đầu thu và bắt đầu phát video cùng lúc. Ghi lại vị trí video lúc bắt đầu, để biết lần hát khớp đoạn nào nếu
  bạn bấm hát giữa chừng.

## Các bước

| Bước | Nội dung | Trạng thái |
|---|---|---|
| **K1** | Tải video: `beat_fetch` chế độ video. yt-dlp `bv*[height<=1080]+ba`, ghép mp4, ≤ 15 phút, ≤ 500 MB → `video.mp4`; `source.mp3` lấy từ âm thanh của video. Nút *Lấy video* / *Lấy video + tách beat*. Bài đã có nhạc thì vẫn lấy thêm video được. Schema `beat`: thêm `video` | ✅ 2026-12-01 |
| **K2** | Video karaoke: sau mỗi lần tách, nếu có `video.mp4` → `karaoke.mp4` (giữ nguyên hình `-c:v copy`, tiếng = beat, AAC). Xem / tải *Video gốc*, *Video karaoke* trên thẻ bài. API `/api/beat/<id>/file/video|karaoke` (hỗ trợ tua) | chưa làm |
| **K3** | Trang hát `#/beat/<id>/sing`: video karaoke + nút 🎤 Bắt đầu / Dừng, đồng hồ, mức micro, nhắc đeo tai nghe. Gửi bản thu `PUT /api/beat/<id>/takes` (raw body, ≤ 30 MB, webm/ogg/m4a/mp3/wav) → `takes/<n>.webm` + `takes/<n>.json` (bắt đầu từ giây nào). Không có micro → nút tải file lên | chưa làm |
| **K4** | Chấm điểm: `studio/tools/karaoke_score.py` (chạy trong venv tách beat, librosa). Cao độ giọng gốc tính 1 lần, cache `ref_pitch.npz`. Tác vụ nền `beat_score` (CPU, ~10–30 s / bài 4 phút) → `takes/<n>.score.json` (schema `karaoke_score`). Tự nhận bài rap (ít khung có cao độ) → chỉ chấm nhịp + đủ bài. Test bằng giọng giả (sóng sin đúng / lệch / trễ) | chưa làm |
| **K5** | Kết quả trên UI: điểm lớn + 3 thành phần, biểu đồ 2 đường cao độ (SVG vẽ tay, không thư viện), đoạn lệch nhiều nhất bấm vào để nghe; danh sách các lần hát (điểm, ngày, nghe lại, xoá). Nghe lại = giọng bạn + beat trộn sẵn (`takes/<n>.mix.mp3`) | chưa làm |
| **K6** | Lời chạy trên video: chữ từ phụ đề người đăng / lời bạn dán, thời gian từ phụ đề tự động YouTube (`studio/lyrics.py`), tô màu từng chữ, câu sau hiện mờ; toàn màn hình cả lời; Sửa lời (LRC), Canh lời bằng tay (Space), chỉnh lời sớm / trễ; `lyrics.json` (schema `beat_lyrics`), tác vụ `beat_lyrics`, API `/api/beat/<id>/lyrics*`. Bài YouTube chưa có video: nút Lấy video gốc ngay trên trang hát | ✅ 2026-12-01 |
| K7 *(tuỳ chọn)* | Xuất **video bạn hát**: hình gốc + beat + giọng bạn → mp4 để lưu / chia sẻ | chưa làm |

Mỗi bước có test (API trong `tests/test_api.py`, UI trong `tests/ui/unit.mjs`), cập nhật `docs/COMMANDS.md` mục 13 và `MAP.md`.

## Câu hỏi cần chốt

1. **Thang điểm:** 60 % cao độ / 25 % nhịp / 15 % đủ bài như trên? Hay kiểu máy karaoke quán: chỉ cần hát đủ là điểm
   cao (dễ đạt 80–100)? Đề xuất: thang trên. Hiện thêm 1 dòng nhận xét kiểu "Hát đúng tông 78 % thời gian".
2. **Lời bài hát (K6):** làm luôn, hay dựa vào chữ có sẵn trong video? Đề xuất: làm sau K5, vì nhiều MV đã có chữ.
3. **Độ phân giải video:** tối đa 1080p (đề xuất) hay 720p cho nhẹ (~ một nửa dung lượng)?

## Bản quyền

Như phần nhạc: chỉ dùng cho video bạn có quyền. Hát karaoke để tự luyện trên máy mình là dùng riêng. **Đăng lại**
video gốc / video karaoke của người khác thì gần như chắc chắn bị Content ID chặn.

## Kết quả kiểm tra (2026-12-01)

Chấm bằng giọng thật của "Mưa Đá 2.0" (giọng Demucs tách ra), đoạn 0:30–1:00, giả làm bản thu: trễ 0,25 giây + tiếng ồn hồng:

| Bản thu | Tổng | Cao độ | Nhịp | Đủ bài | Độ trễ dò được |
|---|---|---|---|---|---|
| Đúng giọng gốc | 99 | 99 | 100 | 100 | −260 ms |
| Cao hơn 1,5 nửa cung (150 cent) | 60 | 34 | 100 | 100 | −240 ms · "cao hơn ~0,8 cung" ở 0:35, 0:45, 0:55 |
| Chỉ hát nửa đầu (bài rap "Ngã 3", không chấm cao độ) | 46 | — | 49 | 41 | "chưa hát đoạn này" 1:00–1:30 |

Đo cao độ giọng gốc mất khoảng 17 giây cho bài 4 phút (lưu lại, chỉ làm 1 lần mỗi lần tách). Mỗi lần chấm thêm khoảng 5–20 giây.
Chưa có: thử với micro thật trên trình duyệt (bạn hát).

## Lời bài hát (K6) — cách lấy và kết quả đo (2026-12-01)

Thứ tự thử (`./scripts/beat.sh lyrics <id>`, tự chạy sau khi lấy video):

1. **Phụ đề người đăng có thời gian từng dòng** → dùng luôn; thời gian **từng chữ** lấy từ phụ đề tự động (cùng dòng).
   Một cue chứa cả bài lời (gặp ở "Mưa Đá 2.0": cue đầu 73 dòng) chỉ giữ dòng đầu.
2. **Có chữ nhưng không có thời gian** → canh theo phụ đề tự động (so từng âm tiết, bỏ dấu: "uông" = "uống"). Chữ lấy theo
   thứ tự: lời bạn dán ở *Sửa lời* > phụ đề người đăng không có giờ > **lời trong mô tả video** ("Lời bài hát:" … tới
   dòng ►/link). Phần lời ghi 1 lần mà bài hát lại (điệp khúc) được canh thêm vào chỗ hát lại (`align_repeats`); chỗ ca
   sĩ hát mà lời không có (đoạn kết) lấy chữ máy nghe, hiện **chữ nghiêng**.
3. **Chỉ có phụ đề tự động** → dùng chữ máy nghe, cắt câu ở chỗ ca sĩ **thật sự lấy hơi** (độ to của giọng đã tách, 0,3 s
   trước mỗi chữ), câu ~8 chữ. Đo trên "Cách Em 1 Milimet" so với lời thật: điểm cắt đúng F1 0,51 (cắt theo số chữ: 0,19).
4. **Bài tải file lên / video không có phụ đề** → dán LRC, hoặc **Canh lời bằng tay**: nghe bài, bấm Space mỗi khi bắt đầu câu.

Đo trên "Mưa Đá 2.0", lấy 48 dòng có thời gian của người đăng làm đáp án:

| Nguồn thời gian | Lệch đầu câu (trung vị / 90 % / lớn nhất) |
|---|---|
| Phụ đề tự động YouTube + lời đúng | 0,10 s / 0,33 s / 0,6 s |
| Whisper `small` trên giọng đã tách (có / không VAD) | ~76 s / ~90 s / ~110 s → **không dùng** |

Phụ đề người đăng + phụ đề tự động: 94 % câu canh được tới từng chữ, mất khoảng 5 giây (chỉ tải phụ đề, vài KB).

### Sửa 2026-12-01 (sau lần dùng thử đầu)

- **Chấm điểm không chạy** (bản thu bị từ chối "quá ngắn", HTTP 400): webm Chrome / Edge ghi ra không có độ dài (ffprobe
  `N/A`). Giờ mỗi bản thu được ffmpeg ghi lại (không mã hoá lại) trước khi đo. Số lần hát không bao giờ dùng lại sau khi xoá.
- **Nhịp thấp vô lý** (76 cho một bản đúng y giọng gốc): ngưỡng "đang hát" của giọng gốc tính trên cả bài, của bạn trên
  đoạn hát → câu dài ngắn khác nhau. Giờ tính trên cùng đoạn, và đầu / cuối câu nhận cả chỗ giọng bạn dịu hẳn xuống
  (< 45 % độ to thường) → bản đúng y: 100.
- **Lời "Cách Em 1 Milimet" sai chữ, cắt câu loạn**: video không có phụ đề người đăng, chỉ có phụ đề tự động ("thuở âu thơ",
  "tài hiện", cắt theo 12 chữ). Giờ dùng lời trong mô tả video: 49 câu đúng chữ, điệp khúc hát lại được canh thêm, câu đầu
  khớp giọng thật trong 0,2 s.
- Tạo lại lời → **độ lệch lời về 0** (độ lệch cũ chỉnh cho bộ lời cũ).

### Người hát, cửa sổ chấm điểm, lịch sử (2026-12-01)

- Trang hát có ô **🎤 Người hát** (trình duyệt nhớ tên lần trước; để trống = "Khách"). Tên lưu trong `takes/<n>.json`
  (`singer`), đổi được sau bằng nút ✏ cạnh mỗi lần hát (`PUT /api/beat/<id>/takes/<n>/singer`).
- Dừng hát → **cửa sổ Chấm điểm**: các bước đang chấm, rồi điểm chạy từ 0 tới số điểm **/100**, lời khen theo mức
  (≥ 90 Xuất sắc · ≥ 80 Rất hay · ≥ 65 Khá · ≥ 50 Cố lên), 3 thanh Cao độ / Nhịp / Đủ bài, nút *Hát lại*.
- Tab *Tách beat* → thẻ **Lịch sử karaoke** (`GET /api/beat-history?day_from=&day_to=&singer=`): mọi lần hát của mọi bài,
  lọc theo **ngày hát** (Hôm nay / 7 ngày / 30 ngày / Tất cả hoặc từ ngày … đến ngày) và người hát; bảng **điểm trung bình
  theo người hát** (số lần, đã chấm, TB, cao nhất, lần cuối — TB chỉ tính lần đã chấm), bấm tên để lọc.

### Micro nghe nhỏ (2026-12-01)

Hai bản thu thật đầu tiên: trung bình −42 dB / −39 dB (micro laptop, đã tắt tự chỉnh âm lượng của trình duyệt để chấm cho
đúng). Thanh *Giọng* cũ tối đa ×2 (+6 dB) → giọng trong tai nghe nhỏ hơn nhạc ~20 dB, và bản *nghe lại* gần như mất giọng.
- **Tự cân giọng** (mặc định bật): đo micro mỗi 0,2 s (4 s gần nhất, bỏ tiếng ồn phòng), tự tăng tới ≈ −20 dB, tối đa
  +21,6 dB, không bao giờ giảm. Sau đó nén (−26 dB, 4:1) và chặn đỉnh (−3 dB) nên hát to không vỡ tiếng. Thanh *Giọng*
  0…×3 thêm vào mức đó; *Nhạc* mặc định 0,7. Trang hiện "micro −40 dB · tự tăng +20 dB"; micro quá nhỏ thì nhắc tăng
  *Mức micro* trong Windows. Chỉ để nghe: bản thu gửi đi chấm vẫn là tiếng gốc.
- **Bản nghe lại** (`takes/<n>.mix.mp3`): giọng được lọc ù (80 Hz), nén nhẹ, chuẩn độ to −16 LUFS trước khi trộn với beat
  (×0,7) → 2 bản thu trên: −42 / −39 dB → bản trộn ≈ −18 dB. Bản trộn cũ làm lại bằng *Chấm lại*.

### Nhạc nhỏ · micro rè / rú · loa ngoài trễ (2026-12-02)

1. **Nhạc karaoke nhỏ:** beat (bỏ lời) to −15 LUFS, bản gốc −12,5 / −12,6 LUFS, cộng thanh *Nhạc* mặc định 0,7 (−3 dB) →
   nhỏ hơn nghe trên YouTube 5–6 dB. Giờ `karaoke.mp4` (và `karaoke.m4a` cho bài không có video) được nâng tới −12 LUFS
   (+3 dB ở 2 bài thử, tối đa +6, chặn đỉnh −1 dB); *Nhạc* mặc định 1,0. Chữ lời to hơn (tự to theo màn hình).
2. **Micro rè và rú:** bản thu #1 có tiếng ồn phòng 0,008 (−42 dB), trên ngưỡng 0,002 → *Tự cân giọng* tưởng là giọng
   và nâng ×8–12: rè = tiếng ồn bị nâng, rú = loa lọt vào micro rồi lại nâng (vòng hú). Giờ:
   - đo tiếng ồn nền liên tục (10 % nhỏ nhất của 6 s gần nhất); giọng = to hơn nền 3 lần; mức tăng ≤ ×6 và không cho
     tiếng ồn vượt −40 dB (phòng ồn như bản #1: không tăng);
   - **cổng chặn ồn**: không hát thì giọng trong tai nghe xuống −26 dB (mở ngay khi hát, đóng sau 0,3 s);
   - **phát hiện rú**: 1 âm thuần cao hơn phần còn lại ≥ 45 dB, giữ nguyên tần số 0,8 s → tự tắt *Nghe giọng mình* + báo;
   - chọn **🎧 Tai nghe / 🔊 Loa ngoài**: loa ngoài thì không phát giọng mình ra loa, và bật chống vọng của trình duyệt
     để tiếng loa không vào bản thu (không thì beat bị chấm như giọng bạn).
3. **Loa ngoài trễ hơn tai nghe:** loa (nhất là Bluetooth) trễ 100–300 ms; trình duyệt chỉ biết phần hệ điều hành báo,
   nên chữ / hình chạy trước tiếng. Ở chế độ *Loa ngoài* có nút **Đo độ trễ loa**: phát 3 tiếng bíp, micro nghe lại (cùng
   đồng hồ AudioContext) → lời chờ thêm phần trễ trình duyệt không biết. Điểm chấm tự bù độ trễ (± 1 s) nên không đổi.
   Giọng mình nghe qua loa Bluetooth luôn bị dội → đeo tai nghe có dây là cách duy nhất nghe giọng mình không trễ.
