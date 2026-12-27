# Changelog

## 0.1.8

- **App webOS native (`webos-app/`, đóng gói `.ipk`)**: màn hình khóa
  chạy ngay trên TV, nhận phím số remote trực tiếp — trình duyệt webOS
  đã kiểm chứng 3 lần (0.1.5/0.1.6/0.1.7) là không cấp phím số cho trang
  khi chưa di chuột bấm trước. Cài app lên TV (root/Homebrew Channel,
  Dev Manager hoặc Developer Mode), đặt `launch_mode: ipk` trong
  Configuration của add-on; chưa cài app thì giữ `launcher_open` như cũ.
  App tự nhận địa chỉ add-on qua launch params. Hướng dẫn:
  `webos-app/README.md`. **Chưa cài thử trên TV thật.**
- **Nút Mở khóa màu xanh lá đậm**, khác hẳn hàng nút thưởng xanh dương.
- **Focus nút nhấp nháy chậm** (đổi độ sáng + quầng vàng ~1.2s) khi di
  chuyển bằng remote, tôn trọng `prefers-reduced-motion`.
- **Đặt lại bộ đếm hôm nay**: phút ngày + phút phiên + giờ thưởng về 0,
  có xác nhận; khóa hết giờ/phiên thì mở khóa + quay lại app + tắt
  mute, khóa thủ công/giờ ngủ chỉ reset số, không tự mở.
- API: CORS cho app native (origin được echo, không dùng `*`), PIN trả
  token phiên cho header `X-TV-Guard-Session` (cookie không qua được
  cross-origin), status thêm `lock_message`.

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
