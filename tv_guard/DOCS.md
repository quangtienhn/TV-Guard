# TV Guard — Hướng dẫn vận hành

## Cách hoạt động

Add-on poll entity TV mỗi 5 giây qua HA API, đọc `app_id`/`source` của app
đang mở. Phút xem tích lũy khi TV bật và app/nguồn không nằm trong danh sách
loại trừ. Hết hạn mức ngày/phiên **khi app được tính giờ đang mở**, hoặc
vào giờ ngủ (bất kể app): add-on ra lệnh TV mở trình duyệt tới
trang khóa `http://<ha_lan_host>:<host_port>/lock` (host port mặc định 8765), tắt tiếng, và kéo TV về trang
khóa nếu trẻ chuyển sang app khác. Trạng thái lưu trong `/data/state.json`
(ghi nguyên tử), reset phút xem lúc 00:00 giờ Asia/Saigon.

## Options

| Option | Ý nghĩa |
| --- | --- |
| `tv_entity` | Entity `media_player` của TV LG (tích hợp LG webOS TV). |
| `ha_lan_host` | IP LAN của máy HA, TV dùng để mở trang khóa. Bắt buộc điền. |
| `api_secret` | Bí mật cho scripts HA gọi `/api/action` (header `X-Api-Secret`). Để trống = tắt đường này. |
| `launch_mode` | `full` (mặc định từ 0.1.9: mở trang khóa rồi launch trình duyệt `fullMode` toàn màn hình; bản cũ phải đổi tay sang `full`). `launcher_open`/`launcher_launch` dự phòng. |
| `tv_port` | `0` = tự nhận diện host port qua Supervisor. Điền số cổng (vd `8766`) để ép dùng cổng đó cho URL trang khóa. |
| `tv_host` | IP LAN của TV cho SSAP auto-click (xem mục dưới). Trống = tắt, giữ hành vi click tay 0.2.0. |

## Tự động kích hoạt nhập PIN (SSAP, từ 0.3.0)

Trình duyệt webOS không đưa phím remote cho trang khóa trước cú click
chuột đầu tiên (kiểm chứng trên TV thật, 0.1.5–0.2.0). Từ 0.3.0 add-on
tự gửi cú click đó:

1. Configuration điền `tv_host` = IP LAN của TV (nên đặt IP tĩnh/DHCP
   reservation cho TV), Save, Restart add-on.
2. Mở panel **TV Guard** trong HA → thẻ **Tự động kích hoạt nhập PIN
   (SSAP)** → **Ghép nối TV** → TV hiện yêu cầu kết nối, bấm **Đồng ý**
   bằng remote (một lần duy nhất). Client-key lưu trong
   `/data/state.json`, không hiện qua API/log.
3. Từ đó mỗi lần trang khóa mở, add-on chờ trình duyệt lên tiền cảnh
   (kiểm tra mỗi giây, tối đa 20 giây — từ 0.3.2; bản 0.3.1 kiểm tra
   cố định sau ~2 giây nên thường thấy app cũ trước khóa và tự hủy
   click) rồi tự kích hoạt con trỏ qua pointer input socket (lăn cuộn
   + di chuột + click hai lần vào giữa màn hình, như thao tác chuột
   bay bằng tay — từ 0.3.1; bản 0.3.0 chỉ click trơ nên con trỏ không
   thức dậy trên TV thật); nhập PIN bằng phím số ngay. Log add-on ghi
   từng bước chờ/gửi/hủy (`ssap auto-click waiting foreground=...`).
   Chỉ click khi vẫn đang khóa và trình duyệt ở tiền cảnh; lỗi (TV đổi
   IP, mất ghép nối) thì quay về click tay như cũ, lỗi hiện trong thẻ
   SSAP của panel. Nút **Gửi click thử** để kiểm tra ngay.

Ghép nối/test click chỉ bấm được từ panel HA (ingress), không qua trang
TV hay api_secret. Đổi IP TV thì sửa `tv_host` và ghép nối lại.

Từ 0.4.0 ô PIN trên màn hình khóa không còn là phần tử nhập liệu
(`<input>`) nữa — PIN hiện dạng chấm trên một khối chữ và phím số
remote được trang nhận trực tiếp — nên bàn phím ảo của webOS không
bật lên che màn hình khi nhập PIN.

## Ảnh nền màn hình khóa (từ 0.4.0)

Panel TV Guard trong HA → thẻ **Ảnh nền màn hình khóa** → chọn ảnh
JPG/PNG/WebP tối đa 8MB (nên dùng ảnh ngang 16:9) → **Tải ảnh lên**.
Ảnh lưu trong `/data` của add-on, màn hình khóa (bố cục từ 0.5.0:
thông tin + đếm ngược phiên/ngày bên trái, thẻ PIN bên phải) phủ ảnh
toàn màn hình (cover) với lớp gradient tối để chữ đọc rõ. **Xóa, về
nền mặc định** quay lại nền gradient xanh + mặt trời/sóng vẽ sẵn
trong trang. Chỉ panel HA (ingress) tải/xóa được ảnh; trang TV chỉ
đọc ảnh. Ảnh hỏng/thiếu thì trang khóa tự quay về nền mặc định.

Từ 0.4.2, **EXIF/metadata được xoá tự động khi tải lên** trước khi
lưu (JPEG: APP1/APP12/APP13/COM; PNG: eXIf/tEXt/iTXt/zTXt/tIME;
WebP: chunk EXIF/XMP + cờ VP8X), vì ảnh nền được phục vụ trong LAN
không cần đăng nhập để trang TV đọc — toạ độ GPS/thời gian/model máy
trong ảnh chụp điện thoại không nên nằm trong file đó. Chỉ cắt
segment/chunk, không re-encode nên chất lượng ảnh giữ nguyên; ảnh
hỏng cấu trúc bị từ chối tải lên. Ảnh dọc chụp bằng điện thoại có
thể mất cờ xoay EXIF và hiện ngang trên TV — xoay đúng chiều trước
khi tải.

## PIN

- Đặt lần đầu trong panel TV Guard của HA (ingress, đã đăng nhập HA).
- Từ TV: nhập PIN mới vào được cài đặt/mở khóa. Đổi PIN từ TV cần PIN hiện tại;
  panel HA được đặt lại PIN không cần PIN cũ.
- Sai 3 lần: khóa nhập 5 phút. Phiên đăng nhập trên TV hết hạn sau 5 phút
  không thao tác.
- Quên PIN: mở panel HA → mục Đổi mã PIN → đặt PIN mới.

## Cài đặt trong giao diện

Hạn mức cả ngày ngày thường/cuối tuần (phút), **hạn mức 1 lần xem
(phiên)** ngày thường/cuối tuần (0 = tắt), **nghỉ bao lâu thì tính phiên
mới** (`session_gap_minutes`, mặc định 5), **các mức thưởng**
(`bonus_options`, mặc định 10, 15, 20, 30, 45), bật/tắt giờ ngủ + khung giờ,
danh sách app loại trừ (theo `app_id`, vd `com.webos.app.browser`),
**app nào được tính giờ** (tất cả app, hoặc chỉ app đã tick trong danh
sách app từng thấy trên TV + `app_id` thêm thủ công; app không tick xem
tự do kể cả khi đã hết hạn mức — từ 0.7.2 khóa hết giờ ngày/phiên chỉ
bật khi app được tính giờ ở tiền cảnh, app tự do/app loại trừ không bị
trang khóa nhảy vào, mở lại app tính giờ mới khóa + kéo về; giờ ngủ vẫn
khóa bất kể app, khóa thủ công vẫn khóa mọi app, khóa đã bật không tự
gỡ khi chuyển app tự do hay ngồi trang khóa), nguồn loại trừ (vd `HDMI 2`) và
**lời nhắn trên màn hình khóa** (vẽ vào
ảnh nền trang khóa; để trống dùng mặc định theo lý do khóa: hết giờ /
giờ ngủ / khóa thủ công). Xem `app_id` thật của từng app ở
`sensor.tv_guard_current_app` khi đang mở app đó.

Trang khóa mở trên trình duyệt sẵn của TV, không cần cài app lên TV.
URL trang khóa có cache-bust mỗi lần launch để TV không hiện trang cũ
bị cache. Từ 0.1.9 `launch_mode: full` launch trình duyệt ở chế độ
`fullMode` toàn màn hình. Kiểm chứng trên TV thật qua 0.1.5–0.1.9:
trình duyệt webOS không đưa phím remote nào (số, mũi tên, OK) cho
trang trước cú click chuột đầu tiên, kể cả fullMode — nên từ 0.2.0
bàn phím số hiện sẵn trên màn hình khóa và **bấm OK chuột bay một lần
ở bất cứ đâu** trên màn hình là nhập PIN bằng phím số remote được.
Một click là tối thiểu của trình duyệt này; từ 0.3.0 add-on tự gửi cú
click đó qua SSAP pointer socket sau khi ghép nối một lần (mục trên),
chưa ghép nối thì vẫn click tay một lần. Điều hướng mũi tên trên trang TV theo hình học, tới cuối
thì dừng, không cuộn tròn; mọi nút nền đặc phân biệt cụm bằng màu,
nút chưa dùng được (`aria-disabled`) vẫn chọn được bằng mũi tên và
báo lý do khi bấm. Icon
add-on: upload tay `icon.png` (256×256) + `logo.png` (512×256) vào
thư mục `tv_guard/` trên GitHub web rồi Check for updates trong HA. Từ 0.7.1 panel trong HA theo theme Home Assistant (đọc biến theme từ trang HA cha cùng origin vì biến CSS không tự qua iframe ingress; sáng/tối theo HA), trang TV giữ nền sáng nhẹ; teal, nút outline + nút chính teal, vàng chỉ ở nút đang chọn trên TV, màn hình khóa giữ phong cách xanh 0.5.0. Thẻ tổng quan ba vùng trạng thái/Còn trong phiên/Còn hôm nay đếm ngược kèm thanh tiến trình, Điều khiển | Cài đặt hai cột màn rộng, điện thoại một cột không tràn ngang, pill trạng thái góc phải. Thưởng/Xem 2 giờ/mở khóa khi đang khóa sẽ tắt mute và quay
lại app đang xem trước đó.

### Hạn mức phiên và ngưỡng nghỉ — đánh đổi cần biết

Phiên là khoảng xem tính giờ liên tục. Phiên chỉ reset khi không có app
tính giờ nào ở tiền cảnh liên tục đủ `session_gap_minutes` (mặc định
5 phút): TV tắt, ngồi ở trang khóa, hoặc xem app loại trừ đều tính là
nghỉ. Hệ quả cố ý: **tắt TV rồi bật lại trong vòng 5 phút không được
phiên mới** (chống trẻ tắt/bật để lách), và ngồi chờ ở trang khóa đủ
5 phút thì phiên mới bắt đầu (hạn mức ngày vẫn chặn). Muốn "tắt là phiên
mới ngay" thì đặt ngưỡng 1 phút, đổi lại trẻ tắt/bật chờ 1 phút là lách
được hạn mức phiên. Hạn mức ngày luôn cộng dồn mọi lần xem trong ngày
dù phiên reset bao nhiêu lần. Hết quota phiên, bố mẹ nhập PIN rồi bấm
**Mở khóa** (trên TV, panel, hay API/script) thì phiên mới bắt đầu ngay
với trọn hạn mức phiên; nếu hạn mức ngày cũng đã hết thì TV khóa lại
theo lý do hết giờ ngày, cần thưởng thêm phút hoặc đặt lại bộ đếm hôm
nay. Mở khóa khi phiên chưa hết (khóa thủ công/giờ ngủ) không reset
phiên đang dở.

## Lưu ý

- Cổng trang khóa (mặc định 8765) chỉ trong LAN, không mở ra internet.
## Trùng cổng 8765 ("port 8765 is already in use")

Đổi được. HA → **Settings → Apps → TV Guard → Configuration** → mục
**Network** đổi host port `8765` thành cổng trống khác (vd `8766`) →
**Save** → **Start**. Add-on tự nhận diện host port mới qua Supervisor để
dựng đúng URL trang khóa cho TV (log lúc start ghi `tv_host_port=...`).
Nếu log vẫn báo cổng cũ, đặt thêm option `tv_port: 8766` (đúng cổng đã
đổi) rồi restart add-on. Lưu ý: nếu dùng `ha-package/tv_guard.yaml` thì
sửa luôn cổng trong URL `rest_command` cho khớp.

- Tắt Guard (nút Bật/tắt Guard) khi chạy giả lập có người xem TV lúc vắng nhà.
- Add-on không root TV, không cài gì lên TV; chỉ dùng LG Connect Apps qua HA.
