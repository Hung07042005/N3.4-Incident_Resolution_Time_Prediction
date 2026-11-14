---
noteId: "7e227800e03611f1ab30f92657f5ad33"
tags: []

---

# 📋 LỘ TRÌNH 18 TUẦN & ĐỀ CƯƠNG CHI TIẾT ĐỒ ÁN N3.4

> **Đồ án Học kỳ Doanh nghiệp:** Trường Đại học Giao thông vận tải TP.HCM (UTH) phối hợp cùng **VNPT NET**  
> **Chủ đề N3:** Dữ liệu, AI và tự động hóa nghiệp vụ  
> **Đề tài N3.4:** Dự báo thời gian hoàn thành xử lý sự cố (Time-to-Resolution - ITSM)

---

## 📅 PHẦN 1: LỘ TRÌNH CHUẨN 18 TUẦN (TIMELINE & MILESTONES)

| Giai đoạn | Tuần | Nội dung công việc chính |
| :--- | :---: | :--- |
| **Giai đoạn 1: Khởi động** | **Tuần 1 – 2** | Kickoff, thống nhất bài toán, dữ liệu, quyền truy cập, môi trường lab, KPI và phân công nhân sự. |
| **Giai đoạn 2: Phân tích & Chuẩn bị** | **Tuần 3 – 4** | Khảo sát tài liệu, phân tích dữ liệu/yêu cầu, thiết lập mô hình cơ sở (baseline) và kế hoạch kiểm thử. |
| **Giai đoạn 3: Thiết kế** | **Tuần 5 – 6** | Thiết kế kiến trúc, mô hình dữ liệu, giao diện và xây dựng các kịch bản đánh giá. |
| **Giai đoạn 4: Prototype v1** | **Tuần 7 – 8** | Hoàn thành prototype phiên bản đầu, có luồng xử lý đầu-cuối (end-to-end) tối thiểu. |
| **Giai đoạn 5: Đánh giá giữa kỳ** | **Tuần 9** | **Đánh giá giữa kỳ (Midterm Review)**, rà soát rủi ro và thu hẹp phạm vi nếu cần. |
| **Giai đoạn 6: Phát triển chuyên sâu** | **Tuần 10 – 13** | Phát triển chức năng chính, huấn luyện mô hình nâng cao, mô phỏng/thử nghiệm, tích hợp hệ thống. |
| **Giai đoạn 7: Kiểm thử & Đánh giá** | **Tuần 14 – 15** | Kiểm thử, đo KPI, đánh giá sai số/độ ổn định và sửa lỗi. |
| **Giai đoạn 8: Đóng gói** | **Tuần 16** | Hoàn thiện tài liệu, hướng dẫn cài đặt, chuẩn bị bản bàn giao. |
| **Giai đoạn 9: Bảo vệ kết quả** | **Tuần 17** | Trình diễn (Demo) và bảo vệ kết quả trước Hội đồng / Doanh nghiệp. |
| **Giai đoạn 10: Tổng kết** | **Tuần 18** | Nghiệm thu, bàn giao mã nguồn/tài liệu theo thỏa thuận và tổng kết đồ án. |

---

## 🎯 PHẦN 2: THÔNG TIN CHI TIẾT ĐỀ TÀI N3.4

### 1. Định hướng đề tài
- **Lĩnh vực:** Tối ưu vận hành mạng và hỗ trợ điều phối nguồn lực xử lý sự cố tại **VNPT NET**.
- **Công nghệ trọng tâm:** Ứng dụng phân tích dữ liệu và AI có khả năng giải thích (Explainable AI - XAI).

### 2. Bài toán thực tiễn
Thời gian xử lý sự cố (Time-to-Resolution - TTR) viễn thông biến động rất lớn theo loại sự cố, mức độ ảnh hưởng, khu vực địa lý, thời điểm phát sinh và nguồn lực kỹ thuật. Nhóm xây dựng mô hình học máy ước lượng thời gian hoàn tất xử lý sự cố nhằm:
- Hỗ trợ sắp xếp thứ tự ưu tiên trong hàng đợi sự cố.
- Cung cấp thông tin hỗ trợ vận hành mạng cho điều phối viên.
- **Nguyên tắc cốt lõi:** Đóng vai trò trợ lý hỗ trợ ra quyết định, **không tự động thay thế quyết định nghiệp vụ của điều hành viên con người**.

---

## 🎯 PHẦN 3: MỤC TIÊU & PHẠM VI THỰC HIỆN

### 1. Mục tiêu cụ thể
- Chuẩn hóa dữ liệu sự cố viễn thông và xác định các yếu tố tương quan/ảnh hưởng mạnh nhất đến thời gian xử lý.
- Xây dựng đường cơ sở thống kê (Baseline Model) và ít nhất một mô hình dự báo học máy có thể so sánh đối chứng.
- Trình bày kết quả dự báo, khoảng tin cậy/nhóm thời gian và các yếu tố tác động trên Dashboard trực quan hoặc API thử nghiệm.

### 2. Phạm vi thực hiện trong 18 tuần
- **Dữ liệu:** Phân tích dữ liệu lịch sử đã ẩn danh hoặc bộ dữ liệu mô phỏng do VNPT phê duyệt.
- **Tiền xử lý:** Xử lý dữ liệu thiếu (missing values), dữ liệu ngoại lệ (outliers), lệch phân phối; đặc biệt **tránh rò rỉ dữ liệu theo thời gian (Data Leakage)** khi phân chia tập huấn luyện/kiểm thử.
- **Mô hình hóa:** Dự báo thời gian liên tục hoặc phân lớp nhóm thời gian; so sánh baseline với mô hình cây tăng cường (Gradient Boosting / XGBoost) hoặc Random Forest.
- **Giao diện:** Xây dựng Dashboard tra cứu theo mã sự cố giả lập, loại sự cố, khu vực và mức độ ưu tiên.

---

## 🛠️ PHẦN 4: CÔNG NGHỆ, DỮ LIỆU & MÔI TRƯỜNG TRIỂN KHAI

### 1. Công nghệ gợi ý
- **Ngôn ngữ & Thư viện:** Python, Pandas, NumPy, Scikit-learn; XGBoost / LightGBM (nếu được phép).
- **Backend / API:** FastAPI.
- **Cơ sở dữ liệu:** SQLite / PostgreSQL (tùy quy mô triển khai).
- **Trực quan hóa & Giao diện:** Streamlit / Power BI Desktop.
- **Tiêu chí ưu tiên:** Ưu tiên các mô hình dễ giải thích (Interpretable), nhẹ và có khả năng tái lập (Reproducible).

### 2. Dữ liệu và Môi trường thử nghiệm
- **Yêu cầu dữ liệu tối thiểu:** Cần các trường giả lập / đã ẩn danh:
  - Thời điểm mở / thời điểm đóng (`open_time`, `resolved_at`).
  - Loại và mức độ sự cố (`incident_type`, `priority` P1 - P4).
  - Khu vực tổng quát (`region`: Bắc, Trung, Nam).
  - Nhóm xử lý, trạng thái, số lần chuyển tuyến (`handover_count`).
  - **Quy tắc bảo mật:** Tuyệt đối không dùng thông tin định danh cá nhân khách hàng (PII).
- **Tài nguyên triển khai:** 01 máy tính phát triển cá nhân; môi trường Python / Jupyter Notebook; GPU là **không cần thiết**.

### 3. Nguồn dữ liệu tham chiếu
- **Telco-AIX – ITSM tickets:** Bộ ticket ITSM công khai quy mô nhỏ để thử phân loại sự cố, trường thông tin ticket và quy trình đánh giá. [Link tham khảo](https://open-experiments.github.io/Telco-AIX/)
- **Loghub:** Log hệ thống công khai để bổ trợ đặc trưng/chuỗi sự kiện. [Link GitHub](https://github.com/logpai/loghub)
- **Dữ liệu tổng hợp (Synthetic Data):** Dữ liệu giả lập có thời điểm mở/đóng, loại/mức độ, số lần chuyển nhóm và độ phức tạp; ghi rõ là dữ liệu mô phỏng phục vụ nghiên cứu.
- **Dữ liệu VNPT (nếu được cung cấp):** Ticket sự cố đã ẩn danh/tổng hợp (nhóm loại sự cố, mức độ, khu vực cấp tổng quát, trạng thái, số lần chuyển tuyến). Không lấy tên, SĐT, địa chỉ hay nội dung tự do chứa bí mật doanh nghiệp.

---

## 📦 PHẦN 5: SẢN PHẨM BÀN GIAO (DELIVERABLES) & TIÊU CHÍ NGHIỆM THU

### 1. Danh mục sản phẩm bàn giao
1. **Tài liệu phân tích dữ liệu & Từ điển dữ liệu (Data Dictionary):** Mô tả chi tiết ý nghĩa và kiểu dữ liệu từng cột.
2. **Data Pipeline & Bộ Notebook hoàn chỉnh:** Pipeline làm sạch và bộ Jupyter Notebook huấn luyện có khả năng chạy lại từ đầu (Reproducible).
3. **Báo cáo Đánh giá mô hình:** So sánh đối chứng Baseline vs Mô hình nâng cao theo các chỉ số MAE, RMSE (hoặc chỉ số phân lớp phù hợp).
4. **Dashboard / API Demo:** Giao diện tra cứu dự báo TTR, hướng dẫn cài đặt, báo cáo các mặt hạn chế và khuyến nghị vận hành thực tế.

### 2. Tiêu chí nghiệm thu đề xuất
- Có mô hình baseline và ít nhất một mô hình học máy được đánh giá khách quan trên tập kiểm thử phân tách theo dòng thời gian (**Chronological Test Set**).
- Báo cáo chi tiết chỉ số và sai số theo từng nhóm sự cố (theo Priority P1–P4, theo Region); không chỉ báo cáo duy nhất một chỉ số trung bình gộp.
- Demo truy vấn dự báo thành công trên dữ liệu thử nghiệm; kết quả có thể tái lập được dựa trên tài liệu hướng dẫn.

### 3. Quản lý rủi ro & Thu hẹp phạm vi
- **Kịch bản rủi ro:** Nếu thiếu dữ liệu lịch sử thực tế đủ chất lượng từ doanh nghiệp.
- **Giải pháp xử lý:** Chủ động chuyển sang sử dụng bộ dữ liệu mô phỏng / ẩn danh chuẩn hóa để chứng minh tính khả thi của quy trình (Pipeline Proof-of-Concept), không tuyên bố mô hình sẵn sàng đưa vào vận hành thực tế ngay lập tức.
- **Chỉ tiêu định lượng:** Ngưỡng đánh giá cụ thể sẽ do UTH và Mentor VNPT NET thống nhất sau khi chốt dữ liệu, không tự ý đặt ngưỡng trước khi đo đạc baseline.
