# Nhân vật mẫu: An (kính đen, sơ mi trắng)

Nhân vật **hư cấu** dùng làm người dẫn chuyện cố định cho video: phong cách selfie phòng thử đồ, kính gọng vuông đen to, tóc búi kẹp càng cua, sơ mi trắng mở cổ, vòng cổ vàng mảnh. Không dựa trên khuôn mặt của người thật nào.

| File | Dùng để |
|---|---|
| `prompt.txt` | Prompt tiếng Anh đầy đủ cho 1 ảnh chân dung mẫu (Z-Image-Turbo). Bản đầu: `prompt.v1.txt` |
| `character.json` | Dòng mô tả ngắn để chép **nguyên văn** vào `style_bible.characters` và mọi prompt cảnh có An |
| `sample-seed<N>.png` | Ảnh mẫu, tạo bằng lệnh bên dưới (không commit) |

## Tạo ảnh mẫu

```bash
./scripts/character_preview.sh library/characters/an-kinh-den        # seed mặc định 7
./scripts/character_preview.sh library/characters/an-kinh-den 21     # đổi seed để ra gương mặt khác
```

Mỗi ảnh khoảng vài phút (lần đầu tải model). Ưng seed nào thì ghi lại để dùng tiếp. Giải phóng VRAM trước nếu vừa chạy model local: `ollama stop qwen3:4b`.

## Dùng trong một video

```bash
./scripts/stage.sh character <job> library/characters/an-kinh-den     # trước bước scene plan
```

`character.json` quyết định nhân vật trong mọi cảnh:

| Khóa | Ý nghĩa |
|---|---|
| `description` | Chép nguyên văn vào prompt mọi cảnh có An (phải bắt đầu bằng `An, …`) |
| `ref` | Ảnh tham chiếu đã ưng (`sample-seed4-ref0.5.png`). Dùng cho ảnh chân dung bằng `character_preview.sh --ref`; cảnh trong video chỉ dùng khi `strength` > 0 |
| `seed` | Seed chung cho mọi cảnh có An (4) → gương mặt na ná nhau. Prompt cảnh được ghép **cảnh trước, nhân vật sau** (`Scene: … Subject: An, …`) để mỗi cảnh khác bố cục |
| `identity` | Câu tả **gương mặt + tóc** (không có quần áo) mà bước `dataset` giữ nguyên khi sửa ảnh: mặt tròn, mắt nâu to, mái thưa, kẹp tóc, kính. Thiếu câu này model hay đổi mặt (thành người phương Tây) hoặc bỏ mái |
| `strength` | Image-to-image từ `ref` ở **cảnh trong video**. Mặc định **0 = tắt**: với 1 ảnh selfie làm tham chiếu, mọi cảnh thành bản sao ảnh đó (job 0001: 9 ảnh giống hệt ở 0.35). Chỉ bật (≤ 0.15) khi muốn mọi cảnh cùng bố cục |

Đổi `ref`/`seed`/`strength` xong thì chạy lại `stage.sh character` rồi `./scripts/assets.sh <job> --only images --force`.
Ảnh `sample-seed*.png` không được commit: máy khác cần tạo lại ảnh tham chiếu bằng `character_preview.sh`.

## Giữ khuôn mặt/bố cục theo ảnh tham chiếu (`--ref`)

Model chỉ đọc chữ: ghi "match the reference photo" hay đường dẫn ảnh trong `prompt.txt` không có tác dụng. Muốn ảnh giống ảnh tham chiếu (ảnh do AI tạo của chính nhân vật này), dùng image-to-image:

```bash
./scripts/character_preview.sh library/characters/an-kinh-den 4 --ref library/characters/an-kinh-den/asian-woman-24.jpg --strength 0.5
```

`--strength`: 0.3 = đổi nhiều theo prompt · 0.5 = cân bằng · 0.7 = gần như giữ nguyên ảnh gốc. Ra file `sample-seed4-ref0.5.png`.

## Mẹo khi ảnh chưa đúng phong cách

- Z-Image-Turbo mặc định ra kiểu "gái xinh filter" (tóc đen, má đỏ đậm, môi bóng). Prompt hiện tại chặn bằng: `natural light makeup`, `real skin texture`, `not airbrushed, no beauty filter`, `unedited iPhone front-camera photo`.
- Bố cục selfie (góc thấp, tay vươn về camera, đèn trần ngược sáng có vệt flare) phải nói rõ **trước** phần mô tả mặt; model ưu tiên phần đầu prompt.
- Thử nhiều seed rồi chọn: `for s in 3 11 21 42; do ./scripts/character_preview.sh library/characters/an-kinh-den $s; done`.

## LoRA nhân vật: cùng gương mặt, đổi được bối cảnh

Mô tả + seed chỉ cho gương mặt *na ná*; ảnh tham chiếu (image-to-image) thì khóa luôn bố cục selfie. Muốn **giống hệt mặt** mà mỗi cảnh một bối cảnh, huấn luyện LoRA cho An (mflux-train, Z-Image-Turbo — đúng model pipeline đang render).

**1. Dataset** — 15–25 ảnh của An trong `dataset/` (jpg/png/webp, không commit):

| Nhóm | Số ảnh | Gợi ý |
|---|---|---|
| Cận mặt | 5–7 | nhiều góc (thẳng, nghiêng 3/4, ngước lên), nhiều biểu cảm |
| Nửa người | 5–7 | ngồi bàn học, quán cà phê, đứng ngoài phố |
| Toàn thân | 3–5 | đi bộ, đứng, ngồi |

- **Đa dạng bối cảnh, ánh sáng, cả quần áo** (không phải ảnh nào cũng sơ mi trắng) → LoRA học *gương mặt*, không học phòng thử đồ. Giữ kính ở hầu hết ảnh.
- Không dùng 20 ảnh gần giống nhau: LoRA sẽ chỉ biết vẽ đúng 1 bức đó.
- **Tự tạo trên máy** (FLUX.2 [klein] 4B edit, 4-bit): sửa ảnh tham chiếu `ref` thành 20 cảnh khác nhau (cận mặt / nửa người / toàn thân, nhiều bối cảnh, ánh sáng, quần áo) mà giữ gương mặt:
  ```bash
  ./scripts/character_lora.sh library/characters/an-kinh-den dataset --n 3 --extra-ref asian-woman-24.jpg   # thử 3 ảnh trước
  ./scripts/character_lora.sh library/characters/an-kinh-den dataset                                      # đủ 20 ảnh (ảnh đã có được bỏ qua)
  ```
  Ra `dataset/shot_XX.png` + caption `.txt`, kèm chính ảnh tham chiếu (`ref_XX`). Lần đầu tải model FLUX.2 klein (vài GB). **Xem từng ảnh, xoá ảnh lệch mặt** (xoá cả `.txt` cùng tên) trước khi `prepare`. Danh sách 20 cảnh nằm ở `SHOTS` trong `studio/tools/character_dataset.py`.
  - Ảnh ra **đen** (lỗi NaN) được tự thử lại với seed khác; chạy lại `dataset` cũng làm lại ảnh đen cũ. Làm lại ảnh thì ảnh cũ bị thay hẳn (không còn `shot_XX_1.png`).
  - Mặt bị đổi (vd thành người phương Tây, mắt xanh): mọi ảnh `ref_*` trong `dataset/` đều được đưa vào làm tham chiếu (tối đa 3) — thêm ảnh gốc độ phân giải cao bằng `--extra-ref asian-woman-24.jpg`; thử `--quantize 8` (giữ mặt tốt hơn, tốn bộ nhớ hơn); làm lại riêng ảnh hỏng: `dataset --only 1,4 --force`.
- Hoặc dùng công cụ đã tạo `asian-woman-24.jpg` (Gemini): đưa ảnh đó vào và yêu cầu *"same woman, same face, now <bối cảnh/tư thế mới>"*, mỗi lần một bối cảnh, rồi chép vào `dataset/`.

**2. Chạy** (giải phóng VRAM trước: `ollama stop qwen3:4b`):

```bash
./scripts/character_lora.sh library/characters/an-kinh-den prepare   # caption "photo of anvn woman" + lora/train.json
./scripts/character_lora.sh library/characters/an-kinh-den check     # mflux kiểm tra config, chưa train
./scripts/character_lora.sh library/characters/an-kinh-den train     # ~24 giờ trên RTX 3050 — dừng rồi chạy lại = chạy tiếp từ checkpoint (mỗi 25 bước)
./scripts/character_lora.sh library/characters/an-kinh-den export    # adapter mới nhất → lora/anvn.safetensors, ghi vào character.json
```

- Caption: `dataset/<ảnh>.txt` = `photo of anvn woman, <thứ thay đổi trong ảnh>` (ví dụ `…, sitting in a cafe, side view`). Chỉ tả những gì **khác** giữa các ảnh; không tả mặt/kính.
- Trong lúc train, mflux vẽ thử 2 ảnh (`dataset/preview1.txt`, `preview2.txt`) vào `lora/training_<ngày giờ>/preview/`, tên bắt đầu bằng **số bước đã train**. Ảnh `0000000_…` vẽ **trước khi học bước nào** (model gốc, chưa có LoRA) nên không giống nhân vật là bình thường; so sánh từ ảnh `0000300_…` trở đi (`generate_image_frequency` trong `lora/train.json`). Mỗi lượt vẽ thử tốn ~8 phút.
- Sau `export`: `character_preview.sh` và bước ảnh của mọi job tự dùng LoRA (`lora_scale` 1.0; giảm còn 0.7–0.8 nếu ảnh bị "cứng"/lặp bố cục dataset). Job đã gắn nhân vật trước đó: chạy lại `./scripts/stage.sh character <job> library/characters/an-kinh-den`.

**Đã đo trên máy này (RTX 3050 6 GB):** train chạy được nhưng chậm — 253 giây/bước ở 512px. Mặc định nay là 384px, ~600 bước (≈ 24 giờ). Muốn nhanh: train trên máy GPU ≥ 16 GB (vài chục phút) rồi chép `lora/anvn.safetensors` về.

## Giới hạn hiện tại

- Không có image-to-image, gương mặt giữa các cảnh **giống nhau tương đối** (cùng mô tả + cùng seed), không giống hệt ảnh mẫu. Muốn giống hệt qua nhiều cảnh khác nhau: dùng **LoRA nhân vật** (mục trên).

## Giới hạn

- Pipeline chỉ tạo ảnh **từ chữ**, không nhận ảnh tham chiếu. Các cảnh sẽ giống nhau về kính, tóc, áo, nhưng gương mặt có thể khác nhẹ giữa các cảnh.
- `--ref` chỉ dùng với ảnh nhân vật AI (như `asian-woman-24.jpg`) hoặc ảnh của người đã đồng ý. Không dùng ảnh người thật khi chưa có sự đồng ý của họ.
