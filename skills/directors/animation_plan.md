# Director: phân cảnh hoạt hình → `animation.json` (cổng duyệt)

**Mục tiêu:** biến kịch bản hội thoại (`script.json`, có `cast` và `who`) thành các **cảnh** cho bộ dựng rối (`services/media/puppet.py`). Mỗi cảnh xác định:
- phông nào, ai đứng đâu, ai vào / ra lúc nào;
- câu nào ai nói, với mặt, tay, hành động nào;
- người nghe phản ứng ra sao.

Định dạng đầy đủ: `schemas/animation.schema.json` · ví dụ chạy được: `services/media/puppet.py` (`DEMO`) · hợp đồng nhân vật: `library/puppets/README.md`.

## Khung

```json
{"title": "…", "width": 1080, "height": 1920,
 "scenes": [{"background": "burrow", "label": "Hang của Niblet · sáng sớm", "tail": 1.0,
             "characters": [{"puppet": "niblet", "x": 0.3, "expression": "sleepy"},
                            {"puppet": "biscuit", "x": 0.72, "facing": "left", "enter": "right", "enter_line": 0}],
             "lines": [{"section": "l01", "who": 1, "audio": "assets/voice/l01.wav", "text": "<subtitle_text của l01>",
                        "pose": "wave", "expression": "happy", "action": "bounce",
                        "reactions": [{"who": 0, "expression": "surprised", "action": "hop", "at": 0.6}]}]}]}
```

- **Khổ:** `brief.aspect` 9:16 thì dùng 1080×1920 (mặc định), 16:9 thì dùng 1920×1080.
- **`lines[].section`** là id section trong script. **Mỗi section đúng 1 lần, đúng thứ tự** của script.
- **`audio`** luôn là `assets/voice/<section>.wav`; bước giọng đọc (A4) ghi file vào đó.
- **`text`** = `subtitle_text` của section.
- **`who`** là **chỉ số 0-based** trong `characters` của cảnh (0, 1, …), không phải puppet id. Đối chiếu
  `lines[].section` với section cùng id trong `script.json`; nhân vật ở vị trí `who` phải có `puppet` trùng chính xác
  với `script.sections[].who`. `script.json` là nguồn chuẩn: nếu khác người nói, sửa `animation.json` (đặt lại chỉ số
  `who`, hoặc thêm đúng puppet vào cảnh), **không sửa kịch bản**.
- **`pose` / `expression` / `action`** lấy từ section (`pose`, `emotion`, `action`). Chỉ đổi khi thật cần cho cảnh.

## Chia cảnh

- Đổi cảnh khi **nội dung đổi chỗ hoặc đổi chặng**: mở đầu (nơi nhân vật đang ở) → giải thích → bất ngờ cuối. Video 60 s thường có 2–3 cảnh, mỗi cảnh 4–10 câu.
- **Phông có sẵn** (`library/animation/backgrounds/`): `room` phòng · `burrow` hang · `library` thư viện · `park` công viên · `snowfield` đồng tuyết. Chọn phông hợp nhân vật và chủ đề (hang cho hamster, thư viện khi "tra cứu", đồng tuyết cho chuyện mùa đông).
- **`label`** là nhãn nhỏ góc trên ("Hang của Niblet · sáng sớm"), ≤ 40 ký tự, đặt ở cảnh đầu và khi đổi chỗ.
- Tối đa 4 nhân vật một cảnh. Chỉ đưa vào cảnh nhân vật **có nói hoặc có phản ứng** trong cảnh đó.

## Vị trí và chuyển động

- **9:16:**
  - 2 nhân vật: `x` 0.3 và 0.72;
  - 3 nhân vật: 0.2 / 0.5 / 0.8, kèm `"scale": 0.82`.
  - 3–4 nhân vật: chỉ cần ghi `x` theo thứ tự trái → phải. Đầu các nhân vật che nhau thì studio tự xếp hai hàng (hàng trước hai bên, hàng sau cao hơn, đứng giữa) để mặt ai cũng thấy.
- **16:9:**
  - 2 nhân vật: 0.35 / 0.65;
  - 3 nhân vật: 0.25 / 0.5 / 0.75;
  - kèm `"scale": 1.3`.
- Nhân vật bên phải `"facing": "left"` để hai bên nhìn nhau.
- **Vào cảnh:** `"enter": "left" | "right" | "bottom" | "pop" | "fade"`, kèm `"enter_line": <số câu>` để tới đúng lúc câu đó bắt đầu. Dùng khi nhân vật "chạy tới" hoặc "xuất hiện".
- **Ra cảnh:** `"exit"` + `"exit_at"`. Không ghi thì nhân vật ở tới hết cảnh.
- **Mặt lúc mở cảnh:** `characters[].expression` / `pose` (ví dụ `sleepy` trước khi bị gọi dậy).
- **`reactions`:** người nghe phản ứng câu đang nói (ngạc nhiên khi nghe fact, cười khi bị đùa, gật khi đồng ý). Mỗi 2–3 câu nên có 1 phản ứng; `at` = giây sau khi câu bắt đầu.

## Thẻ ảnh thật (không bắt buộc)

- `cards` chỉ dùng ảnh **có nguồn**: `image` (file trong thư mục job), `caption`, `credit`, **`source_url`** (http/https, bắt buộc), `at` / `until`.
- Chưa có ảnh thì **không** thêm thẻ. A8 sẽ lấy ảnh Wikimedia Commons có giấy phép.

## Cách làm

1. Đọc `script.json`, `brief.json` (cast, aspect), `puppet.json` của từng nhân vật.
2. Viết `animation.json` theo khung trên.
3. `uv run python -m services.qa.qa_animation <job>`: phải 0 lỗi chặn. QA kiểm:
   - schema, khổ;
   - phông có thật;
   - nhân vật trong cast, đã duyệt;
   - mỗi câu đúng 1 lần, đúng thứ tự, đúng người nói, audio đúng đường dẫn;
   - tư thế / biểu cảm có thật;
   - thẻ ảnh có `source_url`;
   - cảnh báo khi nhân vật đứng quá gần nhau.
4. Trình bày: bảng cảnh (phông · ai · câu từ–đến) và các phản ứng / lượt vào cảnh. Ghi checkpoint `animation_plan` awaiting_human.
