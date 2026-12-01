# Nhân vật: Mạnh

Dựng từ ảnh thẻ chụp thẳng mặt `ref-photo.jpg` (ảnh gốc của người thật: không commit — `.gitignore` đã chặn `*.jpg`).
Chỉ dùng khi chính người trong ảnh đồng ý cho gương mặt mình xuất hiện trong video AI.

| File | Dùng để |
|---|---|
| `character.json` | `description` chép nguyên văn vào mọi cảnh có Mạnh (bắt đầu bằng `Mạnh, …`) · `identity` = mặt + tóc, **không quần áo** (trang phục theo cảnh) · `seed` 7 · `strength` 0 |
| `prompt.txt` | Prompt ảnh chân dung mẫu (sơ mi trắng như ảnh gốc) |
| `ref-photo.jpg` | Ảnh gốc làm tham chiếu cho `character_preview.sh --ref` và dataset LoRA |

## Ảnh mẫu (chạy trên máy có GPU — vài phút / ảnh)

```bash
./scripts/character_preview.sh library/characters/manh 7 --ref library/characters/manh/ref-photo.jpg --strength 0.5
```

`--strength` 0.5 = cân bằng giữa ảnh gốc và prompt; 0.7 = gần giống ảnh gốc. Ưng seed nào thì ghi vào `character.json`.

## Giống hệt mặt ở mọi bối cảnh: LoRA

Mô tả + seed chỉ cho gương mặt *na ná*. Muốn giống ảnh gốc ở mọi cảnh: `./scripts/character_lora.sh library/characters/manh dataset`
(tạo 15–25 ảnh biến thể từ ảnh gốc) → `prepare` → `check` → `train` (hàng giờ) → `export`. Xem README của nhân vật An.
