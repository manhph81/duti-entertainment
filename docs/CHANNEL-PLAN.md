# CHANNEL-PLAN — Kênh là gốc của video và series

Trạng thái: **P1, P2, P3 xong** (2026-11-25). Liên quan: `studio/channel.py`, `docs/COMMANDS.md` mục 4b,
`docs/SERIES-PLAN.md`, `docs/PUBLISH-PLAN.md`.

## 1. Hiện trạng: vì sao kênh "không dính" gì tới video / series

Đường nối **đã có trong code**:

- `brief.channel` của job.
- Series có `settings.channel`.
- Prompt Brief · Góc · Kịch bản · Cảnh · Caption đọc hồ sơ kênh.
- QA kịch bản và caption soát từ cấm, hashtag kênh.
- Giọng đọc lấy theo thứ tự job > nhân vật > kênh.

Nhưng người dùng **không thấy và không dùng được**, vì:

| # | Nguyên nhân | Bằng chứng |
|---|---|---|
| 1 | Kênh duy nhất (`tre-em`) vẫn là **nháp**. Nháp = không áp dụng cho job nào, nên ô "Kênh" trên form tạo video và form tạo series **bị ẩn hẳn** | `library/channels/tre-em/channel.json` `"draft": true` · `ui/js/components/channel/ChannelForm.js` `ChannelSelect` trả `''` khi không có kênh hết nháp |
| 2 | Kênh mặc định trong config là `main`, nhưng không có hồ sơ `main`. Vì vậy job mới không tự gán kênh nào | `config/studio.yaml` `channel.default` · `studio/channel.py` `default_for_new_job` |
| 3 | Hồ sơ "Trẻ em" vẫn là **nội dung mẫu** (khán giả "sinh viên năm 2 hay thức khuya…"). Bỏ nháp lúc này thì prompt sai đối tượng | `channel.json` `audience` |
| 4 | Kênh chỉ là "hồ sơ cho prompt": không dẫn đi đâu khác | xem §2 |

Kết quả: không job nào có `brief.channel`. Series S01–S06 đều không có `settings.channel`.

## 2. Những gì kênh còn thiếu để thành "nơi làm việc"

| Phần | Bây giờ | Cần |
|---|---|---|
| Tạo video / series | Chọn kênh (bị ẩn) là ô cuối form. Khán giả, giọng, nhạc, nhân vật, độ dài nhập lại mỗi lần (series mặc định "Gen Z Việt Nam 18–25") | **Chọn kênh trước**, các ô còn lại **điền sẵn từ kênh**, vẫn sửa được |
| Trang Kênh | Chỉ có form hồ sơ + "Xem prompt" | Danh sách series và video của kênh, nút **Tạo video cho kênh này** / **Tạo series cho kênh này**, số liệu (đã đăng, retention gần nhất) |
| Danh sách Job / Series | Không hiện kênh, không lọc theo kênh | Nhãn kênh trên mỗi dòng + bộ lọc kênh |
| Gán kênh sau khi tạo | Không có | Đổi kênh của job / series **chưa qua bước sáng tạo đầu tiên**. Đã qua thì phải làm lại từ Brief (`studio/invalidate.py`) |
| Bài học (`learnings.md`) | Một file chung cho cả studio | `library/channels/<id>/learnings.md`. Prompt đọc bài học **của kênh** trước, rồi tới bài học chung |
| Đăng bài | `accounts.json` lưu đúng 1 tài khoản mỗi nền tảng cho cả studio | Kênh ghi tài khoản YouTube / Page / TikTok của nó. Khi đăng, mặc định dùng tài khoản của kênh |
| Look ảnh | `visual.look` của kênh. Series truyện giữ style tập 1 | Giữ nguyên. Thêm "mức áp dụng" để series truyện có thể chọn look riêng |

## 3. Mô hình

```
Kênh (library/channels/<id>/channel.json)
 ├─ defaults: audience · duration_s · tts_voice · music · character · engine/model · platforms
 ├─ accounts: {youtube: <channel id>, facebook: <page id>, tiktok: <open_id>}      (P3)
 ├─ learnings.md                                                                     (P2)
 ├─ Series (settings.channel = <id>)  → các tập (job)
 └─ Video lẻ (brief.channel = <id>)
```

Thứ tự ưu tiên, giữ đúng như hiện nay: **ô trên form job / series > kênh > config**. Riêng kênh nháp thì không áp dụng.

## 4. Các bước

### P1: dùng được ngay (nhỏ, không đổi dữ liệu cũ)
1. Form tạo video / series: **ô Kênh luôn hiện, đặt đầu form**.
   - Kênh nháp vẫn hiện trong danh sách nhưng không chọn được, kèm dòng "Hoàn tất hồ sơ → (link trang kênh)".
   - Chưa có kênh nào thì hiện link "Tạo kênh".
2. Chọn kênh xong thì **điền sẵn** khán giả, giọng đọc, nhạc, nhân vật, độ dài từ `channel.defaults`.
   - Ô đã sửa tay thì giữ nguyên.
   - Kênh chưa có `defaults` thì lấy `audience` và `tts_voice` sẵn có.
3. Kênh mặc định: `channel.default` trỏ tới kênh không có hồ sơ thì dùng **kênh duy nhất đã hết nháp** (nếu chỉ có một). Trang Kênh có nút "Đặt làm mặc định" (ghi config qua API, như phần đổi giọng).
4. Trang Kênh liệt kê series + job của kênh.
   - Dùng `channel.explicit_id`, không tính kênh mặc định.
   - Kèm 2 nút tạo, mở form với kênh đã chọn sẵn (`#/create?channel=<id>`, `#/series?new=1&channel=<id>`).
5. Danh sách job / series: nhãn 📺 kênh + lọc theo kênh.
6. Đổi kênh (đã làm):
   - Job: `PUT /api/jobs/{id}/channel {channel, redo}`. Brief chưa xong thì chỉ ghi `brief.channel`. Brief đã xong thì trả 409 nếu
     chưa xác nhận; `redo=true` lưu Brief như sửa tay (`gateway/steps.py`), nên Research → Caption về "chưa làm" và job chờ *Chạy tiếp*.
     Chặn khi runner đang chạy job hoặc job có tác vụ UI.
   - Series: action `set_channel` (`gateway/series_run.set_channel`). Tập chưa làm theo kênh mới; tập đã có job được ghi
     `brief.channel` = kênh cũ (giữ kênh nó được làm).
7. Schema `channel.schema.json`: thêm `defaults` (tuỳ chọn). Hồ sơ cũ vẫn hợp lệ.

### P2: bài học theo kênh (đã làm)
- `studio/learnings.py`: `path(channel)`. `retention.py` ghi vào kênh của job (`brief.channel` / series), job không kênh thì
  ghi vào file chung.
- `prompt_block(stage, job)`: bài học của kênh trước, bài học chung sau, chung một hạn mức ký tự. Kênh khác không đọc.
- UI: trang Kênh → *Bài học từ số liệu thật* (`GET /api/channels/<id>/learnings`).

### P3: tài khoản đăng theo kênh (đã làm)
- "Slot" tài khoản = mã kênh. `studio/publish/tokens.using(<kênh>)` đổi token / Page / `state.accounts` sang slot đó, nên các
  module YouTube / Facebook / TikTok giữ nguyên. Token: `<TÊN>__<KÊNH>` trong `.env` (`YOUTUBE_REFRESH_TOKEN__TRE_EM`…), Page
  Facebook của kênh: `FACEBOOK_PAGE_ID__<KÊNH>` (trống thì dùng `FACEBOOK_PAGE_ID`). Cùng một app cho mọi kênh.
- `accounts.json`: tài khoản chung giữ nguyên chỗ cũ; tài khoản kênh nằm ở `channels.<kênh>.<nền tảng>`.
- Đăng: `connect.account_for(job, nền tảng)` = tài khoản riêng của kênh nếu đã kết nối, không thì tài khoản chung. Bài ghi
  `account: {channel, name}`. Huỷ / đổi giờ / làm mới / ảnh thu nhỏ / link phần tiếp của series dùng đúng tài khoản của bài.
- UI: trang Kênh → *Tài khoản đăng bài của kênh* (`components/publish/accountsFlow.js` dùng chung với Trạng thái). Hộp thoại
  Đăng bài ghi tài khoản sẽ dùng. Danh sách phát YouTube lấy theo tài khoản của job.
- Quota YouTube vẫn tính chung (quota thuộc app / Google Cloud project, không thuộc kênh).

## 5. Test cần có
- `tests/test_channel.py`: `defaults` được form và `job new` dùng; kênh mặc định dự phòng; đổi kênh trước / sau `intake`.
- `tests/test_api.py`: endpoint đổi kênh (guard, 400 khi kênh nháp / không có); danh sách job theo kênh.
- `tests/ui/unit.mjs`: `ChannelSelect` hiện kênh nháp ở dạng bị khoá; prefill không ghi đè ô đã sửa.
