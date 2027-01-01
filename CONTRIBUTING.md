# Đóng góp cho Market Pulse

Bạn có thể dùng tài khoản GitHub cá nhân để [tạo Issue](https://github.com/ThienNguyen0210/UDM_07/issues/new/choose) hoặc gửi Pull Request từ fork. Không cần tạo Issue trước khi gửi mã.

## Gửi Pull Request

1. [Fork UDM_07](https://github.com/ThienNguyen0210/UDM_07/fork) vào tài khoản của bạn. Clone bản fork và tạo một nhánh mới:

   ```sh
   git clone https://github.com/TEN_GITHUB_CUA_BAN/UDM_07.git
   cd UDM_07
   git switch -c feature/ten-thay-doi
   ```

2. Chỉnh sửa và kiểm tra phần liên quan. Trên Windows, dùng `py -3 Code/app.py` để mở ứng dụng. Chạy `py -3 -m unittest discover -s Code -v` nếu thay đổi mã Python. Bộ kiểm thử đầy đủ cần màn hình và Internet.
3. Dùng tài khoản cá nhân, chỉ thêm các tệp liên quan, viết commit mô tả thay đổi rồi đẩy nhánh lên fork:

   ```sh
   git add -- duong-dan-tep
   git commit -m "Mô tả thay đổi"
   git push -u origin HEAD
   ```

4. Mở [Compare across forks](https://github.com/ThienNguyen0210/UDM_07/compare). Chọn **base repository** `ThienNguyen0210/UDM_07`, **base** `main`, **head repository** là fork của bạn và **compare** là nhánh vừa đẩy. Nếu cần, chọn **compare across forks**. Bấm **Create pull request**, mô tả thay đổi và cách đã kiểm tra.

Bạn cũng có thể chọn **Contribute → Open pull request** tại bản fork. Người duy trì dự án sẽ xem xét và quyết định việc hợp nhất.
