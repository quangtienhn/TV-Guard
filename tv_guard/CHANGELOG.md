# Changelog

## 0.7.2

- **Khóa hết giờ chỉ bật trên app được tính giờ**: trước đây hết hạn
  mức ngày/phiên là khóa engage bất kể app đang mở, chỉ watchdog kéo
  về mới tôn trọng app tự do — đang xem app không tick (chế độ chỉ app
  đã tick) hoặc app loại trừ vẫn bị trang khóa nhảy vào một lần. Nay
  khóa quota/phiên chỉ engage khi app được tính giờ ở tiền cảnh; app
  tự do xem bình thường khi đã hết hạn mức, mở lại app tính giờ mới
  khóa + kéo về như cũ. **Giờ ngủ vẫn khóa bất kể app** khi TV bật,
  khóa thủ công nguyên. Khóa đã engage không tự gỡ khi chuyển app tự
  do hay ngồi trang khóa — chỉ gỡ khi điều kiện hết thật (thưởng/đặt
  lại/qua ngày, nghỉ đủ ngưỡng phiên, hết giờ ngủ mà hạn mức còn);
  hết giờ ngủ mà hạn mức cũng hết thì khóa giữ nguyên, lý do chuyển
  sang hết giờ để thưởng/mở khóa đúng nghĩa. Chế độ tính tất cả app
  giữ hành vi cũ (mọi app trừ loại trừ/trang khóa đều tính giờ).
- Kiểm chứng: mô phỏng đúng cấu hình thực tế (chỉ tick YouTube
  AdFree, ngày thường 90/phiên 30/nghỉ 3: hết giờ ngày mở TiviBro/Home
  không khóa, mở YouTube khóa quota; hết phiên tương tự; giờ ngủ mở
  TiviBro vẫn khóa; đã khóa chuyển TiviBro không tự gỡ, quay YouTube
  bị kéo về) + 151/151 unit test. Chưa chạy trên TV thật.

## 0.7.1

- **Panel trong HA theo theme Home Assistant**: nền không còn tô cứng.
  Biến CSS của HA không tự xuyên qua iframe ingress, nên panel đọc
  `--primary-background-color`, `--card-background-color`,
  `--secondary-background-color`, `--primary-text-color`,
  `--secondary-text-color`, `--divider-color`, `--primary-color` từ
  trang HA cha cùng origin (phần tử `home-assistant`, rồi `body`,
  `html`; giá trị dạng `var(--ha-…)` được giải về giá trị thật của
  trang cha) và đổi theo khi HA đổi theme. Theme tối của HA thì panel
  tối theo, chữ/nút outline vẫn đọc rõ; teal/đỏ/vàng focus giữ làm
  điểm nhấn. Trang sau PIN trên TV không có HA cha nên giữ nền sáng
  nhẹ 0.7.0 làm dự phòng.
- **Phân vùng lại bảng điều khiển**: thẻ tổng quan ngang ba vùng
  (trạng thái + đã xem/thưởng | Còn trong phiên | Còn hôm nay, vạch
  ngăn dọc) trên màn rộng, xếp dọc trên điện thoại; hàng dưới hai cột
  **Điều khiển** (thưởng + chế độ xem + đặt lại) | **Cài đặt**; thẻ
  SSAP/Ảnh nền/PIN ở hàng dưới. Điện thoại một cột, không tràn ngang.
- **Chỉ giao diện**: mọi chức năng, logic, API và nhãn đã chốt giữ
  nguyên; màn hình khóa giữ nguyên phong cách xanh 0.5.0.
- **Chưa kiểm chứng trên HA/TV thật**: theme thật của HA (sáng/tối/tùy
  chỉnh) trong iframe ingress, bố cục hai cột trên webOS.

## 0.7.0

- **Thiết kế lại bảng điều khiển sáng nhẹ** theo mẫu phụ huynh gửi
  (kiểu YGuard): nền kem `#faf6ef`, thẻ trắng viền mảnh bo góc, chữ
  navy đậm, điểm nhấn teal `#0f766e`, pill trạng thái xám, nút
  outline + nút chính teal đặc (Lưu cài đặt/Lưu PIN/Tải ảnh/Mở
  khóa), đỏ chỉ ở **Khóa ngay**, vàng chỉ ở nút đang chọn bằng mũi
  tên trên TV. Thẻ tổng quan hai cột **Còn trong phiên / Còn hôm
  nay** số lớn + thanh tiến trình mảnh, phụ Đã xem hôm nay/Giờ
  thưởng. **Chỉ giao diện**: mọi chức năng, logic, API và nhãn đã
  chốt (Xem 2 giờ…) giữ nguyên; màn hình khóa giữ nguyên phong cách
  xanh 0.5.0.
- **Sửa tràn ngang trên điện thoại** (ô cài đặt vượt khỏi khuôn ở
  0.6.0): `minmax(0,1fr)`/`min-width:0` cho mọi lưới và ô nhập,
  nhãn dài + `app_id` dài tự xuống dòng, checklist app không tràn,
  nút thưởng/điều khiển hai cột gọn trên màn hẹp.
- Header bảng điều khiển hiện **app đang mở thật** (trước lấy app
  trước khóa nên có lúc ghi TiviBro trong khi đang ở OpenLauncher);
  header màn hình khóa vẫn là app trước khóa.
- **Chưa kiểm chứng trên TV/điện thoại thật**: bố cục sáng trên
  webOS 1920×1080, panel HA/điện thoại sau cập nhật.

## 0.6.0

- **Thiết kế lại bảng điều khiển** (trang sau PIN trên TV + panel
  ingress HA) đồng bộ phong cách màn hình khóa 0.5.0: nền gradient
  xanh dương + sóng/mặt trời SVG, thẻ bo góc lớn nền navy mờ, chữ
  trắng, nhãn nhỏ vàng nhạt chữ hoa giãn cách, nút bo góc đều nhau,
  nút/ô đang chọn sáng vàng `#f7d774` chữ tối như phím PIN. Header
  logo TV Guard + app đang xem + pill trạng thái góc phải (Đang khóa
  kèm lý do / Đang xem · tính giờ / Không tính giờ / Guard đang tắt /
  Xem tự do còn phút:giây). Thẻ tổng quan: Phiên này còn / Hôm nay
  còn đếm ngược phút:giây kèm thanh tiến trình, Đã xem hôm nay, Giờ
  thưởng. Cụm Thưởng/Điều khiển/Đặt lại và mọi thẻ cài đặt (hạn mức,
  giờ ngủ, chế độ tính giờ + checklist app, đổi PIN, ảnh nền, ghép
  nối SSAP) giữ nguyên chức năng, nhóm thẻ tiêu đề nhãn vàng, form
  2 cột trên TV, 1 cột màn hẹp; panel HA vẫn gọn, TV chữ lớn, mũi tên
  spatial không vòng tới mọi nút/ô. Nền xanh cố định như màn khóa
  nên bảng điều khiển **không còn sáng/tối theo hệ thống**
  (`prefers-color-scheme`). Không đổi hành vi/logic; `/api/status`
  chỉ bổ sung `parent_remaining_seconds` cho pill xem tự do.
- **Chưa kiểm chứng trên TV thật**: bố cục bảng điều khiển 1920×1080,
  điều hướng mũi tên qua mọi thẻ, panel HA ~1100px.

## 0.5.0

- **Thiết kế lại màn hình khóa trên TV** theo mẫu phụ huynh chốt: bên
  trái logo TV Guard + app đang xem, nhãn "DÀNH CHO PHỤ HUYNH", tiêu
  đề lớn theo lý do khóa (hết giờ phiên/hôm nay, đến giờ ngủ, phụ
  huynh đã khóa), lời nhắn tùy chỉnh nếu có, đếm ngược **Phiên này
  còn / Hôm nay còn** dạng phút:giây (giờ:phút:giây khi từ 1 giờ),
  giờ ngủ hiện thêm "Mở lại lúc HH:MM"; bên phải thẻ PIN bo góc nền
  tối với phím 1–9/Xóa/0/OK, phím đang chọn sáng vàng, dòng trạng
  thái ghép Home Assistant; góc trên phải pill "Đang khóa · lý do",
  dưới cùng gợi ý phím remote. **Không có nút Về Home** (đường thoát
  khỏi màn hình khóa). Không ảnh nền tùy ý thì nền gradient xanh +
  mặt trời/sóng vẽ bằng SVG trong trang, không file ảnh/font ngoài;
  có ảnh thì phủ toàn màn hình kèm lớp gradient tối để chữ đọc rõ.
  Nhập PIN giữ nguyên: phím số remote + OK + Back, không ô nhập nên
  không bật bàn phím ảo, click chuột vào phím vẫn chạy, mũi tên
  chọn phím không vòng. Cú click tự động SSAP vẫn click giữa màn
  hình — bố cục chừa vùng giữa trống (cột thông tin tối đa 820px,
  thẻ PIN ở phía phải) nên click không trúng phím/nút nào. Trang cài
  đặt sau PIN và panel HA giữ nguyên.
- `/api/status` bổ sung `session_remaining_seconds` (null khi tắt
  hạn mức phiên), `daily_remaining_seconds`, `sleep_end`,
  `last_app`/`last_source`, `ssap_paired`, `lock_message_custom` cho
  màn hình khóa; không lộ PIN/client-key.
- **Chưa kiểm chứng trên TV thật**: bố cục 1920×1080, đếm ngược,
  click tự động trúng vùng trống, ảnh nền tùy ý với lớp phủ mới.

## 0.4.2

- **Xoá EXIF/metadata khi tải ảnh nền**: ảnh lưu trong add-on được
  trang TV đọc qua đường dẫn cố định không cần đăng nhập trong LAN,
  nên từ 0.4.2 server xoá metadata trước khi lưu — JPEG bỏ
  APP1 (EXIF/XMP), APP12, APP13 (Photoshop/IPTC), COM; PNG bỏ
  eXIf/tEXt/iTXt/zTXt/tIME; WebP bỏ chunk EXIF/XMP và xoá cờ tương
  ứng trong VP8X. Chỉ cắt segment/chunk bằng thư viện chuẩn, không
  re-encode, dữ liệu ảnh giữ nguyên từng byte (profile màu
  ICC/APP2/iCCP/ICCP vẫn giữ). Ảnh hỏng cấu trúc bị **từ chối tải
  lên** thay vì lưu nguyên bản còn metadata. Lưu ý: ảnh dọc chụp
  bằng điện thoại dựa vào cờ xoay EXIF có thể hiện ngang — xoay đúng
  chiều trước khi tải. Panel có ghi chú ngắn ngay dưới ô chọn ảnh.
- **Chưa kiểm chứng trên TV thật**: tải ảnh chụp điện thoại làm nền,
  màn hình khóa hiển thị đúng chiều/màu.

## 0.4.1

- **Mở khóa sau khi hết quota phiên = bắt đầu phiên mới**: trước đây
  nhập PIN rồi bấm **Mở khóa** xong bị khóa lại ngay, vì bộ đếm phiên
  vẫn ở mức hết hạn. Từ 0.4.1, nếu hạn mức phiên đã hết thì mở khóa
  (nút trên TV sau PIN, panel HA, hay API/script cùng action `unlock`)
  reset bộ đếm phiên về 0 tại thời điểm mở khóa, phiên mới có trọn
  hạn mức phiên và đếm tiếp từ đó. **Hạn mức ngày giữ nguyên tích
  lũy**: nếu ngày cũng đã hết quota thì vẫn khóa lại với lý do hết
  giờ ngày — muốn xem tiếp phải thưởng thêm phút hoặc đặt lại bộ đếm
  hôm nay. Mở khóa khi phiên chưa hết (khóa thủ công/giờ ngủ giữa
  phiên) **không** reset phiên đang dở. Thưởng vẫn cộng vào cả hai
  hạn mức như cũ.
- **Chưa kiểm chứng trên TV thật**: hết quota phiên → PIN → Mở khóa →
  xem tiếp trọn phiên mới không bị khóa lại.

## 0.4.0

- **Tắt bàn phím ảo của TV trên màn hình PIN**: ô PIN không còn là
  phần tử `<input>` nữa (trước đây ô PIN nhận focus là webOS bật bàn
  phím ảo che màn hình khóa). PIN hiện dạng chấm trên một khối chữ
  (`tabindex=-1` nhận focus trang), phím số/OK/Back của remote và
  bàn phím máy tính (panel/LAN) đi thẳng vào handler phím của trang,
  click chuột bay bất cứ đâu cũng chỉ focus khối chấm. Bàn phím số
  trên màn hình bấm chuột như cũ.
- **Ảnh nền màn hình khóa tùy ý**: panel HA (ingress) có thẻ **Ảnh
  nền màn hình khóa** — tải ảnh JPG/PNG/WebP tối đa 8MB (kiểm tra
  magic bytes phía server, không tin content-type), xem trước
  thumbnail, xóa về nền đỏ mặc định. Ảnh lưu trong `/data`, trang
  khóa phủ ảnh toàn màn hình kèm lớp phủ mờ nhẹ, lời nhắn khóa hiện
  chữ trắng phía trên thẻ PIN; cache-bust theo phiên bản ảnh. Chỉ
  ingress tải/xóa được, trang TV chỉ đọc; ảnh hỏng/thiếu tự fallback
  nền mặc định.
- **Chưa kiểm chứng trên TV thật**: bàn phím ảo còn hiện khi nhập PIN
  không, ảnh nền hiển thị/đọc chữ trên TV.

## 0.3.2

- **Auto-click chờ trang khóa lên tiền cảnh**: test thật 0.3.1 cho thấy
  nút **Gửi click thử** làm con trỏ di chuyển rồi click (chuỗi kích
  hoạt đúng), nhưng màn hình khóa hiện ra lại không có click tự động.
  Nguyên nhân: `current_app` chỉ cập nhật theo vòng poll ~5 giây của
  HA, nên worker kiểm tra cố định sau 1,8 giây vẫn thấy app cũ trước
  khóa (YouTube...) và tự hủy im lặng. Từ 0.3.2 worker chờ theo nhịp
  1 giây, tối đa 20 giây, tới khi vẫn đang khóa **và** trình duyệt đã
  ở tiền cảnh mới gửi chuỗi kích hoạt; mở khóa giữa chừng thì hủy
  ngay, hết 20 giây chưa thấy trình duyệt thì thôi. Log add-on ghi mọi
  nhánh để đối chiếu: `ssap auto-click scheduled / waiting
  foreground=<app> / pointer activation sent / cancelled: <lý do> /
  timeout`. Worker đang chờ không bị watchdog relaunch thay thế, và
  nút Gửi click thử không chạm vào throttle chống spam nên test ngay
  trước khi khóa thật không nuốt mất click của lần khóa.
  **Chưa kiểm chứng trên TV thật**: khóa TV, chờ vài giây, con trỏ có
  tự xuất hiện và nhập PIN thẳng bằng phím số không.

## 0.3.1

- **Kích hoạt chuột bay trước khi click (SSAP)**: test thật 0.3.0 cho
  thấy ghép nối OK, gửi click thử OK, nhưng màn hình khóa vẫn bắt di
  chuột + bấm OK một lần mới nhập PIN được — cú `move`+`click` trơ
  không làm con trỏ Magic Remote thức dậy. Từ 0.3.1 add-on gửi chuỗi
  kích hoạt giống thao tác tay: lăn cuộn xuống rồi lên (scroll dy ±1,
  tổng bằng 0), đưa con trỏ về góc, lướt ra gần giữa màn hình, lắc
  nhẹ qua lại, về đúng giữa, click, chờ 0,5 giây, click lần hai (giữa
  màn hình khóa là nền phía trên thẻ PIN, handler click-anywhere chỉ
  focus ô PIN nên click hai lần an toàn). Áp dụng cả auto-click khi
  khóa lẫn nút **Gửi click thử**. Định dạng frame kiểm chứng từ
  aiowebostv (`scroll`/`move`/`click`) và lgtv2. Log add-on ghi rõ
  chuỗi đã gửi (`ssap pointer activation sent: scroll(0,1) ...`).
  **Chưa kiểm chứng trên TV thật**: con trỏ có xuất hiện và PIN có
  nhập thẳng không.

## 0.3.0

- **Bỏ hẳn click chuột tay khi nhập PIN (SSAP auto-click)**: trang web
  đã cạn trick (0.1.5–0.2.0), nên add-on tự ghép nối thẳng với TV qua
  SSAP websocket (`wss://<tv>:3001`, dự phòng `ws://<tv>:3000`),
  websocket client tự viết bằng stdlib (vẫn không dependency). Điền
  option mới `tv_host` (IP TV; trống = tắt, giữ nguyên hành vi 0.2.0),
  vào panel bấm **Ghép nối TV**, TV hiện prompt thì bấm Đồng ý một lần;
  client-key lưu trong `/data/state.json`, không lộ qua API/log. Sau mỗi
  lần mở trang khóa, add-on xin pointer input socket
  (`com.webos.service.networkinput/getPointerInputSocket`) và tự gửi một
  click vào giữa màn hình để trang nhận focus — nhập PIN bằng phím số
  remote ngay, không di chuột. Chỉ click khi vẫn đang khóa và trình
  duyệt đang ở tiền cảnh; lỗi thì im lặng quay về click tay như 0.2.0.
  Panel có trạng thái ghép nối + nút **Gửi click thử** (chỉ trong panel
  HA). Manifest đăng ký không chữ ký trước (webOS mới blacklist chứng
  chỉ ký cũ), bị từ chối mới thử manifest ký cổ điển cho firmware cũ.
  **Chưa kiểm chứng trên TV thật**: prompt ghép nối và click tự động có
  kích hoạt PIN không.
- **Tắt Guard khi đang khóa = Mở khóa**: bấm Tắt Guard lúc trang khóa
  đang hiện thì TV quay về app/nguồn đang xem trước khóa và bỏ mute,
  giống nút Mở khóa. Không đang khóa hoặc tiền cảnh không phải trang
  khóa thì không điều hướng gì cả.
- **Thiết kế lại giao diện**: hệ thống lưới nút đều nhau (cùng chiều
  cao/bo góc/cỡ chữ, khoảng cách đều), chia cụm Thưởng / Điều khiển /
  Đặt lại với nhãn cụm, màu trầm hài hòa theo cụm (thưởng xanh dương,
  mở khóa xanh lá, đặt lại hổ phách, bố mẹ tím, khóa đỏ, guard xám),
  bỏ emoji trên nút. Header trạng thái thành 3 thẻ số liệu đều nhau
  (Phiên này / Hôm nay / Còn lại). Form cài đặt 2 cột đều, ô nhập đầy
  cột. Áp dụng cả panel HA (gọn) lẫn trang TV (lớn), sáng/tối theo hệ
  thống; giữ nguyên chức năng, `aria-disabled` + lý do, điều hướng mũi
  tên dừng ở cuối không cuộn tròn.

## 0.2.0

- **PIN một click, không cần ngắm nút**: fullMode (0.1.9) cũng không
  giải quyết được — đủ bằng chứng trên TV thật qua 0.1.5–0.1.9 rằng
  trình duyệt webOS không đưa phím remote nào (số, mũi tên, OK) cho
  trang trước cú click chuột đầu tiên, mọi trick phía trang (autofocus,
  any-key, fullMode) đều hỏng. Không thử trick trang nữa; giảm thao tác
  xuống tối thiểu: bàn phím số **hiện sẵn** trên màn hình khóa (bỏ nút
  "Hiện bàn phím"), **click chuột bay bất cứ đâu** trên màn hình cũng
  kích hoạt nhập PIN rồi bấm phím số remote. Handler click-anywhere cũ
  hỏng vì chỉ nghe `click` bubble, loại trừ click trúng
  BUTTON/INPUT/SELECT, không hiện bàn phím ẩn và không `preventDefault`
  nên focus bị trả về `<body>`; nay nghe capture-phase
  `pointerdown`/`mousedown`/`click` toàn trang + `preventDefault`.
  **Giới hạn:** một click chuột bay là tối thiểu của trình duyệt này.
  Bỏ hẳn click thì cần app cài trên TV, hoặc add-on tự gửi click qua
  SSAP pointer socket — ghi nhận hai phương án, chưa làm.
- **Nút đồng bộ nền đặc, chọn được bằng mũi tên**: Đặt lại giờ thưởng /
  Đặt lại bộ đếm hôm nay (cam hổ phách), Bố mẹ / Tắt chế độ bố mẹ (tím),
  Tắt/Bật Guard (xám đậm) — phân biệt cụm bằng màu như thưởng (xanh
  dương), mở khóa (xanh lá), khóa (đỏ). Trạng thái chưa dùng được dùng
  `aria-disabled` + mờ nhẹ thay vì `disabled` thật, nên mũi tên vẫn
  chọn vào được và bấm vào sẽ báo lý do ngắn thay vì im lặng.
- **Điều hướng mũi tên không cuộn tròn**: tới cuối hàng/hàng cuối thì
  dừng, bấm tiếp đứng yên; ngược lên đầu cũng dừng. Bỏ wrap-around.

## 0.1.9

- **Launch fullMode (giả thuyết đang kiểm chứng)**: any-key vẫn hỏng
  trên TV thật — mũi tên/OK cũng không tới trang trước thao tác chuột,
  tức trình duyệt mở kiểu thường giữ focus phím ở phần chrome của nó.
  `launch_mode: full` (mặc định mới) mở trang khóa bằng
  `system.launcher/open` (điều hướng đã kiểm chứng) rồi launch trình
  duyệt với `params {target, fullMode: true}` để trang toàn màn hình
  và nhận phím remote. Payload `launcher_launch` cũng sửa thành
  `params` + `fullMode` (bản cũ `{id, target}` thiếu cả hai).
  `launcher_open`/`launcher_launch` giữ làm dự phòng. **Đang dùng bản
  cũ phải đổi tay `launch_mode` sang `full`** trong Configuration.
  Watchdog kéo về giãn thành 10 giây tránh launch lặp nhấp nháy.
- **Điều hướng mũi tên theo hình học**: tự viết spatial navigation,
  phím mũi tên chuyển focus tới nút gần nhất theo hướng, vòng qua
  hàng/cột khác và cuộn vào tầm nhìn — không còn kẹt ở nút cuối hàng
  (+45). Trái/phải trong ô nhập liệu giữ hành vi gốc; OK trên nút đang
  focus bấm nút đó (đi được cả bàn phím PIN).
- **Icon/logo mới**: khiên + nút play gradient cyan→tím trên nền navy.
  File PNG không đẩy qua connector được — upload tay `icon.png` +
  `logo.png` vào `tv_guard/` trên GitHub web. Icon trong panel đồng bộ.

## 0.1.8

- **Bấm phím bất kỳ trên remote để nhập PIN**: màn hình khóa hiện hướng
  dẫn "Bấm phím bất kỳ trên remote để nhập PIN", focus ban đầu nằm ở nút
  "Hiện bàn phím" nên riêng phím OK cũng mở được bàn phím số; bất kỳ
  phím nào tới được trang (mũi tên, OK, số, Back...) đều hiện bàn phím +
  focus ô PIN ngay, không cần di chuột. Phím số đầu tiên tính luôn là
  số đầu của PIN; phím kích hoạt khác không đốt lượt PIN. Sau đó phím
  số nhập PIN, OK gửi, Back xóa như cũ. (Trình duyệt webOS không cấp
  phím số cho trang trước thao tác chuột — mũi tên/OK điều hướng focus
  thì tới được, nên dùng chính chúng để mở bàn phím.)
- **Nút Mở khóa màu xanh lá đậm**, khác hẳn hàng nút thưởng xanh dương.
- **Focus nút nhấp nháy chậm** (đổi độ sáng + quầng vàng ~1.2s) khi di
  chuyển bằng remote, tôn trọng `prefers-reduced-motion`.
- **Đặt lại bộ đếm hôm nay**: phút ngày + phút phiên + giờ thưởng về 0,
  có xác nhận; khóa hết giờ/phiên thì mở khóa + quay lại app + tắt
  mute, khóa thủ công/giờ ngủ chỉ reset số, không tự mở.

## 0.1.7

- **PIN trên TV, thử hướng mạnh hơn**: ô nhập PIN nay là ô hiển thị thật
  (type=password, hiện chấm, viền focus rõ) với autofocus, tự focus lại
  khi màn hình PIN hiện và mỗi giây nếu focus bị mất, click bất cứ đâu
  trên màn hình khóa cũng focus vào ô PIN (dự phòng 1 click, không cần
  ngắm nút "Hiện bàn phím"). Ô ẩn của 0.1.6 đã kiểm chứng trên TV thật
  là chưa đủ. **Giới hạn thật:** nếu trình duyệt webOS vẫn đòi thao tác
  người dùng (user gesture) mới cấp phím số cho trang, trang web không
  giải quyết triệt để được — phương án chắc chắn là app `.ipk` native
  cài lên TV (phase 2, chưa làm).
- **Nút "Mở khóa" lên đầu** hàng thao tác (trước các nút thưởng), chỉ
  hiện khi đang khóa, cả panel HA lẫn trang TV.
- **Đặt lại giờ thưởng**: nút đưa tổng phút thưởng hôm nay về 0, hiện
  số phút đang thưởng, có hỏi xác nhận; bỏ thưởng mà hết giờ thì khóa
  lại theo logic thường.
- **Chọn app được tính giờ**: chế độ "Tất cả app" (mặc định, như cũ) hoặc
  "Chỉ các app đã tick" — cài đặt liệt kê các app/cổng từng thấy trên TV
  dạng checkbox (ghi nhớ tối đa 30 app gần nhất), thêm được `app_id` thủ
  công. App không tick xem tự do, không tính giờ, không bị kéo về khi
  khóa hết giờ; khóa thủ công vẫn khóa mọi app, giờ ngủ giữ nguyên.
  Panel hiện app đang xem có đang tính giờ hay không.
- **Giao diện sáng/tối theo hệ thống** (`prefers-color-scheme`) cho panel
  và trang cài đặt; màn hình khóa đỏ giữ nguyên dễ đọc ở cả hai.

## 0.1.6

- Sửa nhập PIN trên TV phải di chuột bấm "Hiện bàn phím" trước mới bấm
  số remote được: trang khóa nay tự focus vào ô nhận phím ẩn ngay khi
  hiện, phím số + OK dùng được ngay không cần chạm chuột. Nút "Hiện bàn
  phím" vẫn còn dự phòng.
- Thưởng nhiều mức: mặc định **+10/+15/+20/+30/+45 phút** trên panel HA,
  trang TV và dashboard card; chỉnh được trong cài đặt
  (`bonus_options`, 1–240 phút/mức, tối đa 8 mức). API `bonus` nhận
  `minutes` và chỉ chấp nhận mức đã cấu hình; `bonus15` cũ vẫn chạy.
  Package HA thêm script `tv_guard_bonus` nhận field `minutes`.
- **Hạn mức 1 lần xem (phiên)** bên cạnh hạn mức cả ngày, mỗi loại riêng
  ngày thường/cuối tuần: vd phiên 30 phút, ngày 2 giờ. Lần xem chưa hết
  mà tắt nghỉ đủ lâu thì lần sau tính đủ phiên mới, các lần xem cộng dồn
  vào hạn mức ngày. "Nghỉ đủ lâu" là `session_gap_minutes` (mặc định
  5 phút không có app tính giờ ở tiền cảnh): nghỉ ngắn/chuyển app/tắt TV
  rồi bật lại ngay không reset phiên, chống lách. Mặc định hạn mức phiên
  = 0 (tắt) để không đổi hành vi bản cũ; tự đặt trong cài đặt. Thưởng
  cộng vào cả hai hạn mức. Panel hiện "Phiên này: x/30 · Hôm nay:
  y/120 · còn z phút"; thêm sensor
  `sensor.tv_guard_session_used_minutes` /
  `sensor.tv_guard_session_remaining_minutes`.

## 0.1.5

- `launch_mode` mặc định đổi thành `launcher_open`: kiểm chứng trên TV thật,
  `launcher_launch` chỉ đưa trình duyệt đã chạy nền lên trước mà không điều
  hướng tới trang khóa; `launcher_open` hiện đúng màn hình PIN.
- Nhập PIN bằng phím số trực tiếp trên remote rồi nhấn OK: nhận cả
  `ev.key`, keyCode hàng số 48-57 và numpad 96-105; Backspace/phím Back
  webOS (461) xóa số cuối. Bàn phím số trên màn hình khóa ẩn mặc định
  (tránh lộ PIN khi bấm), còn nút nhỏ "Hiện bàn phím" dự phòng.
- Sửa session trình duyệt TV bỏ qua PIN ở lần khóa sau: mỗi đợt khóa mới
  (hết giờ/giờ ngủ/khóa tay, kể cả khi trẻ thoát khóa) hủy mọi session
  phía LAN, trang khóa luôn đòi PIN tươi bất kể cookie đã lưu. Session
  rút xuống 5 phút idle và việc trang tự refresh trạng thái không còn
  gia hạn session vô hạn. Panel HA (ingress) không bị ảnh hưởng.
- Thưởng +15 phút, chế độ bố mẹ và mở khóa thủ công khi đang khóa: tắt
  mute và tự chuyển TV về app/cổng HDMI đang xem trước khi khóa. Thưởng
  khi không khóa không giật màn hình. Nhập PIN đúng trên TV vẫn vào trang
  cài đặt như cũ.

## 0.1.4

- Icon/logo nhận diện cho add-on (`tv_guard/icon.png` 256×256,
  `tv_guard/logo.png`): TV + khiên khóa. Lưu ý: file PNG không đẩy được qua
  kênh text của Muse GitHub connector, cần upload tay qua GitHub web vào
  thư mục `tv_guard/` nếu chưa có trên repo.
- Panel HA chữ nhỏ lại kiểu HA (compact ~15px) khi mở qua ingress; trang
  trên TV giữ chữ lớn.
- Màn hình khóa trên TV làm lại vừa một màn hình 1080p, không cuộn: ảnh
  nền toàn màn hình (`lock-bg.svg` do add-on phục vụ) có lời nhắn vẽ sẵn
  trong ảnh theo lý do khóa (hết giờ/giờ ngủ/khóa thủ công), bàn phím PIN
  nằm giữa màn hình trên ảnh, phím số remote nhập trực tiếp. Không cần
  cài app gì lên TV.
- URL trang khóa thêm cache-bust mỗi lần launch (`/lock?v=...&t=...`) để
  trình duyệt TV không hiện trang cũ bị cache (nghi phạm khiến không thấy
  chỗ nhập PIN).
- Thêm cài đặt **Lời nhắn trên màn hình khóa** trong panel/trang TV: tự đặt
  lời nhắn vẽ vào ảnh khóa, để trống dùng mặc định theo lý do khóa.

## 0.1.3

- Sửa khóa thủ công bị bypass: trước đây watchdog chỉ kéo về trang khóa khi
  khóa do hết giờ/giờ ngủ; bấm "Khóa ngay" lúc còn hạn mức thì mở lại app
  là thoát hẳn. Nay mọi trạng thái khóa đều được enforce: khóa thủ công
  kéo về từ mọi app trừ trình duyệt trang khóa (kể cả app/cổng loại trừ);
  khóa hết giờ/giờ ngủ vẫn tôn trọng danh sách loại trừ như cũ.
- Đếm giờ không còn đóng băng khi đang khóa: thoát khóa ra xem tiếp vẫn
  tính vào hạn mức (remaining có thể âm sâu hơn, đúng thời gian đã xem).
  Ngồi ở trang khóa (trình duyệt) vẫn không đếm.
- Trang khóa trên TV hiện bàn phím PIN ngay, bỏ nút "Bố mẹ mở khóa" trung
  gian; phím số remote nhập trực tiếp.
- Panel HA: mục PIN thu gọn thành đặt lần đầu / "Đặt lại PIN khi quên"
  (chỉ PIN mới, đã đăng nhập HA nên không hỏi PIN hiện tại). Trên TV sau
  khi nhập PIN đúng vẫn đổi PIN với PIN hiện tại như cũ.
- Dòng trạng thái hiện lý do khóa (khóa thủ công/hết giờ/giờ ngủ); trang
  khóa thủ công hiện "Bố mẹ đã khóa TV rồi con!".

## 0.1.2

- Sửa lỗi không đặt được PIN trong panel HA: giao diện dùng đường dẫn API
  tuyệt đối (`/api/...`) nên dưới ingress request đập vào HA Core thay vì
  add-on, panel hiện nhầm màn hình nhập PIN. Nay dùng đường dẫn tương đối,
  chạy đúng cả panel ingress lẫn trang LAN/TV.
- Chưa đặt PIN thì trang TV/LAN không hiện bàn phím PIN nữa, chỉ hiện
  hướng dẫn mở panel HA để đặt PIN lần đầu.

## 0.1.1

- Sửa lỗi đổi host port: add-on tự nhận diện host port thật qua Supervisor
  (`/addons/self/info`) để dựng URL trang khóa, thêm option `tv_port`
  (0 = tự nhận diện) làm dự phòng. Trước đây đổi 8765 sang cổng khác thì
  add-on chạy nhưng TV vẫn bị trỏ về 8765.

## 0.1.0

- Bản đầu tiên: đếm giờ xem theo app foreground của TV LG qua entity webostv.
- Hạn mức ngày thường/cuối tuần, giờ ngủ, thưởng +15 phút, chế độ bố mẹ 2 giờ.
- Khóa đỏ toàn màn hình trên TV, watchdog kéo về trang khóa, toast nhắc còn 10/2 phút.
- Chỉnh cài đặt từ panel HA (ingress) và từ TV qua mã PIN kiểm tra phía server.
- Mirror trạng thái sang sensor/binary_sensor `tv_guard_*` trong HA.
