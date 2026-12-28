# UDM_07 · Market Pulse

Ứng dụng desktop nhận và hiển thị bảng giá chứng khoán giả lập qua TCP theo thời gian thực. Một máy chủ phát cùng một bảng giá cho nhiều máy khách. Giá tính bằng đồng Việt Nam; thay đổi tính so với lần phát trước, không phải giá đóng cửa hôm qua.

**[Video demo có chú thích](Extra/demo.mp4)** · [Báo cáo](DOCX/UDM_07.docx) · [Slide](PPTX/UDM_07.pptx) · [Test cases](Test%20Cases%20Template.xlsx) · [Kết quả thực đo](Extra/results.json)

![Biểu đồ nến, đường trung bình, khối lượng và danh sách mã](Extra/market.png)

## Xem biểu đồ

- Mở rộng một cửa sổ Client để xem đầy đủ thống kê. Chọn mã bên phải, nhập để tìm nhanh, bấm ☆ cạnh mã để đánh dấu và ☆ cạnh ô tìm để lọc mục yêu thích trong phiên. Bấm tiêu đề cột để sắp xếp.
- **Nến / Đường** đổi kiểu biểu đồ. Chọn **Tick**, **1s**, **5s**, **15s**, **1m** để gom giá theo thời gian. Lăn chuột để phóng to hoặc thu nhỏ. Di chuột qua nến để đọc giá mở, cao nhất, thấp nhất, đóng và khối lượng (O/H/L/C/Vol).
- **MA** bật/tắt trung bình cộng của 7 và 25 giá đóng gần nhất khi đủ nến. Cột phía dưới thể hiện tổng khối lượng giả lập mỗi nến. Giá và % ở đầu màn hình so với nhịp trước; Cao, Thấp và KL tính trên lịch sử đang giữ của mã.
- **Bảng giá** hiển thị đủ các cột, nhấp đúp một mã để quay lại biểu đồ. **CSV** xuất toàn bộ nến đang giữ của mã và khung hiện tại (0 = Tick). **TCP** mở vùng địa chỉ và cổng; ngắt trước khi sửa.
- Server tạo trước 96 nhịp giả lập. Khung dài có thể chỉ có một nến lúc bắt đầu. Nến đầu và cuối có thể chưa đủ khoảng thời gian; khi đổi cấu hình hoặc kết nối lại, lịch sử khởi tạo lại từ snapshot.

![Máy chủ và ba bảng giá nhận dữ liệu qua TCP](Extra/demo.png)

## Chạy trên Windows

Cần Python 3.10+ kèm Tcl/Tk. Ứng dụng và kiểm thử chỉ dùng thư viện chuẩn. Mở thư mục dự án, nhấp đúp **Demo.bat** hoặc chạy:

```powershell
py -3 Code/server.py --demo
```

1. Cửa sổ máy chủ mở cổng `127.0.0.1:9070`, sau đó khởi chạy **3 tiến trình Client**. So sánh mã, giá, thời điểm và số thứ tự bản tin giữa các bảng. Cuộn để xem các dòng dưới.
2. Tại Server, đổi **Mã** từ 12 thành 30, **Hz** từ 2 thành 5 rồi bấm **Áp dụng**. Cả ba bảng nhận snapshot mới mà không phải kết nối lại. Miền hợp lệ: 1–200 mã, 1–30 Hz.
3. Bấm **Ngắt** trên một Client. Hai bảng còn lại tiếp tục chạy. Bấm **Kết nối** để nhận lại snapshot. Bấm **Dừng** ở Server để thử mất kết nối; bật lại Server và kết nối lại từng Client. Dòng giá giữ lại khi ngắt chỉ là dữ liệu cũ.
4. Đóng các cửa sổ khi kết thúc. Log có thời gian, địa chỉ, kết nối, lỗi và cấu hình nằm tại `Code/server.log`.

### Chạy riêng / mạng LAN tin cậy

```powershell
# Máy chủ: bỏ --headless nếu muốn điều khiển qua GUI
py -3 Code/server.py --host 0.0.0.0 --port 9070 --count 30 --hz 5 --headless

# Mỗi máy khách: thay IP ví dụ bằng IPv4 thực của máy chủ
py -3 Code/client.py --host 192.168.1.10 --port 9070
```

Nếu bị từ chối kết nối, kiểm tra IP, cổng, trạng thái Server và quyền TCP trên tường lửa mạng riêng. Nếu cổng bận, đổi cổng trên cả hai đầu. Không dùng `0.0.0.0` làm địa chỉ đích của Client.

## Kiến trúc và giao thức v1

`server.py` chạy vòng lặp asyncio trong luồng riêng khi bật GUI. Mỗi nhịp, Server sinh giá, đóng gói một lần và đưa vào hàng đợi riêng của từng kết nối. `client.py` có luồng đọc TCP và kiểm tra bản tin qua `protocol.py`. Tkinter vẽ trạng thái mới nhất mỗi khoảng 80 ms. Luồng mạng giữ tối đa 2.400 nhịp mỗi mã, kể cả khi bỏ qua lần vẽ. `charts.py` dựng nến và biểu đồ, `desktop.py` điều khiển Server.

Mỗi bản tin là một đối tượng JSON UTF-8 kết thúc bằng LF. Cổng TCP mặc định 9070, có thể đổi từ 1 đến 65535. Ví dụ phiên một mã:

```jsonl
{"type":"subscribe","version":1}
{"type":"snapshot","seq":40,"ts":1780000000000,"rows":[{"symbol":"FPT","price":80200,"change":0,"volume":200}],"trail":[[1780000000000,"4","2"]]}
{"type":"update","seq":41,"ts":1780000000500,"rows":[{"symbol":"FPT","price":80500,"change":300,"volume":500}]}
```

- Ví dụ rút gọn còn một nhịp. `trail` trong snapshot chứa tối đa 96 bộ `[ts, moves, lots]` từ cũ tới mới. Ký tự thứ i trong từng chuỗi ứng với dòng thứ i: thay đổi = (moves[i] − 4) × 100 đồng, khối lượng = lots[i] × 100 cổ phiếu. Client lần ngược từ giá mới nhất để dựng lịch sử, giữ snapshot trong giới hạn 64 KiB.
- Client gửi đúng một yêu cầu subscribe (tối đa 512 byte trước LF). Server kiểm tra phiên bản và cấu trúc; lỗi trả về dạng `{"type":"error","code":"invalid_json"}` rồi đóng kết nối.
- Snapshot ban đầu mang số `seq` hiện tại của Server. Mỗi lần phát tăng 1; `ts` là thời gian Unix mili giây dùng chung cho tất cả dòng. Mỗi update chứa toàn bộ bảng nên GUI có thể bỏ qua lần vẽ cũ khi quá tải. Thay đổi cấu hình tạo snapshot mới.
- Client kiểm tra cấu trúc, thứ tự, tính duy nhất của mã, giá và khung hoàn tất (tối đa 64 KiB). Timeout kết nối, đọc socket Client, bắt tay và chờ ghi Server là 6 giây. Luồng giá duy trì phiên, TCP EOF kết thúc phiên. Hàng đợi Server đầy 8 bản tin thì ngắt riêng Client chậm.

## Kiểm thử

Chạy `py -3 Code/check.py` từ thư mục gốc trong phiên có màn hình. Không chạy với `-O`. Kiểm thử tạo Server riêng dùng cổng tạm, kiểm tra snapshot, đồng bộ, ngắt đột ngột, dữ liệu lỗi, GUI, đổi cấu hình và đo hai tải trên loopback. Kết quả mới ghi đè `Extra/results.json` khi toàn bộ kiểm tra đạt. Excel và báo cáo lưu số liệu tại lần nộp.

Mỗi tải đo khoảng 10 giây với các Client TCP không vẽ GUI: 3 Client × 12 mã × 2 Hz và 12 Client × 200 mã × 20 Hz. Tính tổng số update và tổng byte JSON gồm LF chia cho thời lượng dài nhất, không tính snapshot hay header TCP/IP. Một bảng gửi tới 3 Client là 3 bản tin. Xem kết quả, cấu hình máy và liên kết minh chứng trong Excel.

## Phạm vi và nhóm

Giá và khối lượng sinh ngẫu nhiên, không giao dịch hoặc lấy dữ liệu sàn. Chỉ dùng ở máy cá nhân hoặc LAN tin cậy, chưa có TLS, đăng nhập, lưu lịch sử lâu dài hay tự động nối lại. Kiểm thử tải ngắn trên cùng máy không xác định sức chứa tối đa hoặc độ trễ Internet.

**Thành viên:** nhóm cần bổ sung họ tên, MSSV và phân công thực tế trước khi nộp. Các hạng mục: Server và protocol, Client và GUI, kiểm thử, báo cáo và demo.
