# TASK-4 — Tài liệu bàn giao Form, Prediction & XAI

**Dự án:** N3.4 – Incident Resolution Time Prediction | **Ngày:** 21/11/2026

**Bàn giao:** Long → Nam (Dashboard & Active Backlog)

**Nhánh:** `feature/TASK-4-prediction-xai`

**Trạng thái:** Kiểm thử độc lập đạt; chờ tích hợp và nghiệm thu toàn ứng dụng.

## 1. Phạm vi và danh sách file

| File | Vai trò |
|---|---|
| `dashboard/incident_form.py` | Form 15 đặc trưng, validation, tạo submission |
| `dashboard/prediction_adapter.py` | Dự báo thật, khoảng dự báo, điều phối XAI |
| `src/explanation_service.py` | TreeSHAP cho từng ticket, gom về 15 đặc trưng |
| `tests/test_incident_form.py` | 5 unit test |
| `tests/test_prediction_adapter.py` | 7 unit test |
| `tests/test_explanation_service.py` | 5 unit test |
| `preview_form.py` | Trang thử form (không ghi DB) |
| `dev_preview_prediction.py` | Trang thử dự báo và XAI (không ghi DB) |

Nam phụ trách `app.py`, `dashboard/results.py`, `dashboard/backlog.py`, `requirements.txt`, `README.md`, lưu SQLite và hàng đợi. Không sao chép logic form/model sang module giao diện. Hai file preview chỉ phục vụ kiểm thử, không phải entry point chính thức.

## 2. Môi trường và dữ liệu phụ thuộc

Chạy tại thư mục gốc repo bằng PowerShell:

```powershell
# Nếu chưa có môi trường ảo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install streamlit
python -m unittest discover -s tests -v
python -m streamlit run dev_preview_prediction.py
```

Môi trường đã kiểm thử: Python 3.10.11; joblib 1.6.0; numpy 2.2.6; pandas 2.3.3; scikit-learn 1.7.2; Streamlit 1.65.0; XGBoost 3.2.0. Nam bổ sung Streamlit vào requirements và thống nhất phiên bản tương thích artifact với TASK-3. Không cần cài `shap`, `numba`, `llvmlite`: TreeSHAP sử dụng XGBoost native.

Các file cần có: `src/prediction_service.py`, `models/best_ttr_model.joblib`, `data/N34_Validation_Set.csv`, `src/db_manager.py`, `src/db_setup.py`, `data/itsm_backlog.db` (hoặc khởi tạo bằng db_setup theo hướng dẫn TASK-2). Không ghi đè model hoặc DB khi tích hợp.

## 3. API bàn giao

```python
from dashboard.incident_form import render_incident_form, LABELS
from dashboard.prediction_adapter import (
    prepare_prediction, predict_incident, predict_incident_with_explanation
)
from src.explanation_service import explain_incident
```

| Hàm | Hợp đồng |
|---|---|
| `render_incident_form()` | Trả dict submission hợp lệ khi submit; None nếu chưa submit hoặc dữ liệu sai (form tự báo lỗi) |
| `prepare_prediction()` | Làm nóng model và cache bán kính khoảng dự báo; trả float |
| `predict_incident(features)` | Trả TTR và khoảng dự báo; không ghi DB |
| `predict_incident_with_explanation(features)` | Trả TTR, khoảng dự báo và XAI; hàm nên dùng trong app chính |
| `explain_incident(features, predicted_ttr=None)` | Trả giải thích TreeSHAP; adapter đã gọi sẵn, UI không cần gọi lại |

### 3.1. Submission

Ví dụ cấu trúc hợp lệ (ID/thời gian minh họa; form tạo tự động UUID và thời gian UTC+7):

```python
submission = {
    "submission_id": "example-id",
    "ticket_id": "INC-EXAMPLE-ID",
    "open_time": "2026-11-21 13:45:14",
    "priority": "P1",
    "features": {
        "incident_type": "Phần mềm",
        "priority": "P1",
        "region": "Bắc",
        "network_layer": "Ứng dụng",
        "service_type": "Cloud",
        "incident_source": "Nhân viên kỹ thuật",
        "impact_scope": "Cục bộ",
        "affected_customers_est_at_open": 252,
        "complexity_est_at_open": 3,
        "weather_at_open": "Bình thường",
        "site_access_at_open": "Dễ",
        "distance_to_site_km_est_at_open": 12.0,
        "team_backlog_at_open": 5,
        "vendor_support_expected_at_open": 1,
        "is_off_hours_at_open": 1,
    },
}
```

Chỉ truyền `submission["features"]` vào adapter. Không truyền `target_ttr_hours`, `resolved_at`, ID, status hoặc metadata. Pipeline tự tiền xử lý; không one-hot lần nữa. Các lựa chọn phân loại lấy từ `CATEGORIES` trong form; số khách hàng và backlog là số nguyên không âm, độ phức tạp là số nguyên 1–5, khoảng cách là số không âm hữu hạn, hai cờ nhị phân là 0/1.

### 3.2. Prediction và explanation

```python
prediction = predict_incident_with_explanation(submission["features"])
```

| Key | Kiểu / ý nghĩa |
|---|---|
| `ttr_hours` | float, TTR dự báo không âm |
| `lower_hours`, `upper_hours` | float, cận dưới và trên |
| `interval_method` | Chuỗi tên phương pháp |
| `explanation` | dict hoặc None nếu XAI lỗi |
| `explanation_error` | None hoặc thông báo lỗi XAI |

Trong `explanation` có `method`, `base_value_hours`, `reconstructed_ttr_hours`, `additivity_error_hours` và `contributions` (list gồm 15 dict, sắp xếp giảm dần theo độ lớn tuyệt đối). Mỗi dict có `feature`, `value`, `contribution_hours`. Không có key `direction` sẵn; UI tự suy ra từ dấu đóng góp.

## 4. Hiển thị kết quả

KPI TTR và cận hiển thị 2 chữ số thập phân, nhưng giữ nguyên độ chính xác khi lưu DB. Priority P1–P4 thể hiện mức khẩn cấp, độc lập với nhóm TTR.

| Điều kiện TTR (giờ) | Badge |
|---|---|
| < 12 | 🟢 Xử lý nhanh |
| 12 đến 24 (bao gồm hai đầu) | 🟡 Trung bình |
| > 24 | 🔴 Phức tạp |

Phân nhóm bằng số gốc, không dùng số đã làm tròn. Khoảng dự báo là phân vị sai số tuyệt đối từ Validation, danh nghĩa 90%, bán kính q = 13.62199981689453 giờ ở lần kiểm thử. Với n mẫu, q lấy tại hạng ceil((n+1)×0.90); khoảng = [max(0,TTR−q), TTR+q]. Không gọi đây là bảo đảm 90% cho từng ticket hay độ chính xác model. Không dùng Test để hiệu chỉnh.

### XAI

Model XGBoost `reg:squarederror` kết hợp ColumnTransformer tạo 43 đặc trưng sau biến đổi. Native `pred_contribs=True` trả 44 giá trị gồm bias; các đóng góp one-hot được cộng về 15 đặc trưng gốc. Kiểm tra base + tổng đóng góp khớp TTR với sai số tuyệt đối ≤ 0.001 giờ.

Gợi ý đoạn hiển thị trong `dashboard/results.py` (không gọi model):

```python
import pandas as pd
import streamlit as st
from dashboard.incident_form import LABELS


def render_explanation(prediction):
    exp = prediction.get("explanation")
    if exp is None:
        st.warning("Chưa có giải thích: " + str(prediction.get("explanation_error")))
        return
    st.subheader("Giải thích dự báo – TreeSHAP")
    st.write(f"Giá trị cơ sở: {exp['base_value_hours']:.2f} giờ")
    df = pd.DataFrame(exp["contributions"])
    df["Yếu tố"] = df["feature"].map(LABELS).fillna(df["feature"])
    df["Chiều tác động"] = df["contribution_hours"].map(
        lambda x: "Tăng TTR" if x > 0 else ("Giảm TTR" if x < 0 else "Không đổi")
    )
    st.bar_chart(df, x="Yếu tố", y="contribution_hours",
                 color="Chiều tác động", horizontal=True)
    st.dataframe(df[["Yếu tố", "value", "contribution_hours", "Chiều tác động"]],
                 hide_index=True)
    st.caption("Đóng góp so với giá trị cơ sở; không phải quan hệ nhân quả.")
```

Ví dụ từ preview thực tế: cần hỗ trợ nhà cung cấp +5.1656 giờ, ngoài giờ +0.702 giờ, tiếp cận hiện trường dễ −1.4515 giờ. Đây là đóng góp của model cho ticket cụ thể, không phải tác động nhân quả hay quy tắc cố định cho mọi ticket.

## 5. Luồng tích hợp Streamlit và SQLite

Luồng: warm-up → form submit hợp lệ → dự báo/XAI → lưu ticket một lần → đọc backlog → xếp hạng → hiển thị và highlight. Khi rerun không submit, chỉ dùng kết quả đã lưu trong `st.session_state`; không gọi model hay insert lại.

Quan trọng: TASK-3 có hàm tạo incident kèm persistence; không dùng hàm đó nếu Nam tự lưu bằng `insert_new_incident`, tránh ghi hai lần. Adapter bàn giao chỉ dự báo, không ghi SQLite.

Ví dụ khung tích hợp tham khảo (Nam ghép vào app của mình, không phải file app chính thức đã nghiệm thu):

```python
import streamlit as st
from dashboard.incident_form import render_incident_form
from dashboard.prediction_adapter import prepare_prediction, predict_incident_with_explanation
from src.db_manager import insert_new_incident, get_active_incidents

st.set_page_config(layout="wide")
try:
    prepare_prediction()
except Exception as exc:
    st.error(f"Không thể chuẩn bị model: {exc}")
    st.stop()

left, right = st.columns(2)
with left:
    submission = render_incident_form()

if submission is not None:
    st.session_state.pop("task4_result", None)
    sid = submission["submission_id"]
    try:
        prediction = predict_incident_with_explanation(submission["features"])
    except Exception as exc:
        st.error(f"Dự báo thất bại: {exc}")
    else:
        state = {"submission": submission, "prediction": prediction,
                 "saved": False, "save_error": None}
        st.session_state["task4_result"] = state
        saved_ids = st.session_state.setdefault("task4_saved_ids", set())
        if sid not in saved_ids:
            f = submission["features"]
            payload = {k: f[k] for k in (
                "priority", "incident_type", "region", "network_layer",
                "affected_customers_est_at_open", "team_backlog_at_open"
            )}
            payload.update(ticket_id=submission["ticket_id"],
                           open_time=submission["open_time"], status="Open",
                           predicted_ttr_hours=prediction["ttr_hours"])
            try:
                insert_new_incident(payload)
            except Exception as exc:
                state["save_error"] = str(exc)
            else:
                saved_ids.add(sid)
                state["saved"] = True
        else:
            state["saved"] = True

with right:
    state = st.session_state.get("task4_result")
    if state:
        p = state["prediction"]
        st.metric("TTR dự báo", f"{p['ttr_hours']:.2f} giờ")
        if not state["saved"]:
            st.warning(f"Dự báo thành công nhưng chưa lưu DB: {state['save_error']}")
    # Nam bổ sung render_prediction và render_explanation tại đây.
    try:
        backlog = get_active_incidents()
    except Exception as exc:
        st.error(f"Không thể đọc backlog: {exc}")
    else:
        order = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
        backlog.sort(key=lambda r: (order.get(r["priority"], 99),
                                    r["open_time"], r["ticket_id"]))
        for i, row in enumerate(backlog, 1):
            row["position"] = i
        highlight_id = (state["submission"]["ticket_id"]
                        if state and state["saved"] else None)
        # Nam render bảng, highlight theo highlight_id và hiện vị trí i/N.
```

DB phải được khởi tạo trước; không seed lại mỗi lần rerun. `submission_id` chống ghi lặp trong session, `ticket_id` là khóa chính chống trùng ở DB; nếu lỗi ID trùng không được tự coi đã lưu thành công. Nếu triển khai retry, dùng lại ID cũ và kiểm tra bản ghi tương ứng. Không lưu toàn bộ features vào schema hiện tại; chỉ ánh xạ các cột DB hỗ trợ. Khi DB lỗi vẫn giữ kết quả dự báo, không báo vị trí ticket chưa lưu. Backlog rỗng: thông báo chưa có sự cố. TTR null của ticket cũ hiển thị chưa dự báo, không tự điền bằng TTR thực tế.

Quy tắc hàng đợi theo phân công TASK-4: Priority P1→P4, sau đó open_time, rồi ticket_id. Hàm DB trả thứ tự thời gian, nên cần sort lại ở UI. TASK-3 có thể có quy tắc scoring khác; nếu leader yêu cầu dùng scoring TASK-3, hai bên cần thống nhất lại trước nghiệm thu, không hiển thị hai thứ hạng mâu thuẫn.

## 6. Kết quả kiểm thử đã ghi nhận

Nguồn: output PowerShell và preview chạy trên máy Long ngày 21/11/2026. Đây không phải kết quả đo lại trên máy Nam.

| Nhóm unit test | Pass |
|---|---:|
| DB Manager | 9/9 |
| Prediction Service | 5/5 |
| Incident Form | 5/5 |
| Prediction Adapter | 7/7 |
| Explanation Service | 5/5 |
| Tổng | 31/31 |

| Benchmark Validation | Kết quả |
|---|---:|
| Mẫu thành công / tổng | 147/147 |
| Mẫu lỗi | 0 |
| Warm-up | 2.858 s |
| Trung bình | 11.750 ms |
| Median | 10.342 ms |
| P95 | 15.068 ms |
| Max | 49.383 ms |
| Mẫu dưới 1 giây | 147/147 |
| Sai số cộng SHAP lớn nhất | 5.5139593314379454e-05 giờ |
| Additivity check | True |
| Coverage trên Validation | 91.16% (134/147) |
| SHA-256 DB trước/sau benchmark giống nhau | True |

Lưu ý: coverage tính trên chính tập dùng hiệu chỉnh, không phải đánh giá độc lập. Benchmark chỉ đo adapter + XAI sau warm-up; chưa bao gồm ghi/đọc DB và render browser. Không tuyên bố đã đạt DoD end-to-end dưới 1 giây trước khi tích hợp.

## 7. Checklist nghiệm thu cùng Nam

- [ ] Nhận đủ module và model, chạy lại 31 unit test (và test mới của Nam).
- [ ] `python -m streamlit run app.py` khởi chạy localhost.
- [ ] Form đủ 15 trường; input thiếu/sai không gọi model, không ghi DB.
- [ ] KPI, Priority, khoảng dự báo, tên phương pháp và TreeSHAP hiển thị đúng.
- [ ] Badge đúng ở 11.99, 12, 24, 24.01 giờ.
- [ ] Một submit hợp lệ tạo đúng một ticket Open có predicted_ttr_hours; dùng DB thử riêng khi kiểm tra.
- [ ] Rerun không dự báo lại, không ghi lại; highlight đúng ticket_id; vị trí đúng thứ tự hàng đợi.
- [ ] DB lỗi hoặc rỗng không làm app dừng; XAI lỗi vẫn giữ TTR và khoảng dự báo.
- [ ] Đo end-to-end từ submit tới kết quả và hàng đợi cập nhật trên máy demo sau warm-up; ghi số lần đo và thời gian thực tế, xác nhận < 1 giây.
- [ ] README và requirements được cập nhật, PR review và merge theo quy trình nhóm.

## 8. Bàn giao Git

Long commit các module, test và tài liệu này trên branch `feature/TASK-4-prediction-xai`; Nam nhận commit/branch theo quy trình nhóm để tích hợp. Không commit `.venv`, `__pycache__`, file DB phát sinh khi thử nghiệm hoặc thay đổi ngoài phạm vi. Không merge main trước khi thống nhất với nhóm. Hai file preview có thể giữ trên branch để demo hoặc thống nhất loại khỏi PR chính.

**Kết luận:** Phần Form, Prediction, khoảng dự báo và XAI đã kiểm thử độc lập thành công. Phần lưu DB, giao diện chính, hàng đợi và nghiệm thu hiệu năng end-to-end còn cần tích hợp cùng Nam.
