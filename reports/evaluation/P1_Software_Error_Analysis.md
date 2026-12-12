# Task 70 (mở rộng từ SCRUM-60): Phân tích sai số P1 và Phần mềm

## 1. Bối cảnh và phạm vi

- Trên Test, audit baseline ghi nhận P1 (n=15) MAE 17.757h, RMSE 36.200h, R²=-0.187; Phần mềm (n=38) RMSE 22.980h. P3/P4 là nhóm đối chiếu.
- Mọi quyết định mô hình và candidate chỉ dùng Train/Validation. Test không được parse/chấm candidate; script thí nghiệm chỉ dùng byte Test để tính SHA-256.
- Baseline Validation là artifact đóng băng `models/best_ttr_model.joblib`; candidate được fit trên Train. Không candidate nào đạt ngưỡng, nên không có model tối ưu được đóng gói.
- Audit ticket-level đã chấm baseline trên cả ba split cho RCA. Vì vậy Test đã được quan sát để phân tích lỗi và không còn là holdout hoàn toàn chưa từng xem; kết quả Test không được dùng để chọn candidate.

## 2. Phương pháp RCA và độ bao phủ

- `scripts/analyze_p1_software_errors.py` đánh giá artifact baseline, tạo residual và xếp hạng sai số tuyệt đối cho từng ticket.
- Audit bao phủ P1 50 ticket (Train/Validation/Test = 28/7/15) và Phần mềm 239 ticket (166/35/38). Giao P1 + Phần mềm có 4/1/2 ticket.
- Split-quality audit ghi nhận 0 ticket ID trùng và 0 ô thiếu trong 15 feature được chọn trên toàn bộ split (`data/model_splits/N34_{Train/Validation/Test}_Set.csv`).
- Baseline Test theo audit: Overall MAE/RMSE/R² 7.149h/13.635h/0.232; P1 MAE/RMSE/R² 17.757h/36.200h/-0.187; Phần mềm MAE/RMSE/R² 9.375h/22.980h/-0.034.

### Ticket sai số lớn nhất theo nhóm và split

| Nhóm audit | Split | Ticket | Priority / incident type | TTR thực tế (h) | Dự đoán baseline (h) | Sai số tuyệt đối (h) |
|---|---|---|---|---:|---:|---:|
| P1 | Train | INC002761 | P1 / Mạng lõi | 69.96 | 42.95 | 27.01 |
| P1 | Validation | INC004204 | P1 / Đường truyền | 23.70 | 34.91 | 11.21 |
| P1 | Test | INC001065 | P1 / Phần mềm | 153.50 | 19.84 | 133.66 |
| Phần mềm | Train | INC002275 | P4 / Phần mềm | 152.30 | 34.97 | 117.33 |
| Phần mềm | Validation | INC004538 | P4 / Phần mềm | 50.97 | 20.08 | 30.89 |
| Phần mềm | Test | INC001065 | P1 / Phần mềm | 153.50 | 19.84 | 133.66 |

### Đặc trưng tại thời điểm mở và giới hạn giải thích

- `INC001065` (Test, P1, Phần mềm): TTR 153.50h, dự đoán 19.84h, sai số tuyệt đối 133.66h. Feature mở ticket ghi nhận: priority=P1; incident_type=Phần mềm; region=Nam; network_layer=Ứng dụng; affected_customers=1; complexity=3; weather=Mưa; site_access=Trung bình; distance=7.0km; backlog=6; vendor_expected=0; off_hours=1.
- Các ca Software long-tail khác: `INC002275` (Train, TTR 152.30h, dự đoán 34.97h, sai số 117.33h); `INC004538` (Validation, TTR 50.97h, dự đoán 20.08h, sai số 30.89h).
- Không có missing value trong 15 feature được chọn; vấn đề không phải ô dữ liệu đầu vào bị khuyết. Schema không có root cause, diễn biến xử lý, escalation, thời lượng chờ từng bên hoặc thay đổi phạm vi ảnh hưởng sau khi mở ticket. Đây là các chiều thông tin không được ghi nhận; audit không chứng minh chúng là nguyên nhân nhân quả của sai số.
- Giao P1 + Phần mềm chỉ có 4/1/2 ticket ở Train/Validation/Test; Validation có 7 P1 tổng cộng. Kết luận riêng cho nhóm giao và hiệu quả P1 có độ bất định cao.

## 3. Thử nghiệm và so sánh trên Validation

- Đã thử trọng số P1/outlier, tương tác Priority×Complexity, Incident Type×Network Layer và Pseudo-Huber trên log1p(TTR). Candidate được so với baseline trên cùng 147 dòng Validation.
- Train OOF dùng 5-fold StratifiedKFold theo priority, shuffle=True, seed=42; chỉ là kiểm tra độ ổn định, không thay thế đánh giá độc lập theo thời gian.
- Ngưỡng định trước: P1 Validation MAE giảm ≥1.0h; Overall, Software, P2, P3/P4 MAE/RMSE không suy giảm >0.25h; P1 OOF-CV MAE phải giảm.
- Cải thiện = Baseline − Candidate; số âm nghĩa là suy giảm. Candidate tốt nhất cho P1 được báo cáo minh bạch nhưng không được xem là mô hình tối ưu đã chấp nhận.

| Metric (giờ) | Baseline | Candidate tốt nhất (chưa chấp nhận) | Cải thiện |
|---|---:|---:|---:|
| Overall MAE | 5.987 | 5.971 | +0.016 |
| Overall RMSE | 7.627 | 7.755 | -0.128 |
| P1 MAE | 5.112 | 4.425 | +0.687 |
| P1 RMSE | 6.606 | 5.897 | +0.709 |
| Software MAE | 5.828 | 5.882 | -0.054 |
| Software RMSE | 8.281 | 8.586 | -0.305 |
| P3/P4 MAE | 5.925 | 5.942 | -0.017 |

Candidate tốt nhất: `incident_x_network_layer`. P1 MAE giảm +0.687h; P1 OOF-CV delta (candidate − baseline) +0.001h; Software RMSE suy giảm 0.305h.

### Tổng hợp các candidate

| Candidate | P1 MAE | Cải thiện P1 MAE | Overall MAE | Overall RMSE | Software MAE | Software RMSE | P3/P4 MAE | P1 CV delta | Đạt ngưỡng? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| incident_x_network_layer | 4.425 | +0.687 | 5.971 | 7.755 | 5.882 | 8.586 | 5.942 | +0.001 | Không |
| both_interactions | 4.826 | +0.286 | 6.108 | 7.805 | 5.893 | 8.325 | 6.063 | -0.391 | Không |
| pseudo_huber_log1p_slope_20 | 5.246 | -0.134 | 6.048 | 7.814 | 6.013 | 8.573 | 5.970 | -0.105 | Không |
| long_tail_weight_2 | 5.441 | -0.328 | 6.062 | 7.807 | 5.908 | 8.411 | 5.942 | +0.177 | Không |
| p1_weight_2 | 5.591 | -0.479 | 6.130 | 7.850 | 6.085 | 8.705 | 6.014 | +0.107 | Không |
| pseudo_huber_log1p_slope_10 | 5.591 | -0.479 | 6.025 | 7.763 | 6.003 | 8.632 | 5.908 | -0.146 | Không |
| pseudo_huber_log1p_slope_5 | 6.067 | -0.955 | 6.161 | 7.841 | 5.917 | 8.392 | 5.975 | -0.328 | Không |
| p1_and_tail_weight_2 | 6.120 | -1.008 | 6.291 | 7.912 | 6.180 | 8.573 | 6.177 | -0.202 | Không |
| priority_x_complexity | 6.207 | -1.094 | 5.974 | 7.634 | 6.004 | 8.494 | 5.869 | -0.889 | Không |
| long_tail_weight_4 | 6.726 | -1.614 | 6.335 | 8.132 | 5.997 | 8.492 | 6.124 | +0.264 | Không |
| p1_weight_4 | 7.052 | -1.940 | 6.307 | 7.993 | 6.193 | 8.731 | 6.136 | -0.261 | Không |

### Kết luận Validation

- Candidate đứng đầu giảm P1 MAE/RMSE, nhưng Overall MAE chỉ tốt hơn 0.016h và Overall RMSE xấu hơn 0.128h; Software MAE xấu hơn 0.054h, Software RMSE xấu hơn 0.305h; P3/P4 MAE xấu hơn 0.017h.
- Không candidate nào đạt đồng thời các ngưỡng. Giữ baseline; không đóng gói candidate.

## 4. Đánh giá cuối trên Test

- Không có candidate được chấp nhận trên Validation, do đó không chạy candidate trên Test và không có so sánh Baseline–Optimized cuối cùng trên Test.
- Đây là quyết định có chủ đích để không chọn candidate chỉ nhằm tạo bảng Test. Test baseline đã được dùng cho RCA nên cần nêu rõ giới hạn holdout.


Dữ liệu xuất từ `reports/evaluation/test_model_comparison.csv` trên tập `Test` ($n = 147$, `target_ttr_hours`):

| Model | Split | n | MAE_hours | RMSE_hours | R2 |
|---|---:|---:|---:|---:|---:|
| Dummy Regressor (mean) | Test | 147 | 10.277391 | 15.560960 | -0.000015 |
| Mean Predictor | Test | 147 | 10.277391 | 15.560960 | -0.000015 |
| Linear Regression | Test | 147 | 7.546328 | 13.706323 | 0.224153 |
| Random Forest (random_forest_ttr.joblib) | Test | 147 | 7.987770 | 14.406073 | 0.142912 |
| XGBoost v1 (best_ttr_model_v1.joblib) | Test | 147 | 7.966848 | 14.443484 | 0.138455 |
| Log-Target XGBoost v2 Default (best_ttr_model_log1p.joblib) | Test | 147 | 7.317999 | 13.746006 | 0.219654 |
| Log-Target XGBoost v2 Tuned (best_ttr_model.joblib) | Test | 147 | 7.149416 | 13.634946 | 0.232213 |

## 5. Giới hạn và kết luận Task 70 (SCRUM-60)

- RCA cho thấy underprediction rõ ở các long-tail, đặc biệt `INC001065`; nhưng không thể quy kết chắc chắn do thiếu thông tin cụ thể khi mở ticket. Nhận định về thông tin không được ghi nhận là giới hạn schema, không phải kết quả nhân quả.
- Dữ liệu synthetic, P1 Validation n=7, và P1 + Phần mềm Validation n=1 giới hạn suy luận. Mức giảm P1 MAE 0.687h trên Validation chưa được CV củng cố.
- Đã hoàn thành script phân tích, audit theo từng ticket, thí nghiệm Train/Validation và bảng đối chiếu artifact Test (`test_model_comparison.csv`). Kết quả khoa học hiện tại là chưa có candidate đủ bằng chứng; giữ baseline (`models/best_ttr_model.joblib`) và không tuyên bố cải thiện P1.

## 6. Tái lập

- Commit nền `711765068e7e0321ab12908dc8d1ee002b41c28b` (các thay đổi trong worktree có thể chưa commit); Python 3.10.11; numpy 2.2.6; pandas 2.3.3; scikit-learn 1.7.2; xgboost 3.2.0; joblib 1.6.0.
- Chia dữ liệu trong `src/N34_SCRUM31_split_data.py` theo chronological 70/15/15, `open_time` rồi tie-break `ticket_id`; số dòng Train/Validation/Test = 687/147/147. Train dùng fit; Validation lựa chọn; Test ngoài lựa chọn candidate.
- Seed `42`; target `target_ttr_hours`, fit trên log1p và inverse bằng expm1. Baseline `XGBoost_Log1p`; hyperparameters `{'n_estimators': 300, 'max_depth': 4, 'learning_rate': 0.1, 'reg_alpha': 1.0, 'reg_lambda': 10.0, 'min_child_weight': 5, 'gamma': 0.5, 'subsample': 0.8, 'colsample_bytree': 0.8}`.
- Candidate tốt nhất nhưng chưa chấp nhận: `incident_x_network_layer`, thêm tương tác `incident_type × network_layer` dạng categorical; tham số `{'n_estimators': 300, 'max_depth': 4, 'learning_rate': 0.1, 'reg_alpha': 1.0, 'reg_lambda': 10.0, 'min_child_weight': 5, 'gamma': 0.5, 'subsample': 0.8, 'colsample_bytree': 0.8, 'random_state': 42, 'n_jobs': -1, 'verbosity': 0}`. Không lưu artifact candidate.
- Features: `incident_type`, `priority`, `region`, `network_layer`, `service_type`, `incident_source`, `impact_scope`, `affected_customers_est_at_open`, `complexity_est_at_open`, `weather_at_open`, `site_access_at_open`, `distance_to_site_km_est_at_open`, `team_backlog_at_open`, `vendor_support_expected_at_open`, `is_off_hours_at_open`.
- Chạy trong PowerShell/venv: `& .\.venv\Scripts\Activate.ps1; python scripts\analyze_p1_software_errors.py` rồi `python scripts\experiment_p1_software_improvements.
- Audit CSV: `p1_ticket_error_audit.csv`, `software_ticket_error_audit.csv`, `p1_software_split_summary.csv`, `p1_software_split_quality.csv`; kết quả thử nghiệm: `p1_software_improvement_experiments.csv`; đối chiếu Test: `test_model_comparison.csv` trong `reports/evaluation/`.

| Tệp | SHA-256 |
|---|---|
| Train CSV | `1B3C4CCF9182BFFE5319C018C1F67F0E8FB6030A57CD3BBD73CA01084F125ADB` |
| Validation CSV | `7B7CD690BC1A7839D9C06A7C0756232C46B002CE379CB209F3FAF0505185F99F` |
| Test CSV (checksum only; not parsed/scored) | `F6A8CEB251ADC0455DC9320DDC6D1F73014D1601A927DD5AA515A17DFA90C825` |
| Baseline artifact | `A6345EA9524CBBEE4A4501569C5FC044F04559B6D7C1C12EAAD1BBC497284A7E` |
| Split-generation script | `B66746A79574904090A93699ADEF8531292E034D47E607C3088F9AA47C297A7C` |
| RCA script | `D522C9EB7EDCA34EE8E9C2D2FCB70497E56BD33CAA5A881D97103E101F1DCCB4` |
| Experiment script | `D3EB0439695930BC48261CEEBCCF67CE26A2AFF4AD6841331D23A0CA5D93D1D0` |
| Report generator | `5033D78776A9BDA3D79EC60388A8FCA12157685E90610A7E7C652D57DC2ECD6B` |
| Experiment results CSV | `F6ED95913F67C81C1AA690AE789F10AF12BC865147BF4621D8331A042379445D` |
| P1 audit | `96DD222E92681C6A68D1A05145EF2C45EEC0BE5444B73F86C45456255C579346` |
| Software audit | `EE9DD11394E2F12F7DED6AA047BB2CAA1B40AB03F2DFEEF2BC4A56E7CB65C1A5` |
| Split summary | `763FF151EA6CBE22034A26F8935CB8155678BC2E59DC0E548B5DA130D2733606` |
| Split quality | `4201B43A9614A1FB7232EE1D562E1FD2D3509F71C97A1CDFC9EF74AFADEEAD2A` |