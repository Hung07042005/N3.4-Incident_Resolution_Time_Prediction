# Prototype hệ thống dự báo thời gian xử lý sự cố

## 1. Mục tiêu

Prototype minh họa quy trình hỗ trợ điều phối sự cố mạng: nhập thông tin tại thời điểm mở ticket, dự báo thời gian xử lý (Time-to-Resolution, TTR), giải thích kết quả và theo dõi hàng đợi xử lý. Đây là bản thử nghiệm phục vụ trình bày và lấy ý kiến, chưa phải sản phẩm triển khai chính thức.

## 2. Chức năng hiện có

- **Dự báo TTR:** biểu mẫu nhận 15 đặc trưng của sự cố; mô hình trả về TTR dự kiến và khoảng dự báo đã hiệu chỉnh bằng dữ liệu validation.
- **Giải thích kết quả:** hiển thị thông tin XAI khi tính toán giải thích thành công.
- **Thử nghiệm điều phối:** thay đổi một số điều kiện xử lý và so sánh TTR giả lập với dự báo gốc. Đây là dự báo theo kịch bản bằng mô hình, không phải kết quả mẫu cố định.
- **Hàng đợi SQLite:** lưu và xếp hạng sự cố theo TTR hoặc mức ưu tiên; hỗ trợ tìm kiếm, lọc theo ưu tiên/khu vực/trạng thái/đội xử lý, cập nhật ticket đơn lẻ hoặc hàng loạt, và tải CSV/Excel.
- **Lịch sử vận hành:** tổng hợp số ca đã đóng, MAE trên các ca đủ dữ liệu và tỷ lệ đạt SLA tham chiếu.
- **API:** backend có trang tài liệu tương tác tại `/docs`.

Phiên bản hiện tại chỉ có luồng **mô hình thật và lưu SQLite**; không còn chế độ Demo với dữ liệu hoặc kết quả dự báo mô phỏng. Dữ liệu hàng đợi được lưu trong `data/itsm_backlog.db`.

## 3. Luồng trình diễn

1. Khởi chạy các dịch vụ bằng `docker compose up --build`.
2. Mở giao diện tại `http://localhost:8501`.
3. Nhập đủ thông tin sự cố ở thời điểm mở ticket rồi chọn **Dự báo**.
4. Trình bày TTR, khoảng dự báo, giải thích XAI (nếu có) và vị trí ticket trong hàng đợi.
5. Thử điều chỉnh điều kiện trong **Thử nghiệm điều phối** để so sánh kịch bản; cập nhật trạng thái hoặc đội xử lý; lọc/xếp hạng hàng đợi và tải báo cáo nếu cần.
6. Mở `http://localhost:8000/docs` để xem API backend.

## 4. Ảnh giao diện

Ảnh chụp dashboard đang chạy trên phiên bản hiện tại. Các chỉ số trong ảnh phản ánh dữ liệu SQLite tại thời điểm chụp và có thể thay đổi khi hàng đợi được cập nhật.

![Tổng quan dashboard prototype, chế độ mô hình thật và SQLite](images/04-prototype-dashboard.png)

## 5. Phạm vi và lưu ý

Prototype thể hiện luồng tích hợp giao diện, mô hình, SQLite và API. Các chỉ số MAE/SLA trong lịch sử phụ thuộc vào số ca đã đóng có đủ dữ liệu; chúng không thay thế báo cáo đánh giá mô hình trên tập kiểm định. Khoảng dự báo cũng không phải cam kết thời gian hoàn thành. Trước khi sử dụng trong vận hành thực tế, cần đánh giá chất lượng trên dữ liệu phù hợp và hoàn thiện quy trình triển khai, bảo mật, giám sát.

## 6. Thành phần liên quan

- Điều phối giao diện: `src/app.py`
- Biểu mẫu: `dashboard/incident_form.py`
- Dự báo và khoảng dự báo: `dashboard/prediction_adapter.py`
- Giải thích: `dashboard/explanation_view.py`
- Hàng đợi và xuất dữ liệu: `dashboard/backlog.py`
- Cập nhật trạng thái: `dashboard/status_view.py`
- Lịch sử vận hành: `dashboard/history_view.py`
- Thử nghiệm điều phối: `dashboard/what_if_view.py`
- Cấu hình API và dashboard: `docker-compose.yml`
