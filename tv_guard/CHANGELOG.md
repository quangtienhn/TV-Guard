# Changelog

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
