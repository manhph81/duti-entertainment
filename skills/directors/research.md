# Director: research → `research_brief.json`

**Mục tiêu:** có **số liệu đúng, có nguồn**, và các góc kể chuyện bám vào số liệu đó. Đây là stage chặn nội dung sai trước khi viết script.

## Cách làm

1. Tìm 8–12 nghiên cứu hoặc nguồn chính thống: bài báo khoa học (PubMed/PMC), cơ quan y tế (NIH, WHO), tổ chức chuyên ngành, thông cáo của trường đại học. Dùng WebSearch, ưu tiên nguồn gốc hơn báo lá cải.
2. Với **mỗi fact** (`facts[]`, id `f01`…):
   - `claim_vi`: câu nói được trên video, **không vượt quá** phạm vi nguồn.
   - `numbers`: các con số sẽ dùng.
   - `evidence`: chọn 1 trong `guideline` / `review` / `rct` / `lab_experiment` / `cohort` / `animal`.
   - `sample_size` nếu có.
   - `caveats`: ghi rõ những gì **không được nói**, ví dụ "nghiên cứu trên chuột", "chỉ là tương quan", "con số X chưa xác minh".
   - `source.citation` + `source.url`: URL phải lấy từ kết quả tìm kiếm hoặc trang đã mở được, **không tự dựng URL**. Chi tiết nào không xác minh được (số trang, danh sách tác giả) thì bỏ.
3. `angles[]`: tối thiểu 3 góc **thật sự khác nhau** (sốc, phá mẹo/bóc mẽ, khám phá…). Mỗi góc có `hook` 1 câu và `fact_ids`.
4. `avoid[]`: các câu hay bị nói sai về chủ đề này, mỗi câu kèm lý do. Bao gồm những con số phổ biến nhưng không tìm được nguồn gốc.
5. `gaps[]`: những gì chưa tìm được, ví dụ số liệu riêng cho Việt Nam.

## Chú ý

- Con số chỉ xuất hiện ở nguồn thứ cấp thì ghi vào `caveats`, nếu cần thì đưa vào `avoid`.
- Viết lại bằng lời của mình. Không chép nguyên câu dài từ nguồn.

## Xong khi

Validate được, có ≥ 5 fact kèm URL, ≥ 3 góc, có `avoid`, và `uv run python -m services.qa.link_check <job>` không báo
link chết (✘). Link chết = URL bịa hoặc sai: tìm lại nguồn gốc, không tìm được thì bỏ fact. Ghi checkpoint `research` completed
(runner kiểm lại link; còn link chết thì bước Research bị trả lại).
