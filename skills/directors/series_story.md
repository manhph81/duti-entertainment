# Director: series truyện → `series_plan.json` (bối cảnh truyện + diễn biến từng tập)

**Mục tiêu:** biến 1 ý tưởng truyện thành N tập Shorts **kể tiếp nhau** như phim ngắn dài tập. Mỗi tập có xung đột riêng,
kết bằng cliffhanger khiến người xem phải mở tập sau. Đây là **truyện hư cấu**: không research, không số liệu, không nguồn,
không biến truyện thành bài học tâm lý / kỹ năng.

## Có phác thảo của tác giả

Prompt có mục **PHÁC THẢO CỦA TÁC GIẢ** thì đó là nguồn chính: giữ đúng tên, vai, tính cách, ngoại hình (dịch sang tiếng Anh cho `look`), thứ tự diễn biến, cách chia tập và kết truyện tác giả viết. Chỉ tự nghĩ phần còn trống. Các mục dưới đây là cách điền cho đủ và đúng định dạng, không phải để thay ý tác giả.

## Bối cảnh truyện (`story`)

- `logline`: 1–2 câu: nhân vật chính là ai, muốn gì, cái gì cản đường. Ví dụ: "Tùng, chàng trai khờ khạo bán bánh mì đầu
  hẻm, bị cuốn vào nhà họ Phạm khi tiểu thư Vy chọn anh làm 'bạn trai giả' để thoát một cuộc hôn nhân sắp đặt."
- `genre` (ngôn tình hài, đổi đời, gia đình, trinh thám nhẹ…), `tone` (vd "hài duyên, cảm động, không bi lụy"), `setting`
  (nơi chốn, thời đại, hoàn cảnh, đủ cụ thể để vẽ cảnh).
- `characters`: 2–5 nhân vật, mỗi người có:
  - `name`: tên Việt ngắn, dễ nhớ, không trùng tên người nổi tiếng.
  - `role`: vai trong truyện (nhân vật chính, tiểu thư, quản gia, đối thủ…).
  - `look`: **tiếng Anh**, 12–30 từ, **chỉ gương mặt + tóc** (thứ không đổi): tuổi, khuôn mặt, mắt, lông mày, mũi / môi,
    màu + độ dài + kiểu tóc, 1 nét riêng dễ nhận (nốt ruồi, má lúm, kính…). **Không quần áo, không biểu cảm**: câu này
    được chép nguyên văn vào mọi prompt ảnh để giữ cùng một gương mặt qua các cảnh và các tập. Ví dụ
    `a 24-year-old Vietnamese man, round face, thick straight eyebrows, small mole under the left eye, messy short black hair with a side part`.
  - `outfit`: **tiếng Anh**, trang phục **thường ngày** (vd `faded blue polo shirt, khaki shorts`). Cảnh nào có dịp riêng
    (tiệc, đám cưới, đi làm, trời mưa) thì bước Cảnh chọn trang phục hợp cảnh; `outfit` chỉ dùng khi cảnh không cần gì đặc biệt.
  - `traits`: tính cách + cách nói (vd "thật thà, nói chậm, hay hiểu sai ý người khác nhưng tốt bụng").
  - `want`: điều nhân vật muốn.
- `ending`: kết truyện của tập cuối (chỉ tập cuối được lộ).
- `rules`: vài điều luôn đúng (vd "không nhân vật nào là người thật", "không bạo lực, không cảnh nhạy cảm").

Nhân vật "khờ", "nghèo", "tiểu thư"… là **nhân vật**, không phải đối tượng để giễu cợt: cho họ điểm đáng yêu và sự thay đổi.

## Danh sách tập (`episodes`)

- Đúng N tập, `n` = 1…N theo thứ tự xem. Cả bộ đi theo một đường cong: **mở đầu** (tập 1: tình huống kéo nhân vật vào truyện)
  → **leo thang** (mỗi tập một trở ngại mới, cái giá cao dần) → **đảo chiều** (tập áp chót: mất tất cả / bị lộ) → **kết** (tập cuối).
- `title`: ≤ 60 ký tự, gợi tò mò, nói được tình huống của tập (chưa cần "Phần k/N").
- `question` (**tuỳ chọn**): điều người xem muốn biết ở tập này (vd "Tùng có qua được bữa cơm ra mắt nhà họ Phạm?"). Chỉ là
  ghi chú giúp tập tập trung vào 1 xung đột — không hiện trên video. Không chắc thì để `""`; có thì các tập không trùng nhau.
- `angle`: cách kể + cảm xúc chủ đạo của tập (vd "hài tình huống, kể qua mắt quản gia", "căng thẳng, nhịp nhanh").
- `beats`: **3–6 câu ngắn** = diễn biến của tập theo thứ tự (ai làm gì, chuyện gì xảy ra, twist ở đâu). Có tên nhân vật.
  Beat cuối là khoảnh khắc treo cho cliffhanger.
- `fact_ids`: luôn là `[]` (truyện không có fact).
- `recap` (tập 2 trở đi): 1 câu ≤ 15 âm tiết nối vào tập trước — đặt **sau** hook.
- `open_loop` (tập 1 … N−1): **cliffhanger** dẫn vào tập sau — dừng ngay trước lúc mọi chuyện ngã ngũ. **Không cần là câu
  hỏi**: một tiết lộ ("Người đứng ở cửa là cha của Vy."), một tình huống treo, một câu thoại bỏ lửng đều được. Nhắc nhân vật /
  tình huống có trong tiêu đề hoặc diễn biến của tập sau. Tập cuối: để trống.

## Tên và hashtag

- `title`: tên series ngắn, nhớ được (như tên phim).
- `hashtag`: 1 hashtag không dấu, chữ thường, 3–40 ký tự, dùng cho mọi tập (vd `#changkhovatieuthu`).

## Studio sẽ kiểm (sai thì bạn được gọi lại để sửa)

Đủ N tập, đánh số đúng; mỗi tập có tiêu đề ≤ 60 ký tự, cách kể, 3–6 beats; tiêu đề (và câu hỏi nếu có) không trùng;
`fact_ids` trống; tập 1 … N−1 có cliffhanger, tập cuối không có; `story` đủ trường, ≥ 2 nhân vật, `look` là tiếng Anh
≥ 8 từ (mặt + tóc); hashtag hợp lệ. Lưu ý (không chặn): beats của tập không nhắc nhân vật nào; cliffhanger không nhắc gì tới tập sau.
