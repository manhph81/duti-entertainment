# Bộ prompt hoạt hình 2D: kế thừa giọng điệu video mẫu

> Ngày: 2026-12-06 · Người soạn: AI agent (Claude Code) · Trạng thái: **bản nháp để thử**. Không đổi skill / code / pipeline. Muốn đưa vào `skills/directors/` thì chủ dự án duyệt trước.
>
> Video mẫu: YouTube Short "Cá Nóc Thật Kỳ Diệu!" (kênh *Minh & Mom*, 45 s, hoạt hình 3D). Chỉ kế thừa **cấu trúc, giọng điệu, cách dàn cảnh**. Không chép nhân vật, tên, hình hay lời thoại của kênh đó: mọi ví dụ dưới đây dùng nhân vật của studio.

## 1. Vì sao rối 2D hiện tại trông không tự nhiên

| Nguyên nhân | Trong studio | Video mẫu làm gì |
|---|---|---|
| **Lệch chất liệu** | Bảng thiết kế trong thư mục PROMPT là ảnh **3D lông mềm**. Rối thì là vector phẳng nhìn thẳng (`skills/directors/puppet_make.md`), nên nhìn cạnh nhau thấy "nghèo" đi. | Hình và chuyển động cùng một chất liệu. |
| **Không có máy quay** | Mọi câu đều là cùng một khung toàn cảnh, nhân vật đứng yên ở `x` cố định. | Toàn cảnh → cận tay / đạo cụ → cận mặt phản ứng → hai người ngang tầm mắt. |
| **Nói chuyện "đứng trình bày"** | Mỗi câu có 1 tư thế tay + 1 hành động, và hành động chạy ngay lúc câu bắt đầu. | Nhân vật **làm việc gì đó** (múc nước, chạy, cúi xuống), lời thoại đi kèm hành động. |
| **Hành động lặp máy móc** | `bounce`, `shake`, `tremble` là các nhịp `yoyo` lặp đều. Dùng ở mọi câu thì giống rối giật dây. | Chỉ một cú bất ngờ (cá phồng to), các đoạn còn lại chuyển động nhỏ. |
| **Câu dài, nhiều chữ** | Kịch bản kiểu "giải mã" dồn kiến thức vào lời thoại. | Trẻ nói câu ngắn có cảm thán. Người lớn giải thích **một** ý, rồi dặn **một** câu. |
| **Thiếu khoảng lặng** | Câu nối câu, không có nhịp thở. | 17 s đầu gần như không thoại, hình tự kể. |

**Prompt sửa được:** kịch bản, phân cảnh, phản ứng, nhịp, bảng thiết kế (mục 3–5).
**Prompt không sửa được, cần sửa code (đề xuất ở mục 7):** máy quay, đạo cụ, nhân vật quay nghiêng, độ "mềm" của chuyển động.

## 2. Những gì kế thừa từ video mẫu

**Mạch 6 nhịp (45–60 s):**

| Nhịp | Thời gian | Nội dung | Giọng điệu |
|---|---|---|---|
| 1. Hook | 0–3 s | Trẻ cảm thán khi **phát hiện** một con vật / sự vật lạ ("Ôi, …!") | tò mò, thương |
| 2. Hành động tốt | 3–15 s | Trẻ làm một việc tử tế, lời rất ít | ấm, êm |
| 3. Bất ngờ | 15–22 s | Con vật làm điều lạ, trẻ giật mình gọi người lớn | ngạc nhiên, hơi hoảng (≤ 3 s, không đáng sợ) |
| 4. Giải thích | 22–32 s | Người lớn bình tĩnh nói **1 sự thật**, có chữ "vì / để" | dịu, chắc chắn |
| 5. Vỡ lẽ | 32–36 s | Trẻ: "Ồ, thì ra…" | thích thú |
| 6. Dặn + đáp | 36–45 s | Người lớn dặn **1 điều an toàn** kết bằng "nhé" · trẻ: "Vâng ạ!" | ân cần · lễ phép |

**Ngôn ngữ:** gia đình Việt (con / mẹ / cô / anh chị, "ơi", "nhé", "ạ"). Câu của trẻ ≤ 10 từ. Câu của người lớn ≤ 22 từ, chỉ 1 ý.
**Hình:** màu nắng ấm, mặt biểu cảm rõ. Người lớn "cúi xuống" ngang tầm trẻ khi giải thích.

## 3. Prompt kịch bản (stage `script` của job hoạt hình)

Dán vào cửa sổ chat của agent khi làm stage `script` (engine `chat`), hoặc thêm vào yêu cầu khi giao việc. Thay các phần `<…>`.

```text
Viết kịch bản hoạt hình 2D tiếng Việt, 45–55 giây, cho trẻ 4–8 tuổi và phụ huynh xem cùng.
Dàn nhân vật (đúng puppet id): <trẻ: truffle> và <người lớn: cloud>. Chủ đề: <con rùa rụt cổ vào mai để tự vệ>.

GIỌNG ĐIỆU: ấm áp, an toàn, "người lớn dạy trẻ" như gia đình Việt; chỉ một khoảnh khắc bất ngờ ngắn rồi được trấn an
ngay; không doạ, không mỉa mai, không meme. Xưng hô <con / cô>, có "ơi", "nhé", "ạ".

MẠCH 6 NHỊP, đúng thứ tự, 7–9 câu (section) tổng cộng:
1. Hook (câu 1, trẻ): cảm thán khi phát hiện, bắt đầu bằng "Ôi" hoặc "Ơ", ≤ 8 từ.
2. Hành động tốt (1–2 câu ngắn của trẻ): trẻ làm một việc tử tế với con vật, nói rất ít ("Để tớ giúp nhé!").
3. Bất ngờ (1–2 câu của trẻ): con vật làm điều lạ; trẻ giật mình gọi người lớn ("Cô ơi, cô ơi!").
4. Giải thích (1 câu của người lớn, ≤ 22 từ): đúng MỘT sự thật khoa học có "để" hoặc "vì"; không liệt kê.
5. Vỡ lẽ (1 câu của trẻ): "Ồ, thì ra …".
6. Dặn (1 câu của người lớn, ≤ 22 từ, kết bằng "nhé") + đáp (câu cuối của trẻ: "Vâng ạ!" hoặc tương tự, ≤ 4 từ).

QUY TẮC CÂU: câu của trẻ ≤ 10 từ; mỗi section chỉ 1 câu; không dùng số liệu khó; sự thật phải đúng và có nguồn
trong research_brief.

TRƯỜNG HOẠT HÌNH cho mỗi section (chỉ dùng đúng các giá trị này):
- who: puppet id của người nói.
- emotion: neutral | happy | surprised | sad | angry | cry | laugh | sleepy | doubt | nervous | proud | stuffed
- pose: rest | wave | point | open | cheer | shrug | hips | think | cover
- action (KHÔNG bắt buộc, bỏ trống là tốt): bounce | hop | shake | nod | lean | tremble
Gợi ý: hook = surprised + point · hành động tốt = happy + open · bất ngờ = surprised/nervous + cover + tremble (đây là
lần DUY NHẤT dùng tremble) · giải thích = neutral/happy + open + lean · vỡ lẽ = happy + think → nod · dặn = neutral +
point (nghiêm vừa phải) · đáp = happy + rest + nod.
Tổng số action trong cả kịch bản ≤ 3. Đa số câu để action trống: đứng yên đúng lúc mới tự nhiên.
```

## 4. Prompt phân cảnh (stage `animation_plan`)

Thêm sau phần hướng dẫn của `skills/directors/animation_plan.md` (không thay nó):

```text
Dàn cảnh theo giọng điệu "mẹ kể con nghe", ưu tiên TỰ NHIÊN hơn là nhiều chuyển động:
- 2 cảnh: cảnh 1 = phát hiện + hành động tốt + bất ngờ; cảnh 2 = giải thích + vỡ lẽ + dặn + đáp (cùng phông, label
  đổi, ví dụ "Bờ ao · một lúc sau"). Phông: <park>.
- Cảnh 1: chỉ có trẻ. Người lớn VÀO CẢNH đúng câu trẻ gọi ("Cô ơi!"): "enter": "right", "enter_line": <chỉ số câu gọi>.
- Cảnh 2: trẻ x 0.3, người lớn x 0.68, "facing": "left", "scale" người lớn 1.0, trẻ 0.85 (người lớn cao hơn, như cúi
  xuống nói với trẻ).
- Con vật / sự vật của câu chuyện: dùng THẺ ẢNH THẬT (cards) có source_url, hiện từ câu phát hiện tới hết câu bất ngờ,
  rồi hiện lại ở câu giải thích. Chưa có ảnh thì không thêm thẻ (A8 tìm ảnh Wikimedia sau).
- Phản ứng (reactions, mỗi phần tử 1 expression / action, at = giây sau khi câu bắt đầu): ở câu giải thích, trẻ có 2
  phản ứng {"expression": "doubt", "at": 0.4} rồi {"expression": "surprised", "at": 1.8}; ở câu dặn, trẻ
  {"action": "nod", "at": 1.5}. Không thêm phản ứng ở các câu khác.
- Mở cảnh 1 trẻ ở expression "neutral", pose "rest"; không có action ở câu đầu (hook đến từ lời, không từ nhún nhảy).
- Không đổi pose/expression của kịch bản trừ khi trùng lặp 3 câu liền; tổng số action trong animation.json ≤ 3.
```

## 5. Prompt bảng thiết kế nhân vật mới: bản 2D phẳng, dễ thành rối

Mục đích: giảm khoảng lệch giữa ảnh 3D và rối phẳng. Bảng vẫn giữ **đúng bố cục** các bảng cũ, vì `puppet_make` đọc tên, tagline, tính cách, bảng màu, chi tiết từ bảng. Dán vào công cụ tạo ảnh của bạn, lưu ảnh vào thư mục PROMPT (`gocNN.jpg`).

**Con vật (giữ đúng khuôn để vẽ rối):**

```text
Tạo một bảng thiết kế nhân vật (character reference sheet) theo phong cách HOẠT HÌNH 2D VECTOR PHẲNG cho trẻ em,
tỉ lệ dọc 4:5, nền kem ấm. Nhân vật là <một chú rùa con> tên <TITO>, <mai xanh rêu có hoa văn lục giác vàng nhạt, đeo
khăn quàng cam>. Phong cách: khối màu phẳng, mỗi phần tối đa 2 sắc (màu chính + một mảng bóng), viền mảnh cùng tông
màu tối hơn, không lông, không chất liệu 3D, không đổ bóng mềm, không gradient phức tạp. Dáng chibi: đầu to bằng ½
chiều cao, thân tròn, chân ngắn, đứng thẳng.
Bố cục giống ảnh mẫu, gồm: tiêu đề "<TITO>" và tagline "<CHẬM MÀ CHẮC / BẠN NHỎ CỦA BỜ AO>"; danh sách tính cách
"<HIỀN LÀNH, KIÊN NHẪN, TÒ MÒ, NHÚT NHÁT>"; năm góc nhìn toàn thân (MẶT TRƯỚC, GÓC 3/4, MẶT BÊN, MẶT SAU, T-POSE);
MẶT TRƯỚC là hình lớn nhất, nhìn thẳng, hai tay buông thẳng hai bên thân, không cầm gì, hai mắt tròn rõ, miệng nhỏ;
bốn biểu cảm khuôn mặt (vui, ngạc nhiên, sợ, buồn ngủ) vẽ bằng mắt tròn + lông mày + miệng đơn giản; bảng màu 5 chấm
có tên (<MAI XANH RÊU, HOA VĂN VÀNG, DA XANH NHẠT, KHĂN CAM, MẮT NÂU ĐẬM>); so sánh chiều cao với hình bóng người;
đoạn mô tả ngắn 2 câu; bốn ô "CHI TIẾT NỔI BẬT" (mai, khăn, mặt, bàn chân).
Chữ tiếng Việt rõ ràng, không thêm nhân vật khác, không logo.
```

**Người (bé + người lớn): thử trước 1 nhân vật.** Bộ tay chung vẽ tay kiểu que, nên hợp nhân vật chibi tay ngắn:

```text
… (giữ nguyên khung trên) … Nhân vật là một bé trai Việt Nam 6 tuổi tên <BI>, tóc đen ngắn bổ luống, áo thun vàng có
hình chiếc lá xanh, quần soóc xanh lá, ba lô nhỏ màu xanh dương sau lưng, dép quai hậu. Tỉ lệ chibi: đầu to bằng ½ chiều
cao, tay ngắn tròn, không ngón tay chi tiết (bàn tay tròn đơn giản). Tính cách "<TÒ MÒ, TỐT BỤNG, HAY HỎI, NHANH NHẢU>".
```

## 6. Nếu muốn giống hẳn video mẫu (3D chuyển động thật): prompt image → video

Rối 2D không thể có máy quay và cầm nắm như video mẫu. Video mẫu nhiều khả năng làm bằng AI image→video, mỗi cảnh một clip vài giây. Studio hiện **chưa** có bước này: cần `media.api` (trả tiền, mặc định tắt, ADR-0014) và một ADR mới. Mẫu danh sách shot (tiếng Anh vì các model video hiểu tốt hơn), dùng nhân vật studio:

```text
Style: premium 3D animated children's film, soft warm sunlight, shallow depth of field, consistent character design
from the reference sheet, 9:16 vertical, gentle camera, no text on screen.
Shot 1 (3s) wide: <Truffle the piglet> walks along a sunny pond path, stops and leans forward, curious.
Shot 2 (3s) close-up: a small turtle on its back among pebbles near the water, legs waving slowly.
Shot 3 (4s) medium: Truffle kneels and gently flips the turtle over with both hands, smiling kindly.
Shot 4 (2s) close-up: the turtle suddenly pulls its head and legs into its shell; Truffle's eyes go wide.
Shot 5 (2s) medium: Truffle steps back, hands over mouth, calls toward off-screen right.
Shot 6 (5s) two-shot eye level: <Cloud the alpaca> kneels beside Truffle and points softly at the turtle, explaining.
Shot 7 (3s) close-up: Truffle's face changes from worried to delighted understanding.
Shot 8 (5s) two-shot: Cloud raises one finger, gentle but serious; Truffle nods; the turtle peeks out and walks away.
```

## 7. Đề xuất sửa code để rối tự nhiên hơn (cần duyệt, chưa làm)

1. **Máy quay theo câu:** `camera: wide | medium | close` (+ `focus: who`) trong `animation.json`, zoom / pan mềm bằng GSAP. Đây là thay đổi lớn nhất về cảm giác "phim".
2. **Nhịp thở + lắc nhẹ ngẫu nhiên** cho mỗi nhân vật (lệch pha, biên độ nhỏ), thay cho đứng im giữa các hành động.
3. **Hành động có đà:** `ease` dạng anticipation → overshoot, không `yoyo` lặp đều; hành động rơi vào **từ được nhấn** (giờ từng tiếng từ Whisper / viseme), không phải đầu câu.
4. **Đạo cụ / con vật phụ** dạng SVG nhỏ (`props`: vỏ sò, con rùa…) di chuyển theo câu. Thẻ ảnh thật chỉ là tạm.
5. **Phông mới:** `beach`, `pond`, `kitchen` (thư viện hiện chỉ có `room`, `burrow`, `library`, `park`, `snowfield`).
6. **Quay nghiêng ¾** cho rối (2 bản art: thẳng + nghiêng), để hai nhân vật nhìn nhau thật.
