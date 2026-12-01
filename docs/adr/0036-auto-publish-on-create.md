# ADR-0036: Tự đăng lên kênh, chọn ngay lúc tạo video / series

> Ngày: 2026-12-06 · Người quyết định: chủ dự án · Người soạn: AI agent (Claude Code)
> Trạng thái: **Chấp nhận — chủ dự án duyệt phương án A 2026-12-06**. Đổi một yêu cầu trong SPEC ("Đăng bài") và
> AGENTS quy tắc 7 (đã sửa cùng ngày).

## Bối cảnh
- Chủ studio muốn lúc **Tạo video** hoặc **Tạo series** (gồm cả hoạt hình 2D, `/anim`) có ô thiết lập *tự đăng lên
  các kênh*.
- Hiện có:
  - **Video lẻ:** chỉ đăng khi người mở hộp *Đăng bài*, tick checklist rồi bấm Đăng (PB5, PB7 hẹn giờ).
  - **Series:** đã có *Series tự đăng* (PB8, `PUT /api/series/{sid}/publish`, `enabled_by: human`). Nhưng chỉ bật được
    ở trang series **sau khi** tạo. Mỗi tập vẫn qua bước kiểm tra trước khi đăng; ô checklist được bỏ vì người đã cho
    phép khi bật (`docs/PUBLISH-PLAN.md` §7).
- Ràng buộc đang có:
  - SPEC "Đăng bài: không bao giờ đăng khi chưa có người bấm".
  - AGENTS quy tắc 7 "saga Publish chỉ start khi có người bấm xác nhận".
  - Job có thể bật `auto_approve` (tự duyệt mọi cổng). Khi đó, nếu tự đăng thì video ra ngoài mà **chưa ai xem**.

## Quyết định (đề xuất phương án A)
1. **"Người bấm" gồm cả ô *Tự đăng* do người tick trên app** lúc tạo video / series.
   - Ghi lại sự đồng ý trong job (`brief.json` → `publish_auto`) hoặc series (`settings.publish`) với
     `enabled_by: "human"`, thời điểm và nguồn `"app"`.
   - LINE, agent, runner và series tự chạy **không** bật được: API chỉ nhận cờ này từ app, như PB8.
   - Tắt được bất cứ lúc nào ở trang job / series.
2. **Video lẻ** (Tạo video, tab Sản xuất của `/anim`):
   - Form có thêm khung **Tự đăng khi xong**, mặc định **tắt**. Trong khung:
     - các nền tảng đã kết nối của kênh đã chọn (mặc định tick hết);
     - chế độ xem (công khai / riêng tư, theo mặc định của kênh);
     - thời điểm: *ngay khi xong* hoặc *giờ hẹn*.
   - Khi job **phát hành**, gateway (cùng nhịp `publish_tick`) chạy kiểm tra trước khi đăng, với caption số 1 của
     bước caption và không đòi tick checklist (giống PB8). Đạt thì bắt đầu tác vụ `publish` như nút Đăng.
     - Có lỗi chặn thì không đăng: job ghi "tự đăng dừng: <lý do>", báo LINE, người mở hộp Đăng bài để xử lý.
   - **Bản cuối phải do người duyệt:** không có bài nào ra ngoài mà chưa ai xem.
     - *Làm rõ 2026-12-06 (chủ dự án chọn "một chạm Duyệt & đăng"):* bước Dựng (`compose` / `render`) không thuộc
       `line.gates` mặc định nên checkpoint của nó luôn `approved_by: auto`. Vì vậy "người duyệt bản cuối" là nút
       **Duyệt & đăng** trên trang job của app.
     - Khi job xong, tự đăng chuyển sang "chờ duyệt bản cuối" và báo LINE (mở app để xem video). Bấm nút thì ghi
       `approved_by: human` vào `publish_auto.json`, rồi đăng ngay theo thiết lập lúc tạo: không mở hộp Đăng bài, không
       tick checklist.
     - Nếu checkpoint bước Dựng đã có `approved_by: human` (người tự đưa bước này vào cổng duyệt) thì đăng luôn khi xong.
     - Runner không đổi.
3. **Series** (Tạo series, tab Sản xuất của `/anim`):
   - Form có thêm khung **Tự đăng các tập**, mặc định tắt, gồm đúng các ô của PB8 (nền tảng, giờ bắt đầu, cách nhau,
     danh sách phát YouTube).
   - Tạo series xong, app gọi `PUT /api/series/{sid}/publish` có sẵn. Backend không đổi; phần còn lại theo PB8.
   - Các tập đăng theo PB8 như hiện nay (đúng lựa chọn đã duyệt: "Series dùng tự đăng PB8 có sẵn"), không cần chạm
     "Duyệt & đăng" từng tập.
     - Lý do: series lên lịch tập cách nhau 3 giờ; bắt chạm từng tập thì mất tác dụng.
     - Muốn tập nào cũng phải được xem trước thì cần một ADR mới (đổi PB8).
4. **Không đổi:**
   - không token trong log / API / `publish.json`;
   - tải dở thì tải tiếp, không bài trùng;
   - TikTok lỡ hơn 1 giờ thì không đăng;
   - nhãn AI tự bật.
5. **API:**
   - `NewJob` thêm trường tuỳ chọn `publish_auto` (`platforms`, `privacy`, `at`).
   - Thêm `PUT /api/jobs/{id}/publish-auto` để bật / tắt sau khi tạo. Endpoint qua `guard`, có test, lỗi giống
     `/publish/check`.
   - Không gửi trường mới thì mọi thứ như cũ (parity P-2 giữ nguyên).
6. **Sửa văn bản sau khi duyệt:**
   - SPEC: "không bao giờ đăng khi chưa có người bấm **nút Đăng, hoặc ô Tự đăng do người tick trên app (ADR-0036);
     tự đăng chỉ chạy khi bản cuối do người duyệt**".
   - AGENTS quy tắc 7: tương tự.
   - `docs/PUBLISH-PLAN.md` thêm mục *Tự đăng lúc tạo*.
   - Kèm test: không có request ra ngoài khi cờ do người khác bật hoặc bản cuối tự duyệt.

## Hệ quả
- **Được:** tạo xong là đủ. Video lẻ lên kênh ngay khi người duyệt bản cuối; series tự lên lịch như PB8.
- **Mất / rủi ro:**
  - Caption được chọn tự động (số 1), không có ai đọc lại lúc đăng.
  - Người vẫn xem video ở cổng cuối, nhưng không tick checklist.
  - Với video lẻ, cần thêm một vòng kiểm tra trong gateway.

## Phương án đã cân nhắc
| Phương án | Vì sao |
|---|---|
| **A (đề xuất):** ô Tự đăng lúc tạo + bản cuối phải do người duyệt | Không bài nào ra ngoài mà chưa ai xem; vẫn bỏ được thao tác mở hộp Đăng bài. |
| B: tự đăng cả khi `auto_approve` (không ai xem) | Nhanh nhất, nhưng một video lỗi (sai sự thật, sai nhạc bản quyền) lên kênh thật mà không ai chặn. Muốn vậy thì chủ studio chọn rõ B. |
| C: tick lúc tạo chỉ làm sẵn hộp Đăng bài; lúc xong vẫn phải bấm Đăng | Giữ nguyên SPEC, nhưng chưa phải "tự đăng" như yêu cầu. |
| D: chỉ làm cho series (PB8 đã có, chỉ đưa ô ra form tạo) | Ít việc, không đổi SPEC, nhưng video lẻ không có. |
