# TASK-2 — Log-Target XGBoost và khoảng dự báo động

## Kết quả

| Hạng mục | Trạng thái |
|---|---|
| Train/fit target `log1p(TTR)` | Hoàn thành |
| Inverse `expm1` khi dự báo giờ | Hoàn thành |
| Regularization tuning | Hoàn thành |
| Frozen Test benchmark | Hoàn thành |
| Khoảng dự báo động theo Priority/Incident Type | Hoàn thành |
| Fallback global/priority/incident | Hoàn thành |
| SHAP/XAI additivity | Hoàn thành |
| Artifact mặc định mới | `models/best_ttr_model.joblib` |
| Artifact XGBoost v1 dự phòng | `models/best_ttr_model_v1.joblib` |

## Hyperparameters tốt nhất

Candidate Validation tốt nhất:

- `n_estimators=300`
- `max_depth=4`
- `learning_rate=0.10`
- `reg_alpha=1.0`
- `reg_lambda=10.0`
- `min_child_weight=5`
- `gamma=0.5`
- `subsample=0.8`
- `colsample_bytree=0.8`

## Metric

| Tập | MAE | RMSE | R² |
|---|---:|---:|---:|
| Validation — candidate | 5.9868 | 7.6271 | 0.6019 |
| Test — candidate | 7.1494 | 13.6349 | 0.2322 |
| Test — XGBoost v1 | 7.9668 | 14.4435 | 0.1385 |

Cải thiện candidate trên frozen Test:

- MAE: `7.9668 → 7.1494` giờ
- RMSE: `14.4435 → 13.6349` giờ
- R²: `0.1385 → 0.2322`
- P1 MAE: `20.2659 → 17.7573` giờ

## Khoảng dự báo động

Calibration lấy 90% residual quantile trên Validation. Adapter ưu tiên:

1. `(priority, incident_type)` nếu đủ ít nhất 5 mẫu
2. `priority`
3. `incident_type`
4. toàn bộ Validation

Thông tin calibration nằm trong artifact tại `interval_calibration`. UI chỉ hiển thị interval là danh nghĩa 90%, không mô tả là xác suất bảo đảm từng ticket.

## XAI

Model log-transform được kiểm tra bằng native XGBoost contribution. Trong log artifact, đóng góp được quy đổi sang đơn vị giờ bằng phân rã thang đổi tuyến tính dọc cộng log và giữ điều kiện:

`base giờ + tổng đóng góp giờ ≈ TTR dự báo`

Sai số additivity ≤ 0.001 giờ trong smoke-test và unittest.

## Lệnh tái tạo/kiểm tra

```powershell
python scripts/train_log_target_xgb.py
python scripts/evaluate_log_target_xgb_test.py
python scripts/validate_environment.py
python -m unittest discover -s tests -v
```

Lưu ý: không chạy lại `evaluate_log_target_xgb_test.py` sau khi xem kết quả rồi tune theo Test. Script Test là checkpoint đã frozen.
