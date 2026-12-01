# 🌱 Đạo đức & an toàn cho bé — hoạt hình rối ([ADR-0053](../../docs/adr/0053-kids-animation.md) K4)

Job hoạt hình có `brief.mode = "values"`: một **bài học sống** ("Qua đường phải nắm tay người lớn", "Không đi theo người lạ",
"Rửa tay trước khi ăn", "Xin lỗi khi làm sai"). Người xem: trẻ 3–8 tuổi và bố mẹ. Phần này **ưu tiên** hơn skill chung khi hai
bên khác nhau.

## Bước research — quy tắc có nguồn chính thống

`research_brief.json` như Giải mã (≥ 3 fact, mỗi fact có URL đã mở được), nhưng fact là **quy tắc / hướng dẫn** cho trẻ:

- Nguồn chính thống: cơ quan nhà nước (Uỷ ban An toàn giao thông, Bộ Y tế, Bộ GD&ĐT), UNICEF, WHO, bệnh viện nhi, hội chữ thập đỏ…
  Không lấy blog / diễn đàn làm nguồn của quy tắc.
- `claim_vi` là quy tắc nói được cho bé ("Khi qua đường, bé nắm tay người lớn và đi trên vạch kẻ"), `caveats` ghi phạm vi.
- `angles`: ≥ 3 **tình huống** khác nhau (ở cổng trường, ở chợ, ở công viên…).
- `avoid`: điều không được nói / dạy sai (vd "chạy thật nhanh qua đường").

## Bước kịch bản

- Mạch: **tình huống → hậu quả nhẹ → cách làm đúng**. Hậu quả nhẹ và không đáng sợ (giật mình, suýt ngã, bị nhắc) — không máu,
  không tai nạn, không người bị thương, không doạ.
- Nhân vật nói với nhau; người làm đúng giải thích bằng lời dễ hiểu. Quy tắc lấy đúng từ `research_brief.facts` (ghi `sources`
  ở câu nói quy tắc).
- Câu cuối (`kind: cta`) **nhắc lại quy tắc** ngắn gọn, dễ nhớ — câu này được nói với bé ("Nhớ nhé: qua đường là nắm tay người lớn!").
- Không kêu gọi bình luận / theo dõi / đăng ký (video cho trẻ em).
