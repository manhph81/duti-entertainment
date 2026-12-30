---
name: ui-options
description: So sánh 2 phương án bố cục khác hẳn nhau cho tối đa 3 màn rủi ro cao (màn dùng hằng ngày của role chính, lưới sửa trực tiếp nhiều cột, luồng popup nhiều bước) trên Claude Artifact (Design canvas) — tả người dùng, hỏi tối đa 5 câu kèm mặc định, vẽ 2 phương án tĩnh với dữ liệu giống thật và đủ trạng thái, nêu được / mất, tự đi thử, rồi chờ người chọn. Dùng ở bước 4 (G2) sau `/basic-design-screens` và `/ui-mock`, khi `walkthrough.md` có chỗ loại `Bố cục` mức Cao, hoặc khi người gõ /ui-options, "so sánh bố cục", "2 phương án màn …", "layout option". Không thay `/ui-mock`, không sửa 画面設計書, không phải code sản phẩm.
---

# So sánh phương án bố cục (`/ui-options`)

`/ui-mock` viết **một** bố cục cho mỗi màn (màn 既存 theo tài liệu cũ, màn 新規 theo 画面設計書), nên không trả lời được câu "xếp màn thế nào thì người dùng làm nhanh và ít sai". Skill này làm việc đó cho **vài màn đáng công**: vẽ 2 phương án khác hẳn nhau để người có thứ so sánh rồi mới chọn.

`docs/harness/` = thư mục có `harness.md`.

## Áp dụng ở dự án này (thắng phần dưới khi khác nhau)

Dự án không có `/ui-mock`, `/basic-design-screens`, `/qa-triage` và không có 画面設計書. Thay bằng:

- **Màn**: gọi bằng route của app (vd `/videos`, `/create`), theo `apps/app/COVERAGE.md`.
- **Có gì trên màn**: đọc file route trong `apps/app/app/` và `spec.md` của gói. Điều kiện vào: spec phần A của gói đã duyệt.
- **Kiểu dáng**: component ở `apps/app/src/components/ui/`, màu ở `apps/app/tailwind.config.js`; vẽ đủ khổ 390px và 1280px.
- **Sau khi chọn**: sửa `spec.md` phần B rồi code màn. Quyết định áp cho nhiều màn thành ADR ở `docs/adr/`. Câu nghiệp vụ hỏi thẳng chủ dự án.

Phân vai giữa hai skill (ở dự án có `/ui-mock`):

| | `/ui-mock` | `/ui-options` |
|---|---|---|
| Phạm vi | Mọi màn | Tối đa 3 màn / luồng mỗi lượt |
| Bố cục | Một bố cục cho mỗi màn, theo template giao diện đã chọn trong 3 template (`design/mock/templates.md`), viết bằng code thật | Agent thiết kế, 2 phương án |
| Nguồn | Tài liệu cũ của khách (màn 既存), 画面設計書 (màn 新規) | 画面設計書 (mục, sự kiện, kiểm) + bối cảnh người dùng |
| Nơi vẽ | Code thật trong `docs/harness/design/mock/` | Claude Artifact (Design canvas), riêng tư |
| Kết quả | Ảnh 「モック・仮」 trong 画面設計書 | Phương án được chọn → đầu vào UI của bước 5 |

Thiết kế vẫn là nguồn duy nhất về **có gì** trên màn; skill này chỉ quyết **xếp thế nào**.

## Đầu vào

1. Đối số: danh sách `画面ID` hoặc tên luồng (tối đa 3 màn, popup của cùng một luồng tính là một). Không có đối số → đề xuất theo tiêu chí dưới rồi hỏi người chọn.
2. Điều kiện vào: spec phần A của gói `Đã duyệt` (G1); `design/screens/<画面ID>.json` của các màn đó có và qua được `build_screen_design.py`; đã chạy `/ui-mock` (có code mock ở `design/mock/`, nên có `walkthrough.md`).
3. Đọc: User Story và bảng vai × chức năng ở spec phần A của gói; `screens/<画面ID>.json` (画面項目, イベント, 入力チェック, メッセージ); `design/mock/walkthrough.md`; ảnh `design/mock/img/<画面ID>.png` và `img/state-max|state-error/`; template giao diện đã chọn ở `design/mock/templates.md` (chưa chọn thì chờ, không vẽ trên giao diện sắp bỏ); dữ liệu mẫu của mock (`design/mock/src/…/Data/SampleData/`; dự án còn file cũ `mock-hints.json` thì đọc `_samples` ở đó).

**Chọn màn** (đủ ít nhất 2 trong 4, ghi lý do vào `options.md`):

- Role chính dùng nhiều lần mỗi ngày, hoặc là bước không bỏ qua được của luồng chính.
- Lưới sửa trực tiếp từ 8 cột trở lên, hoặc form từ 15 mục trở lên.
- Luồng từ 3 popup / bước nối tiếp trở lên.
- `walkthrough.md` có chỗ loại `Bố cục` hoặc `Thiết kế` mức Cao, hoặc ảnh `state-max` có chữ bị cắt / cột tràn.

Màn danh sách + form đăng ký thông thường (マスタ) không dùng skill này: bố cục của `/ui-mock` là đủ.

## Đầu ra

| Nơi | Nội dung |
|---|---|
| `docs/harness/design/options/<YYYYMMDD>-<tên ngắn>/options.md` | Khối trạng thái 3 dòng (cho `/approve`); người dùng và bối cảnh; câu hỏi + trả lời; bảng so sánh; link artifact; kết quả tự đi thử; **phương án đề xuất**; việc phải làm sau khi chọn |
| `…/canvas/project/` | Bản chép các file đã đưa lên canvas (`canvas.json`, `*.dc.html`), để repo còn giữ nguồn khi artifact đổi / mất |
| Claude Artifact (Design canvas) | Các artboard của 2 phương án. **Riêng tư**; chỉ người mới chia sẻ |

## Dữ liệu được đưa lên artifact (harness §7)

Artifact nằm ngoài repo (claude.ai). Chỉ đưa lên thứ đã có trên UI mock:

- Được: tên màn, tên mục, nhãn nút, mã thông báo `MSG-…`, dữ liệu mẫu giả từ `_samples`, tên role.
- **Không**: tên khách và khách của khách, tên người, tên tenant thật; nội dung chép từ thư mục tài liệu khách; mã nội bộ (G-xxx, BR, AC, ADR, CR, Q-xx); thông tin đăng nhập, URL môi trường; chữ tiếng Việt của bản review.
- Tên artifact và tên hệ thống trên artboard đặt trung tính (vd 「注文詳細 レイアウト案」, header 「業務システム（モック）」).
- Không gọi tool đổi quyền xem. Gửi khách hay chia sẻ cho ai là việc của người.

Trước khi publish, tự soát cả các file `.dc.html` theo danh sách trên (người xem đọc được mọi file, kể cả phần không hiển thị).

## Các bước

1. **Tả người dùng trước khi tả màn.** Viết 3–5 dòng vào `options.md`, lấy từ spec phần A (trỏ mã US / BR): ai, làm việc gì, ở đâu, bằng thiết bị gì, mỗi ngày bao nhiêu lần, vội hay không, sai thì hậu quả gì. Spec không nói thì ghi "chưa biết", không tự bịa; điểm ảnh hưởng tới bố cục thì đưa vào câu hỏi ở bước 2.
2. **Hỏi trước khi vẽ: tối đa 5 câu, mỗi câu kèm phương án mặc định.** Hỏi người trong phiên bằng `AskUserQuestion` (Tech Lead / PM / BA), không hỏi khách. Chỉ hỏi điều làm đổi bố cục (vd số dòng thường gặp của một đơn; có dùng máy quét mã vạch / bàn phím là chính không; độ phân giải màn hình hiện trường; sửa từng dòng hay sửa hàng loạt; bước nào hay bị làm sai). Không ai trả lời → dùng mặc định và ghi "giả định". Câu thuộc nghiệp vụ mà chỉ khách biết → không hỏi ở đây, ghi vào `options.md` mục "Chuyển `/qa-triage`" và vẽ theo giả định.
3. **Nghĩ 2 phương án khác nhau về nguyên tắc tổ chức**, không phải hai bản khác màu / khác khoảng cách. Ví dụ cặp hợp lệ: lưới sửa trực tiếp ↔ danh sách gọn + panel chi tiết một dòng; chuỗi popup nối tiếp ↔ một trang nhiều bước có tóm tắt lựa chọn; thao tác ở đầu màn ↔ thanh thao tác cố định ở đáy theo số dòng đang chọn. Mỗi phương án ghi một câu "tối ưu cho tình huống nào".
   - Ràng buộc: cùng bộ 画面項目, イベント, 入力チェック của 画面設計書 — **không thêm, không bỏ, không đổi tên mục / nút**. Được: đổi thứ tự, gom nhóm, ẩn bớt vào vùng mở rộng (mục vẫn tồn tại), đổi popup thành panel nếu số bước và dữ liệu không đổi.
   - Phương án cần đổi thiết kế (thêm / bỏ mục, gộp màn, đổi 遷移) vẫn được nêu nhưng đánh dấu **「cần đổi thiết kế」** kèm danh sách chỗ đổi: chọn nó thì phải qua CR (§3.4).
   - Chuẩn enterprise (§15): giữ được thao tác bàn phím, vùng bấm ≥ 44 px, tương phản chữ 4.5:1 (WCAG 2.1 AA); mã màu / cỡ chữ là tham số, chưa phải thiết kế chốt.
4. **Vẽ bản tĩnh trước** (chưa làm bản bấm được). Mỗi phương án × mỗi màn một artboard ở trạng thái 通常, cộng tối thiểu:
   - 最大桁: mọi ô ở độ dài tối đa của cột 書式 (lấy từ kịch bản `max` của mock), để thấy chỗ vỡ;
   - 入力エラー: đúng ô có trong 入力チェック, kèm mã thông báo;
   - màn có bảng: thêm 0件; màn theo `leave_confirm` của mock: thêm hộp xác nhận rời màn.
   Dữ liệu lấy từ `_samples` (cùng 商品コード, cùng số lượng với UI mock). Số liệu tính toán trên màn (tổng số dòng chọn, tổng 数量) phải **cộng đúng** với dữ liệu đang vẽ.
5. **Đưa lên Claude Artifact.** Gọi `guide` của MCP `claude-artifacts` với `intent: "design"` và làm đúng hướng dẫn nó trả về (loại Design; mỗi artboard một file; viết từng file rồi gửi). Bố trí canvas: mỗi phương án một hàng, tiêu đề hàng 「案A：<một câu>」「案B：<một câu>」, các trạng thái xếp từ trái sang phải theo cùng thứ tự ở cả hai hàng để so được theo cột. Được / mất viết ở `options.md` và câu trả lời, không vẽ vào artboard. Làm việc trong thư mục tạm của phiên, xong thì chép `project/` vào `…/canvas/project/`.
   - Phiên không có MCP `claude-artifacts` (hoặc bị từ chối): dừng, báo người; không tự chuyển sang dịch vụ khác. Người đồng ý thì vẽ 2 file HTML tự chứa trong `…/canvas/` thay thế và ghi rõ ở `options.md`.
6. **Xem lại kết quả và tự đi thử từng phương án** như người dùng lần đầu, với cùng một việc lấy từ User Story (vd "xử lý 12 cái của một 商品 trong đơn này, 2 dòng khác bỏ qua"). Với mỗi phương án ghi: số lần bấm / số lần chuyển vùng nhìn để xong việc; 3 chỗ dễ nhầm nhất theo mức (Cao / Vừa / Thấp), mỗi chỗ đủ "chỗ nào — vướng gì — muốn sao"; chỗ nào vỡ ở 最大桁. Lỗi vẽ (chữ cắt, chồng lấn) thì sửa trước khi báo.
7. **Viết `options.md`** (mẫu dưới), trạng thái `Nháp`. Nêu **một** phương án đề xuất và lý do gắn với người dùng ở bước 1; không để người đọc tự suy.
8. Báo người: link artifact, bảng so sánh rút gọn, phương án đề xuất, câu còn giả định. **Dừng ở đây chờ người chọn.**

### Sau khi người chọn (`/approve design/options/<…>/options.md`)

- Ghi phương án được chọn và người chọn vào mục "Quyết định" của `options.md`. Tech Lead duyệt (thuộc G2); phương án 「cần đổi thiết kế」 thì thêm PM và mở CR trước.
- **Lúc này mới dựng bản bấm được** của phương án đã chọn, nếu người yêu cầu (demo, thử với người dùng): trên cùng canvas, thêm artboard có điều khiển hoạt động; không dựng cho phương án bị loại.
- Chuyển kết quả đi đâu:
  - Bố cục đã chọn → mục "Đầu vào UI" trong `plan.md` của gói (bước 5), trỏ về `options.md`.
  - Có đổi mục / sự kiện / 遷移 → sửa `screens/<画面ID>.json` bằng `/basic-design-screens` (về `Nháp`, duyệt lại; đã gửi khách thì CR), rồi sửa code màn bằng `/ui-mock`.
  - Quyết định áp cho nhiều màn (vd "mọi lưới sửa trực tiếp dùng thanh thao tác ở đáy") → ADR ở `docs/adr/`.
- Ảnh 「モック・仮」 trong 画面設計書 giữ nguyên: đó vẫn là ảnh chụp từ mock theo thiết kế, không thay bằng ảnh của phương án.

## Mẫu `options.md`

```markdown
Trạng thái: Nháp
Người duyệt:
Ngày duyệt:

# Phương án bố cục — <tên màn / luồng> (<YYYY-MM-DD>)

Màn: <画面ID, …> · 画面設計書 v<x.y.z> · Artifact: <link> (riêng tư)
Lý do chọn màn: <tiêu chí nào trong 4>

## 1. Người dùng và bối cảnh   (mỗi dòng trỏ US / BR; chưa biết thì ghi "chưa biết")
## 2. Câu hỏi trước khi vẽ     | # | Câu hỏi | Mặc định | Trả lời / giả định | Ai trả lời |
## 3. Hai phương án
| | 案A <tên> | 案B <tên> |
|---|---|---|
| Nguyên tắc tổ chức | | |
| Tối ưu cho | | |
| Được | | |
| Mất | | |
| Số bước cho việc "<việc thử>" | | |
| Vỡ ở 最大桁 | | |
| Cần đổi thiết kế | Không / Có: … | |
## 4. Tự đi thử               (mỗi phương án 3 chỗ: mức / chỗ nào / vướng gì / muốn sao)
## 5. Đề xuất                 (một phương án + lý do; điều kiện để chọn phương án kia)
## 6. Chuyển `/qa-triage`     (câu nghiệp vụ chỉ khách trả lời được, nếu có)
## 7. Quyết định              (người chọn điền: phương án, ngày, ghi chú)
## 8. Việc sau khi chọn       (plan.md gói nào, màn nào phải sửa thiết kế, có cần ADR)
```

## Kiểm trước khi báo xong

- Tối đa 3 màn; mỗi màn đúng 2 phương án, khác nhau về nguyên tắc tổ chức.
- Mỗi phương án có đủ 通常, 最大桁, 入力エラー (và 0件 nếu có bảng); cùng thứ tự trạng thái ở hai hàng.
- So mục trên artboard với 画面項目: không thừa, không thiếu, không đổi tên; chỗ lệch đã đánh dấu 「cần đổi thiết kế」.
- Không có tên khách, tên người, mã nội bộ, chữ tiếng Việt, dữ liệu thật trên artboard và trong file; artifact còn riêng tư.
- `options.md` có khối trạng thái `Nháp`, một phương án đề xuất, các giả định ghi rõ; `canvas/project/` đã chép.
- Nêu rõ: agent đi thử không thay được người dùng thật — nên giao đúng việc thử đó cho một người chưa biết hệ thống và quan sát chỗ họ khựng trước khi chốt.
- Không tự ghi `Đã duyệt`, không chia sẻ artifact, không commit, không gửi khách.
