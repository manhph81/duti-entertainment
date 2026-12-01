# Director: series plan → `series_plan.json` (research chung + danh sách tập)

**Mục tiêu:** chia 1 chủ đề lớn thành N tập Shorts **nối nhau**, mỗi tập trả lời đúng 1 câu hỏi, và chuẩn bị số liệu có
nguồn cho cả bộ. Mỗi tập sau đó là 1 video bình thường (brief → … → caption) dùng fact được giao.

## Research chung (`research`)

### SOURCE VALIDATION & ANTI-403 POLICY

- Chỉ dùng nguồn có độ tin cậy cao, ưu tiên theo thứ tự:
  1. PubMed, PubMed Central (PMC), NCBI Bookshelf, tổ chức khoa học và trường đại học.
  2. Crossref DOI, PLOS, Frontiers, BMC, MDPI và tạp chí truy cập mở.
  3. Trang chính thức của tổ chức nghiên cứu, bảo tồn động vật và bảo tàng khoa học.
  4. Tạp chí trả phí (ScienceDirect, Oxford Academic, Cell Press…): chỉ dùng khi không tìm được nguồn thay thế đáng tin cậy.
- Mỗi fact phải có bằng chứng đủ để xác định nghiên cứu/tài liệu: `source.title`, `source.authors` (nếu xác định được),
  `source.year`, `source.doi` hoặc `source.pmid` (nếu có), `source.url` và `source.status`. Không bịa thông tin còn thiếu.
- `source.status` chỉ nhận `VERIFIED`, `ACCESS_RESTRICTED`, `NOT_FOUND`, `UNVERIFIED`:
  - `VERIFIED`: đã truy cập được URL và xác định đúng tài liệu.
  - `ACCESS_RESTRICTED`: URL trả 403/chặn truy cập, nhưng tài liệu được nhận diện đáng tin cậy.
  - `NOT_FOUND`: đã tìm nhưng không thấy tài liệu được dẫn.
  - `UNVERIFIED`: chưa đủ bằng chứng để xác nhận URL hoặc nội dung.
- Nếu URL trả 403, tìm **đúng nghiên cứu đó** qua DOI, PubMed, PMC hoặc trang chính thức của tác giả/trường. Không đổi DOI
  hay thay nghiên cứu bằng nghiên cứu tương tự. Nếu không có bản thay thế, giữ URL gốc với `ACCESS_RESTRICTED` khi đã xác định
  được tài liệu; nếu chưa xác định được thì dùng `UNVERIFIED`. 403 không đồng nghĩa link hỏng và không tự nó làm fact sai.
- Không ưu tiên URL trực tiếp từ ScienceDirect, Oxford Academic, Cell Press hoặc trang thường chặn bot khi có bản công khai
  cùng nghiên cứu. Không dùng Google Search snippet làm bằng chứng; không tự ghép DOI thành URL, đổi domain, hay coi URL
  chưa kiểm tra là đã xác minh.
- Nếu phiên lập kế hoạch không có công cụ truy cập web, không tuyên bố đã mở/kiểm chứng nguồn: đánh dấu `UNVERIFIED` khi
  nhận diện được nguồn nhưng chưa xác minh truy cập; không tự tạo URL. Fact không đủ nguồn tin cậy thì ghi vào `gaps`
  thay vì khẳng định như sự thật.
- Mỗi fact: `id` (`f01`, `f02`…), `claim_vi` (câu ngắn nói được trên video, số viết bằng chữ số), `source` {`citation`,
  `title`, `authors`, `year`, `doi`, `pmid`, `url`, `status`}, `evidence` (guideline · review · rct · lab_experiment · cohort · animal),
  `caveats` (điều KHÔNG được nói quá).
- Đủ cho cả bộ: **≥ 3 fact mỗi tập**, không có 2 fact nói cùng một ý. `avoid`: các "sự thật" phổ biến nhưng sai / chưa chắc.

## Danh sách tập (`episodes`)

- Đúng N tập, `n` = 1…N theo thứ tự xem.
- `title`: ≤ 60 ký tự, hấp dẫn, nói được chủ đề tập (chưa cần "Phần k/N" — studio tự thêm).
- `question`: **1 câu hỏi** tập này trả lời. Các tập không trùng câu hỏi, đi từ dễ / gần → sâu / bất ngờ hơn.
- `angle`: góc kể (vd "bóc mẽ huyền thoại", "thí nghiệm", "mẹo áp dụng ngay") + vì sao hợp tập này.
- `fact_ids`: 3–4 fact của research, **mỗi fact chỉ thuộc 1 tập**.
- `recap` (tập 2 trở đi): 1 câu ≤ 15 âm tiết nhắc ý chính tập trước — đặt **sau** hook, không mở video bằng "ở phần trước".
- `open_loop` (tập 1 … N−1): câu hỏi cuối video dẫn sang tập sau — phải nhắc **đúng ý câu hỏi của tập sau** (dùng lại từ
  khoá của nó). Tập cuối: để trống (tập cuối chốt series + kêu gọi follow).

## Tên và hashtag

- `title`: tên series ngắn, nhớ được.
- `hashtag`: 1 hashtag không dấu, chữ thường, 3–40 ký tự, dùng cho mọi tập (vd `#giacngucungnao`).

## Studio sẽ kiểm (sai thì bạn được gọi lại để sửa)

Đủ N tập, đánh số đúng; mỗi tập có tiêu đề ≤ 60 ký tự, câu hỏi, góc; câu hỏi / tiêu đề không trùng; mỗi tập ≥ 3 fact có
trong research, không fact nào dùng ở 2 tập; open loop tập k nhắc câu hỏi tập k+1; tập cuối không có open loop; research
đúng schema; hashtag hợp lệ; **mọi `source.url` mở được** — link chết (404 / tên miền không tồn tại) bị chặn, link trang
chặn truy cập tự động (403) thành cảnh báo để người kiểm tay.
