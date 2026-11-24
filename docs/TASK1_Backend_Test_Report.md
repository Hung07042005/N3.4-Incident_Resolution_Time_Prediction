---
noteId: "bda91b30e7d611f1a2b11fc566cd41df"
tags: []

---

# TASK-1 — Báo cáo kiểm thử và nghiệm thu Backend

**Dự án:** N3.4 – Incident Resolution Time Prediction | **Ngày:** 24/11/2026

**Người thực hiện:** Long | **Nhánh:** `feature/TASK-1-backlog-ranking`

**Mốc nghiệm thu:** `05aa7232aee6555fc43f536962826f8376160fb0`

**Trạng thái:** Đạt kiểm thử Backend độc lập; chưa nghiệm thu UI mới.

## 1. Mục tiêu và phương pháp

Kiểm chứng Auto Prediction, Ranking theo TTR, Prediction Interval, Status Update, chống dự báo lặp, xử lý lỗi và tính toàn vẹn SQLite. Kết quả lấy từ các lần chạy PowerShell trên máy phát triển ngày 24/11/2026, không phải benchmark chạy lại khi soạn báo cáo.

Môi trường: Windows, Python 3.10.11, pytest 9.2.0, XGBoost 3.2.0, pandas 2.3.3, NumPy 2.2.6, scikit-learn 1.7.2, joblib 1.6.0, Streamlit 1.65.0. Model `models/best_ttr_model.joblib` không được huấn luyện lại.

Kiểm thử có ghi DB dùng bản sao trong thư mục tạm. Kiểm tra SHA256 DB gốc trước/sau; dùng mock để phát hiện model call, CSV reload hoặc ghi dự báo không cần thiết. Thời gian đo bằng `perf_counter`, đơn vị ms; P95 là phân vị 95 của mẫu đo. Các nhóm kiểm thử có thể trùng nhau, không cộng thành số test độc lập.

## 2. Baseline và Regression Test

| Chỉ số | Baseline | Sau TASK-1 |
|---|---:|---:|
| Test cases | 66 | 152 |
| Passed | 66 | 152 |
| Subtests passed | 40 | 134 |
| Failed | 0 | 0 |
| Thời gian lần chạy | 13.29 s | 11.97 s |

Tăng 86 test cases (130.30%). Thời gian là hai lần chạy riêng, không đủ để kết luận tốc độ bộ test được cải thiện. Tỷ lệ pass không phải code coverage.

Lệnh tái kiểm tra:

```powershell
python -m pip check
python -m pytest tests -v --ignore=tests/ui --tb=short --durations=10
```

| Module | Pass |
|---|---:|
| test_app_flow.py | 8/8 |
| test_backlog.py | 10/10 |
| test_backlog_prediction_service.py | 21/21 |
| test_backlog_ranking.py | 28/28 |
| test_db_manager.py | 36/36 |
| test_explanation_service.py | 5/5 |
| test_explanation_view.py | 12/12 |
| test_incident_form.py | 5/5 |
| test_prediction_adapter.py | 17/17 |
| test_prediction_service.py | 5/5 |
| test_task4_app.py | 5/5 |
| **Tổng** | **152/152** |

Bước 10.6 chạy riêng năm module Backend (DB Manager, Backlog Prediction, Backlog Ranking, Prediction Service, Prediction Adapter): 107/107 test, 98/98 subtests, 2.12 s. Bước 10.7 chạy toàn bộ regression ngoài `tests/ui`: 152/152, 134 subtests, exit code 0. Một số test UI logic vẫn thuộc cơ chế cũ, cần cập nhật khi Nam tích hợp.

## 3. Auto Prediction

DB khởi tạo có 30 ticket active (15 Open, 15 In Progress), tất cả thiếu TTR. Cả 30 ID khớp duy nhất với Test CSV và đủ 15 features; sáu trường chung và open_time khớp DB. Không dùng target hoặc kết quả thực tế để dự báo.

### 3.1. Benchmark bước 10.3

Năm lần chạy trên năm bản sao DB mới, mỗi lần 30 ticket; một cold run và bốn warm run.

| Lần | Tổng ms | ms/ticket (bình quân) | Thành công |
|---|---:|---:|---:|
| Cold | 2521.1845 | 84.0395 | 30/30 |
| Warm 1 | 358.8892 | 11.9630 | 30/30 |
| Warm 2 | 382.0794 | 12.7360 | 30/30 |
| Warm 3 | 357.9680 | 11.9323 | 30/30 |
| Warm 4 | 368.0088 | 12.2670 | 30/30 |

Warm mean 366.7364 ms, median 363.4490 ms, P95 379.9688 ms, max 382.0794 ms; bình quân 12.2245 ms/ticket. Cold chậm hơn warm mean khoảng 6.87 lần. P95 warm chỉ có bốn mẫu nên mang tính tham khảo. Thời gian bao gồm khôi phục dữ liệu, inference và lưu SQLite, không phải latency inference riêng lẻ.

150/150 lượt dự báo thành công, 150 model calls, không lỗi; đây là 30 ticket lặp trên năm bản sao, không phải 150 mẫu đánh giá độ chính xác độc lập. TTR min 13.2749 h, max 64.5288 h, mean 32.3331 h; kết quả nhất quán, các trường ngoài TTR được bảo toàn.

### 3.2. Idempotency

Bước 7.6: lần đầu 30 dự báo, lần tiếp theo 0 dự báo mới, 0 model call, 0 CSV reload, 0 prediction write. Mười lần gọi bổ sung đều bỏ qua toàn bộ 30 ticket. 16/16 tiêu chí nghiệm thu PASS. Bước 10.5 tiếp tục xác nhận hành vi này qua 200 rerun.

## 4. Ranking và Prediction Interval

Ranking sử dụng TTR điểm giảm dần; tie-break priority P1–P4, open_time tăng dần, ticket_id tăng dần; NULL xếp cuối. Interval sử dụng calibration Validation hiện tại, q = 13.62199981689453 giờ, danh nghĩa 90%.

### 4.1. Benchmark bước 10.4

100 lần Ranking và 100 lần tính interval theo batch cho mỗi quy mô. 30 ticket thật từ bản sao DB; 100, 1.000, 10.000 ticket giả lập. Thời gian đo xử lý trong bộ nhớ, không bao gồm đọc SQLite, render hoặc warmup.

| Ticket | Ranking mean (ms) | Median | P95 | Max |
|---:|---:|---:|---:|---:|
| 30 | 0.1063 | 0.1029 | 0.1209 | 0.2238 |
| 100 | 0.3476 | 0.3294 | 0.4234 | 0.5054 |
| 1000 | 2.5694 | 2.2105 | 2.7357 | 28.2079 |
| 10000 | 39.0246 | 32.7924 | 61.5127 | 68.2161 |

| Ticket | Interval mean (ms) | Median | P95 | Max |
|---:|---:|---:|---:|---:|
| 30 | 0.0303 | 0.0281 | 0.0418 | 0.0718 |
| 100 | 0.0877 | 0.0846 | 0.1087 | 0.1398 |
| 1000 | 0.7653 | 0.5922 | 1.1497 | 1.3310 |
| 10000 | 6.4343 | 6.2446 | 7.6531 | 11.6286 |

400 batch Ranking và 400 batch Interval hoàn thành; mỗi nhóm xử lý 1.113.000 lượt ticket. 33/33 acceptance checks PASS. Calibration warmup 902.9953 ms; sau warmup không có model call. Tổng hai mean ở 10.000 ticket khoảng 45.46 ms, không phải latency toàn dashboard. Giá trị max Ranking 1.000 ticket cao hơn P95; chưa xác định nguyên nhân. Các trường hợp NULL được kiểm tra bằng unit test riêng, không thuộc workload benchmark này.

### 4.2. Acceptance test độc lập

| ID | Nội dung | Kết quả |
|---|---|---|
| TC-ACC-01 | TTR dài nhất đứng đầu dù Priority thấp | PASS |
| TC-ACC-02 | TTR bằng nhau, P1–P4 | PASS |
| TC-ACC-03 | TTR giảm dần, TTR 0 hợp lệ | PASS |
| TC-ACC-04 | Tie-break thời gian mở | PASS |
| TC-ACC-05 | TTR thiếu xếp cuối | PASS |
| TC-ACC-06 | Model thật, lưu SQLite, loại Resolved | PASS |
| TC-ACC-07 | Dữ liệu đầu vào không hợp lệ | PASS |
| TC-ACC-08 | Phân loại TTR và TreeSHAP additivity | PASS |

TC-ACC-06: dự báo 39.1368 h, rank 2/4. TC-ACC-08: sai số additivity 0.000020 h, dưới ngưỡng 0.001 h. Báo cáo [CSV](TASK1_TTR_Ranking_Test_Results.csv) và [Excel](TASK1_TTR_Ranking_Test_Results.xlsx) có 8 dòng kết quả tương ứng, đã kiểm tra nội dung khớp nhau.

Có thể chạy `python tests/test_priority_accuracy.py` tại root để tái tạo báo cáo; thao tác này ghi lại CSV/XLSX TASK1, cần kiểm tra Git diff sau khi chạy. Không ghi đè báo cáo TASK-6 cũ.

## 5. Status Update và Rerun

Bước 10.5 sử dụng ticket INC003591, TTR 64.5288 h, rank 1. Thực hiện 100 vòng Open → In Progress → Resolved → Open, xen kẽ rerun khi có 29 và 30 ticket active.

| Thao tác | Mẫu | Mean (ms) | P95 (ms) | Max (ms) |
|---|---:|---:|---:|---:|
| Open → In Progress | 100 | 4.9787 | 5.8289 | 6.9826 |
| In Progress → Resolved | 100 | 5.4558 | 6.0193 | 48.7210 |
| Resolved → Open | 100 | 4.9974 | 6.1150 | 6.7780 |
| Rerun 29 active | 100 | 0.4990 | 0.6964 | 0.9077 |
| Rerun 30 active | 100 | 0.4873 | 0.7081 | 0.9601 |

| Tổng hợp | Status Update | Rerun |
|---|---:|---:|
| Mẫu | 300 | 200 |
| Mean (ms) | 5.1440 | 0.4932 |
| Median (ms) | 4.8879 | 0.4567 |
| P95 (ms) | 6.0257 | 0.7081 |
| Max (ms) | 48.7210 | 0.9601 |

500/500 thao tác, 100/100 vòng đời, 19/19 acceptance checks PASS. Không model call, CSV reload hoặc prediction write sau khi chuẩn bị backlog. Resolved không xuất hiện trong Ranking nhưng vẫn lưu DB; khi mở lại, rank và TTR được khôi phục. Không mất ticket hoặc thay đổi trường ngoài status. Status timing bao gồm kết nối và cập nhật SQLite; không bao gồm đọc lại Ranking. Rerun chỉ đo API Auto Prediction, không đo Streamlit rerun. Một mẫu status có latency cao, chưa xác định nguyên nhân.

## 6. Kiểm thử vòng đời ticket mới (10.2)

52/52 tiêu chí PASS trên DB tạm với model thật. Sau khi dự báo 30 backlog, tạo submission hợp lệ đủ 15 features, dự báo và XAI, lưu đúng một ticket mới.

| Chỉ số | Kết quả |
|---|---|
| Ticket | INC-359F516EA8B8435F87E3658735F6D6D0 |
| TTR | 14.00432014465332 h |
| Interval | 0.38232032775879077–27.62631996154785 h |
| XAI contributions | 15 |
| Additivity error | 3.0888477340340614e-06 h |
| Prediction + XAI | 11.8911 ms |
| Lưu ticket | 7.3318 ms |
| Đọc và Ranking 31 ticket | 1.1391 ms |
| Rank ticket mới | 30/31 |

Submit lại cùng ledger không insert thêm. Open → In Progress giữ rank; Resolved còn 30 active nhưng 31 bản ghi lưu; mở lại khôi phục 31 active. Rerun không gọi model lại. Đây là kiểm thử tích hợp các hàm Backend, không phải browser E2E.

## 7. Error Handling và Data Integrity

Các unit test kiểm tra ID sai/trùng/không tồn tại, status/priority sai, SQL injection qua ID/status, TTR âm/NaN/Infinity, thiếu CSV/features, lỗi model, calibration lỗi, overflow interval, DB thiếu, backlog rỗng, cập nhật có điều kiện và chống target leakage.

Database audit bước 10.6:

| Tiêu chí | Kết quả |
|---|---|
| SQLite integrity_check | PASS |
| Không vi phạm foreign key | PASS |
| Không mất ticket | PASS |
| Không trùng ID | PASS |
| Status hợp lệ | PASS |
| Priority hợp lệ | PASS |
| Không có TTR lưu sai | PASS |
| Trường bắt buộc đã kiểm tra đầy đủ | PASS |
| Numeric fields hợp lệ | PASS |
| Phân bố status gốc giữ nguyên | PASS |
| Trạng thái dự báo gốc giữ nguyên | PASS |
| SHA256 trước/sau giống nhau | PASS |
| SHA256 khớp baseline | PASS |

13/13 PASS. DB gốc vẫn 30 ticket (15 Open, 15 In Progress), 30 TTR NULL. Đây là trạng thái chủ đích để kiểm thử khởi tạo, không phải lỗi Auto Prediction. Kiểm tra TTR lưu hợp lệ không chứng minh có dự báo trong DB gốc; dự báo đã được xác nhận riêng trên bản sao.

SHA256 gốc:

```text
ECE16B51CF4FBFAB5485FA5E32DF8C516E2AA2E8809DB9EC43F9C9A299A15A0C
```

```powershell
Get-FileHash .\data\itsm_backlog.db -Algorithm SHA256
```

## 8. Nghiệm thu API và Git (10.8)

| API | Import và danh sách tham số |
|---|---|
| predict_missing_backlog | PASS |
| rank_backlog | PASS |
| get_ranked_backlog | PASS |
| rank_in_backlog | PASS |
| update_incident_prediction | PASS |
| update_incident_status | PASS |
| interval_from_ttr | PASS |

7/7 PASS, exit code 0. Kiểm tra này xác nhận import và chữ ký tham số; hành vi API được kiểm chứng qua các test trước.

Ba commit triển khai: `63a4df2`, `7f6f030`, `05aa723`. Trước khi thêm tài liệu: 12 file thay đổi (5 mới, 7 chỉnh sửa), +2945/-179 dòng so với main tại thời điểm kiểm tra. Local và remote cùng commit `05aa7232aee6555fc43f536962826f8376160fb0`; working tree sạch; git diff check không báo lỗi.

## 9. Tổng hợp nghiệm thu

| Nhóm | Kết quả |
|---|---|
| Regression | 152/152 + 134 subtests PASS |
| Backend chuyên sâu | 107/107 + 98 subtests PASS |
| Vòng đời ticket mới | 52/52 PASS |
| Auto Prediction benchmark | 150/150 lượt dự báo |
| Ranking/Interval benchmark | 33/33 checks, 800 batch |
| Status/Rerun benchmark | 19/19 checks, 500 thao tác |
| Database audit | 13/13 PASS |
| Ranking acceptance độc lập | 8/8 PASS |
| API acceptance | 7/7 PASS |

Các số liệu không cộng dồn thành số lượng test case độc lập. Không phát hiện lỗi trong phạm vi đã kiểm thử. Hiệu năng phù hợp với quy mô backlog hiện tại trong môi trường đo, chưa phải SLA production.

## 10. Giới hạn và công việc tiếp theo

- Chưa đo statement/branch coverage; 100% pass không đồng nghĩa coverage 100%.
- Chưa đánh giá độ chính xác model mới; 150/150 là thành công thực thi, không phải accuracy.
- Khoảng dự báo danh nghĩa 90% chưa phải bảo đảm từng ticket; cần đồng bộ TASK-2 mới.
- Chưa kiểm thử tải nhiều người dùng đồng thời, browser E2E hoặc UI mới của Nam.
- SQLite chỉ lưu 6/15 features; khả năng khôi phục phụ thuộc nguồn đầy đủ theo ID.
- Các benchmark inline được ghi nhận từ Terminal, không khẳng định đã có script benchmark riêng trong repo.

Tiếp theo: hoàn thiện tài liệu, review Git, tích hợp cùng Nam, cập nhật test UI và README, đo end-to-end và nghiệm thu chung trước merge main.

**Kết luận:** Backend TASK-1 đạt nghiệm thu độc lập theo phạm vi phân công. Xem [tài liệu tích hợp](TASK1_Backend_Integration.md) để bàn giao API và checklist nghiệm thu chung.
