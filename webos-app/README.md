# TV Guard — app webOS native (cài trên TV LG)

Màn hình khóa chạy ngay trên TV thay cho trang trình duyệt. Lý do tồn
tại: trình duyệt webOS không đưa phím số của remote vào trang web khi
chưa có thao tác chuột trước, nên nhập PIN phải di chuột bấm "Hiện bàn
phím" — app native nhận phím số trực tiếp, bấm số + OK là xong.

App chỉ là màn hình khóa/PIN + hàng nút thao tác (Mở khóa, thưởng,
bố mẹ, đặt lại bộ đếm). Mọi logic đếm giờ/khóa vẫn ở add-on TV Guard
trên Home Assistant; app gọi API của add-on qua LAN, PIN kiểm tra
phía add-on.

## Cài đặt

1. Lấy file `.ipk` (bản dựng sẵn trong release, hoặc tự đóng gói:
   `./package.sh`, cần `npm install -g @webos-tools/cli`).
2. Cài lên TV, một trong các cách:
   - **webOS Dev Manager** (máy tính): thêm TV (rooted: cổng 22, user
     `root`; hoặc Developer Mode), tab **Apps → Install**, chọn file
     `.ipk`.
   - **SSH vào TV đã root** (Homebrew Channel bật SSH):
     ```sh
     scp com.quangtienhn.tvguard_*_all.ipk root@<IP_TV>:/tmp/tvguard.ipk
     ssh root@<IP_TV> "luna-send -i 'luna://com.webos.appInstallService/dev/install' '{\"id\":\"com.quangtienhn.tvguard\",\"ipkUrl\":\"/tmp/tvguard.ipk\",\"subscribe\":true}'"
     ```
     Chờ báo `installed` rồi Ctrl-C.
   - **ares-install** (Developer Mode): `ares-setup-device` một lần,
     rồi `ares-install com.quangtienhn.tvguard_*_all.ipk`.
3. Trong add-on TV Guard (HA → Settings → Apps → TV Guard →
   Configuration): đặt `launch_mode: ipk`, giữ `native_app_id:
   com.quangtienhn.tvguard`, chắc chắn `ha_lan_host` là IP LAN của HA.
   Save + Restart add-on.
4. Test: bấm **Khóa ngay** trong panel — TV phải mở app TV Guard,
   bấm số PIN trên remote + OK mở được, không cần chuột.

Lần khóa đầu tiên app tự nhận địa chỉ add-on qua launch params và lưu
lại. Mở app thủ công trước khi từng khóa thì app hỏi địa chỉ
`IP:cổng` của add-on, nhập bằng phím số remote.

## Quay về trang trình duyệt

Đổi `launch_mode` về `launcher_open`, Restart add-on. Gỡ app trên TV
qua Homebrew Channel / Dev Manager nếu muốn.

## Đóng gói

`./package.sh [thư-mục-ra]` — icon PNG 80×80/130×130 (webOS bắt buộc
PNG, không nhận SVG trong `appinfo.json`) được sinh từ
`../tv_guard/icon.png`, rồi `ares-package` tạo `.ipk`.
