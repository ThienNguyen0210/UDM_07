# UDM_07 · Market Pulse — bảng giá chứng khoán Việt Nam

[Báo lỗi hoặc đề xuất tính năng](https://github.com/ThienNguyen0210/UDM_07/issues/new/choose) · [Hướng dẫn gửi Pull Request](CONTRIBUTING.md) · [Fork dự án](https://github.com/ThienNguyen0210/UDM_07/fork)

Server lấy dữ liệu cổ phiếu thật từ **VNDIRECT** qua HTTPS, chuẩn hóa giá sang VND rồi phát bảng giá qua TCP tới nhiều Client desktop. Không sinh giá, mã hoặc khối lượng ngẫu nhiên.

**[Video 3 Client](Extra/demo.mp4)** · [Nhật ký demo](Extra/demo-events.txt) · [Báo cáo](DOCX/UDM_07.docx) · [Slide](PPTX/UDM_07.pptx) · [Test cases](Test%20Cases%20Template.xlsx) · [Kết quả đo](Extra/results.json)

![Biểu đồ FPT theo ngày và bảng giá](Extra/market.png)

## [Tải bộ cài Windows x64](https://github.com/ThienNguyen0210/UDM_07/releases/latest/download/MarketPulse-Setup.exe)

Khi `Code/`, `Packaging/` hoặc workflow thay đổi trên `main`, [GitHub Actions](https://github.com/ThienNguyen0210/UDM_07/actions/workflows/windows-release.yml) kiểm thử, build và phát hành `v1.0.<số lần chạy>` lên GitHub Releases. Chỉ có bản phát hành thành công mới được thông báo. Có thể chạy thủ công bằng **Run workflow** trên `main`.

Ứng dụng đã cài kiểm tra khi mở và mỗi 6 giờ; **Help → Kiểm tra cập nhật…** kiểm tra ngay. Khi bạn chọn đồng ý, ứng dụng tải bộ cài, đối chiếu kích thước và SHA-256 từ GitHub rồi cài lại và mở bản mới. Đóng cửa sổ demo trước khi cập nhật. Watchlist lưu riêng. Sửa mã cục bộ cần push lên `main` để phân phối cho máy đã cài.

## Cài trên Windows 10/11 x64

Mở **MarketPulse-Setup.exe** rồi chọn Install. Trình cài tạo shortcut **Market Pulse** trên Desktop và hai mục trong Start Menu: ứng dụng, Demo. Không cần cài Python trên máy người dùng. Gỡ bằng Settings → Apps → Installed apps. Dữ liệu người dùng, nhật ký và Watchlist nằm ở `%LOCALAPPDATA%\MarketPulse`.

Để tự build, dùng Python 3.14 x64 trong môi trường ảo, chạy `py -m pip install -r Packaging/requirements.txt`, đặt biến `ISCC` tới `ISCC.exe` của Inno Setup 6 rồi chạy `py Packaging/build.py`. Kết quả: `dist/MarketPulse-Setup.exe`. Không commit thư mục build và dist.

## Mở ứng dụng một cửa sổ

Chạy `py -3 Code/app.py` để vào thẳng bảng giá phóng to. Ứng dụng tự khởi động một tiến trình Server riêng trên cổng TCP cục bộ còn trống và đóng tiến trình đó khi thoát. Nút **Máy chủ** hiển thị địa chỉ, tốc độ và điều chỉnh 1–200 mã, 1–30 Hz. **File → Mở demo 3 Client** chạy bản demo độc lập. Nếu nguồn bị lỗi khi mở, bấm **Thử lại**.

## Trò chuyện với Pulse AI

**Nhật ký AI** nằm ngay dưới mỗi câu hỏi. Bấm ▸ để xem thời điểm, lượng ngữ cảnh, tiến độ, kết quả từng truy vấn và trạng thái hoàn tất. Có thể cuộn trong nhật ký dài. Nhật ký thao tác lưu cùng phiên trên máy, không gửi lại trong lịch sử hội thoại của model.

Dùng `Ctrl+F` để tìm tên phiên, `Ctrl+B` để ẩn/hiện cột lịch sử. Bấm **Theo kỳ** để điền mẫu câu hỏi khoảng phiên, rồi sửa mốc ngày hoặc số phiên trước khi gửi. Nút **Sao chép** lấy phản hồi Markdown gần nhất. Khi cuộn lên đọc, nút **↓ Mới nhất** đưa bạn về cuối câu trả lời.

Tin nhắn của bạn nằm bên phải, Pulse AI bên trái. Ô nhập tự mở rộng và có thanh cuộn cho văn bản dài. Tin nhắn AI hỗ trợ tiêu đề, chữ đậm/nghiêng, danh sách, trích dẫn, bảng và khối mã Markdown. Khi bật Stream, câu trả lời được định dạng ngay trong lúc viết. Bảng rộng giữ từng mã trên một hàng, tự xuống dòng trong ô dài. Khi cửa sổ hẹp, dùng thanh cuộn ngang cuối bảng hoặc Shift + lăn chuột trên bảng. Tin nhắn gốc vẫn được lưu để xem lại.

Mở **✦ Chat AI** (`Ctrl+I`) và nhập trực tiếp ở ô dưới cùng. **Enter** gửi, **Shift+Enter** xuống dòng. Có thể chat trong lúc đợi bảng giá; công cụ dữ liệu hoạt động khi TCP đã kết nối. Nếu thiếu cấu hình, ứng dụng giữ lại câu hỏi.

Cấu hình riêng trong `.env` theo [.env.example](.env.example): `VILAO_API_KEY`, `VILAO_MODEL` và `VILAO_STREAM=true` hoặc `false`. Windows dùng `%LOCALAPPDATA%\MarketPulse\.env`; bản mã nguồn dùng `.env` ở thư mục gốc. Ứng dụng đọc lại khi gửi, không hiển thị khóa trên giao diện. Nếu đã lưu từ bản trước, tiếp tục dùng tệp đó.

- **+ Trò chuyện mới** (`Ctrl+N`), nhấp chuột phải vào tên phiên ở cột trái để **Đổi tên** hoặc **Xóa phiên**. Có thể dùng nút dưới danh sách hoặc nhấn `F2` / `Delete` khi danh sách có tiêu điểm. Xóa cần xác nhận và xóa cả tóm tắt của phiên trên máy. Gõ câu hỏi bên phải, **Enter** gửi, **Shift+Enter** xuống dòng. **Dừng** ngừng hiển thị phản hồi. Các lượt chưa hoàn tất không được gửi lại làm ngữ cảnh.
- SQLite tại `%LOCALAPPDATA%\MarketPulse\chat.sqlite3` lưu tin nhắn trên máy theo tài khoản Windows và hồ sơ cửa sổ demo. Đây là dữ liệu văn bản cục bộ. Chỉ gửi tới Vilao khi bạn bấm Gửi, gồm câu hỏi, ngữ cảnh phiên đang chọn, thống kê bảng và dữ liệu mã đang xem. Có thể phát sinh chi phí API. Xóa phiên chỉ xóa bản lưu trên máy.

### Tin nhắn dài

Ô nhập nhận nội dung nhiều dòng. Câu hỏi dài trên 2.200 ký tự được rút gọn **chỉ ở bản xem trước**; dùng **Xem câu hỏi** để đọc và chép lại toàn văn. Mỗi lần gọi dành tối đa 16.384 token trả lời. Khi Vilao báo `finish_reason=length` và đã có văn bản, app yêu cầu viết tiếp tối đa 3 lần, ghép thành một câu trả lời Markdown. Các lần viết tiếp có thể phát sinh thêm phí; hạn mức thực tế tùy model. Khi dừng hoặc mất mạng, phần đã nhận được lưu riêng và đánh dấu chưa hoàn tất, không gửi lại làm ngữ cảnh.

### Ngữ cảnh và nén tự động

Ngân sách mỗi yêu cầu là **300.000 token** (gồm hướng dẫn, hội thoại, câu hỏi, công cụ và chỗ cho phản hồi). Ứng dụng ước tính bằng `o200k_base`; cách đếm và giới hạn thật còn tùy model Vilao. Không còn giới hạn 12 lượt/24.000 ký tự. Khi đạt **225.000 token (75%)**, ứng dụng gọi thêm API Vilao ở luồng nền để tóm tắt các lượt cũ, song song với câu trả lời. Mỗi phiên chỉ nén một lần tại một thời điểm. Khi thành công, lần gửi tiếp theo dùng tóm tắt và các lượt gần nhất. Bản gốc vẫn nằm trong SQLite. Nếu lỗi, bản tóm tắt trước được giữ và ứng dụng có thể thử lại vào lượt sau. Khi chạm trần, các cặp hỏi–đáp cũ nhất được bỏ khỏi yêu cầu trước khi gửi; câu hỏi hiện tại được giữ nguyên; kết quả công cụ quá dài được thu gọn có ghi chú. Nén có thể phát sinh phí API.

### Hỏi dự báo giá

Ví dụ: “FPT sắp tới có tăng không?” (mặc định 5 phiên), “So sánh triển vọng FPT và VIC trong 20 phiên” hoặc “Nếu chỉ biết đến 31/12/2024, dự báo HPG sau 5 phiên ra sao?”. Câu trả lời ưu tiên kết luận, % biến động ước tính, tần suất tăng trong mẫu lịch sử và điều kiện làm thay đổi nhận định.

`stock_outlook` lấy lịch sử đến ngày chốt, so sánh đà giá 5 phiên hiện tại với các mốc cũ có đủ N phiên sau đó. Các khoảng tính lợi suất không chồng lấn. Cần ít nhất 12 khoảng; chọn một nửa số khoảng có đà gần nhất, tối thiểu 12, tối đa 60. Dự báo cơ sở là trung vị % biến động sau N phiên. **Tần suất tăng trong mẫu không phải xác suất tương lai đã hiệu chuẩn.** Giá chưa điều chỉnh có thể bị ảnh hưởng bởi cổ tức hoặc chia tách. Khi thiếu mẫu, AI được hướng dẫn nêu kịch bản theo ngưỡng giá có dữ liệu. Nếu không bật công cụ, ứng dụng tính trước cho kỳ 1, 5 và 20 phiên từ lịch sử mã đang xem, khi đủ mẫu.

### Công cụ dữ liệu cho LLM

Chọn model Vilao hỗ trợ OpenAI **function calling**. Bật **Công cụ** để model tự quyết định khi nào tra cứu bằng TCP. Nếu model không hỗ trợ, tắt tùy chọn này để chat với ngữ cảnh của bảng hiện tại. Stream và Công cụ có thể bật đồng thời. Ví dụ: “Xếp hạng 10 mã thanh khoản cao nhất trong 200 mã” hoặc “So sánh FPT với VCB trong 20 phiên gần đây”.

| Công cụ | Dữ liệu trả về |
|---|---|
| `market_snapshot` | Tất cả mã Server quản lý (tối đa 200), không phụ thuộc số mã đang hiển thị. Có thể lọc mã, xếp theo % biến động hoặc khối lượng, chọn top N. |
| `stock_history` | OHLCV theo khoảng ngày hoặc số thứ tự phiên của một mã trong danh mục Server. |
| `stock_fundamentals` | P/E, P/B, P/S, giá trị sổ sách/cổ phiếu và vốn hóa. Kết quả kinh doanh tối đa 4 quý, có tăng trưởng cùng kỳ khi nền so sánh dương. |
| `stock_outlook` | Ước tính % thay đổi và tần suất tăng/giảm theo mã, kỳ hạn 1–250 phiên, có thể chỉ định `end_date`. |

**Phân tích cơ bản:** bật **Tra cứu dữ liệu** rồi hỏi “So sánh P/E, P/B và lợi nhuận quý gần nhất của TCB và CTG”. Server dùng `ratios` và `financial_statements` của VNDIRECT với trường chỉ tiêu theo `financial_models`. Định giá có ngày riêng cho từng chỉ số, vốn hóa và BVPS tính bằng đồng. Báo cáo quý tính bằng tỷ đồng, phân biệt LNST toàn doanh nghiệp và phần thuộc cổ đông công ty mẹ. Ngân hàng dùng thu nhập hoạt động và thu nhập lãi thuần. Không quy số liệu thiếu về 0. Ngày dữ liệu là ngày nguồn ghi nhận/cập nhật, không bảo đảm trùng ngày công bố. Có thể thiếu một phần dữ liệu; giá lịch sử và mô hình dự báo được tính riêng.

TCP `{"type":"fundamentals","version":2,"symbol":"FPT","end_date":"2026-12-31"}` trả một khung JSON có `ratios`, `quarters` và `unavailable`. Server giới hạn mã theo danh mục, lọc ngày sau mốc yêu cầu, lưu đệm 15 phút nếu đầy đủ và 1 phút nếu thiếu. Client và Server LAN cần cùng hỗ trợ lệnh này.

**Tra cứu quá khứ:** bật Công cụ rồi hỏi “FPT từ 01/01/2019 đến 31/12/2019”, “so sánh VIC và VCB từ phiên 21 tới phiên 60 tính tới 31/12/2024” hoặc “HPG trong 500 phiên gần nhất”. Cả hai đầu đều được tính. Phiên 1 là phiên gần nhất có dữ liệu vào hoặc trước ngày kết thúc, theo giờ Việt Nam; phiên 21–60 gồm 40 phiên nếu nguồn có đủ. Không tự điền giá ngày nghỉ. `sessions` chỉ kết hợp với ngày, không kết hợp với `from_session`/`to_session`.

Công cụ không bị giới hạn ở 180 phiên trên biểu đồ. Server đọc ngược theo từng trang, tới ngày đầu hoặc hết dữ liệu VNDIRECT. Tối đa 30.000 phiên/yêu cầu, tùy lịch niêm yết và dữ liệu có sẵn. Trên 2.000 phiên, AI nhận OHLCV tổng hợp tháng từ dữ liệu ngày, kèm số phiên và khoảng ngày thực. Muốn xem từng ngày hãy chọn khoảng hẹp hơn. Không hỗ trợ dữ liệu tick hoặc nến trong ngày.

Client hiển thị kết quả tra cứu trong hội thoại. Không đặt trần 6 lệnh hay 3 vòng tra cứu. Khi model chỉ lặp lại các truy vấn cũ, lượt kế tiếp sẽ tổng hợp từ dữ liệu đã có. Khi kết quả công cụ vượt ngân sách ngữ cảnh, ứng dụng lấy mẫu từng tập dữ liệu và đánh dấu `sampled=true`; không coi mẫu là toàn bộ chuỗi. Dữ liệu thô của công cụ chỉ gửi trong lượt hiện tại. Các lượt tiếp theo dùng câu hỏi và câu trả lời đã lưu. Vilao có thể tính phí từng yêu cầu. Phạm vi 200 mã không đại diện cho toàn bộ thị trường. Nguồn có thể trễ hoặc chỉ cập nhật cuối phiên.

## Khi dữ liệu tải chậm

Nếu sau 0,8 giây vẫn chưa nhận được bảng giá hoặc lịch sử của mã đang xem, một thẻ **Đang tải dữ liệu...** hiển thị tiến trình. Thẻ tự đóng khi tải xong, gặp lỗi hoặc ngắt kết nối. Chọn **Ẩn** để tiếp tục dùng ứng dụng trong lúc tải.

## Chỉ báo kỹ thuật

Bấm **▥ Chỉ báo** cạnh 1D / 1W / 1M để bật MA, khối lượng, RSI hoặc chọn RSI 7, 14, 21 kỳ. RSI dùng công thức Wilder trên giá đóng cửa của khung đã chọn, cần tối thiểu N+1 nến. Rê chuột để xem chỉ báo tại từng nến. Khung RSI tự ẩn khi vùng vẽ thấp hơn 245 px.

## Bố cục thị trường

Thanh giá phía trên ưu tiên mã đánh dấu sao. Bấm mã để chuyển biểu đồ. Ở cửa sổ rộng, cột phải hiển thị **Lịch sử phiên** (giá đóng cửa và khối lượng theo ngày) và **Tính thử**. Nhập giá VND và số cổ phiếu để tính giá trị, chênh lệch so với thị giá trước phí và thuế. Mua tính chênh lệch theo giá hiện tại trừ giá nhập, Bán theo chiều ngược lại. Đây là phép tính cục bộ, không gửi lệnh. Bấm **Ẩn tính thử** để dành thêm chỗ cho biểu đồ.

## Thanh menu desktop

Trên Windows, các menu nằm ngay trên thanh tiêu đề tối. Kéo vùng trống cạnh menu để di chuyển cửa sổ hoặc nhấp đúp để phóng to/khôi phục. Các nút thu nhỏ, phóng to và đóng nằm bên phải.

**File · Edit · Selection · View · Window · Help** — tìm mã bằng `Ctrl+F`, chuyển mã bằng `Alt+↑/↓`, đánh dấu bằng `Ctrl+D`, đổi bảng/biểu đồ bằng `Ctrl+B`, xuất CSV bằng `Ctrl+S`. `F11` bật toàn màn hình, `Esc` thoát toàn màn hình. `Ctrl+K` mở cấu hình TCP.

## Chạy demo

**Đồng hồ TCP trên Server** hiển thị số Client, tin/s và KiB/s mỗi giây. Bộ đếm cộng từng bản sao snapshot và update sau khi ghi vào luồng TCP và chờ `drain()`, gồm LF, không tính gói lịch sử. Đây là số liệu phía gửi; bảng kiểm thử bên dưới chỉ đếm update ở phía nhận.

Cần Python 3.10+ có Tkinter và Internet trên Server. Bản chạy từ mã nguồn: cài thư viện chat bằng `py -3 -m pip install -r Packaging/requirements.txt`. Tại thư mục gốc, bấm **Demo.bat** hoặc chạy `py -3 Code/server.py --demo`.

1. Đợi Server tải bảng thật. Ba Client tự mở thành ba tiến trình riêng. Bấm **Bảng giá** để xem mã, giá, thay đổi, %, khối lượng và ngày giờ nguồn (UTC+7). So sánh cùng số bản tin giữa các Client.
2. Đổi **Mã** từ 12 sang 30 và **Hz** từ 2 sang 5, bấm **Áp dụng**. Server hỗ trợ 1–200 mã và 1–30 lần gửi/giây. Mỗi lần đổi cấu hình tạo snapshot mới, giữ kết nối cũ.
3. Chọn mã để xem nến **1D / 1W / 1M** (ngày, tuần, tháng), đường giá và MA7/25. Rê chuột xem OHLCV, cuộn để zoom. Nhập để tìm mã, ☆ để đánh dấu và lọc. **CSV** xuất các nến hiện có. Bấm tiêu đề cột để sắp xếp, nhấp đúp mã để mở biểu đồ.
4. Thử **Ngắt** một Client rồi **Kết nối** lại. **TCP** mở trường địa chỉ, cổng. Bấm **Dừng** trên Server để kiểm tra báo lỗi. Xem `Code/server.log` để đối chiếu kết nối, lỗi và thời điểm tải nguồn.

![Máy chủ và 3 Client](Extra/demo.png)

### Mạng LAN tin cậy

**Danh sách yêu thích:** bấm ☆ trên dòng để lưu hoặc bỏ mã. Bấm ☆ cạnh ô tìm kiếm để lọc. Các cửa sổ demo 1, 2, 3 có danh sách riêng, Client mở độc lập dùng danh sách chung. Chạy lại để nạp từ `%LOCALAPPDATA%/MarketPulse/watchlists.sqlite3`. Nếu không thể ghi, ứng dụng báo “Chỉ phiên này”.

```powershell
# Máy chủ: bỏ --headless nếu cần giao diện điều khiển
py -3 Code/server.py --host 0.0.0.0 --port 9070 --count 30 --hz 5 --headless
# Máy khách: dùng IPv4 thực của máy chủ
py -3 Code/client.py --host 192.168.1.10 --port 9070
```

Mặc định 127.0.0.1:9070. Có thể đổi cổng 1–65535. Kiểm tra tường lửa mạng riêng khi chạy LAN. Nếu không tải được bảng đầu tiên, kiểm tra mạng và quyền truy cập API rồi bấm Bật lại. Server không thay bằng dữ liệu tự tạo.

## Hiểu đúng dữ liệu

**Duyệt biểu đồ:** kéo nến sang phải để xem các phiên cũ, sang trái để xem phiên mới hơn. Lăn chuột để thu phóng. Số âm ở góc phải là số nến cách phiên mới nhất. Nhấp đúp biểu đồ hoặc nhấn Home sau khi bấm vào biểu đồ để trở lại cuối chuỗi. Giá ở đầu cửa sổ vẫn là báo giá mới nhất của nguồn.

- [Bảng giá VNDIRECT](https://api-finfo.vndirect.com.vn/v4/stock_prices?sort=date:desc&q=floor:HOSE~type:STOCK&size=1000) cung cấp bản ghi theo phiên, có thể chậm hoặc chỉ cập nhật cuối ngày. Server kiểm tra lại nguồn sau mỗi 10 giây kể từ lần tải trước. **Hz là nhịp phát TCP**, không phải số giao dịch mới. Ngoài giờ, giá và giờ nguồn có thể đứng yên trong khi `seq` vẫn tăng. Không cam kết giá tick-by-tick.
- Ưu tiên FPT, VCB, HPG và các mã trong `PRIORITY`, sau đó theo mã chữ cái. Danh sách ổn định trong phiên Server. `price = close × 1000`, `change = (close − basicPrice) × 1000`, `% = change / (price − change) × 100`, `volume = nmVolume` (khối lượng khớp lệnh phiên). Sử dụng giá chưa điều chỉnh.
- [Ví dụ lịch sử FPT](https://api-finfo.vndirect.com.vn/v4/stock_prices?sort=date:desc&q=code:FPT&size=180): tối đa 180 phiên. Server lưu kết quả lịch sử 5 phút, Client giữ lịch sử mã đã xem trong phiên kết nối và thay bản ghi ngày hiện tại bằng bảng mới nhất. Không cộng khối lượng lặp. Dữ liệu tuần/tháng biên có thể thiếu phiên. Ngắt rồi nối lại để nạp lại toàn bộ lịch sử.
- Nếu lỗi sau khi đã tải bảng, Server giữ bảng hợp lệ cuối, gắn `stale=true` và thử lại ở vòng sau. Client hiển thị **Dùng giá cũ**. Nếu lỗi riêng lịch sử, vẫn xem được phiên cuối. `stale=false` chỉ xác nhận lần đọc API thành công; kiểm tra thời gian từng mã để biết độ mới.

## Tổ chức mã trong Code/

| Tệp | Trách nhiệm |
|---|---|
| `market_data.py` | HTTPS, giới hạn phản hồi, xác thực và quy đổi đơn vị |
| `server.py` | Điều phối asyncio: tải nguồn, phát TCP, bộ nhớ đệm lịch sử, hàng đợi riêng từng Client |
| `protocol.py` | Kiểm tra yêu cầu, khung JSON và thứ tự bản tin |
| `feed.py` | Luồng đọc bảng và truy vấn lịch sử qua TCP riêng, không gọi HTTP từ Client |
| `candles.py` | Gom nến theo ngày, tuần, tháng ở giờ Việt Nam |
| `client.py`, `desktop.py`, `charts.py` | Giao diện Client, điều khiển Server và vẽ biểu đồ Tkinter |
| `check.py` | Kiểm thử TCP, giao diện, lỗi nguồn, lịch sử và hai mức tải |

## TCP v2

Mỗi khung là một JSON UTF-8 kết thúc bằng LF. Yêu cầu tối đa 512 byte trước LF, phản hồi tối đa 64 KiB. Mỗi socket nhận đúng một yêu cầu. Kết nối bảng gửi `{"type":"subscribe","version":2}` rồi nhận `snapshot` và các `update` có `seq` liên tiếp. Ví dụ một dòng dữ liệu đã đo:

```json
{"symbol":"FPT","price":44800,"change":-2300,"volume":7757800,"ts":1798444149000,"open":47200,"high":47450,"low":44750}
```

Khung có `type`, `seq`, `ts` (giờ Server tạo khung), `fetched` (giờ lấy bảng thành công), `stale`, `rows`. `rows[i].ts` là ngày giờ giá do nguồn ghi. Các thời điểm dùng Unix ms. Socket lịch sử gửi `{"type":"history","version":2,"symbol":"FPT"}`, nhận một khung `history` với `rows` tăng dần thời gian rồi đóng. Server chấp nhận mã trong danh mục tối đa 200 mã. Yêu cầu `{"type":"universe","version":2}` nhận một snapshot toàn bộ danh mục qua socket riêng rồi đóng, không thay đổi số mã của luồng `subscribe`. Lỗi dạng `{"type":"error","code":"invalid_json"}`.

Ví dụ yêu cầu lịch sử khoảng: `{"type":"history_range","version":2,"symbol":"FPT","start_date":"2019-01-01","end_date":"2019-12-31"}`. Kết quả đi qua nhiều khung `history` tối đa 180 dòng/khung, chỉ được chấp nhận sau `history_end` có đúng mã và số dòng. Server chờ tối đa 90 giây, Client 96 giây trên socket riêng.

Đọc bảng và bắt tay có timeout 6 s, lịch sử Client chờ tối đa 16 s, socket HTTPS 10 s. Mỗi Client có hàng đợi 8 khung. Khi đầy, Server ngắt riêng kết nối chậm. GUI kiểm tra trạng thái khoảng 80 ms/lần và chỉ dựng lại bảng khi dữ liệu hoặc lựa chọn thay đổi. Đóng TCP để kết thúc.

## Kiểm thử và phép đo

Chạy `py -3 Code/check.py` từ thư mục gốc với màn hình và Internet. Chương trình tạo Server trên cổng tạm, dùng giá thật cho cả hai tải, mô phỏng riêng lỗi mất nguồn để kiểm tra cờ giá cũ. Ghi đè `Extra/results.json` sau khi đạt tất cả kiểm tra.

| Client TCP | Mã | Hz | Số update | Giây | Tin/s | KiB/s | Lỗi |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 3 | 12 | 2 | 63 | 10.488 | 6.01 | 8.98 | 0 |
| 12 | 200 | 20 | 2407 | 10.063 | 239.2 | 5371.15 | 0 |

Đo trên loopback Windows 11, i5-11400H, 12 luồng, RAM 15,8 GiB, Python 3.14.10. Đồng bộ Client sau snapshot; mỗi Client đọc tối thiểu 10 s. Tổng số update và byte JSON gồm LF chia cho thời lượng dài nhất. Không tính HTTP, snapshot, header TCP/IP hoặc chi phí vẽ GUI. Một bảng gửi cho 3 Client tính là 3 tin. Đây là thông lượng mạng ứng dụng, không phải tốc độ giao dịch của sàn.

**Phạm vi:** demo LAN, chưa có xác thực/TLS trên TCP, giao dịch hoặc tự nối lại. Phụ thuộc tính sẵn có, quyền sử dụng và lịch xuất bản của VNDIRECT. Kiểm thử ngắn không xác định sức chứa cực đại.

**Thành viên:** chờ nhóm xác nhận họ tên, MSSV và phân công thực tế (Server, Client, kiểm thử, tài liệu và demo).
