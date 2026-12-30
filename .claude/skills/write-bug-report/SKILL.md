---
name: write-bug-report
description: Viết bug report gồm phần tổng hợp dễ hiểu để báo khách (nguyên nhân, cách sửa) và 7 mục (tóm tắt, môi trường, bước tái hiện, kết quả thực tế, kết quả mong đợi kèm nguồn AC / spec, mức độ, bằng chứng) từ mô tả lỗi của tester / khách ở UAT. Dùng khi ghi nhận lỗi mới hoặc chuyển phản hồi UAT thành phiếu lỗi. Không dùng để sửa lỗi hay đoán nguyên nhân trong code.
argument-hint: "<mô tả lỗi | file ghi chú>"
---

# Viết bug report

## Quy tắc

1. Kết quả mong đợi PHẢI trỏ về nguồn: `AC-nn` / mục spec / câu trả lời Q&A. Không có nguồn: ghi "Chưa có trong spec — cần BA xác nhận" (có thể là yêu cầu mới, không phải lỗi).
2. Bước tái hiện cụ thể: tài khoản / quyền, dữ liệu (mã, ngày), màn, thao tác theo thứ tự. Chưa tái hiện được: ghi "Chưa tái hiện", nêu điều kiện đã thử.
3. Không đoán nguyên nhân trong code; giả thuyết (nếu có) ghi nhãn "Suy luận" ở mục riêng.
4. Không chép secret, mật khẩu, dữ liệu cá nhân thật vào report; che bằng `***`.
5. Một report một lỗi. Nhiều lỗi thì tách.
6. **Luôn có phần "Tổng hợp để báo khách"** ở đầu phiếu, trước mục 1, theo quy tắc dưới đây.

## Phần "Tổng hợp để báo khách"

Viết cho người **hoàn toàn chưa có nền tảng kỹ thuật**, bằng tiếng Việt và ngôn ngữ của khách, hai bản cùng nội dung. Bốn ý: chuyện gì xảy ra · nguyên nhân · cách sửa · khách cần làm gì.

- **Từ ngữ đời thường, câu ngắn.** Không dùng thuật ngữ (API, token, OTP, server, database, log, response…): nói điều nó làm, ví dụ "mã xác nhận gửi vào điện thoại". Không có tên file, hàm, bảng, đường dẫn, mã lỗi. Tên nút, tên màn ghi đúng như khách thấy.
- **Nguyên nhân khó hình dung thì kèm một ví dụ đời thường** (cửa phụ, thẻ nhân viên, sổ ghi nợ). Một ví dụ là đủ, và phải đúng bản chất lỗi.
- **Nguyên nhân chỉ ghi khi đã xác định** từ tái hiện hoặc đọc code. Chưa rõ thì ghi "đang điều tra", không đoán. Mới kiểm trên dữ liệu thử thì nói rõ.
- **Cách sửa ghi việc sẽ làm và kết quả khách nhận được.** Chưa sửa thì viết "sẽ", không viết như đã xong. Chưa chốt thì ghi "đề xuất". Không hứa ngày hay chi phí khi PM chưa chốt.
- **Nói thật về ảnh hưởng**, kể cả tiền và dữ liệu; không làm nhẹ đi.
- **Lỗi bảo mật**: không mô tả cách lợi dụng; ghi rõ chỉ gửi sau khi đã vá và PM duyệt. Khách đã bị ảnh hưởng thật thì PM quyết việc báo ngay, không chờ vá.
- **Tự kiểm**: đọc lại và hỏi "người chưa từng dùng phần mềm này có hiểu không?". Còn từ phải giải thích thì viết lại.

## Mức độ

| Mức | Khi nào |
|---|---|
| Nghiêm trọng | Mất / sai dữ liệu, lộ dữ liệu tenant khác, chặn nghiệp vụ chính, không có cách tránh |
| Cao | Sai kết quả nghiệp vụ, có cách tránh tạm |
| Trung bình | Sai ở luồng phụ, hiển thị sai số liệu không quyết định |
| Thấp | Giao diện, chữ, căn lề |

## Mẫu (phần tổng hợp + 7 mục)

```
# BUG-<số>: <tóm tắt một dòng: ở đâu, sai gì>

Tổng hợp để báo khách — <PM duyệt; lỗi bảo mật: chỉ gửi sau khi đã vá>
[Tiếng Việt]
- Chuyện gì xảy ra: <khách thấy gì, ảnh hưởng gì>
- Nguyên nhân: <lời đơn giản, kèm ví dụ đời thường nếu khó hình dung>
- Cách sửa: <việc sẽ làm, kết quả khách nhận được>
- Quý khách cần làm gì: <hoặc "chưa cần làm gì">
[<Ngôn ngữ của khách>] <cùng nội dung>

1. Tóm tắt: <1–2 câu>
2. Môi trường: <môi trường (dev / stg / prod), phiên bản / commit, trình duyệt / thiết bị, tài khoản (quyền)>
3. Bước tái hiện:
   1. …
4. Kết quả thực tế: <quan sát được, nguyên văn thông báo>
5. Kết quả mong đợi: <…> — Nguồn: <AC-nn / spec mục / Q&A>
6. Mức độ: <Nghiêm trọng / Cao / Trung bình / Thấp> — lý do
7. Bằng chứng: <ảnh, log, request / response (đã che secret)>

Suy luận (không bắt buộc): …
```
