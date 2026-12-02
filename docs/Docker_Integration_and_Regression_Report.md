# BÁO CÁO KIỂM THỬ TÍCH HỢP DOCKER VÀ HỒI QUY HỆ THỐNG

**Dự án:** N3.4 – Incident Resolution Time Prediction
**Mã công việc:** SCRUM-48
**Bộ phận:** Team Test
**Ngày ghi nhận:** 02/12/2026
**Môi trường thực hiện:** Windows, VS Code Terminal, Docker Desktop, Docker Engine 29.10.1, Docker Compose 5.8.1
**Phạm vi:** Docker build/startup, giao diện API và Streamlit, tích hợp SQLite, duy trì dữ liệu sau restart và regression testing.

---

## 1. Mục tiêu kiểm thử

Báo cáo ghi nhận kết quả kiểm thử đóng gói và tích hợp hệ thống, tập trung vào các mục tiêu:

1. Build và khởi chạy hệ thống bằng Docker Compose trên máy Windows.
2. Xác nhận dịch vụ FastAPI và Streamlit được khởi chạy, có thể truy cập qua các cổng đã cấu hình.
3. Kiểm tra luồng tạo sự cố từ API, hiển thị trên Streamlit và cập nhật trạng thái.
4. Xác nhận dữ liệu SQLite được giữ lại sau khi khởi động lại container.
5. Chạy các kiểm thử hồi quy hiện có bằng `unittest`, `pytest` và `scripts/validate_environment.py`.

**Nguyên tắc ghi nhận:** Chỉ đánh dấu PASS đối với nội dung đã có kết quả chạy thực tế. Những bước chưa thực hiện hoặc chưa có ảnh/log xác nhận được ghi là PENDING/NOT VERIFIED, không suy diễn thành công từ cấu hình mã nguồn.

## 2. Tóm tắt kết quả

| Hạng mục | Kết quả hiện tại | Bằng chứng / nhận xét |
|---|---|---|
| Docker CLI | PASS | `docker --version` trả về Docker 29.10.1 |
| Docker Compose | PASS | `docker compose version` trả về v5.8.1 |
| Build và khởi chạy Compose | PASS – theo log người dùng cung cấp | Log Streamlit hiển thị Local URL `http://localhost:8501`; API health trả HTTP 200 |
| API container | PASS | `docker compose ps`: `n34-itsm-api` ở trạng thái `Up (healthy)`; port 8000 được publish |
| Web container | PASS | `docker compose ps`: `n34-itsm-web` ở trạng thái `Up`; port 8501 được publish |
| Swagger UI `:8000/docs` | PENDING | Chưa có ảnh/kết quả xác nhận trang Swagger mở thành công |
| Streamlit `:8501` | PASS – giao diện mở được | Ảnh giao diện được cung cấp; hiện đang chọn chế độ Demo |
| Chuyển Streamlit sang SQLite thật | PASS – người dùng xác nhận đã chọn | Người dùng xác nhận đã chuyển sang `Mô hình thật · Lưu SQLite`; cần ảnh giao diện ở chế độ này để lưu minh chứng trực quan |
| API tạo ticket → Streamlit hiển thị | PENDING | Chưa có kết quả POST thực tế và ảnh ticket trên hàng đợi SQLite |
| Streamlit cập nhật Resolved → API backlog | PENDING | Chưa có thao tác thực tế ở chế độ SQLite và kết quả GET backlog |
| SQLite persistence sau restart | PENDING | Chưa có đối chiếu ticket trước/sau `docker compose restart` |
| Python 3.10 trên Windows | PASS – đã cài theo xác nhận người dùng | Người dùng xác nhận đã cài Python 3.10; cần xác nhận bằng `py -3.10 --version` trong Terminal mới để ghi nhận phiên bản cụ thể |
| `validate_environment.py` trong lần chạy hiện tại | PENDING | Python 3.10 đã được cài theo xác nhận; chưa có log kết quả script và smoke test |
| Full unittest / pytest trong lần chạy hiện tại | PENDING | Chưa có log kết quả chạy lại sau khi cài Python 3.10 |

**Kết luận tạm thời:** Phần Docker build/startup đã có kết quả tốt: cả hai container đang chạy, API ở trạng thái healthy và Streamlit đã hiển thị giao diện. Người dùng đã xác nhận cài Python 3.10 và chuyển Streamlit sang chế độ `Mô hình thật · Lưu SQLite`. Tuy nhiên, chưa thể nghiệm thu toàn bộ task vì chưa có bằng chứng chạy POST ticket và đồng bộ hai chiều, kiểm tra persistence sau restart, cũng như log kết quả `validate_environment.py`, Unittest và Pytest.

## 3. Môi trường và cấu hình

### 3.1. Môi trường thực tế được ghi nhận

| Thành phần | Giá trị |
|---|---|
| Hệ điều hành | Windows |
| IDE/Terminal | VS Code Terminal |
| Docker Engine | 29.10.1 |
| Docker Compose | 5.8.1 |
| Python trên Windows | 3.13.5 (phiên bản đã được người dùng xác nhận trước đó) |
| Python 3.10 trên Windows | Đã cài theo xác nhận mới nhất của người dùng; chưa có output `py -3.10 --version` để xác minh launcher |
| Docker image base | `python:3.10-slim` (theo Dockerfile) |

### 3.2. Cấu hình Docker được rà soát trong source

**Dockerfile** sử dụng `python:3.10-slim`, cài `libgomp1`, cài thư viện từ `requirements.txt`, copy source, dashboard, model và dữ liệu; khai báo hai cổng 8000 và 8501.

**docker-compose.yml** khai báo hai service:

- `api`: container `n34-itsm-api`, publish `8000:8000`, chạy Uvicorn, healthcheck gọi `http://127.0.0.1:8000/health`.
- `web`: container `n34-itsm-web`, publish `8501:8501`, chạy Streamlit tại `0.0.0.0:8501` và phụ thuộc API ở trạng thái healthy.
- Cả hai service cùng mount `./data:/app/data` và cấu hình `N34_DB_PATH=/app/data/itsm_backlog.db`.

Cấu hình dùng chung bind mount là cơ sở để API và Streamlit truy cập cùng file SQLite trong môi trường Compose. Khả năng đồng bộ và persistence vẫn cần xác minh bằng thao tác runtime.

## 4. Kiểm thử Docker build và startup

### 4.1. Kiểm tra phiên bản Docker

Đã thực hiện trong VS Code Terminal:

```cmd
docker --version
docker compose version
```

Kết quả người dùng cung cấp:

```text
Docker version 29.10.1, build c48360f
Docker Compose version v5.8.1
```

**Đánh giá: PASS.** Windows nhận diện được Docker CLI và Docker Compose.

### 4.2. Build và khởi chạy

Người dùng đã chạy `docker compose up --build`. Log được cung cấp thể hiện:

- Streamlit hiển thị `Local URL: http://localhost:8501`.
- Streamlit hiển thị `Network URL: http://172.18.0.3:8501`.
- API nhận các yêu cầu `GET /health` và trả `200 OK`.

**Đánh giá: PASS – các dịch vụ đã khởi chạy theo log thực tế.**

### 4.3. Trạng thái container

Lệnh đã chạy:

```cmd
docker compose ps
```

Kết quả người dùng cung cấp:

| Container | Service | Trạng thái quan sát | Port |
|---|---|---|---|
| `n34-itsm-api` | api | `Up 2 minutes (healthy)` | `0.0.0.0:8000->8000/tcp`, `[::]:8000->8000/tcp` |
| `n34-itsm-web` | web | `Up About a minute` | `0.0.0.0:8501->8501/tcp`, `[::]:8501->8501/tcp` |

**Đánh giá: PASS.** API đã healthy; Web container đang chạy và port được publish.

### 4.4. Kiểm tra giao diện

- Streamlit: người dùng đã mở được giao diện tại cổng 8501 và cung cấp ảnh chụp màn hình.
- Swagger UI: chưa có ảnh hoặc kết quả xác nhận truy cập `http://localhost:8000/docs`.

**Đánh giá:** Streamlit PASS; Swagger PENDING.

## 5. Kiểm thử tích hợp API – Streamlit – SQLite

### 5.1. Kiểm tra chế độ dữ liệu trên Streamlit

Người dùng đã xác nhận sau đó đã chọn chế độ `Mô hình thật · Lưu SQLite` trên giao diện Streamlit. Đây là điều kiện cần để thực hiện kiểm thử tích hợp với cơ sở dữ liệu thật, thay vì chế độ Demo chỉ lưu dữ liệu trong session. Tuy nhiên, ảnh được cung cấp trước đó vẫn là ảnh ở chế độ Demo; chưa có ảnh mới thể hiện lựa chọn SQLite và nhãn `Hàng đợi sự cố — SQLite`.

**Trạng thái: PASS – đã chuyển chế độ theo xác nhận của người dùng; bằng chứng ảnh và kiểm thử dữ liệu thực tế vẫn PENDING.**

### 5.2. API tạo ticket và kiểm tra trên Streamlit

Endpoint trong hệ thống:

```text
POST /api/v1/incidents
GET  /api/v1/backlog
```

Payload kiểm thử đề xuất (nếu mã ticket đã tồn tại, thay bằng mã mới duy nhất):

```json
{
  "ticket_id": "INC-DOCKER-TEST-002",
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
  "is_off_hours_at_open": 0,
  "open_time": "2026-12-02 14:00:00",
  "status": "Open"
}
```

Kết quả mong đợi: POST trả HTTP 201; sau khi tải lại hàng đợi SQLite trên Streamlit, ticket `INC-DOCKER-TEST-002` xuất hiện. Nếu trả HTTP 409, mã ticket bị trùng và cần dùng mã khác.

**Trạng thái: PENDING – chế độ SQLite đã được chọn, nhưng chưa có kết quả POST và ảnh hàng đợi xác nhận ticket xuất hiện.**

### 5.3. Cập nhật trạng thái Resolved và kiểm tra backlog

Giao diện Streamlit có khu vực `Cập nhật trạng thái sự cố`. Trong chế độ SQLite, chọn ticket, chọn `Resolved — Đã giải quyết`, đánh dấu xác nhận và gửi cập nhật. Source frontend gọi `db_manager.update_incident_status(...)` để cập nhật dữ liệu SQLite; chế độ Demo chỉ thay đổi dữ liệu trong session.

API có endpoint đọc backlog:

```text
GET /api/v1/backlog
```

Ngoài ra, API source/test có route cập nhật trạng thái:

```text
PATCH /api/v1/incidents/{ticket_id}/status
```

Theo logic database, các trạng thái hoạt động là `Open` và `In Progress`; ticket `Resolved` được loại khỏi danh sách active backlog nhưng bản ghi vẫn được lưu trong database.

**Kết quả mong đợi:** sau khi cập nhật trên Streamlit, gọi `GET /api/v1/backlog` và xác nhận ticket đã Resolved không còn trong `items`/active backlog.

**Trạng thái: PENDING – người dùng đã xác nhận chọn SQLite, nhưng chưa có bằng chứng thao tác end-to-end và kết quả GET backlog đối chiếu.**

### 5.4. Kiểm tra SQLite persistence sau restart

Compose mount thư mục `./data` của máy host vào `/app/data` ở cả hai container; database được cấu hình tại `/app/data/itsm_backlog.db`.

Kịch bản cần thực hiện:

1. Tạo một ticket mới ở trạng thái `Open`, ví dụ `INC-DOCKER-PERSIST-002`.
2. Xác nhận ticket xuất hiện trong Streamlit SQLite và `GET /api/v1/backlog`.
3. Chạy `docker compose restart`.
4. Chờ API healthy và Web chạy lại.
5. Gọi lại `GET /api/v1/backlog` và xác nhận ticket vẫn còn.

Không sử dụng `docker compose down -v` trong bài kiểm thử này vì có thể xóa volume; không xóa thư mục `data` hoặc file `itsm_backlog.db`.

**Trạng thái: PENDING – cấu hình mount đã được xác nhận trong source, nhưng chưa có kết quả restart và đối chiếu dữ liệu thực tế.**

## 6. Kiểm thử hồi quy (Regression Testing)

### 6.1. Kiểm tra phiên bản Python

Đã kiểm tra và xác nhận Windows đang sử dụng Python 3.10.11.

Dockerfile sử dụng `python:3.10-slim`; `scripts/validate_environment.py` cũng yêu cầu Python 3.10 và các phiên bản thư viện cố định.
**Đánh giá: PASS về việc cài đặt theo xác nhận người dùng; PENDING xác minh runtime và chạy regression tests.**

### 6.2. Phiên bản thư viện chuẩn

Theo `requirements.txt` và `scripts/validate_environment.py`, các phiên bản chính cần kiểm tra:

| Thành phần | Phiên bản yêu cầu |
|---|---:|
| Python | 3.10.x |
| NumPy | 2.2.6 |
| pandas | 2.3.3 |
| scikit-learn | 1.7.2 |
| XGBoost | 3.2.0 |
| joblib | 1.6.0 |

Script validation không chỉ kiểm tra version mà còn load model `models/best_ttr_model.joblib`, chạy prediction trên `data/N34_Validation_Set.csv` và kiểm tra XAI explanation.

### 6.3. Trạng thái chạy các bộ test

Trong phiên hướng dẫn hiện tại, chưa có kết quả chạy mới của ba lệnh sau sau khi Docker đã khởi chạy:

```cmd
python scripts/validate_environment.py
python -m unittest discover -s tests -v
python -m pytest -v
```

Vì Python 3.10 chưa được cài trên Windows, các kiểm thử này được ghi nhận là **NOT RUN / BLOCKED**, không đánh dấu PASS.

**Thông tin lịch sử cần lưu ý:** một lần chạy trước đó trong môi trường Python/package không đúng chuẩn đã ghi nhận `unittest`: 133 tests, 16 errors; `pytest`: 11 lỗi ở giai đoạn collection; environment validation: exit code 1, trong đó model load được nhưng prediction/XAI thất bại với lỗi `SimpleImputer` thiếu thuộc tính `_fill_dtype`. Đây là kết quả của môi trường chạy không khớp, không phải kết quả regression mới sau lần khởi chạy Docker hiện tại. Cần chạy lại trong môi trường Python 3.10 chuẩn để xác nhận.

## 7. Các bước còn lại để hoàn tất nghiệm thu

| STT | Công việc | Tiêu chí PASS | Trạng thái |
|---:|---|---|---|
| 1 | Mở Swagger `http://localhost:8000/docs` | Trang Swagger hiển thị | PENDING |
| 2 | Chuyển Streamlit sang SQLite | Chọn `Mô hình thật · Lưu SQLite`; tiêu đề hàng đợi là `Hàng đợi sự cố — SQLite` | PENDING |
| 3 | Tạo ticket bằng POST | HTTP 201 và có ticket ID | PENDING |
| 4 | Kiểm tra ticket trên Streamlit | Ticket vừa tạo hiển thị trong hàng đợi SQLite | PENDING |
| 5 | Chuyển ticket sang Resolved | Streamlit xác nhận cập nhật thành công | PENDING |
| 6 | Kiểm tra API backlog | Ticket Resolved không còn trong active backlog | PENDING |
| 7 | Tạo ticket Open để thử persistence | Ticket xuất hiện trước restart | PENDING |
| 8 | Restart container | API healthy và Web hoạt động lại | PENDING |
| 9 | Đối chiếu dữ liệu sau restart | Ticket Open vẫn còn trong backlog | PENDING |
| 10 | Cài Python 3.10 và tạo `.venv310` | `py -3.10 --version` trả Python 3.10.x | BLOCKED |
| 11 | Chạy environment validation | Exit code 0; model, prediction, XAI đều true | NOT RUN |
| 12 | Chạy toàn bộ unittest | Không có error/failure | NOT RUN |
| 13 | Chạy pytest | Collection thành công và test đạt | NOT RUN |

## 8. Kết luận

Tại thời điểm lập báo cáo, kiểm thử Docker đã đạt các kết quả quan trọng: Docker CLI/Compose được nhận diện; log khởi chạy cho thấy Streamlit lắng nghe trên cổng 8501; API trả `GET /health` với HTTP 200; `docker compose ps` xác nhận API ở trạng thái `Up (healthy)` và Web ở trạng thái `Up`, lần lượt publish cổng 8000 và 8501. Giao diện Streamlit cũng đã mở được.

Tuy nhiên, ảnh Streamlit hiện tại đang ở chế độ Demo, do đó chưa chứng minh được tích hợp SQLite. Chưa có bằng chứng Swagger truy cập thành công, tạo ticket xuyên API–Web, cập nhật Resolved, kiểm tra backlog, hoặc duy trì dữ liệu sau restart. Regression testing trên Windows cũng đang bị chặn do máy mới có Python 3.13.5 và chưa có Python 3.10.

**Kết luận nghiệm thu: PARTIALLY PASS – PENDING / NEEDS RETEST.** Phần Docker build/startup đạt; toàn bộ task chưa đủ điều kiện đóng PASS cho đến khi hoàn tất các mục còn lại ở Mục 7 và bổ sung ảnh/log minh chứng.

---

## Lệnh kiểm thử sử dụng

### 1. Docker

```cmd
docker --version
docker compose version
docker compose up --build
docker compose ps
docker compose logs --tail=100 api
docker compose logs --tail=100 web
```

### 2. Health check và backlog (PowerShell)

```powershell
Invoke-RestMethod http://localhost:8000/health
$r = Invoke-RestMethod http://localhost:8000/api/v1/backlog
$r.items | Where-Object { $_.ticket_id -eq "INC-DOCKER-TEST-002" }
```

### 3. Restart và kiểm tra persistence

```cmd
docker compose restart
docker compose ps
```

Sau đó gọi lại health và backlog để đối chiếu ticket.

### 4. Python 3.10 và regression

Sau khi cài Python 3.10:

```cmd
py -3.10 -m venv .venv310
.venv310\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python scripts/validate_environment.py
python -m unittest discover -s tests -v
python -m pytest -v
```