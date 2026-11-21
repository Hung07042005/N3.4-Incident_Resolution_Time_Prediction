# SCRUM-39: Tóm tắt Module Dự báo TTR và Xếp hạng Backlog

## 1. Mục tiêu

SCRUM-39 xây dựng lớp nghiệp vụ nối model dự báo TTR của TASK-1 với SQLite backlog và các thao tác dữ liệu của TASK-2. Khi nhận một sự cố mới, hệ thống dự báo thời gian xử lý, lưu ticket vào backlog và trả về vị trí ưu tiên của ticket đó.

Đây là prototype/PoC hỗ trợ điều phối; điểm xếp hạng là heuristic ban đầu, không thay thế quyết định của điều phối viên hay quy tắc ITSM đã được phê duyệt.

## 2. Vai trò trong luồng dự án

1. **TASK-1 — Huấn luyện model:** cung cấp pipeline preprocessing + model đã huấn luyện. Artifact hiện được module sử dụng là `models/best_ttr_model.joblib` (XGBoost được chọn theo Validation MAE), không phải tên `.pkl` trong một số mô tả ban đầu.
2. **TASK-2 — Backlog/database:** `src/db_manager.py` thêm ticket mới và truy vấn các ticket có trạng thái `Open` hoặc `In Progress` trong bảng `incidents`.
3. **SCRUM-39 — Điều phối nghiệp vụ:** `src/prediction_service.py` gọi model, ghi prediction cho ticket mới, tính điểm và xếp hạng backlog.

## 3. API và luồng xử lý

### `predict_incident_ttr(incident_dict)`

- Nhận dictionary có đủ 15 đặc trưng thô mà model đã dùng khi huấn luyện.
- Kiểm tra schema đặc trưng, gọi pipeline trong model artifact và trả số giờ TTR dự báo.
- Từ chối input thiếu đặc trưng và kết quả không hữu hạn hoặc âm.

### `create_incident_and_rank(incident_dict, db_path=None)`

Đây là luồng end-to-end dành cho sự cố mới:

1. Kiểm tra thông tin cần để tạo ticket và xếp hàng.
2. Dự báo TTR.
3. Thêm ticket cùng `predicted_ttr_hours` qua `db_manager.insert_new_incident()`.
4. Lấy backlog đang hoạt động, xếp hạng và trả thông tin dự báo, nhóm thời gian, điểm, vị trí và danh sách backlog.

### `rank_in_backlog(new_incident_id, db_path=None)`

- Đọc các sự cố hoạt động bằng `db_manager.get_active_incidents()`.
- Trả danh sách đã xếp hạng; ticket được yêu cầu có `rank`, `is_new_incident` và `position_label`.
- Báo lỗi nếu backlog rỗng hoặc ticket cần tìm không nằm trong backlog.

## 4. Heuristic Priority Score hiện tại

- Điểm nền theo Priority: `P1=4`, `P2=3`, `P3=2`, `P4=1`.
- Ảnh hưởng khách hàng được chuẩn hóa theo backlog bằng `log1p(affected_customers)`, với trọng số `0.1`.
- Khi **mọi** ticket hoạt động đều có `predicted_ttr_hours`, TTR được chuẩn hóa tương tự và cộng thêm với trọng số `0.1`. TTR dài hơn được coi là rủi ro/chiếm dụng lâu hơn nên tăng điểm.
- Nếu còn ít nhất một ticket chưa có TTR, toàn bộ backlog được xếp nhất quán theo Priority và ảnh hưởng khách hàng; trường `ranking_basis` là `priority_impact`. Khi đã đủ TTR, giá trị là `priority_impact_ttr`.
- Nếu điểm bằng nhau, thứ tự phụ được xác định theo Priority, số khách hàng ảnh hưởng, TTR (khi áp dụng), thời gian mở và `ticket_id`.

Các trọng số và cách diễn giải TTR là lựa chọn kỹ thuật tạm thời cho PoC. Cần được mentor/nghiệp vụ ITSM xác nhận trước khi coi là chính sách vận hành.

## 5. Đầu ra

- Module nghiệp vụ: `src/prediction_service.py`.
- Kiểm thử: `tests/test_prediction_service.py`.
- Artifact inference: `models/best_ttr_model.joblib`.
- Các hàm dự báo/xếp hạng trả giá trị có thể dùng cho backend; ví dụ vị trí có dạng `Vị trí X / N sự cố tồn đọng`.

## 6. Kiểm thử và bằng chứng PoC

Chạy kiểm thử từ thư mục gốc repository:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Các test kiểm tra giá trị dự báo từ pipeline giả, input thiếu feature, xếp hạng khi thiếu TTR, xếp hạng khi đủ TTR và luồng dự báo → lưu DB → trả vị trí. Tại lần ghi nhận ban đầu, cả 14 test của repository đều pass. Số lượng test có thể thay đổi khi bộ test được mở rộng.

Giá trị `4.5` trong test là output cố định của model giả, dùng để kiểm tra tích hợp; không phải cam kết rằng model thật sẽ dự báo 4.5 giờ. Luồng end-to-end PoC được thử trên database tạm để không thêm ticket kiểm thử vào database dự án.

## 7. Giới hạn và việc cần xác nhận tiếp

- Database TASK-2 hiện có các ticket hoạt động nhưng có thể chưa có prediction cho các ticket cũ. Khi đó xếp hạng không dùng thành phần TTR và cần đọc `ranking_basis` để biết chế độ đang áp dụng.
- `db_manager` hiện lưu một phần thông tin sự cố, không lưu đầy đủ 15 đặc trưng model. Muốn backfill/re-predict cho backlog cũ cần quyết định nơi lưu đủ đặc trưng hoặc nguồn dữ liệu để ghép lại.
- Artifact tốt nhất hiện tại là XGBoost; prediction interval giữa các cây chỉ có cho artifact Random Forest trong notebook. Module service hiện trả số giờ dự báo và nhóm thời gian, chưa trả prediction interval.
- Cần mentor/nghiệp vụ xác nhận trọng số P1–P4, tác động của số khách hàng, chiều tác động của TTR, cách xử lý ticket thiếu dự báo, và yêu cầu về prediction interval/SLA.
- Test Set dùng để đánh giá model, không dùng làm nguồn backlog vận hành; các tập split có thể không có cột `status`.
- Kết quả dự báo phụ thuộc phiên bản artifact. Khi huấn luyện lại, cần kiểm tra notebook và service dùng cùng artifact trước khi lưu bằng chứng nghiệm thu.

## 8. Quy trình Jira/GitHub

- Làm việc trên nhánh gắn với task SCRUM-39; commit message bắt đầu bằng Jira key, ví dụ:
  `SCRUM-39: Add TTR prediction and PoC backlog ranking`
- Stage có chọn lọc các file thuộc task; tránh `git add .` khi worktree có thay đổi dataset, database, notebook hoặc model ngoài phạm vi commit.
- Trong Jira SCRUM-39 hoặc PR, ghi lệnh test, kết quả, artifact/version đã dùng, và các giới hạn PoC nêu trên.
- Có thể nghiệm thu là PoC khi người phụ trách chấp nhận heuristic hiện tại; chưa nên mô tả công thức là quy tắc ITSM production đã được phê duyệt.
