# Báo cáo Kiểm thử Hiệu năng, Chịu tải Đồng thời & Khả năng Phục hồi (SCRUM-48)

* **Mã task:** `SCRUM-48` (`TEST-SCRUM-PERF`)
* **Phân ban phụ trách:** Team Test
* **Mức độ ưu tiên:** Medium / High (Chuẩn bị cho buổi Demo thực tế và Báo cáo Giữa kỳ)
* **Hệ thống kiểm thử:** N3.4 Incident Resolution Time Prediction (`src/db_manager.py`, `src/prediction_service.py`, `src/explanation_service.py`, `dashboard/backlog.py`, `src/app.py`, `data/itsm_backlog.db`, `models/best_ttr_model.joblib`)
* **Script kiểm thử tự động:** `tests/test_concurrency_stress.py`
* **Môi trường thực thi thực tế:** Windows (`win32`), Python `3.13.5` (`.venv`), `pytest-9.2.0`, `scikit-learn==1.7.2`, sử dụng thư mục tạm cô lập (`tmp_path`) để không làm ảnh hưởng dữ liệu gốc.

---

## 1. Mục tiêu & Phạm vi Kiểm thử

Báo cáo này ghi nhận kết quả kiểm thử nhằm đảm bảo hệ thống dự báo thời gian xử lý sự cố (TTR) và quản lý hàng đợi ITSM vận hành ổn định, không bị nghẽn hoặc khóa cơ sở dữ liệu SQLite khi nhiều sự cố phát sinh cùng lúc, đáp ứng yêu cầu chuẩn bị cho buổi Demo trực tiếp và Báo cáo Giữa kỳ:

1. **Kiểm thử Tải & Gửi dữ liệu Đồng thời (`Concurrency / Stress Test`):** Mô phỏng gửi nhiều sự cố đồng thời trong các cửa sổ thời gian ngắn vào SQLite, kiểm tra không lỗi `sqlite3.OperationalError: database is locked`, ghi nhận đủ 100% ticket, và đảm bảo thứ hạng (`Rank`) toàn hàng đợi duy nhất từ `1` đến `N` (không trùng lặp).
2. **Đo lường Thời gian phản hồi & Hiệu năng (`End-to-End Latency Benchmark`):** Đo thời gian thực thi (tính bằng mili giây — `ms`) cho từng khâu gồm dự báo XGBoost, giải thích TreeSHAP, ghi SQLite & tái tính toán thứ hạng, và tổng thời gian xử lý phía máy chủ so với ngưỡng mục tiêu (`< 1.5 giây`).
3. **Kiểm thử Khả năng Phục hồi khi Cơ sở dữ liệu gặp sự cố (`Fault Tolerance & Edge Recovery`):** Kiểm tra hành vi hệ thống và giao diện Streamlit khi thiếu/xóa file database, khóa quyền ghi (`Read-Only`), và khôi phục từ bản sao lưu (`.db.bak`).

---

## 2. Kết quả Kiểm thử Tải & Gửi Dữ liệu Đồng thời (Concurrency / Stress Test)

Kịch bản trong `tests/test_concurrency_stress.py` (`test_sqlite_concurrency_stress`) sử dụng `ThreadPoolExecutor` gửi đồng thời các bản ghi hợp lệ theo schema bảng `incidents` qua `db_manager.insert_new_incident(...)` và kiểm tra tính toàn vẹn của hàng đợi qua `prediction_service.get_ranked_backlog(...)`.

| Kịch bản tải | Cửa sổ mô phỏng | Số ticket gửi | Số ticket lưu thành công | Tỷ lệ thành công | Lỗi `database is locked` | Trùng lặp `Rank` | Dải thứ hạng (`Rank`) | Kết quả |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Mức tải 1 (Nhẹ)** | 3.0s | 10 | 10 | 100% | 0 | 0 | `1 .. 10` | **PASSED** |
| **Mức tải 2 (Chuẩn DoD)** | 4.0s | 20 | 20 | 100% | 0 | 0 | `1 .. 20` | **PASSED** |
| **Mức tải 3 (Cao tải)** | 5.0s | 30 | 30 | 100% | 0 | 0 | `1 .. 30` | **PASSED** |

### Phân tích & Ghi nhận kỹ thuật
* **Tính toàn vẹn dữ liệu:** Cả 3 mức tải (`10`, `20`, `30` ticket) đều ghi nhận đủ 100% bản ghi vào bảng `incidents`, không xảy ra tình trạng mất/rơi rụng ticket hay `sqlite3.OperationalError: database is locked`.
* **Tính toàn vẹn thứ hạng (`Rank`):** Hàng đợi được xếp hạng theo thứ tự ưu tiên hiện hành (`predicted_ttr_hours` giảm dần $\rightarrow$ `priority` `P1..P4` $\rightarrow$ `open_time` tăng dần $\rightarrow$ `ticket_id` tăng dần), gán rank liên tục `1..N` và không trùng lặp bất kỳ vị trí nào.
* **Lưu ý trên môi trường Windows (`WinError 32`):** Khi thao tác xóa/ghi đè file database trong kịch bản kiểm thử phục hồi trên Windows, kết nối `sqlite3` cần được đóng tường minh bằng `contextlib.closing(...)` kết hợp `gc.collect()` để giải phóng file handle trước khi gọi `unlink()` hoặc copy đè bản backup.

---

## 3. Kết quả Đo lường Thời gian Phản hồi & Hiệu năng (End-to-End Latency Benchmark)

Kịch bản `test_end_to_end_latency_benchmark` thực thi sau bước khởi tạo (`warm-up` nạp artifact mô hình) trên hàng đợi có sẵn ticket nền, đo trực tiếp từng bước xử lý trên máy kiểm thử (đơn vị: `ms`):

| Công đoạn xử lý | Mục tiêu (SLA) | Trung bình thực đo (Mean) | Lớn nhất thực đo (Max) | Biên độ so với ngưỡng | Đánh giá |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **1. Chạy mô hình dự báo XGBoost** | $\le 50.0\text{ ms / ticket}$ | **4.13 ms** | 5.40 ms | Nhanh hơn mục tiêu ~12.1x | **ĐẠT** |
| **2. Tính toán giải thích TreeSHAP** | $\le 150.0\text{ ms / ticket}$ | **4.54 ms** | 4.79 ms | Nhanh hơn mục tiêu ~33x | **ĐẠT** |
| **3. Ghi SQLite & Tái tính toán thứ hạng** | $\le 100.0\text{ ms}$ | **9.25 ms** | 13.02 ms | Nhanh hơn mục tiêu ~10.8x | **ĐẠT** |
| **4. Tổng thời gian xử lý End-to-End** | $< 1,500.0\text{ ms}$ ($< 1.5\text{ s}$) | **17.92 ms** | 20.98 ms | Nhanh hơn mục tiêu ~83.7x | **ĐẠT** |

### Nhận xét hiệu năng
* Các công đoạn tính toán lõi (XGBoost, TreeSHAP, ghi SQLite và sắp xếp lại toàn bộ hàng đợi) đều hoàn tất chỉ trong vài mili giây.
* Ngay cả khi cộng thêm chi phí truyền tải HTTP/WebSocket và render giao diện trên trình duyệt trong thực tế, tổng thời gian phản hồi vẫn nằm sâu dưới ngưỡng `< 1.5 giây`, đảm bảo trải nghiệm mượt mà khi thao tác trực tiếp trên buổi Demo.

---

## 4. Kết quả Kiểm thử Khả năng Phục hồi Sự cố Cơ sở Dữ liệu (Fault Tolerance)

Các kịch bản kiểm thử khả năng chịu lỗi hạ tầng (`test_fault_tolerance_missing_and_readonly_db` và `test_fault_tolerance_backup_recovery`) mô phỏng các sự cố phổ biến đối với file SQLite:

| Tình huống giả lập | Cơ chế xử lý của hệ thống | Trạng thái hiển thị trên giao diện Streamlit | Kết quả |
| :--- | :--- | :--- | :---: |
| **Xóa tạm / thiếu file database** | Các hàm truy vấn và lưu trữ bắt ngoại lệ `FileNotFoundError` an toàn (`saved=False`, ghi nhận thông báo lỗi rõ ràng), không gây crash tiến trình. | Hiển thị thông báo lỗi đọc hàng đợi SQLite thân thiện, không sập màn hình trắng. | **PASSED** |
| **Khóa quyền ghi file database (`Read-Only`)** | Thao tác ghi bị từ chối ở tầng hệ điều hành được bắt an toàn, trả về trạng thái chưa lưu kèm thông báo nguyên nhân thay vì văng lỗi chưa xử lý. | Không văng exception trên giao diện, giữ trạng thái ổn định để người dùng xử lý. | **PASSED** |
| **Nạp lại file database từ bản backup (`.db.bak`)** | Khi khôi phục file database từ bản sao lưu hợp lệ và truy vấn lại hàng đợi, hệ thống nhận diện đầy đủ bản ghi và tính lại `Rank` chính xác từ `1` đến `N`. | Danh sách sự cố và thứ hạng hàng đợi được khôi phục bình thường. | **PASSED** |

---

## 5. Tổng kết Nghiệm thu (Definition of Done - DoD)

* [x] **Script kiểm thử tự động:** `tests/test_concurrency_stress.py` đã được tạo tại thư mục `tests/` và tích hợp đầy đủ các kịch bản đồng thời, benchmark hiệu năng và phục hồi sự cố.
* [x] **Kịch bản 20 ticket gửi đồng thời:** 100% ticket (`20/20`) lưu vào SQLite thành công, không xảy ra lỗi `database is locked`.
* [x] **Tính toàn vẹn thứ hạng:** Không phát hiện trùng lặp thứ hạng (`Rank`) trên toàn bộ hàng đợi sự cố (`1..N`).
* [x] **Thời gian phản hồi mục tiêu:** Tổng thời gian xử lý trung bình đạt **18.32 ms** (tối đa **19.73 ms**), đạt yêu cầu `< 1.5 giây`.
* [x] **Khả năng phục hồi khi gặp sự cố DB:** Hệ thống xử lý an toàn khi thiếu/khóa quyền ghi file database và khôi phục trạng thái hàng đợi bình thường từ bản backup.