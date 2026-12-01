# Nhân vật rối 2D — hợp đồng

Mỗi nhân vật nằm trong `library/puppets/<id>/` (id: `a-z 0-9 _ -`). Trang hoạt hình (`services/media/puppet.py`) chèn SVG của nhân vật vào cảnh rồi bật / tắt từng lớp theo lời thoại.

| File | Ai viết | Nội dung |
|---|---|---|
| `puppet.json` | người / agent | Tên, mô tả, bảng nhân vật gốc, giọng VieNeu, bảng màu và **rig**. Kiểm theo `schemas/puppet.schema.json` |
| `art.svg` | người / agent | Hình riêng của nhân vật, gồm 3 nhóm (xem dưới) |
| `puppet.svg` | máy (`sheet`) | SVG đầy đủ đã dựng, chỉ để đọc. Không sửa tay |
| `preview.png` | máy (`sheet`) | Bảng xem trước: 9 tư thế, 12 biểu cảm, 11 dáng miệng |
| `compare.png` | máy (`character-check`) | Bảng thiết kế gốc đặt cạnh rối (4 dáng) |
| `avatar.png` | máy (`sheet` / `avatar`) | Ảnh đứng yên 200×240 cho ô chọn dàn nhân vật ở web UI |

```bash
uv run python -m services.media.puppet sheet            # dựng lại puppet.svg + preview.png của mọi nhân vật
uv run python -m services.media.puppet sheet clop       # chỉ 1 nhân vật
uv run python -m services.media.puppet avatar [id …]    # chỉ vẽ lại avatar.png
```

## art.svg — phần riêng của nhân vật

- Khung `viewBox="0 0 400 480"`. Nhân vật đứng giữa, chân chạm y ≈ 455–465.
- Có đúng 3 nhóm. Mỗi nhóm kết thúc bằng một dấu chú thích:
  ```xml
  <g id="back">…đuôi, phần sau lưng…</g><!-- /back -->
  <g id="body">…chân, thân, túi, khăn…</g><!-- /body -->
  <g id="head">…tai, đầu, mõm, mũi, má…</g><!-- /head -->
  ```
- **Không** vẽ mắt, lông mày, miệng, tay. Bộ dùng chung (`services/media/puppet_kit.py`) vẽ các phần này theo rig.
- Chỉ dùng hình tĩnh (`path`, `ellipse`, `circle`, `rect`, `g`, `defs`, gradient). Trình nạp từ chối `script`, `foreignObject`, `iframe`, `object`, `embed`, `image`, `use`, thuộc tính `on…=`, `href` và `javascript:`, vì SVG được chèn thẳng vào trang render.

## Rig trong puppet.json

```json
"rig": {
  "face": {"eyes": [[x, y], [x, y]], "eye_r": 22, "lid": "#màu-da-quanh-mắt", "eye_color": "#…", "brow_color": "#…",
           "mouth": [x, y], "mouth_scale": 0.9, "tongue": "#…", "cheeks": [[x, y], [x, y]],
           "temple": [x, y], "head_top": [x, y]},
  "arms": {"shoulders": [[x, y], [x, y]], "chest": [[x, y], [x, y]], "length": 105, "width": 24,
           "color": "#màu-tay", "paw": "#màu-bàn-tay", "outline": "#viền (lông trắng)"}
}
```

| Khóa | Dùng cho |
|---|---|
| `eyes`, `eye_r` | Tâm và bán kính 2 mắt; lông mày đặt phía trên |
| `lid` | Màu mí mắt khi chớp / buồn ngủ, nên trùng màu da quanh mắt |
| `mouth`, `mouth_scale` | Tâm miệng và cỡ miệng; nhân vật mõm dài (Noodle) đặt ở đầu mõm, cỡ nhỏ |
| `cheeks` | Má hồng (cười lớn) |
| `temple` | Giọt mồ hôi (lo lắng), dấu giận |
| `head_top` | Chữ z (buồn ngủ), lấp lánh (tự hào) |
| `shoulders`, `chest` | Gốc tay và chỗ tay đặt khi nghỉ / chống hông / che miệng |

## Các lớp mà cảnh dùng được

| Phần | Tên trong `animation.json` |
|---|---|
| **Tư thế** (`pose`) | `rest`, `wave`, `point`, `open`, `cheer`, `shrug`, `hips`, `think`, `cover` |
| **Biểu cảm** (`expression`) | `neutral`, `happy`, `surprised`, `sad`, `angry`, `cry`, `laugh`, `sleepy`, `doubt`, `nervous`, `proud`, `stuffed` (má phồng) |
| **Hành động** (`action`) | `bounce` nhún, `hop` nhảy, `shake` lắc, `nod` gật, `lean` nghiêng, `tremble` run |
| **Vào / ra cảnh** (`enter`, `exit`) | `left`, `right`, `bottom`, `fade`, `pop` |

Mỗi biểu cảm gồm mắt, lông mày, **miệng khi im lặng** và hiệu ứng (nước mắt, mồ hôi, z, dấu giận, má hồng, lấp lánh). Khi nhân vật nói, miệng chạy **theo âm tiết tiếng Việt** (`services/media/viseme.py`): m / b / p khép môi, ph / v môi dưới chạm răng (`fv`), a → `open`, e / ê / i → `ee` (bè, lộ răng), o / ô → `o`, u → `u` (chu môi), ơ / ư → `mid`; tiếng nhỏ mở ít hơn. `anim.lipsync: level` thì miệng theo độ to như cũ. Các khung im lặng dùng miệng của biểu cảm (đang cười thì giữ miệng cười).

Một nhân vật có thể thêm hoặc đổi biểu cảm / tư thế của riêng mình bằng `expressions` / `poses` trong `puppet.json`. Các khóa này ghi đè bản của bộ chung.

## Tạo nhân vật từ bảng thiết kế (thư mục PROMPT)

```bash
./scripts/anim.sh characters                       # các bảng trong thư mục PROMPT + nhân vật đã vẽ từ bảng đó
./scripts/anim.sh character <ảnh bảng> [--note "mắt to hơn"] [--engine chat|claude]
./scripts/anim.sh character --all                  # cả thư mục (bỏ qua bảng đã có nhân vật)
./scripts/anim.sh character-check <id>             # sau khi sửa tay art.svg / puppet.json
./scripts/anim.sh character-approve <id> --voice "Mai Anh"
```

Cách vẽ: [skills/directors/puppet_make.md](../../skills/directors/puppet_make.md).
- Nhân vật mới có `"status": "draft"`, kèm `tagline`, `species`, `personality`, `traits` đọc từ bảng.
- `compare.png` đặt bảng gốc cạnh rối để so.
- Bản nháp không bao giờ ghi đè nhân vật đã duyệt. Bản nháp cũ được giữ ở `versions/<n>/`.

## Nhân vật hiện có

| id | Nhân vật | Bảng gốc (PROMPT) | Giọng |
|---|---|---|---|
| `niblet` | Hamster mê ăn vặt, túi hạt | `goc.jpg` | Trúc Ly |
| `clop` | Lừa xám, giỏ mây | `goc10.jpg` | Thiện Minh |
| `noodle` | Thú ăn kiến, mõm dài, nơ đỏ | `goc20.jpg` | Hải Đăng |
| `summit` | Dê núi trắng, khăn cam | `goc30.jpg` | Mai Anh |
| `biscuit` | Chó con vàng, khăn xanh | `goc5.jpg` | Thùy Dung |
| `frost` *(nháp)* | Tuần lộc con, gạc nhỏ, khăn len đỏ | `goc25.jpg` | — |
| `truffle` *(nháp)* | Heo con, khăn ca rô xanh, móng bùn | `goc14.jpg` | — |
| `ringo` *(nháp)* | Vượn cáo đuôi vòng, dây mặt trời | `goc2.jpg` | — |
| `zip` *(nháp)* | Khỉ sóc, mặt nạ trắng, vòng tay đỏ | `goc15.jpg` | — |
| `cloud` *(nháp)* | Alpaca, khăn len xanh – hồng | `goc8.jpg` | — |

5 nhân vật đầu làm tay ở A1 (đã duyệt). 5 nhân vật nháp được vẽ bằng `puppet_make` ở A2.

## Phông nền

`library/animation/backgrounds/<id>.svg`: `room` (phòng), `burrow` (hang), `library` (thư viện), `park` (công viên), `snowfield` (đồng tuyết).

- Mỗi phông là **một file vuông 1920×1920** dùng cho cả 2 khổ:
  - 9:16 lấy cột giữa x 420–1500, đủ chiều cao;
  - 16:9 lấy đủ chiều ngang, dải y 640–1720.
- Mép tường / sàn ở y ≈ 1400, nên nhân vật đứng ở 80 % khung hình luôn chạm sàn.
- Đồ trang trí chính nằm trong y 700–1340 và x 420–1500. Đồ ở hai bên chỉ khổ 16:9 thấy.
- Vẽ lại bằng `python3 scripts/anim_backgrounds.py library/animation/backgrounds`.
