# 📦 Hướng dẫn tạo SQLite Database `itsm_backlog.db`

> **Mục tiêu:** Tạo cơ sở dữ liệu SQLite chứa **30 ticket đang hoạt động** (15 `Open`, 15 `In Progress`) từ file nguồn `data/N34_Test_Set.csv`.

---

## 1️⃣ Chuẩn bị môi trường

- Đảm bảo **Python ≥ 3.10** và các thư viện trong `requirements.txt` đã được cài đặt (đặc biệt `pandas`).
- Mở **PowerShell** và di chuyển đến thư mục dự án:

```powershell
cd "d:/N3.4 Dự báo thời gian hoàn thành xử lý sự cố/N3.4-Incident_Resolution_Time_Prediction"
```

## 2️⃣ Kiểm tra script `src/db_setup.py`

Script này chịu trách nhiệm:
- Tạo schema SQLite (`incidents` table).
- Đọc `data/N34_Test_Set.csv`.
- Lọc chỉ các ticket có `status` là **Open** hoặc **In Progress**.
- Gán **Open** cho 15 ticket đầu và **In Progress** cho 15 ticket tiếp theo (nếu DB chưa tồn tại).
- Nếu DB đã có, các ticket trùng `ticket_id` sẽ bị bỏ qua (`ON CONFLICT DO NOTHING`).

Bạn có thể xem nội dung script tại:

```text
src/db_setup.py
```

## 3️⃣ Tạo (hoặc làm mới) database

### 3.1 Tạo schema mà không nạp dữ liệu
Nếu muốn **chỉ tạo bảng** mà không chèn dữ liệu (để khởi tạo lại DB sạch):

```powershell
python src/db_setup.py --init-only
```

Kết quả:
```
Database ready: <project_root>/data/itsm_backlog.db
```

### 3.2 Tạo và nạp dữ liệu
Để **tạo DB và nạp 30 ticket hoạt động** ngay lập tức:

```powershell
python src/db_setup.py
```

Kết quả mẫu (khi DB chưa tồn tại):
```
Database ready: <project_root>/data/itsm_backlog.db
Read=147, inserted=30, skipped=117 (inactive=117, invalid=0, duplicates=0, unknown_status=0).
```

> **Lưu ý:** Nếu DB đã tồn tại, script sẽ báo `duplicates=30` và không chèn lại (đảm bảo idempotent).

## 4️⃣ Kiểm tra nội dung DB

Sử dụng Python để xác nhận số lượng và trạng thái:

```python
import sqlite3, pathlib
db_path = pathlib.Path(r'd:/N3.4 Dự báo thời gian hoàn thành xử lý sự cố/N3.4-Incident_Resolution_Time_Prediction/data/itsm_backlog.db')
with sqlite3.connect(db_path) as conn:
    cur = conn.cursor()
    cur.execute('SELECT COUNT(*), SUM(status="Open"), SUM(status="In Progress") FROM incidents')
    print(cur.fetchone())  # (30, 15, 15)
```

Kết quả `(30, 15, 15)` chứng minh **30 ticket** (15 Open, 15 In Progress) đã được lưu.

## 5️⃣ Ghi chú quan trọng

- **Không** thay đổi cột `resolved_at` hay bất kỳ trường thời gian nào; script chỉ dựa trên cột `status` trong CSV.
- Các ticket đã có `status = Resolved` sẽ **không** được nạp (`inactive`).
- Nếu muốn **làm sạch hoàn toàn** và tạo lại DB, xóa file hiện có:

```powershell
rm data/itsm_backlog.db
python src/db_setup.py
```

- Đường dẫn trong script được tính dựa trên **repository root**, vì vậy bạn không cần chỉ định `--db` hoặc `--csv` trừ khi muốn dùng file ở vị trí khác.

---

> **Đối tượng người dùng:** Nam (TASK‑2) và Long (bàn giao). 
