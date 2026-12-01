# ADR-0056: Truyện dài chấm "câu ngắn" theo tỉ lệ câu dài, giữ ngưỡng 25 âm tiết

> Ngày: 2026-12-09 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt 2026-12-09** ("Duyệt, làm code", trong chat)

## Bối cảnh

QA kịch bản (`services/qa/qa_script.py`, mục 5; rubric `skills/meta/reviewer.md`) cho 10 điểm "câu ngắn":
- câu nào dài hơn 25 âm tiết (`SENTENCE_MAX["vi"]`; tiếng Anh 20 từ) thì có một WARN;
- mỗi câu dài trừ 3 điểm, nên 4 câu dài là mất trọn 10 điểm;
- đạt khi được ≥ 85 điểm (`pipelines/shorts-viral.yaml`, SPEC P1).

Vì sao giữ ngưỡng 25: 25 âm tiết ÷ 4,75 âm tiết/giây ≈ 5 s, tức một hơi đọc tự nhiên của giọng TTS và vừa một dòng phụ đề
trên điện thoại. Câu dài hơn thì giọng đọc dễ ngắt sai chỗ, phụ đề bị cắt giữa câu, người nghe dễ mất mạch. Nghe truyện
cũng cần câu ngắn như video kiến thức, nên ngưỡng không có lý do để đổi.

Cái không hợp với truyện dài là **cách trừ điểm theo số câu tuyệt đối**. Luật được đặt cho video 60 s, khoảng 20 câu:
4 câu dài ở đó là khoảng 20 % số câu. Truyện dài 181–720 s ([ADR-0050](0050-long-story-video.md)) có 100–300 câu, nhưng
vẫn mất trọn 10 điểm chỉ vì 4 câu dài.

Đo trên kịch bản thật (`projects/*/script.json`, tiếng Việt, đếm bằng `_sentences` + `count_units` của QA):

| Kịch bản | Thời lượng | Số câu | Câu > 25 âm tiết | Tỉ lệ | Điểm hiện nay |
|---|---|---|---|---|---|
| 54 video ngắn (0001–0060) | 27–60 s | 13–38 | 0 (2 video có 1 câu) | 0–5,6 % | 10 (2 video: 7) |
| 0054 (truyện dài) | 720 s | 301 | 0 | 0 % | 10 |
| 0061, lần viết 2 | 720 s | 220 | 6 | 2,7 % | **0** |
| 0061, lần viết 1 | 720 s | ~200–250 | 66 | ~30 % | 0 |

Ở 0061, lần viết 1 được 74/85 điểm. QA trượt thì bước script viết lại cả 6 chương, tốn khoảng 20 phút mỗi lần,
và cũng có thể hết quota như lần trước. Lần viết 2 chỉ có 2,7 % câu dài nhưng vẫn mất cùng 10 điểm như lần 1.

## Quyết định

1. **Ngưỡng giữ nguyên**: 25 âm tiết (tiếng Việt) / 20 từ (tiếng Anh). Mỗi câu dài vẫn có một WARN nêu tên section,
   để model biết chỗ cần sửa.
2. **Chỉ truyện dài** (`chapters.is_long(job)`: truyện lẻ 📖 > 180 s) chấm theo tỉ lệ, quy về một video 20 câu:

   `điểm = max(0, round(10 − 3 × số câu dài × 20 / tổng số câu))`

   Với video khoảng 20 câu, công thức này cho đúng điểm như cách trừ hiện nay. Ví dụ với truyện dài:

   | Câu dài | Tỉ lệ | Điểm |
   |---|---|---|
   | 6 / 220 (0061 lần 2) | 2,7 % | 8 |
   | 11 / 220 | 5 % | 7 |
   | 22 / 220 | 10 % | 4 |
   | ≥ 35 / 220 | ≥ 16 % | 0 |

3. **Video ngắn, series, hoạt hình và video tiếng Anh dưới 180 s giữ nguyên** cách trừ 3 điểm mỗi câu. Test nguồn của
   QA không đổi phép kiểm tra nào (quy tắc 13).
4. **Rubric** `skills/meta/reviewer.md` ghi thêm một dòng: truyện dài chấm theo tỉ lệ (trên mỗi 20 câu). File này là file
   tĩnh của baseline, nên thêm một mục vào `STATIC_PATCHES` (`tools/port/layout.py`).

## Hệ quả

- 0061 lần 2 sẽ được 8/10 thay vì 0/10 ở mục này. Nó có qua 85 hay không còn tùy các mục khác (độ dài ±10 %,
  khoảng cách curiosity beat, lặp cụm…); ADR này không nới mục nào khác.
- Một kịch bản có nhiều câu dài (0061 lần 1: khoảng 30 %) vẫn mất trọn 10 điểm như trước.
- Video ngắn và golden của QA không đổi.
- Hằng số "20 câu" nằm cạnh `SENTENCE_MAX` trong `qa_script.py`. Đổi nó thì cần ADR mới.

## Phương án đã cân nhắc

| Phương án | Vì sao không chọn |
|---|---|
| Giữ nguyên (trừ 3 điểm mỗi câu) | Truyện dài gần như luôn mất trọn 10 điểm, kể cả khi chỉ 1–3 % số câu dài; một lần QA trượt là viết lại cả 6 chương |
| Nâng ngưỡng lên 30–35 âm tiết cho truyện | Câu 30–35 âm tiết là 6–7 s một hơi: TTS ngắt sai chỗ, phụ đề phải cắt; đổi cả chất lượng nghe chứ không chỉ cách chấm |
| Bỏ mục này với truyện dài | Mất tín hiệu duy nhất bắt được kịch bản đầy câu dài như 0061 lần 1 |
| Bước chỉnh độ dài theo chương (sửa 2026-12-09) tách luôn câu dài | Thêm việc cho model ngoài độ dài; chủ dự án đã chọn không yêu cầu sẵn câu ≤ 25 trong prompt viết chương. Có thể làm sau, bằng ADR riêng, nếu tỉ lệ câu dài vẫn cao |
| **Chấm theo tỉ lệ, chỉ truyện dài (chọn)** | Giữ ngưỡng nghe tốt, giữ nguyên video ngắn, bỏ việc trừ điểm quá nặng cho truyện 100–300 câu |
