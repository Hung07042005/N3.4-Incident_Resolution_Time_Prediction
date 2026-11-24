---
noteId: "bdafaae0e7d611f1a2b11fc566cd41df"
tags: []

---

# TASK-1 — Tài liệu bàn giao Backend, Auto Prediction & TTR Ranking

**Dự án:** N3.4 – Incident Resolution Time Prediction | **Ngày:** 24/11/2026

**Bàn giao:** Long → Nam (Dashboard & UI/UX)

**Nhánh:** `feature/TASK-1-backlog-ranking`

**Mốc mã nguồn nghiệm thu:** `05aa7232aee6555fc43f536962826f8376160fb0`

**Trạng thái:** Backend đã kiểm thử độc lập; chờ tích hợp và nghiệm thu chung.

## 1. Phạm vi và phân công

TASK-1 cải tiến giao diện tác nghiệp, tự động dự báo backlog và tái cấu trúc xếp hạng theo TTR. Tài liệu này thay thế quy tắc xếp hạng cũ trong TASK-3/TASK-4 đối với chức năng TASK-1, không thay đổi lịch sử các tài liệu trước.

| Thành phần | Trách nhiệm |
|---|---|
| Long | Auto Prediction, khôi phục features, persistence, Ranking, Interval API, Status API, kiểm thử Backend |
| Nam | Hướng dẫn nhập liệu, hiển thị khoảng dự báo, tìm kiếm ID, cập nhật trạng thái trên UI, tích hợp Streamlit và kiểm thử UI |
| Cả hai | Đồng bộ hợp đồng khoảng dự báo với TASK-2 mới, kiểm thử tích hợp và bàn giao nhóm |

| File | Vai trò |
|---|---|
| `src/backlog_prediction_service.py` | Tự động dự báo ticket active chưa có TTR |
| `src/db_manager.py` | Đọc/ghi SQLite, cập nhật dự báo và trạng thái |
| `src/prediction_service.py` | Dự báo điểm, xếp hạng TTR, API tương thích TASK-3 |
| `dashboard/prediction_adapter.py` | Dự báo, khoảng dự báo và XAI |
| `tests/test_backlog_prediction_service.py` | 21 test Auto Prediction |
| `tests/test_backlog_ranking.py` | 28 test Ranking |
| `tests/test_db_manager.py` | 36 test DB |
| `tests/test_prediction_adapter.py` | 17 test adapter |
| `tests/test_prediction_service.py` | 5 test prediction service |
| `tests/test_priority_accuracy.py` | 8 acceptance test chạy độc lập |

Nam phụ trách `src/app.py`, `dashboard/backlog.py`, `dashboard/results.py`, `dashboard/design.py`, `dashboard/styles.css` và hướng dẫn nhập liệu trong `dashboard/incident_form.py`. Giữ nguyên hợp đồng 15 features, validation và submission. Không sao chép thuật toán Ranking vào UI.

## 2. Kiến trúc và luồng dữ liệu

```mermaid
flowchart TD
    UI[Streamlit Dashboard] --> A[Auto Prediction]
    UI --> P[Prediction Adapter]
    UI --> R[Ranking API]
    UI --> D[DB Manager / Status API]
    CSV[Test CSV: features theo ticket_id] --> A
    A --> M[Prediction Service]
    A --> D
    P --> M
    V[Validation CSV: calibration] --> P
    M --> X[XGBoost artifact]
    R --> D
    D --> DB[(SQLite)]
    P --> E[TreeSHAP]
```

Auto Prediction chỉ bổ sung TTR còn thiếu. Ranking đọc TTR đã lưu; Interval API tính cận từ TTR điểm; Status API chỉ thay đổi trạng thái. Các thao tác này không yêu cầu huấn luyện lại model.

## 3. Môi trường và dữ liệu phụ thuộc

Môi trường kiểm thử: Windows, Python 3.10.11, joblib 1.6.0, NumPy 2.2.6, pandas 2.3.3, scikit-learn 1.7.2, Streamlit 1.65.0, XGBoost 3.2.0, pytest 9.2.0, openpyxl 3.1.5.

Chạy tại thư mục gốc repo:

```powershell
# Nếu chưa có môi trường ảo
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest tests -v --ignore=tests/ui --tb=short
```

Các dữ liệu bắt buộc:

| Đường dẫn | Mục đích |
|---|---|
| `models/best_ttr_model.joblib` | Pipeline dự báo đã huấn luyện |
| `data/N34_Test_Set.csv` | Khôi phục features của backlog khởi tạo |
| `data/N34_Validation_Set.csv` | Hiệu chỉnh khoảng dự báo hiện tại |
| `data/itsm_backlog.db` | SQLite lưu incident |

Khởi tạo DB bằng `python src/db_setup.py` khi cần, không seed lại mỗi rerun. Không ghi đè model, CSV hoặc DB gốc khi kiểm thử. Không cần chạy lại pipeline training hay cài thêm SHAP; XAI dùng TreeSHAP native của XGBoost.

## 4. Hợp đồng API

```python
from src.backlog_prediction_service import predict_missing_backlog
from src.prediction_service import rank_backlog, get_ranked_backlog, rank_in_backlog
from src.db_manager import update_incident_prediction, update_incident_status
from dashboard.prediction_adapter import interval_from_ttr
```

| API | Giá trị trả về và hành vi |
|---|---|
| `predict_missing_backlog(db_path=None, csv_path=None)` | dict tổng hợp kết quả; chỉ xử lý active thiếu TTR |
| `rank_backlog(incidents)` | list dict đã xếp hạng, không sửa đầu vào hoặc ghi DB |
| `get_ranked_backlog(db_path=None)` | list dict active đã xếp hạng từ SQLite |
| `rank_in_backlog(new_incident_id, db_path=None)` | list backlog có metadata highlight ticket được chọn |
| `update_incident_prediction(ticket_id, predicted_ttr_hours, db_path=None)` | bool; True nếu cập nhật được bản ghi active còn NULL TTR |
| `update_incident_status(ticket_id, new_status, db_path=None)` | bool; True nếu tìm thấy và cập nhật, False nếu không có ID |
| `interval_from_ttr(ttr_hours)` | dict TTR và hai cận; không dự báo lại ticket |

`db_path=None` và `csv_path=None` dùng đường dẫn mặc định của repo. Truyền đường dẫn DB thử nghiệm nhất quán cho tất cả API khi kiểm thử.

## 5. Auto Prediction

### 5.1. Quy trình

1. Đọc ticket có status `Open` hoặc `In Progress`.
2. Bỏ qua ticket đã có TTR hợp lệ; chỉ dự báo ticket có TTR NULL.
3. Đọc CSV nguồn theo `ticket_id`; yêu cầu ID khớp duy nhất.
4. Khôi phục đủ 15 features, kiểm tra validation, đối chiếu sáu trường chung và thời gian mở với SQLite.
5. Gọi model, kiểm tra TTR hữu hạn và không âm.
6. Cập nhật có điều kiện: chỉ ghi nếu ticket vẫn active và TTR vẫn NULL.
7. Ghi nhận lỗi từng ticket, tiếp tục xử lý các ticket còn lại.

Danh sách features theo `FEATURE_COLUMNS`:

| Feature | Kiểu / quy tắc |
|---|---|
| `incident_type` | Danh mục form |
| `priority` | P1–P4 |
| `region` | Danh mục form |
| `network_layer` | Danh mục form |
| `service_type` | Danh mục form |
| `incident_source` | Danh mục form |
| `impact_scope` | Danh mục form |
| `affected_customers_est_at_open` | Số nguyên không âm |
| `complexity_est_at_open` | Số nguyên 1–5 |
| `weather_at_open` | Danh mục form |
| `site_access_at_open` | Danh mục form |
| `distance_to_site_km_est_at_open` | Số hữu hạn không âm, km |
| `team_backlog_at_open` | Số nguyên không âm |
| `vendor_support_expected_at_open` | 0 hoặc 1 |
| `is_off_hours_at_open` | 0 hoặc 1 |

SQLite hiện lưu sáu features: priority, incident_type, region, network_layer, affected_customers_est_at_open, team_backlog_at_open. Không tự điền mặc định chín features còn thiếu. Không đưa `target_ttr_hours`, `resolved_at`, TTR thực tế hoặc TTR có sẵn trong CSV vào model.

### 5.2. Kết quả trả về

Ví dụ lần chạy đầu trên bản sao DB khởi tạo:

```python
{
    "total_active": 30,
    "already_predicted": 0,
    "predicted_count": 30,
    "failed_count": 0,
    "errors": [],
}
```

Lần chạy tiếp theo khi cả 30 ticket vẫn active và có TTR: `already_predicted=30`, `predicted_count=0`, `failed_count=0`. Không gọi model, không đọc lại CSV, không ghi TTR. Nếu có lỗi, UI cần hiển thị số ticket lỗi và thông tin phù hợp từ `errors`, không báo thành công toàn bộ.

## 6. Ranking theo TTR

Thứ tự so sánh:

1. Ticket có TTR hợp lệ trước ticket chưa có TTR.
2. TTR điểm giảm dần (dài nhất đứng đầu).
3. Nếu TTR bằng nhau: P1 → P2 → P3 → P4.
4. Nếu vẫn bằng nhau: open_time tăng dần, sau đó ticket_id tăng dần.

Thời gian không có timezone được hiểu là UTC+7, sau đó chuẩn hóa để so sánh. TTR bằng 0 là hợp lệ; NULL xếp cuối. TTR âm, NaN, Infinity, ID trùng hoặc dữ liệu Ranking không hợp lệ bị từ chối.

Ví dụ:

| Ticket | Priority | TTR (giờ) | Rank |
|---|---|---:|---:|
| INC-A | P4 | 50 | 1 |
| INC-B | P1 | 20 | 2 |
| INC-C | P2 | 20 | 3 |
| INC-D | P1 | NULL | 4 |

Kết quả có `rank` và `position` cùng bắt đầu từ 1, `ranking_basis="ttr_desc"`. `rank_backlog` là hàm thuần, không tự lọc status; chỉ truyền các ticket active vào hàm này. `get_ranked_backlog` tự đọc active từ DB. `rank_in_backlog` bổ sung `is_new_incident` và `position_label` cho ticket được chọn, báo lỗi nếu không tìm thấy ticket active.

API cũ `create_incident_and_rank` vẫn dự báo, lưu và xếp hạng; `priority_score` trả None, không còn là cơ sở xếp hạng. Không gọi API này nếu đã lưu bằng `save_submission_once`.

Tìm kiếm phải lọc sau khi xếp hạng toàn bộ backlog, không đánh lại rank trên kết quả tìm kiếm. Priority vẫn biểu thị mức khẩn cấp nghiệp vụ; Ranking TTR là thứ tự hỗ trợ tác nghiệp, không thay thế quyết định điều phối.

## 7. Prediction Interval

```python
from dashboard.prediction_adapter import prepare_prediction, interval_from_ttr

prepare_prediction()
interval = interval_from_ttr(40.0)
```

Ví dụ kết quả theo calibration hiện tại (số làm tròn để minh họa):

```python
{
    "ttr_hours": 40.0,
    "lower_hours": 26.37800018310547,
    "upper_hours": 53.62199981689453,
    "interval_method": "Empirical absolute residual quantile (Validation, nominal 90%)",
}
```

Bán kính q = 13.62199981689453 giờ; cận dưới `max(0, TTR-q)`, cận trên `TTR+q`. q lấy từ phân vị sai số tuyệt đối trên Validation tại hạng `ceil((n+1)*0.90)`. Không dùng Test để hiệu chỉnh. Mức 90% là danh nghĩa, không phải bảo đảm cho từng ticket.

API từ chối TTR không hữu hạn, âm, bool và calibration không hợp lệ. Không gọi API cho TTR NULL. Sau warmup, tính interval không gọi lại model; cold calibration vẫn cần dự báo Validation. UI hiển thị hai cận (ví dụ 26.38–53.62 giờ), giữ số gốc để Ranking. Không lưu số đã làm tròn vào DB. Phương pháp hiện tại là tạm thời, cần đồng bộ với TASK-2 mới trước nghiệm thu chung.

## 8. Status Update

```python
updated = update_incident_status("INC003591", "Resolved", db_path=db_path)
if updated:
    backlog = get_ranked_backlog(db_path=db_path)
```

Trạng thái hợp lệ: `Open`, `In Progress`, `Resolved`. ID được strip; status phải khớp chính xác. True kể cả cập nhật cùng trạng thái, False nếu ID không tồn tại. ValueError nếu tham số không hợp lệ; FileNotFoundError nếu DB không tồn tại. Lỗi SQLite được truyền cho bên gọi xử lý.

Chỉ cột status thay đổi. Resolved vẫn tồn tại trong SQLite nhưng không xuất hiện trong active backlog. API cho phép mở lại ticket; UI chỉ hiển thị active nên không mặc nhiên có chức năng mở lại ticket đã Resolved. Không dự báo lại hoặc xóa ticket khi đổi trạng thái. Dùng câu lệnh SQL có tham số và transaction.

## 9. Hướng dẫn tích hợp Streamlit

### 9.1. Luồng Live Mode

- Chuẩn bị model/calibration bằng `prepare_prediction()`; nếu lỗi, thông báo và không cho dự báo mới.
- Gọi `predict_missing_backlog` trước khi đọc backlog live; không seed lại DB. Có thể gọi lại khi rerun vì ticket đã dự báo được bỏ qua. Ticket lỗi còn NULL có thể được thử lại ở lần gọi sau.
- Form hợp lệ → `predict_incident_with_explanation(submission["features"])` → `save_submission_once` → đọc Ranking mới.
- Giữ ledger submission và kết quả trong session; không gọi lại model hoặc insert khi chỉ thao tác UI.
- Đổi status → kiểm tra kết quả API → đọc Ranking mới → lọc tìm kiếm → render.

Khung tích hợp tham khảo, không phải app hoàn chỉnh đã nghiệm thu:

```python
from dashboard.prediction_adapter import prepare_prediction, interval_from_ttr
from src.backlog_prediction_service import predict_missing_backlog
from src.prediction_service import get_ranked_backlog, rank_backlog
from src.db_manager import update_incident_status

# Live mode, sau khi xác định db_path và xử lý lỗi khởi tạo
prepare_prediction()
summary = predict_missing_backlog(db_path=db_path)
# UI hiển thị summary nếu failed_count > 0
rows = get_ranked_backlog(db_path=db_path)

# Tìm kiếm sau khi đã có rank toàn cục
query = search_text.strip().casefold()
visible = [r for r in rows if query in r["ticket_id"].casefold()]
for row in visible:
    ttr = row["predicted_ttr_hours"]
    interval = interval_from_ttr(ttr) if ttr is not None else None
    # Render rank gốc và khoảng dự báo hoặc 'Chưa dự báo'.
```

Bọc các API có I/O hoặc calibration bằng xử lý exception phù hợp; không che giấu lỗi. Sau status update thành công cần reload toàn bộ backlog, không chỉ sửa dòng đang hiển thị. Không dùng lại sort theo Priority cũ trong `sort_backlog`, `position_of` hoặc `render_backlog`.

### 9.2. Ticket mới và XAI

Giữ hợp đồng TASK-4: submission gồm `submission_id`, `ticket_id`, `open_time`, `priority`, `features` (đủ 15 trường). Adapter trả `ttr_hours`, `lower_hours`, `upper_hours`, `interval_method`, `explanation`, `explanation_error` và thông tin timing. XAI lỗi không làm mất dự báo thành công.

`save_submission_once(state, submission, prediction, *, demo=False, db_path=None)` lưu một lần theo ledger của session. Không gọi thêm `create_incident_and_rank` cho cùng ticket. Chỉ highlight ticket đã lưu thành công; không tự coi lỗi trùng khóa là thành công.

### 9.3. Demo Mode

Không gọi Auto Prediction trên SQLite, không ghi DB thật, không đưa mock prediction vào DB. Cập nhật status trong session; lọc active rồi dùng `rank_backlog` cho danh sách demo. Giữ nhãn phân biệt dữ liệu minh họa với dự báo thật.

### 9.4. UX nhập liệu và tìm kiếm

Dùng danh mục `CATEGORIES` và validation hiện có. Hiển thị đơn vị km, số khách hàng, số ticket backlog; độ phức tạp 1–5; cờ nhị phân 0/1. Không đặt giới hạn tối đa tùy ý mâu thuẫn với validation. Tìm ID không phân biệt hoa thường, hỗ trợ chuỗi con, chuỗi rỗng hiển thị tất cả. Không đánh lại thứ hạng khi lọc.

## 10. Error Handling và Data Integrity

| Tình huống | Xử lý |
|---|---|
| Thiếu CSV, ID không khớp, features thiếu hoặc sai | Ghi lỗi ticket, không bịa dữ liệu |
| Model lỗi | Ghi lỗi ticket; tiếp tục các ticket khác |
| TTR đã có | Không ghi đè |
| Ticket thay đổi trong lúc dự báo | UPDATE có điều kiện; ghi nhận cập nhật không thành công |
| DB không tồn tại | Báo lỗi; không tạo DB rỗng ngoài ý muốn ở API mới |
| Status sai hoặc ID rỗng | ValueError |
| ID không tồn tại khi đổi status | False, UI không báo thành công |
| Backlog rỗng | Hiển thị trạng thái rỗng |
| Calibration lỗi | Báo lỗi khoảng dự báo, không tạo cận giả |

## 11. Giới hạn kỹ thuật

- DB chỉ lưu 6/15 features. Ticket mới nếu mất TTR và không có nguồn đủ features tương ứng có thể không khôi phục được; cần nguồn lưu đầy đủ hoặc migration trong phạm vi tương lai.
- Interval hiện tại phụ thuộc calibration Validation và cần đồng bộ TASK-2 mới.
- Ledger chống ghi lặp trong session; khóa chính bảo vệ ID ở DB. Chưa kiểm thử tải đồng thời nhiều người dùng.
- Chưa nghiệm thu UI mới hoặc đo latency toàn bộ trình duyệt. Chưa đo code coverage.

## 12. Checklist nghiệm thu cùng Nam

- [ ] Đồng bộ đủ ba commit Backend, kiểm tra import và chạy regression.
- [ ] Live Mode tự dự báo 30 ticket khởi tạo trên DB thử nghiệm, không cần submit mới.
- [ ] Rerun không gọi model/ghi lại TTR cho ticket đã dự báo.
- [ ] UI hiển thị interval, Ranking đúng TTR giảm dần và tie-break.
- [ ] Search ID giữ rank toàn cục; highlight đúng ticket đã lưu.
- [ ] Đổi trạng thái thành công, Resolved rời backlog nhưng vẫn tồn tại trong DB.
- [ ] Form có hướng dẫn numeric, dữ liệu sai không dự báo hoặc lưu.
- [ ] Demo không ghi SQLite; lỗi DB/model/calibration được hiển thị phù hợp.
- [ ] Prediction và XAI ticket mới vẫn hoạt động, không insert lặp.
- [ ] Đồng bộ phương pháp interval với TASK-2, cập nhật README và test UI cũ.
- [ ] Kiểm thử trình duyệt, đo end-to-end, review PR trước merge main.

## 13. Bàn giao Git

| Commit | Nội dung |
|---|---|
| `63a4df2` | Auto Prediction và Idempotency |
| `7f6f030` | Ranking và Prediction Interval |
| `05aa723` | Status Update và kiểm thử tích hợp |

Nam kiểm tra working tree sạch trước khi nhận commit. Nếu chưa nhận các commit Backend, có thể merge mốc `05aa723` vào nhánh UI sau `git fetch origin`. Nếu đã cherry-pick hoặc merge một phần, kiểm tra lịch sử và phối hợp xử lý xung đột; không reset hoặc force push để đồng bộ. Không merge main khi chưa review chung.

Báo cáo liên quan: [Backend Test Report](TASK1_Backend_Test_Report.md), [Ranking CSV](TASK1_TTR_Ranking_Test_Results.csv), [Ranking Excel](TASK1_TTR_Ranking_Test_Results.xlsx), [TASK-4 Integration](TASK4_Prediction_XAI_Integration.md).

**Kết luận:** Backend đủ điều kiện bàn giao theo phạm vi đã phân công. Nghiệm thu toàn ứng dụng còn phụ thuộc tích hợp UI và đồng bộ TASK-2.
