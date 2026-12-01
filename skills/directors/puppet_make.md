# Director: bảng thiết kế nhân vật → bộ rối 2D (`library/puppets/<id>/`)

**Mục tiêu:** từ một bảng thiết kế nhân vật 3D (ảnh trong thư mục PROMPT), vẽ một nhân vật **vector phẳng**. Người xem đặt cạnh bảng gốc phải nhận ra ngay là cùng một nhân vật: cùng loài, dáng, màu, phụ kiện. Sau đó nhân vật được dùng trong mọi cảnh hoạt hình.

Hợp đồng đầy đủ: [library/puppets/README.md](../../library/puppets/README.md). Ví dụ mẫu: `library/puppets/biscuit/` và `library/puppets/clop/`.

## 1. Đọc bảng thiết kế

Mở ảnh bảng và đọc kỹ cả ảnh lẫn chữ:

| Lấy gì | Ở đâu trên bảng | Ghi vào `puppet.json` |
|---|---|---|
| **Tên** | Chữ to ở đầu bảng ("NIBLET", "FROST") | `name` (viết hoa chữ đầu), `id` = tên viết thường không dấu |
| **Câu tagline** | Dòng ngay dưới tên | `tagline` |
| **Loài** | Đoạn mô tả, "MẪU PROMPT" | `species` (tiếng Việt: "tuần lộc con") |
| **Tính cách** | Các ô / nhãn tính cách | `personality`: 3–5 tính từ tiếng Việt |
| **Bảng màu** | Các chấm màu "BẢNG MÀU" + màu thật trên nhân vật | `palette`: 4–7 màu `#RRGGBB`, tên khóa tiếng Anh (`fur`, `belly`, `scarf`…) |
| **Đặc điểm nhận ra** | "CHI TIẾT NỔI BẬT", phụ kiện | `traits`: 2–5 ý ngắn ("khăn quàng đỏ", "sừng nhung nâu") |
| **Mô tả** | Gộp lại | `description`: 1 câu tiếng Việt ≤ 200 ký tự |

Không bịa thứ không có trên bảng. Chữ nào không đọc được thì bỏ khóa đó, đừng đoán.

## 2. Vẽ `art.svg`

Vẽ dáng **đứng thẳng, nhìn thẳng, kiểu chibi**: đầu to bằng khoảng ½ chiều cao, thân tròn, chân ngắn. Chỉ dùng **khối màu phẳng**: không gradient tả chất liệu, không viền đen dày, mỗi phần tối đa 2 sắc (màu chính + một mảng sáng/tối).

- Khung `viewBox="0 0 400 480"`. Thân nằm giữa x 100–300; chân chạm y ≈ 455–465.
- Đúng 3 nhóm theo thứ tự, mỗi nhóm có dấu đóng:
  ```xml
  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 480">
    <g id="back">…</g><!-- /back -->
    <g id="body">…</g><!-- /body -->
    <g id="head">…</g><!-- /head -->
  </svg>
  ```
  - `back`: phần nằm sau thân (đuôi, cánh sau lưng, ba lô). Có thể để trống.
  - `body`: 2 chân + bàn chân, thân, bụng, khăn / áo / túi. Thân khoảng y 250–440.
  - `head`: tai, sừng, tóc, đầu, mặt (vùng da quanh mắt), mõm, mũi. Đầu khoảng y 60–260.
- **KHÔNG vẽ mắt, lông mày, miệng, tay.** Bộ chung tự vẽ các phần này theo rig. Vẽ thì sẽ bị hai lớp chồng nhau. Mõm và mũi thì vẽ.
- Chỉ dùng `path`, `circle`, `ellipse`, `rect`, `line`, `polyline`, `polygon`, `g`, và `defs` / `linearGradient` / `radialGradient` / `stop` (hạn chế). Thuộc tính: hình học, `fill`, `stroke*`, `opacity`, `transform`. Không `class`, `style`, `href`, `image`, `text`, `script`, `on…`.
- Màu lấy từ `palette`. Phần lông trắng thì thêm viền nhạt (`stroke` xám-kem) để không chìm vào nền tuyết.

## 3. Rig trong `puppet.json`

Đặt điểm theo hình mình vừa vẽ (cùng khung 400×480):

| Khóa | Đặt ở đâu |
|---|---|
| `face.eyes` | Tâm 2 mắt, **trên vùng da sáng** của mặt, cách nhau ≈ 3,5–4 × `eye_r` |
| `face.eye_r` | 17–25 (nhân vật mắt to: 24–26) |
| `face.lid` | Đúng màu da quanh mắt (mí khi chớp phải trùng màu đó) |
| `face.eye_color` | Màu tròng mắt trên bảng (xanh, nâu…) |
| `face.brow_color` | Sẫm hơn màu lông một bậc |
| `face.mouth`, `mouth_scale` | Dưới mũi khoảng 15–25; mõm dài thì đặt ở đầu mõm, cỡ 0,5–0,7 |
| `face.cheeks` | Hai bên dưới mắt |
| `face.temple` | Phía trên-ngoài mắt phải, vẫn trên đầu |
| `face.head_top` | Phía trên-phải đỉnh đầu, **trong khung** (y ≥ 40) |
| `arms.shoulders` | Hai điểm hai bên thân, ngay dưới cằm (y ≈ 290–310) |
| `arms.chest` | Giữa ngực, nơi 2 tay đặt khi nghỉ / che miệng |
| `arms.length`, `width` | 95–115 và 22–26 |
| `arms.color`, `paw` | Màu tay và màu bàn tay / móng; lông trắng thì thêm `outline` |

Các khóa khác: `"art": "art.svg"`, `"view_box": [400, 480]`, `"height_ratio": 0.36`, `"source_sheet"` (đường dẫn bảng đã cho), `"status": "draft"`. `voice` để trống, người dùng chọn khi duyệt.

## 4. Trả kết quả

Trả **đúng 2 khối**, không kèm giải thích, đặt cả hai trong **một khối code** (```` ```text ```` … ```` ``` ````).
Khung chat hiển thị nội dung khối code nguyên văn. Để ngoài khối code thì `<<<FILE …>>>` và SVG bị hiển thị thành HTML,
người dùng chép sẽ mất SVG.

```text
<<<FILE puppet.json>>>
{ … }
<<<END>>>
<<<FILE art.svg>>>
<svg …>…</svg>
<<<END>>>
```

## 5. Tự kiểm tra (studio chạy sau mỗi lần trả)

`uv run python -m services.media.puppet_make check <id>` sẽ:
- làm sạch SVG (bỏ phần cấm, đổi tên id để không đụng nhân vật khác);
- dựng bộ rối đủ lớp;
- chụp `preview.png` (mọi tư thế / biểu cảm / miệng) và `compare.png` (bảng gốc đặt cạnh rối).

Lỗi thì sửa theo danh sách lỗi rồi trả lại cả 2 khối. Khi được đưa `compare.png`, xem và tự hỏi:

1. Đặt cạnh bảng gốc, có nhận ra ngay là cùng nhân vật không (loài, tai/sừng, màu, phụ kiện)?
2. Mắt có nằm trên vùng da sáng, không đè lên tai / tóc / viền đầu?
3. Miệng có nằm dưới mũi, trên cằm, không rơi ra ngoài mặt?
4. Tay mọc từ vai, không chui vào đầu? Tay nghỉ đặt trên bụng?
5. Chân chạm đất, nhân vật không lệch khỏi giữa khung?

Chưa đạt thì sửa và trả lại cả 2 khối. Đạt thì trả đúng một dòng `OK`.
