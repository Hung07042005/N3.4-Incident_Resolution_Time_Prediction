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

`src/prediction_service.py` dùng `models/best_ttr_model.joblib` để dự báo từ đủ 15 đặc trưng thô. Theo cập nhật TASK-1, các hàm `rank_backlog()`, `get_ranked_backlog()` và `rank_in_backlog()` đều xếp TTR giảm dần; nếu bằng nhau thì xét Priority P1–P4, thời điểm mở và mã sự cố. Ticket thiếu TTR đứng cuối. `create_incident_and_rank()` dự báo, lưu ticket mới rồi trả vị trí theo cùng quy tắc này.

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

## Frontend UX — nhánh feature/TASK-1-ui-ux

- Form có hướng dẫn, đơn vị km/khách hàng/sự cố, độ phức tạp 1–5, các số không âm và help cho checkbox. Giới hạn số nguyên 2^53−1 là giới hạn kỹ thuật giao diện, không phải ngưỡng nghiệp vụ.
- Tìm mã ticket không phân biệt hoa/thường, hỗ trợ một phần ID; số thứ tự luôn là vị trí toàn hàng đợi.
- KPI chính và bảng ưu tiên khoảng TTR. Không có lower_hours/upper_hours thì hiện chưa có khoảng, không tự dựng từ TTR đơn lẻ.
- Cập nhật trạng thái trong Demo chỉ sửa bộ nhớ phiên. Chọn mã → chọn trạng thái → xác nhận → Cập nhật; Resolved được loại khỏi Active Backlog ngay.
- SQLite thật: giao diện gọi update_incident_status sau khi người dùng xác nhận; Resolved vẫn nằm trong DB nhưng không còn trong Active Backlog.
- Cập nhật hàng loạt: chọn nhiều mã sự cố để gán một đội hoặc chuyển các ticket `Open` sang `In Progress`. Demo chỉ cập nhật session; SQLite cập nhật trong một transaction và báo lỗi nếu bất kỳ ticket nào không hợp lệ.
- Danh sách đội dùng thống nhất: Đội Mạng lõi, Đội Truyền dẫn, Đội Truy nhập, Đội Phần mềm, Đội Hiện trường. Bảng hàng đợi có cột Đội xử lý; có thể lọc theo đội và tải đội xử lý trong CSV/Excel. Ticket chưa được phân công hiển thị “Chưa phân công”.

Contract TASK-1 đã triển khai và kiểm tra tích hợp:

- `predict_missing_backlog(db_path=None,csv_path=None)`: sau warm-up, trước đọc backlog, chỉ chế độ thật. UI gọi một lần mỗi DB/phiên; nút Tải lại cho phép thử lại. API dự báo các ticket còn thiếu, không ghi đè TTR có sẵn; lỗi từng ticket được báo riêng.
- `rank_backlog(incidents)`: TTR giảm dần; hòa xét Priority → open_time → ticket_id; thiếu TTR cuối. UI hiện gọi trực tiếp API này. Stub chỉ phục vụ phát triển song song, không được dùng để nghiệm thu Backend.
- `get_ranked_backlog(db_path=None)`: đọc bảng đã xếp hạng; UI giữ đúng thứ tự trả về và rank toàn cục khi tìm kiếm.
- `update_incident_status(ticket_id,new_status,db_path=None)`: True thành công, False không tìm thấy, ValueError trạng thái sai. Khi SQLite chuyển ticket đang hoạt động sang Resolved, dùng `resolved_at` từ nguồn nếu có; nếu không, ghi thời điểm xác nhận đóng và tự tính `actual_ttr_hours`. Ticket lịch sử đã Resolved nhưng thiếu thời điểm đóng không bị tự điền dữ liệu giả. Demo chỉ sửa session; Resolved biến mất khỏi Active Backlog, SQLite vẫn lưu lịch sử.
- `interval_from_ttr(ttr_hours)`: chỉ dùng khoảng do adapter cung cấp, giữ predicted_ttr_hours cho ranking. Ticket cũ và mới dùng cùng bán kính sai số Validation đã cache. Không suy ra khoảng bằng % tùy ý và không hiệu chỉnh trên Test.

Các điểm nối nằm ở `dashboard/backend_contract.py`, đã tích hợp API TASK-1 mới của Long. XAI, chống trùng submission và 15 đặc trưng được giữ nguyên. Ứng dụng đọc thứ hạng bằng `get_ranked_backlog()` và lưu mỗi submission một lần qua `db_manager.py`.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_frontend_ux.py -v
```


### Nghiệm thu đầy đủ TASK-1

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_task1_acceptance.py -v
```

Kiểm tra bằng model thật, DB tạm: khởi tạo 30 ticket → tự dự báo 30/30 → có 30 khoảng TTR → xếp TTR giảm dần → tìm ID giữ rank → đổi một ticket sang Resolved → Active Backlog còn 29, SQLite vẫn có 30 bản ghi. Rerun không dự báo đè hoặc thêm ticket. Model, CSV và DB chính không bị thay đổi bởi các kiểm thử.

---

##  REST API (FastAPI) & Đóng gói Docker 

### 1. Chạy REST API trực tiếp (Local)

Đảm bảo đã cài đặt môi trường Python 3.10 và khởi tạo database (`python src/db_setup.py`), sau đó chạy:

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload
```

- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`

### 2. Danh sách Endpoints chính

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `GET` | `/health` | Kiểm tra trạng thái API, model đã load và kết nối SQLite (`200` / `503`). |
| `GET` | `/api/v1/schema` | Trả về schema đặc trưng và danh mục hợp lệ trích xuất từ model artifact đang chạy. |
| `POST` | `/api/v1/predict` | Nhận đủ 15 đặc trưng → trả về `ttr_hours`, `category`, `lower_hours`, `upper_hours` và `explanation` (TreeSHAP). |
| `POST` | `/api/v1/incidents` | Dự báo TTR, lưu sự cố mới vào SQLite (`itsm_backlog.db`) và trả về vị trí `rank` trong backlog (`201`). |
| `GET` | `/api/v1/backlog` | Danh sách sự cố đang hoạt động sắp xếp TTR giảm dần (hỗ trợ lọc `priority`, `region`, `status`, giữ nguyên `rank` toàn cục). |
| `PATCH` | `/api/v1/incidents/{ticket_id}/status` | Cập nhật trạng thái (`Open` / `In Progress` / `Resolved`), trả `404` nếu không tồn tại. |

### 3. Ví dụ gọi nhanh với `curl`

```bash
# Kiểm tra health
curl http://localhost:8000/health

# Dự báo TTR + TreeSHAP (không ghi DB)
curl -X POST http://localhost:8000/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{
    "incident_type": "Mạng lõi",
    "priority": "P2",
    "region": "Bắc",
    "network_layer": "Lõi",
    "service_type": "MPLS/VPN",
    "incident_source": "Giám sát NMS",
    "impact_scope": "Cục bộ",
    "affected_customers_est_at_open": 120,
    "complexity_est_at_open": 3,
    "weather_at_open": "Bình thường",
    "site_access_at_open": "Dễ",
    "distance_to_site_km_est_at_open": 12.5,
    "team_backlog_at_open": 4,
    "vendor_support_expected_at_open": 0,
    "is_off_hours_at_open": 0
  }'
```

### 4. Chạy đồng thời API & Streamlit Web bằng Docker Compose

Yêu cầu máy đã cài Docker Desktop / Docker Engine hỗ trợ `docker compose`:

```powershell
docker compose up --build
```

- **FastAPI REST API & Swagger UI:** `http://localhost:8000/docs`
- **Streamlit Dashboard:** `http://localhost:8501`
- Thư mục `./data` trên máy host được mount chung vào `/app/data` cho cả hai container (`api` và `web`) để đồng bộ dữ liệu trên `data/itsm_backlog.db` (tự động bật SQLite WAL mode khi API khởi động).

### 5. Kiểm thử tự động REST API

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_api.py -v
```
