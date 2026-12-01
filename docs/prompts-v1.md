# Prompt v1 — Quy trình 8 bước (bản gốc)

> Lưu lại từ README v1. Ở v2 các prompt này trở thành chỉ dẫn bên trong director skill của pipeline `shorts-viral` (xem [README §5](../README.md#5-pipeline-sản-xuất-video)).

## Bước 1 — Xác định chủ đề và mục tiêu video

```text
Hãy tạo một video Shorts dài khoảng 60 giây về chủ đề [chủ đề].
Mục tiêu là giữ chân người xem trong 3 giây đầu tiên, duy trì watch time cao,
tạo sự tò mò liên tục và kết thúc bằng lời kêu gọi hành động để người xem
comment hoặc follow.
Nền tảng mục tiêu là TikTok, Facebook Reels và YouTube Shorts.
Đối tượng người xem là [mô tả đối tượng].
```

> 👉 Đây là bước quyết định toàn bộ hướng đi của video.

## Bước 2 — Xây dựng cấu trúc viral

```text
Dựa trên chủ đề trên, hãy xây dựng cấu trúc video Shorts 60 giây theo mô hình
viral gồm Hook, Curiosity, Value, Open Loop và CTA.
Chia rõ từng phân đoạn theo từng mốc thời gian từ giây thứ 0 đến giây thứ 60.
Mỗi đoạn cần có mục tiêu giữ chân người xem.
```

> 👉 Gemini sẽ tạo xương sống cho video.

## Bước 3 — Viết script giữ người xem đến cuối

```text
Hãy viết toàn bộ lời thoại cho video theo cấu trúc vừa tạo.
- Câu ngắn.
- Dễ hiểu.
- Nhịp nhanh.
- Không dùng từ ngữ học thuật.
- Cứ mỗi 5 đến 8 giây phải xuất hiện một yếu tố gây tò mò hoặc bất ngờ.
```

> 👉 Đây là phần quyết định retention.

## Bước 4 — Tạo danh sách cảnh quay

```text
Dựa trên script trên, hãy tạo storyboard chi tiết.
Với mỗi câu thoại, hãy đề xuất hình ảnh minh họa, video B-roll, animation hoặc
cảnh AI phù hợp.
Mô tả thật cụ thể để có thể tạo bằng AI.
```

> 👉 Gemini sẽ đóng vai đạo diễn.

## Bước 5 — Tạo prompt video AI cho từng cảnh

```text
Từ storyboard vừa tạo, hãy viết prompt video AI điện ảnh cho từng cảnh.
Mỗi prompt phải mô tả:
- Chủ thể
- Bối cảnh
- Góc quay
- Chuyển động camera
- Ánh sáng
- Phong cách hình ảnh
- Độ dài cảnh
```

> 👉 Có thể dùng ngay cho Veo, Kling, Runway hoặc Pika.

## Bước 6 — Thiết kế phụ đề và hiệu ứng

```text
Hãy đề xuất hệ thống subtitle cho video.
Xác định từ khóa nào cần highlight.
Đề xuất hiệu ứng zoom, motion, emoji hoặc visual effect xuất hiện ở từng phân
đoạn để tăng retention.
```

> 👉 Đây là phần nhiều creator bỏ qua.

## Bước 7 — Tạo caption và CTA

```text
Dựa trên nội dung video, hãy tạo:
- 5 caption Facebook Reels
- 5 caption TikTok
- 5 caption YouTube Shorts
- 10 hashtag liên quan
- 5 CTA khiến người xem comment
```

> 👉 Một video có thể tái sử dụng trên nhiều nền tảng.

## Bước 8 — Nhân bản thành 10 video mới

```text
Phân tích video này và tạo thêm 10 ý tưởng tương tự.
Giữ nguyên cấu trúc viral nhưng thay đổi góc tiếp cận, câu chuyện và ví dụ.
Mỗi ý tưởng phải đủ khác biệt để tạo thành một video mới.
```

> 👉 Một video thành cả series nội dung.


---

# Phụ lục — Nội dung khác từ README v1

## Luồng Bot viết bài (v1)

| # | Bot | Việc |
|---|---|---|
| 1 | Bot tin tức (Grok bot) | Nhận task: cần viết bao nhiêu bài? |
| 2 | Bot viết bài (Muse) | Viết 3 bản nháp cho mỗi bài. |
| 3 | Bot kiểm tra (Grok bot) | Bài nào sai số liệu → yêu cầu sửa lại. |
| 4 | Bot viết bài (Muse) | Sửa bài → gửi bản mới. |
| 5 | Bot kiểm tra (Grok bot) | Duyệt → lên lịch đăng bài. |

## Prompt Tầng 1 — Nền tảng

```text
Hãy thiết lập thư mục này thành dự án chuyên nghiệp. Hỏi tôi lần lượt 5 câu để
hiểu mục tiêu, đối tượng, sản phẩm đầu ra, cách làm việc và các quy tắc.
Sau đó tạo CLAUDE.md, MAP.md, contexte/ và livrables/. Thiết lập quy tắc tham
chiếu MAP.md, cập nhật bản đồ khi thay đổi cấu trúc, lưu các quyết định quan
trọng vào contexte/. Không tạo file thừa hoặc ghi đè dữ liệu hiện có.
```

## Prompt Tầng 2 — Harness

```text
Hãy nâng cấp dự án thành hệ thống Harness chuyên nghiệp. Đánh giá cấu trúc hiện
có và chỉ bổ sung những thành phần thực sự cần thiết: rules, skills, agents,
MCP, SPEC.md, PLAN.md và cấu hình bảo mật.
Mỗi thành phần phải có mục đích rõ ràng. Đảm bảo secrets không xuất hiện trong
mã nguồn, tài liệu hoặc file được commit. Cập nhật MAP.md và giải thích những
gì đã thay đổi.
```
