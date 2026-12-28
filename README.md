# 🛡️ TV Guard

Giới hạn giờ xem **TV LG (webOS)** cho trẻ, chạy hoàn toàn trong nhà bằng
**Home Assistant add-on** — không cloud, không trạm Android/Windows riêng.
Chỉnh được **cả từ TV lẫn từ Home Assistant**, có **mã PIN** chống trẻ tự chỉnh.

> EN summary: a local-first Home Assistant add-on that counts foreground-app
> viewing time on an LG webOS TV, enforces weekday/weekend quotas and a
> bedtime window, shows a full-screen red lock page on the TV, and lets
> parents adjust settings from the TV (PIN-protected, verified server-side)
> or from Home Assistant. No cloud, Python stdlib only.

## Tính năng (v0.7.2)

- Đếm phút xem theo app đang mở trên TV (qua entity `webostv` trong HA).
  Chọn được **app nào tính giờ**: tất cả app trừ danh sách loại trừ
  (mặc định), hoặc chỉ các app đã tick trong cài đặt (app từng mở trên TV
  tự hiện dạng checkbox; app không tick xem tự do không tính giờ).
  Từ 0.7.2 khóa hết giờ ngày/phiên **chỉ bật khi app được tính giờ đang
  mở**: hết hạn mức mà đang xem app tự do (không tick, hoặc app loại trừ)
  thì trang khóa không nhảy vào, mở lại app tính giờ mới khóa và kéo về;
  giờ ngủ vẫn khóa bất kể app, khóa thủ công vẫn khóa mọi app, và khóa
  đã bật không tự gỡ khi chuyển sang app tự do.
- Hai hạn mức song song, mỗi loại riêng **ngày thường / cuối tuần**:
  **hạn mức 1 lần xem (phiên)** và **hạn mức cả ngày** cộng dồn các lần
  xem (vd phiên 30 phút, ngày 2 giờ). Lần xem chưa hết mà tắt nghỉ đủ
  lâu (`session_gap_minutes`, mặc định 5 phút) thì lần sau tính đủ phiên
  mới; tắt TV bật lại ngay không reset phiên. Hết quota phiên mà bố mẹ
  nhập PIN bấm **Mở khóa** thì bắt đầu phiên mới trọn hạn mức (hạn mức
  ngày vẫn tích lũy; ngày cũng hết thì khóa lại theo giờ ngày, phải
  thưởng hoặc đặt lại bộ đếm). Mặc định hạn mức phiên tắt
  (0), tự bật trong cài đặt. **Giờ ngủ** qua nửa đêm được, reset 00:00
  (Asia/Saigon).
- Nhắc trên TV khi còn **10 phút** và **2 phút** (toast).
- Hết giờ / tới giờ ngủ / bấm **Khóa ngay**: TV tự mở **trang khóa đỏ toàn
  màn hình** — ảnh nền có lời nhắn vẽ sẵn (tự đặt được trong cài đặt, trống
  thì theo lý do khóa), bàn phím số hiện sẵn, nhập PIN bằng phím số
  remote. Trình duyệt webOS không đưa phím remote cho trang trước cú
  click chuột đầu tiên (đã kiểm chứng trên TV thật), nên từ 0.3.0
  add-on tự gửi thao tác đó qua SSAP sau khi ghép nối một lần (0.3.1:
  lăn cuộn + di chuột kích hoạt con trỏ rồi click, vì click trơ không
  làm con trỏ thức dậy; 0.3.2: chờ tối đa 20 giây cho trang khóa lên
  tiền cảnh rồi mới click, vì kiểm tra cố định sau ~2 giây thường thấy
  app cũ trước khóa; điền
  `tv_host`, bấm **Ghép nối TV** trong panel, Đồng ý trên TV); chưa ghép
  nối thì bấm OK chuột bay một lần ở bất cứ đâu như cũ. Tắt tiếng; trẻ thoát
  sang app khác sẽ bị
  **kéo về trang khóa** (watchdog enforce mọi trạng thái khóa; khóa thủ công
  kéo về cả từ app loại trừ). Thoát khóa xem tiếp vẫn **tính vào hạn mức**.
  Từ 0.4.0 ô PIN không còn là ô nhập liệu nên **bàn phím ảo của TV
  không hiện** che màn hình khóa nữa (PIN hiện dạng chấm, phím số
  remote đi thẳng vào trang). **Ảnh nền khóa đổi tùy ý** được: panel
  HA tải ảnh JPG/PNG/WebP (≤8MB) lên, màn hình khóa dùng ảnh đó phủ
  toàn màn hình kèm lớp gradient tối để chữ đọc rõ; xóa ảnh là về
  nền xanh vẽ sẵn. Từ 0.5.0 màn hình khóa bố cục hai cột: thông tin
  + đếm ngược phiên/ngày bên trái, thẻ PIN bên phải, pill trạng thái
  góc trên, không nút Về Home. Từ 0.4.2 **EXIF/metadata (GPS, thời gian, model
  máy…) bị xoá tự động khi tải lên** (chỉ cắt segment/chunk, không
  re-encode; ảnh hỏng cấu trúc bị từ chối) vì ảnh nền được phục vụ
  trong LAN không cần đăng nhập cho trang TV đọc — ảnh dọc điện thoại
  nên xoay đúng chiều trước, cờ xoay EXIF cũng bị xoá.
- **Thưởng nhiều mức** (mặc định +10/+15/+20/+30/+45 phút, chỉnh được
  trong cài đặt, cộng vào cả hạn mức phiên lẫn ngày) và nút **đặt lại
  giờ thưởng** về 0, **Xem 2 giờ** (xem tự do) (không tính giờ, không
  khóa), khóa ngay / mở khóa (nút mở khóa đứng đầu khi đang khóa) /
  bật-tắt Guard. Từ 0.7.1 panel trong HA **theo theme Home Assistant**
  (nền/thẻ/chữ/viền lấy từ biến theme HA, sáng hay tối đều theo; biến
  CSS không tự qua iframe ingress nên panel đọc từ trang HA cha cùng
  origin), trang sau PIN trên TV không có HA cha nên giữ nền sáng nhẹ
  kiểu YGuard (kem, thẻ trắng viền mảnh, chữ navy). Điểm nhấn teal,
  nút outline + nút chính teal, đỏ chỉ ở Khóa ngay, vàng chỉ ở nút
  đang chọn trên TV; màn hình khóa giữ nguyên phong cách xanh 0.5.0.
  Bố cục: thẻ tổng quan ba vùng trạng thái/còn phiên/còn hôm nay, dưới
  là Điều khiển | Cài đặt hai cột màn rộng, điện thoại một cột không
  tràn ngang.
- Chỉnh cài đặt từ **panel TV Guard trong sidebar HA** hoặc **ngay trên TV**
  (nhập PIN bằng remote: phím số, mũi tên, OK). Giao diện lưới nút đều
  nhau, chia cụm Thưởng / Điều khiển / Đặt lại, màu trầm theo cụm, thẻ
  số liệu Phiên này còn/Hôm nay còn (đếm ngược phút:giây + thanh
  tiến trình)/Đã xem hôm nay/Giờ thưởng, pill trạng thái góc phải;
  nút chưa dùng được vẫn chọn được bằng
  mũi tên và báo lý do khi bấm. Điều hướng mũi tên tới cuối thì dừng,
  không cuộn tròn.
- Trạng thái mirror sang HA: `sensor.tv_guard_used_minutes`,
  `sensor.tv_guard_remaining_minutes` (theo hạn mức chặt hơn),
  `sensor.tv_guard_session_used_minutes`,
  `sensor.tv_guard_session_remaining_minutes`,
  `sensor.tv_guard_current_app`,
  `binary_sensor.tv_guard_locked`, `binary_sensor.tv_guard_parent_mode`.
- Kèm package HA (`ha-package/`) với scripts + dashboard card để thao tác nhanh.

## Bảo mật — đọc trước khi cài

- PIN lưu dạng **hash PBKDF2-SHA256 + salt** trong `/data`, không lưu PIN gốc,
  kiểm tra phía server. Sai PIN 3 lần bị khóa nhập 5 phút. Mỗi đợt khóa mới hủy session trình duyệt TV, luôn phải nhập PIN lại.
- Panel trong HA (ingress) đã qua đăng nhập HA nên không hỏi PIN. Trang trên TV
  qua cổng LAN **bắt buộc nhập PIN** mới vào được cài đặt.
- ⚠️ **Cổng 8765 chỉ dùng trong mạng LAN nhà. Tuyệt đối không mở (port-forward)
  ra internet.** Ai trong LAN cũng mở được trang khóa (nhưng không qua được PIN).
- Mức bảo vệ là chống trẻ cầm remote tự chỉnh, không phải chống người lớn
  rành mạng trong nhà.

## Cài đặt

1. HA → **Settings → Add-ons → Add-on Store → ⋮ → Repositories** → thêm:
   `https://github.com/quangtienhn/TV-Guard`
2. Cài add-on **TV Guard**, vào tab **Configuration** điền:
   - `tv_entity`: entity TV LG của bạn (mặc định
     `media_player.lg_webos_tv_65qned80sra_playing`).
   - `ha_lan_host`: **IP LAN của máy HA** (vd `192.168.1.105`) — TV dùng địa chỉ
     này để mở trang khóa. Để trống thì không khóa được bằng trang đỏ.
   - `api_secret`: chuỗi bí mật tự đặt, để scripts HA gọi API add-on
     (khớp với `tv_guard_api_secret` trong `secrets.yaml`).
   - `launch_mode`: `full` (mặc định từ 0.1.9: mở trang khóa rồi launch
     trình duyệt fullMode toàn màn hình). Đang dùng bản cũ thì đổi tay sang `full` trong
     Configuration — giá trị đã lưu không tự đổi theo mặc định mới.
     `launcher_open`/`launcher_launch` là dự phòng.
   - `tv_host`: **IP LAN của TV** (vd `192.168.1.99`) để add-on tự gửi
     click kích hoạt nhập PIN qua SSAP. Để trống = tắt, vẫn click tay
     một lần như bản cũ. Điền xong restart add-on, mở panel TV Guard,
     bấm **Ghép nối TV** rồi Đồng ý trên màn hình TV (một lần duy nhất).
   - `tv_port`: để `0` (tự nhận diện host port). Chỉ điền khi đã đổi host
     port mà add-on không tự nhận diện được, xem mục trùng cổng bên dưới.
3. Start add-on, mở **panel TV Guard** ở sidebar HA → **đặt mã PIN lần đầu**.
4. (Tùy chọn) Chép `ha-package/tv_guard.yaml` vào thư mục packages của HA,
   sửa IP HA trong các `rest_command`, thêm vào `secrets.yaml`:
   `tv_guard_api_secret: <chuỗi đã đặt ở bước 2>`. Dán
   `ha-package/dashboard-card.yaml` vào dashboard.

Chi tiết vận hành: xem `tv_guard/DOCS.md`.

## Trùng cổng 8765 ("port 8765 is already in use")

Đổi được. HA → **Settings → Apps → TV Guard → Configuration** → mục
**Network** đổi host port `8765` thành cổng trống khác (vd `8766`) →
**Save** → **Start**. Add-on tự nhận diện host port mới qua Supervisor để
dựng đúng URL trang khóa cho TV (log lúc start ghi `tv_host_port=...`).
Nếu log vẫn báo cổng cũ, đặt thêm option `tv_port: 8766` (đúng cổng đã
đổi) rồi restart add-on. Lưu ý: nếu dùng `ha-package/tv_guard.yaml` thì
sửa luôn cổng trong URL `rest_command` cho khớp.


## ⚠️ Trạng thái kiểm chứng

v0.1.3 qua **unit test + smoke test local**; v0.1.2 đã chạy trên HAOS/TV thật
(đặt PIN, khóa hiện trang đỏ + tắt tiếng) và lộ 2 lỗi đã sửa ở 0.1.3: khóa thủ
công không enforce, đếm giờ đóng băng khi đang khóa.
Checklist vòng test đầu tiên:

- [ ] Add-on cài/start được trên HAOS, panel hiện trong sidebar, đặt được PIN.
- [ ] `sensor.tv_guard_current_app` đổi đúng khi mở YouTube/Netflix/HDMI
      (ghi lại `app_id` thật của từng app để điền danh sách loại trừ).
- [ ] Hạn mức đặt nhỏ (vd 2 phút) → toast nhắc, hết giờ TV mở trang khóa đỏ
      toàn màn hình (browser có sạch thanh địa chỉ không?).
- [ ] Đang khóa mà bấm Home/mở YouTube → bị kéo về trang khóa trong vài giây.
- [ ] Trên trang khóa: phím số nhập PIN, mũi tên + OK điều hướng được,
      PIN đúng mở được cài đặt, sai 3 lần bị khóa nhập.
- [ ] Thưởng +15 / Xem 2 giờ / tắt Guard từ panel và từ dashboard card.
- [ ] Tắt Guard trước khi chạy chế độ vắng nhà giả lập TV (tránh đánh nhau).

## Giấy phép

MIT — xem `LICENSE`.
