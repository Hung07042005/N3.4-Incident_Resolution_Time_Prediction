# BÁO CÁO KIỂM THỬ TÍCH HỢP DOCKER VÀ HỒI QUY HỆ THỐNG

**Dự án:** N3.4 – Incident Resolution Time Prediction
**Mã công việc:** SCRUM-59 – Docker E2E và Regression Testing
**Bộ phận:** Team Test
**Ngày cập nhật:** 10/12/2026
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

**Nguyên tắc ghi nhận:** Các kết quả có log/đầu ra được ghi nhận theo bằng chứng người dùng cung cấp trong phiên kiểm thử. Các thao tác E2E cuối cùng do người dùng xác nhận đã hoàn thành được đánh dấu PASS theo xác nhận người dùng; báo cáo không giả định có log hoặc ảnh chụp chưa được cung cấp.

## 2. Tóm tắt kết quả

| Hạng mục | Kết quả | Bằng chứng / nhận xét |
|---|---|---|
| Docker CLI | PASS | Phiên bản đã xác nhận: Docker Engine 29.10.1 |
| Docker Compose | PASS | Phiên bản đã xác nhận: Docker Compose 5.8.1 |
| Docker build | PASS | `docker compose up --build` build thành công image API và Web |
| API container | PASS | `n34-itsm-api` ở trạng thái `Running`; health check báo `Healthy`; `GET /health` trả HTTP 200 OK |
| Web container | PASS | `n34-itsm-web` ở trạng thái `Running` |
| Swagger UI `:8000/docs` | PASS – theo xác nhận người dùng | Người dùng xác nhận đã mở được Swagger UI trên trình duyệt |
| Streamlit `:8501` | PASS – theo xác nhận người dùng | Người dùng xác nhận đã mở được Streamlit trên trình duyệt |
| Chuyển Streamlit sang SQLite thật | PASS – theo xác nhận người dùng | Đã chọn `Mô hình thật · Lưu SQLite` |
| API tạo ticket → Streamlit hiển thị | PASS – có ảnh minh chứng | Ảnh Swagger cho thấy endpoint POST; ảnh Streamlit ghi nhận ticket `INC-SCRUM59-001` xuất hiện trong danh sách |
| Streamlit cập nhật Resolved → API backlog | PASS – có ảnh + JSON | Ảnh cho thấy `INC-SCRUM59-001` được chọn và cập nhật `Đã giải quyết`; JSON backlog sau đó không còn ticket `001` |
| SQLite persistence sau restart | PASS – có ảnh + JSON | Ảnh JSON sau restart cho thấy `INC-SCRUM59-002` vẫn ở trạng thái `Open`; JSON backlog ghi nhận ticket `002` xuất hiện |
| Python runtime | PASS | Python 3.10.11 trong môi trường ảo `(.venv310)` |
| Environment validation | PASS | `mismatches: []`; `model_loaded`, `prediction_ok`, `xai_ok` đều `true` |
| Unittest | PASS | `Ran 181 tests in 11.359s` – `OK` |
| Pytest | PASS | `210 passed, 1 warning, 166 subtests passed in 28.69s` |

**Kết luận:** Các hạng mục Docker E2E và regression được người dùng xác nhận đã hoàn tất. Những kết quả có đầu ra cụ thể được ghi kèm trong các mục bên dưới; các thao tác E2E được đánh dấu rõ là xác nhận của người dùng do không có log/ảnh chi tiết trong cuộc trò chuyện.

## 3. Môi trường và cấu hình

### 3.1. Môi trường thực tế được ghi nhận

| Thành phần | Giá trị |
|---|---|
| Hệ điều hành | Windows |
| IDE/Terminal | VS Code Terminal |
| Docker Engine | 29.10.1 |
| Docker Compose | 5.8.1 |
| Python trên Windows | Có thể cài song song Python 3.13.5; không dùng cho lần regression này |
| Python dùng cho regression | 3.10.11, chạy trong môi trường ảo `(.venv310)` |
| Docker image base | `python:3.10-slim` (theo Dockerfile) |

### 3.2. Cấu hình Docker được rà soát trong source

**Dockerfile** sử dụng `python:3.10-slim`, cài `libgomp1`, cài thư viện từ `requirements.txt`, copy source, dashboard, model và dữ liệu; khai báo hai cổng 8000 và 8501.

**docker-compose.yml** khai báo hai service:

- `api`: container `n34-itsm-api`, publish `8000:8000`, chạy Uvicorn, healthcheck gọi `http://127.0.0.1:8000/health`.
- `web`: container `n34-itsm-web`, publish `8501:8501`, chạy Streamlit tại `0.0.0.0:8501` và phụ thuộc API ở trạng thái healthy.
- Cả hai service cùng mount `./data:/app/data` và cấu hình `N34_DB_PATH=/app/data/itsm_backlog.db`.

Cấu hình dùng chung bind mount là cơ sở để API và Streamlit truy cập cùng file SQLite trong môi trường Compose. Người dùng xác nhận đã thực hiện các thao tác runtime kiểm tra đồng bộ và persistence; chi tiết mã ticket và log đối chiếu không được cung cấp trong cuộc trò chuyện.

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

- Swagger UI: người dùng xác nhận đã mở được `http://localhost:8000/docs`.
- Streamlit: người dùng xác nhận đã mở được `http://localhost:8501`.

**Đánh giá: PASS theo xác nhận người dùng.** Không đính kèm ảnh chụp trong phiên cập nhật báo cáo này.

## 5. Kiểm thử tích hợp API – Streamlit – SQLite

### 5.1. Kiểm tra chế độ dữ liệu trên Streamlit

Người dùng xác nhận đã chuyển giao diện Streamlit sang chế độ `Mô hình thật · Lưu SQLite`. Đây là chế độ sử dụng dữ liệu lưu trong SQLite thay vì dữ liệu Demo trong session.

**Trạng thái: PASS theo xác nhận người dùng.**

### 5.2. API tạo ticket và kiểm tra trên Streamlit

Endpoint trong hệ thống:

```text
POST /api/v1/incidents
GET  /api/v1/backlog
```

Payload kiểm thử đề xuất (nếu mã ticket đã tồn tại, thay bằng mã mới duy nhất):

```json
{
  "ticket_id": "INC-DOCKER-TEST-001",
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

Kết quả mong đợi: POST trả HTTP 201; sau khi tải lại hàng đợi SQLite trên Streamlit, ticket `INC-DOCKER-TEST-001` xuất hiện. Nếu trả HTTP 409, mã ticket bị trùng và cần dùng mã khác.

**Trạng thái: PASS – có ảnh minh chứng.** Ảnh `evidence/08_Tạo ticket mới 001.png` ghi nhận payload tạo ticket `INC-SCRUM59-001` trên Swagger; ảnh `evidence/09_Xuất hiện ticket mới 001.png` ghi nhận ticket này xuất hiện trong danh sách Streamlit. Ảnh tạo ticket thứ hai cũng được lưu trong thư mục evidence. Ảnh chụp không hiển thị response HTTP đầy đủ nên báo cáo không tự ghi mã HTTP hoặc response body.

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

**Trạng thái: PASS – có ảnh và JSON đối chiếu.** Ảnh `evidence/03_Cập nhật trạng thái cho 001.png` cho thấy ticket `INC-SCRUM59-001` được chọn, trạng thái mới là `Đã giải quyết` và thao tác cập nhật được xác nhận. File `evidence/Backlog xác nhận ticket 001 đã mất.json` là snapshot backlog sau cập nhật: `total_active = 35`, `filtered_count = 35`; ticket `INC-SCRUM59-001` không xuất hiện trong `items`. Điều này phù hợp với tiêu chí ticket đã Resolved không còn trong active backlog. JSON không chứa ticket `002` ở snapshot này.

### 5.4. Kiểm tra SQLite persistence sau restart

Compose mount thư mục `./data` của máy host vào `/app/data` ở cả hai container; database được cấu hình tại `/app/data/itsm_backlog.db`.

Kịch bản cần thực hiện:

1. Tạo một ticket mới ở trạng thái `Open`, ví dụ `INC-DOCKER-PERSIST-001`.
2. Xác nhận ticket xuất hiện trong Streamlit SQLite và `GET /api/v1/backlog`.
3. Chạy `docker compose restart`.
4. Chờ API healthy và Web chạy lại.
5. Gọi lại `GET /api/v1/backlog` và xác nhận ticket vẫn còn.

Không sử dụng `docker compose down -v` trong bài kiểm thử này vì có thể xóa volume; không xóa thư mục `data` hoặc file `itsm_backlog.db`.

**Trạng thái: PASS – có ảnh và JSON minh chứng.** Ảnh `evidence/Ticket 002 vẫn còn sau khi restart.png` ghi nhận ticket `INC-SCRUM59-002` với trạng thái `Open`. File `evidence/Backlog xác nhận ticket 002 đã xuất hiện.json` ghi nhận `total_active = 36`, `filtered_count = 36`; ticket `INC-SCRUM59-002` xuất hiện trong `items` với `priority = P1`, `status = Open`, `rank = 23`, `position = 23`. Đây là bằng chứng ticket còn trong active backlog sau kịch bản restart được người dùng thực hiện. Hai snapshot JSON là các lần chụp riêng; không diễn giải chúng thành cùng một response hoặc suy ra thay đổi tổng số ticket ngoài những gì mỗi file thể hiện.

## 6. Kiểm thử hồi quy (Regression Testing)

### 6.1. Kiểm tra phiên bản Python

Người dùng đã tạo và kích hoạt môi trường ảo `.venv310` trong VS Code Terminal. Kết quả lệnh `python --version`:

```text
Python 3.10.11
```

**Đánh giá: PASS.** Regression được chạy trong môi trường Python 3.10.11, không phụ thuộc Python 3.13.5 cài trên máy.

### 6.2. Phiên bản thư viện và environment validation

Kết quả `python scripts/validate_environment.py`:

| Thành phần | Phiên bản thực tế |
|---|---:|
| Python | 3.10.11 |
| NumPy | 2.2.6 |
| pandas | 2.3.3 |
| scikit-learn | 1.7.2 |
| XGBoost | 3.2.0 |
| joblib | 1.6.0 |

Kết quả kiểm tra:

```json
{
  "mismatches": [],
  "smoke_test": {
    "model_loaded": true,
    "prediction_ok": true,
    "xai_ok": true
  }
}
```

**Đánh giá: PASS.** Không phát hiện sai lệch phiên bản; model load, prediction và XAI smoke test đều thành công.

### 6.3. Kết quả chạy các bộ test

**Unittest** – lệnh:

```cmd
python -m unittest discover -s tests -v
```

Kết quả:

```text
Ran 181 tests in 11.359s
OK
```

**Đánh giá: PASS – 181 tests chạy thành công, không có lỗi hoặc failure.**

**Pytest** – lệnh:

```cmd
python -m pytest -v
```

Kết quả tổng kết:

```text
210 passed, 1 warning, 166 subtests passed in 28.69s
```

**Đánh giá: PASS – 210 test passed; không có test failed.** Có 1 `StarletteDeprecationWarning` phát sinh từ `fastapi/testclient.py` về cách sử dụng `httpx` với Starlette TestClient. Đây là cảnh báo deprecation, không làm test thất bại; nên theo dõi và cập nhật tương thích dependency trong lần bảo trì tiếp theo.

## 7. Checklist nghiệm thu SCRUM-59

| STT | Công việc | Tiêu chí PASS | Trạng thái |
|---:|---|---|---|
| 1 | Mở Swagger `http://localhost:8000/docs` | Swagger UI mở được | PASS – xác nhận người dùng |
| 2 | Mở Streamlit `http://localhost:8501` | Giao diện Web mở được | PASS – xác nhận người dùng |
| 3 | Chuyển Streamlit sang SQLite | Chọn `Mô hình thật · Lưu SQLite` | PASS – xác nhận người dùng |
| 4 | Tạo ticket bằng POST | Ticket được API tiếp nhận và tạo | PASS – ảnh Swagger tạo ticket `INC-SCRUM59-001` và ticket `002` |
| 5 | Kiểm tra ticket trên Streamlit | Ticket mới xuất hiện trong hàng đợi SQLite | PASS – ảnh Streamlit có `INC-SCRUM59-001` |
| 6 | Chuyển ticket sang Resolved | Cập nhật trạng thái thành công trên Web | PASS – ảnh cập nhật `INC-SCRUM59-001` sang `Đã giải quyết` |
| 7 | Kiểm tra API backlog | Ticket Resolved không còn trong active backlog | PASS – JSON snapshot không chứa `INC-SCRUM59-001` |
| 8 | Tạo ticket Open để thử persistence | Ticket xuất hiện trước restart | PASS – xác nhận người dùng |
| 9 | Restart container | API/Web khởi động lại | PASS – xác nhận người dùng |
| 10 | Đối chiếu dữ liệu sau restart | Ticket Open vẫn còn trong backlog | PASS – ảnh và JSON ghi nhận `INC-SCRUM59-002` ở trạng thái `Open` |
| 11 | Tạo và kích hoạt `.venv310` | Python 3.10.11 | PASS – có output Terminal |
| 12 | Chạy environment validation | Không mismatch; model/prediction/XAI true | PASS – có output Terminal |
| 13 | Chạy toàn bộ unittest | Không có error/failure | PASS – 181 tests, `OK` |
| 14 | Chạy pytest | Test collection thành công, test pass | PASS – 210 passed, 1 warning |

**Ghi chú về bằng chứng:** Các kết quả regression có số liệu và đầu ra Terminal được ghi theo nội dung người dùng gửi. Các mục Docker E2E được đánh dấu `PASS – xác nhận người dùng` vì người dùng xác nhận đã thực hiện đầy đủ nhưng không cung cấp response/log chi tiết hoặc ảnh chụp ở từng bước trong cuộc trò chuyện.

## 8. Kết luận

**Kết luận nghiệm thu: PASS – theo kết quả regression có log và xác nhận hoàn thành Docker E2E của người dùng.**

Các kết quả đã ghi nhận:

- Docker Compose build thành công image API và Web; hai container `n34-itsm-api` và `n34-itsm-web` ở trạng thái `Running`; API đạt `Healthy` và `/health` trả HTTP 200 OK.
- Người dùng xác nhận Swagger UI và Streamlit đều mở được; Streamlit đã chuyển sang chế độ `Mô hình thật · Lưu SQLite`.
- Người dùng xác nhận đã hoàn tất luồng tạo ticket qua API, kiểm tra ticket trên Streamlit, cập nhật `Resolved`, đối chiếu active backlog và kiểm tra dữ liệu `Open` còn tồn tại sau `docker compose restart`.
- Regression chạy trong Python 3.10.11: environment validation không có mismatch và cả model, prediction, XAI đều đạt.
- Unittest: 181 tests, kết quả `OK`.
- Pytest: 210 passed, 1 warning, 166 subtests passed. Cảnh báo Starlette/httpx là deprecation warning, không phải test failure.

**Giới hạn hồ sơ:** Ảnh và JSON đã được đính kèm trong `evidence/`. Các ảnh Swagger chụp màn hình endpoint/payload, không thể hiện đầy đủ response HTTP cho mọi thao tác; hai JSON là snapshot backlog độc lập, không phải log liên tục của cùng một request. Kết quả `git status` chưa được cung cấp nên báo cáo không kết luận Git working tree sạch.

---

## Phụ lục – Lệnh kiểm thử sử dụng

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
$r.items | Where-Object { $_.ticket_id -eq "INC-DOCKER-TEST-001" }
```

### 3. Restart và kiểm tra persistence

```cmd
docker compose restart
docker compose ps
```

Sau đó gọi lại health và backlog để đối chiếu ticket.

### 4. Python 3.10 và regression

Regression đã được chạy trong môi trường ảo Python 3.10.11:

```cmd
py -3.10 -m venv .venv310
.venv310\Scripts\activate.bat
python --version
python -m pip install -r requirements.txt
python scripts/validate_environment.py
python -m unittest discover -s tests -v
python -m pytest -v
```
