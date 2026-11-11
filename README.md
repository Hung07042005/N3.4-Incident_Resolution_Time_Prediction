# 🚀 N3.4: Dự báo thời gian hoàn thành xử lý sự cố (Time-to-Resolution - ITSM)

> Đồ án Học kỳ Doanh nghiệp phối hợp giữa **Trường Đại học Giao thông vận tải TP.HCM (UTH)** và **VNPT NET**.

---

## 📖 Giới thiệu dự án

Trong vận hành hạ tầng viễn thông cấp độ doanh nghiệp tại **VNPT NET**, việc dự báo chính xác thời gian xử lý sự cố (Time-to-Resolution - TTR) đóng vai trò then chốt giúp tối ưu hóa vận hành mạng và hỗ trợ điều phối nguồn lực hiệu quả[cite: 1].

Đồ án này xây dựng một hệ thống tích hợp **Khoa học Dữ liệu & Trí tuệ Nhân tạo (Machine Learning)** kết hợp với trực quan hóa báo cáo trên **Power BI**, nhằm cung cấp công cụ hỗ trợ ra quyết định cho các điều phối viên mà không làm thay thế quyết định nghiệp vụ con người[cite: 1].

---

## 👥 Cấu trúc nhân sự & Phân công

Nhóm thực hiện gồm **8 thành viên**, được phân chia theo mô hình chuyên môn hóa:

- **Nhóm trưởng (PM / Lead Data Architect):** Nguyễn Phạm Hùng
- **💻 Team Dev (4 thành viên):** Phụ trách Data Engineering, Feature Engineering và Xây dựng mô hình (Baseline, Random Forest, XGBoost).
- **🧪 Team Test (3 thành viên):** Phụ trách kiểm thử mô hình (MAE, RMSE), rà soát dữ liệu sự cố ITSM và kiểm tra giao diện Power BI Dashboard.

---

## 🛠️ Công nghệ & Công cụ sử dụng

- **Ngôn ngữ lập trình:** Python
- **Môi trường phát triển:** Jupyter Notebook / JupyterLab
- **Thư viện xử lý dữ liệu & Machine Learning:** Pandas, NumPy, Scikit-learn, XGBoost, Random Forest
- **Trực quan hóa & Báo cáo:** Power BI Desktop
- **Quản lý dự án & Version Control:** Git, GitHub, Atlassian Jira

---

## 📂 Cấu trúc Thư mục Repository

```text
├── data/                  # Thứa chứa dữ liệu mẫu và dữ liệu sạch (synthetic_itsm_n34_data.csv)
├── notebooks/             # Các Jupyter Notebook thử nghiệm, tiền xử lý và huấn luyện mô hình
├── models/                # Lưu trữ các file mô hình đã huấn luyện (.pkl, .json)
├── dashboard/             # File thiết kế Power BI (.pbix) và tài nguyên trực quan
├── docs/                  # Tài liệu kỹ thuật, báo cáo tuần và biên bản họp nhóm
├── src/                   # Mã nguồn xử lý dữ liệu và feature engineering
└── README.md              # Tài liệu giới thiệu dự án
```

## Chuẩn hóa dữ liệu thời gian

Chạy lệnh sau để tạo dataset đặc trưng thời gian từ dữ liệu sự cố:

```bash
python src/N34_time_feature_engineering.py
```

Kết quả mặc định được ghi vào `data/N34_Time_Feature_Dataset.csv`.

## Feature Selection

```bash
python src/N34_feature_selection.py
python src/N34_feature_importance.py
```

Training Dataset được ghi vào `data/N34_Training_Feature_Dataset.csv`.
