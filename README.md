# 🚀 N3.4: Dự báo thời gian hoàn thành xử lý sự cố (Time-to-Resolution - ITSM)

> Đồ án Học kỳ Doanh nghiệp phối hợp giữa **Trường Đại học Giao thông vận tải TP.HCM (UTH)** và **VNPT NET**.

---

## 📖 Giới thiệu dự án

Trong vận hành hạ tầng viễn thông cấp độ doanh nghiệp tại **VNPT NET**, việc dự báo chính xác thời gian xử lý sự cố (Time-to-Resolution - TTR) đóng vai trò then chốt giúp tối ưu hóa vận hành mạng và hỗ trợ điều phối nguồn lực hiệu quả.

Đồ án này xây dựng một hệ thống tích hợp **Khoa học Dữ liệu & Trí tuệ Nhân tạo (Machine Learning)** kết hợp với trực quan hóa báo cáo trên **Power BI**, nhằm cung cấp công cụ hỗ trợ ra quyết định cho các điều phối viên mà không làm thay thế quyết định nghiệp vụ con người.

---

## ⚡ Hướng dẫn Cài đặt & Khởi chạy nhanh (Quick Start)

> 💡 **Lưu ý:** Để khởi chạy và sử dụng ứng dụng web, bạn **chỉ cần cài đặt 2 bước này là được** (không cần chạy lại các pipeline xử lý dữ liệu phức tạp phía dưới):

### 1. Cài môi trường — máy cần có Python 3.10
```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Tạo database và mở web
```powershell
.\.venv\Scripts\python.exe src/db_setup.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```
> Mở trình duyệt và truy cập vào địa chỉ hiển thị trên terminal (mặc định: `http://localhost:8501`).

---

## 👥 Cấu trúc nhân sự & Phân công

Nhóm thực hiện gồm **8 thành viên**, được phân chia theo mô hình chuyên môn hóa:

- **Nhóm trưởng (PM / Lead Data Architect):** Nguyễn Phạm Hùng
- **💻 Team Dev (4 thành viên):** Phụ trách Data Engineering, Feature Engineering và Xây dựng mô hình (Baseline, Random Forest, XGBoost).
- **🧪 Team Test (3 thành viên):** Phụ trách kiểm thử mô hình (MAE, RMSE), rà soát chất lượng dữ liệu sự cố ITSM và kiểm tra giao diện Power BI Dashboard.

---

## 🛠️ Công nghệ & Công cụ sử dụng

- **Ngôn ngữ lập trình:** Python (>= 3.10)
- **Môi trường phát triển:** Jupyter Notebook / JupyterLab, VS Code
- **Thư viện xử lý dữ liệu & Machine Learning:** Pandas, NumPy, Scikit-learn, XGBoost, Matplotlib, Seaborn
- **Trực quan hóa & Báo cáo:** Power BI Desktop
- **Quản lý dự án & Version Control:** Git, GitHub, Atlassian Jira

---

## 📂 Hướng dẫn Cấu trúc Thư mục & Mục lục File Repository

```text
N3.4-Incident_Resolution_Time_Prediction/
├── data/                  # Dữ liệu dự án
│   ├── synthetic_itsm_n34_data.csv        # Dữ liệu sự cố thô gốc ban đầu (981 dòng, 30 cột)
│   ├── N34_Train_Set.csv                  # ⭐ TẬP CHUẨN: Train set 70% theo dòng thời gian (687 dòng)
│   ├── N34_Validation_Set.csv             # ⭐ TẬP CHUẨN: Validation set 15% (147 dòng)
│   ├── N34_Test_Set.csv                   # ⭐ TẬP CHUẨN: Test set 15% (147 dòng)
│   ├── N34_Time_Feature_Dataset.csv       # Dữ liệu sau trích xuất đặc trưng thời gian
│   ├── N34_Training_Feature_Dataset.csv   # Dữ liệu train 15 đặc trưng (split cũ 80/20)
│   ├── N34_feature_selection_metadata.json# Metadata 15 đặc trưng tối ưu tại thời điểm mở ticket
│   └── N34_feature_importance.csv         # Xếp hạng độ quan trọng đặc trưng bằng Random Forest
│
├── notebooks/             # Các Jupyter Notebook nghiên cứu & thực nghiệm
│   ├── SCRUM-20_priority_severity_analysis_N34.ipynb  # Phân tích mức độ ưu tiên Priority (P1-P4)
│   ├── SCRUM-21-Region_Analysis.ipynb                 # Phân tích sự cố theo 3 miền Bắc - Trung - Nam
│   ├── SCRUM-23_Correlation.ipynb                     # Phân tích tương quan giữa các đặc trưng
│   ├── SCRUM-19 Data Quality Report.ipynb             # Kiểm thử chất lượng dữ liệu (Missing, Outlier IQR)
│   ├── SCRUM-140_Data_Quality_Train_Val_Test.ipynb    # Kiểm thử chất lượng trên 3 tập Train/Val/Test
│   ├── N34_Baseline_Model_v1.ipynb                    # Huấn luyện mô hình cơ sở Baseline v1
│   └── SCRUM-141_Model_Evaluation_Report.ipynb        # Đánh giá chi tiết Baseline Model & chỉ số sai số
│
├── src/                   # Toàn bộ mã nguồn Python tái sử dụng (.py)
│   ├── N34_time_feature_engineering.py    # Chuẩn hóa đặc trưng thời gian (hour, weekday, ca trực)
│   ├── N34_feature_selection.py           # Lọc đặc trưng chống rò rỉ dữ liệu (Anti-leakage)
│   ├── N34_feature_importance.py          # Tính toán độ quan trọng của đặc trưng
│   ├── N34_SCRUM31_split_data.py          # Phân chia dữ liệu Chronological Split (70/15/15)
│   ├── N34_feature_encoding.py            # Pipeline mã hóa One-Hot / Ordinal
│   ├── N34_data_quality_check.py          # Script kiểm thử tự động chất lượng dữ liệu
│   └── prediction_service.py              # Dự báo TTR và xếp hạng backlog
│
├── models/                # Lưu trữ file mô hình đã huấn luyện (.joblib)
│   ├── N34_Baseline_Dummy_Regressor_v1.joblib
│   ├── N34_Baseline_Linear_Regression_v1.joblib
│   └── N34_Baseline_Mean_Predictor_v1.joblib
│
├── reports/               # Báo cáo kỹ thuật, tài liệu đối soát và biểu đồ xuất bản
│   ├── Correlation_Heatmap.png            # Ma trận nhiệt tương quan đặc trưng
│   ├── eda_dashboard.png                  # Dashboard phân tích khám phá dữ liệu (EDA)
│   ├── average_ttr_by_priority.png        # Biểu đồ thời gian xử lý trung bình theo Priority
│   ├── priority_distribution.png          # Biểu đồ phân phối số lượng sự cố theo Priority
│   ├── N34_SCRUM31_split_report.txt       # Báo cáo đối soát chia dữ liệu chuỗi thời gian
│   └── Resolution_Time_Analysis.docx      # Báo cáo phân tích thời gian xử lý sự cố
│
├── docs/                  # Tài liệu quản lý đồ án & nghiệp vụ
│   ├── Bang Phan Cong Vai Tro - Du An N3.4.pdf
│   ├── Danh Sach Nhom - Du An N3.4.pdf
│   ├── Ke_hoach_du_an_N3_4_Sprint.docx
│   ├── N34_Data_Dictionary.xlsx           # Từ điển dữ liệu chi tiết
│   └── N34_MoTa_Dataset.docx
│
└── requirements.txt       # Danh sách thư viện phụ thuộc
```

---

## ⚡ Hướng dẫn Chạy các Pipeline Xử lý Dữ liệu

### 1. Chuẩn hóa dữ liệu thời gian

```bash
python src/N34_time_feature_engineering.py
```

### 2. Lựa chọn đặc trưng an toàn (Anti-Leakage)

```bash
python src/N34_feature_selection.py
python src/N34_feature_importance.py
```

### 3. Phân chia tập dữ liệu Chronological 70/15/15

```bash
python src/N34_SCRUM31_split_data.py data/N34_Time_Feature_Dataset.csv data/N34_feature_selection_metadata.json data/model_splits/
```

### 4. Log-target XGBoost và khoảng dự báo động

Artifact mặc định hiện là `models/best_ttr_model.joblib`, kế thừa model XGBoost v1 nhưng train mục tiêu bằng `log1p(TTR)` và inverse bằng `expm1` khi trả giờ. Bản v1 được giữ tại `models/best_ttr_model_v1.joblib` để rollback.

Candidate cải thiện frozen Test: MAE `7.1494 giờ`, RMSE `13.6349 giờ`, R² `0.2322`; P1 MAE `17.7573 giờ`. Khoảng dự báo lấy 90% residual quantile theo `(Priority, Incident Type)` với fallback Priority → Incident Type → toàn bộ Validation.

Tái huấn luyện chỉ trên Train và chọn hyperparameter trên Validation:

```powershell
python scripts/train_log_target_xgb.py
python scripts/evaluate_log_target_xgb_test.py
```

Không chạy script Test để điều chỉnh tuning sau khi đã xem kết quả.

### 5. Kiểm tra môi trường và smoke-test model/XAI

Trước khi chạy dashboard hoặc package artifact, xác nhận phiên bản Python/library và khả năng load/dự báo/giải thích:

```powershell
python scripts/validate_environment.py
```

Script hiện yêu cầu môi trường đã xác thực: Python 3.10, scikit-learn 1.7.2, XGBoost 3.2.0, NumPy 2.2.6, pandas 2.3.3 và joblib 1.6.0. Nếu nâng scikit-learn/XGBoost, phải xuất lại artifact, chạy full test suite và sửa lại `validate_environment.py` sau cùng.

### 6. Dự báo TTR và xếp hạng backlog (TASK-3)

`src/prediction_service.py` cung cấp `predict_incident_ttr()`, `create_incident_and_rank()` và `rank_in_backlog()`. Module dùng `models/best_ttr_model.joblib` để dự báo từ đủ 15 đặc trưng thô, lưu ticket mới qua `db_manager.py` và trả backlog đã xếp hạng. Priority có trọng số cơ sở P1=4, P2=3, P3=2, P4=1; mức ảnh hưởng khách hàng được chuẩn hóa theo backlog. Công thức hiện coi TTR dài hơn là rủi ro/chiếm dụng lâu hơn và chỉ cộng thành phần TTR khi mọi ticket đang hoạt động đã có dự báo. Nếu còn ticket thiếu dự báo, cả backlog được xếp tạm theo Priority và ảnh hưởng khách hàng để tránh so sánh lệch thành phần. Đây là heuristic ban đầu, cần được nghiệp vụ ITSM xác nhận.

---

## 📜 Quy định Làm việc & Đóng góp Code (Team Guidelines)

Để giữ repository luôn gọn gàng và không gây xung đột Git giữa 8 thành viên:

1. **Cam kết nhánh & Mã task Jira:**
   - Mỗi commit phải có mã task Jira tương ứng ở đầu message: `SCRUM-XX: <Nội dung công việc>`.
2. **Quản lý Notebook sạch sẽ:**
   - Không commit các file nháp tạm thời (như `test.ipynb`, `copy.ipynb`).
   - Mỗi task chỉ đẩy **1 notebook hoàn chỉnh** vào thư mục `notebooks/`.
   - Xóa outputs lỗi hoặc outputs nặng trước khi commit nếu không cần thiết.
3. **Tuyệt đối không dùng đường dẫn tuyệt đối (Absolute Path):**
   - Không viết cứng `D:/...` hoặc `C:/Users/...` trong code.
   - Luôn sử dụng thư viện `pathlib.Path` với đường dẫn tương đối để đảm bảo code chạy được trên máy của tất cả thành viên.
4. **Vị trí lưu trữ file đúng quy định:**
   - Code logic xử lý $\rightarrow$ `src/`.
   - File thử nghiệm $\rightarrow$ `notebooks/`.
   - File kết quả báo cáo, đồ thị ảnh $\rightarrow$ `reports/`.


## TASK-4 — Giao diện và hàng đợi SQLite

### 1. Tải dự án

Tải từ [GitHub](https://github.com/Hung07042005/N3.4-Incident_Resolution_Time_Prediction):
chọn nhánh có giao diện đã bàn giao → **Code → Download ZIP** → giải nén, mở thư mục bằng VS Code.
Chọn **Terminal → New Terminal** tại thư mục chứa `app.py` và `requirements.txt`.
Nếu chưa có `app.py`, kiểm tra lại nhánh với nhóm; code chưa push sẽ chưa tải được.

### 2. Cài đặt & Khởi chạy (Chỉ cần 2 bước)

> 💡 **Lưu ý:** Chỉ cần thực hiện 2 bước dưới đây là có thể chạy web, không cần chạy lại các pipeline tiền xử lý dữ liệu.

#### Bước 1: Cài môi trường — máy cần có Python 3.10
```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

#### Bước 2: Tạo database và mở web
```powershell
.\.venv\Scripts\python.exe src/db_setup.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Mở **Local URL** trong Terminal (thường là http://localhost:8501).
Giữ Terminal đang chạy; nhấn **Ctrl+C** để dừng. Những lần sau chỉ cần chạy lại lệnh mở web `.\.venv\Scripts\python.exe -m streamlit run app.py`.
*Lưu ý khi tạo DB:* `inserted=0, duplicates=30` nghĩa là dữ liệu DB đã được nạp trước đó, hệ thống vẫn hoạt động bình thường.

### 4. Sử dụng

- **Demo · Chỉ lưu trong phiên:** thử giao diện bằng TTR minh họa, không ghi SQLite.
- **Mô hình thật · Lưu SQLite:** dùng model thật và lưu sự cố vào database.
- Điền đủ 15 trường → bấm **Dự báo** → xem TTR, khoảng dự báo, Priority, vị trí và dòng **Mới** tô vàng.
- Phần **Vì sao có dự báo này?** hiển thị giải thích cho ticket hiện tại; thiếu XAI vẫn giữ kết quả TTR.

**Lỗi thường gặp:** chưa chọn Loại dịch vụ thì chọn lại dropdown; thiếu `status` thì lấy đúng CSV bàn giao;
không tải được model thì kiểm tra Python 3.10 và cài đủ thư viện ở bước 2.

**Kiểm thử (dành cho Dev):**

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Chi tiết API: [bàn giao của Long](docs/TASK4_Prediction_XAI_Integration.md).
Kết quả đo: [máy chủ](reports/task4_day3_benchmark.json), [trình duyệt](reports/task4_day3_browser.json).
