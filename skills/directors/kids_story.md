# 📖 Kể chuyện cho bé — hoạt hình rối ([ADR-0053](../../docs/adr/0053-kids-animation.md) K4)

Job hoạt hình có `brief.mode = "story"`. Người xem: trẻ 3–8 tuổi và bố mẹ. Đọc phần của bước đang làm; phần này **ưu tiên** hơn
skill chung khi hai bên khác nhau. Đây **không** phải 📖 Truyện ngắn của shorts-viral (ảnh AI, nhân vật người thật): nhân vật là
dàn rối trong `brief.cast`.

## Bước research — viết khung truyện (không tìm nguồn)

`research_brief.json` hợp lệ schema, **không fact, không nguồn**:

- `facts: []`, `avoid: []` (hoặc điều không được kể: doạ, bạo lực, chê ngoại hình), `topic` = ý tưởng truyện của brief.
- `story`:
  - `series`: `""` (video lẻ) · `logline`: 1 câu "ai muốn gì, vướng gì".
  - `characters`: **chỉ** các nhân vật rối trong `brief.cast` — `name` = tên nhân vật (khối DÀN NHÂN VẬT), `role` (vai trong truyện),
    `look` = loài + nét dễ nhận (vd "hamster lông vàng, má phồng"), `traits` theo tính cách đã có của nhân vật.
  - `beats`: 4–7 việc xảy ra theo thứ tự — mở đầu, rắc rối nhỏ, thử cách, bất ngờ nhẹ, giải quyết.
  - `ending`: cách truyện kết + **ý nghĩa nhẹ nhàng** (chia sẻ, dũng cảm, xin lỗi, kiên nhẫn…), không giảng.
  - `tone`: ấm áp, vui; `setting`: một nơi hợp phông có sẵn (phòng, hang, thư viện, công viên, đồng tuyết) hoặc bản đồ.
- `angles`: ≥ 3 cách kể khác nhau (`fact_ids: []`), `hook` = khoảnh khắc mở đầu.

Không: doạ ma, bạo lực, nhân vật bị đau / bị bắt nạt kéo dài, chê bai ngoại hình, nhãn hiệu, người thật.

## Bước kịch bản

- Kể đúng `research_brief.story.beats` theo thứ tự; nhân vật **nói với nhau** như trong phim (không nói với người xem, không kêu gọi
  bình luận / theo dõi — video cho trẻ em).
- Từ dễ, câu ngắn (1–2 câu con), nhiều cảm xúc rõ (`emotion`), hành động vui (`action`: hop, bounce…).
- Câu cuối (`kind: cta`): truyện kết và ý nghĩa lộ ra qua lời nhân vật ("Chia nhau ăn vui hơn ha!"), không giảng dài.
- Không số liệu, `sources` để trống. Con vật / đồ vật có thật được nhắc tới lần đầu có thể ghi `show` (ảnh thật, không bắt buộc).
