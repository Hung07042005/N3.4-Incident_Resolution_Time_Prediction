"""SCRUM-47: Independent Quality, Dynamic Interval & Regression Test for Model v2 (SCRUM-44)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard import prediction_adapter
from src import prediction_service

TEST_SET_CANDIDATES = (
    ROOT / "data" / "N34_Test_Set.csv",
    ROOT / "data" / "model_splits" / "N34_Test_Set.csv",
)
REPORT_XLSX_PATH = ROOT / "reports" / "evaluation" / "Model_v2_Quality_Report.xlsx"

# Baseline & acceptance thresholds defined in SCRUM-47
V1_BASELINE_MAE = 7.97
V1_BASELINE_RMSE = 14.44
TARGET_MAX_MAE = 7.50
TARGET_MAX_RMSE = 12.50
TARGET_MIN_COVERAGE = 0.85


def resolve_test_set_path() -> Path:
    for path in TEST_SET_CANDIDATES:
        if path.is_file():
            return path
    raise FileNotFoundError(
        "Không tìm thấy file tập Test tại các đường dẫn dự kiến: "
        + ", ".join(str(p) for p in TEST_SET_CANDIDATES)
    )


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    errors = y_true - y_pred
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(errors ** 2)))
    ss_res = float(np.sum(errors ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = float(1.0 - ss_res / ss_tot) if ss_tot > 0 else float("nan")
    return {"mae": mae, "rmse": rmse, "r2": r2}


def evaluate_test_set(df: pd.DataFrame) -> pd.DataFrame:
    records = []
    for idx, row in df.iterrows():
        features = {col: row[col] for col in prediction_service.FEATURE_COLUMNS}
        actual = float(row["target_ttr_hours"])
        pred_result = prediction_adapter.predict_incident(features)

        pred = float(pred_result["ttr_hours"])
        lower = float(pred_result["lower_hours"])
        upper = float(pred_result["upper_hours"])
        radius = prediction_adapter.dynamic_radius(
            str(features["priority"]),
            str(features["incident_type"]),
        )
        covered = lower <= actual <= upper

        records.append(
            {
                "STT": idx + 1,
                "Mã sự cố": row["ticket_id"] if "ticket_id" in df.columns else f"TEST-{idx + 1:03d}",
                "Mức độ ưu tiên": str(features["priority"]),
                "Loại sự cố": str(features["incident_type"]),
                "Lớp mạng": str(features["network_layer"]),
                "TTR thực tế (giờ)": round(actual, 4),
                "TTR dự báo (giờ)": round(pred, 4),
                "Sai số tuyệt đối (giờ)": round(abs(actual - pred), 4),
                "Bán kính động (giờ)": round(radius, 4),
                "Cận dưới Lower (giờ)": round(lower, 4),
                "Cận trên Upper (giờ)": round(upper, 4),
                "Độ rộng khoảng (giờ)": round(upper - lower, 4),
                "Nằm trong khoảng": "Đạt" if covered else "Ngoài khoảng",
                "Phương pháp khoảng tin cậy": pred_result.get("interval_method", ""),
                "_is_covered": covered,
            }
        )
    return pd.DataFrame(records)


def build_group_summary(eval_df: pd.DataFrame) -> pd.DataFrame:
    def _agg(col_name: str, group_label: str) -> pd.DataFrame:
        grouped = (
            eval_df.groupby(col_name, as_index=False)
            .agg(
                **{
                    "Số lượng sự cố": ("TTR thực tế (giờ)", "count"),
                    "TTR thực tế TB (giờ)": ("TTR thực tế (giờ)", "mean"),
                    "TTR dự báo TB (giờ)": ("TTR dự báo (giờ)", "mean"),
                    "MAE (giờ)": ("Sai số tuyệt đối (giờ)", "mean"),
                    "Bán kính động TB (giờ)": ("Bán kính động (giờ)", "mean"),
                    "Độ rộng khoảng TB (giờ)": ("Độ rộng khoảng (giờ)", "mean"),
                    "Tỷ lệ bao phủ (%)": ("_is_covered", lambda s: round(float(s.mean()) * 100.0, 2)),
                }
            )
            .rename(columns={col_name: "Giá trị nhóm"})
        )
        grouped.insert(0, "Phân nhóm theo", group_label)
        for num_col in (
            "TTR thực tế TB (giờ)",
            "TTR dự báo TB (giờ)",
            "MAE (giờ)",
            "Bán kính động TB (giờ)",
            "Độ rộng khoảng TB (giờ)",
        ):
            grouped[num_col] = grouped[num_col].round(4)
        return grouped

    return pd.concat(
        [
            _agg("Mức độ ưu tiên", "Mức độ ưu tiên"),
            _agg("Loại sự cố", "Loại sự cố"),
        ],
        ignore_index=True,
    )


def style_workbook(xlsx_path: Path) -> None:
    """Apply clean header styling, column widths, and PASS/FAIL highlights."""
    wb = load_workbook(xlsx_path)
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    pass_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
    pass_font = Font(color="375623", bold=True)
    fail_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    fail_font = Font(color="C00000", bold=True)

    for ws in wb.worksheets:
        ws.freeze_panes = "A2"
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for col_cells in ws.columns:
            col_letter = col_cells[0].column_letter
            max_len = max(len(str(c.value or "")) for c in col_cells)
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 70)

        for row in ws.iter_rows(min_row=2):
            for cell in row:
                val = str(cell.value or "").strip().upper()
                if val in {"PASS", "ĐẠT"}:
                    cell.fill = pass_fill
                    cell.font = pass_font
                    cell.alignment = Alignment(horizontal="center")
                elif val in {"FAIL", "NGOÀI KHOẢNG"}:
                    cell.fill = fail_fill
                    cell.font = fail_font
                    cell.alignment = Alignment(horizontal="center")

    wb.save(xlsx_path)


def run_all_checks() -> None:
    test_path = resolve_test_set_path()
    raw_df = pd.read_csv(test_path)
    artifact = prediction_service._load_model_artifact()

    # Warm up adapter (same entry point as Streamlit app)
    calibration_r = prediction_adapter.prepare_prediction()

    eval_df = evaluate_test_set(raw_df)
    y_true = eval_df["TTR thực tế (giờ)"].to_numpy(dtype=float)
    y_pred = eval_df["TTR dự báo (giờ)"].to_numpy(dtype=float)
    metrics = compute_regression_metrics(y_true, y_pred)
    coverage_rate = float(eval_df["_is_covered"].mean())
    covered_count = int(eval_df["_is_covered"].sum())
    total_count = len(eval_df)

    test_cases = []

    def record(tc_id: str, group: str, scenario: str, passed: bool, evidence: str) -> None:
        test_cases.append(
            {
                "Mã Test Case": tc_id,
                "Nhóm kiểm thử": group,
                "Kịch bản kiểm thử": scenario,
                "Kết quả": "PASS" if passed else "FAIL",
                "Kết quả thực tế / Bằng chứng": evidence,
            }
        )

    # 1. Error Metrics & Inverse Transform
    target_transform = artifact.get("target_transform")
    record(
        "TC-V2-01",
        "1. Chỉ số sai số",
        "Nạp đủ 147 sự cố tập Test & xác nhận cấu hình Log-Target (log1p)",
        total_count == 147 and target_transform == "log1p",
        f"Số dòng={total_count} ({test_path.name}), target_transform={target_transform!r}, bán kính tổng Validation={calibration_r:.4f}h",
    )

    mae_delta = V1_BASELINE_MAE - metrics["mae"]
    record(
        "TC-V2-02",
        "1. Chỉ số sai số",
        f"MAE giảm từ {V1_BASELINE_MAE:.2f}h xuống <= {TARGET_MAX_MAE:.2f}h",
        metrics["mae"] <= TARGET_MAX_MAE,
        f"MAE={metrics['mae']:.4f}h (cải thiện so với v1: {mae_delta:+.4f}h, R2={metrics['r2']:.4f})",
    )

    rmse_delta = V1_BASELINE_RMSE - metrics["rmse"]
    record(
        "TC-V2-03",
        "1. Chỉ số sai số",
        f"RMSE giảm từ {V1_BASELINE_RMSE:.2f}h xuống <= {TARGET_MAX_RMSE:.2f}h",
        metrics["rmse"] <= TARGET_MAX_RMSE,
        f"RMSE={metrics['rmse']:.4f}h (cải thiện so với v1: {rmse_delta:+.4f}h)",
    )

    min_pred = float(np.min(y_pred))
    all_finite = bool(np.isfinite(y_pred).all())
    easiest_row = {col: raw_df.iloc[0][col] for col in prediction_service.FEATURE_COLUMNS}
    easiest_row.update(
        {
            "priority": "P4",
            "incident_type": "Thiết bị đầu cuối",
            "affected_customers_est_at_open": 1,
            "complexity_est_at_open": 1,
            "distance_to_site_km_est_at_open": 0.0,
            "team_backlog_at_open": 0,
            "vendor_support_expected_at_open": 0,
            "is_off_hours_at_open": 0,
        }
    )
    edge_pred = prediction_service.predict_incident_ttr(easiest_row)
    record(
        "TC-V2-04",
        "1. Biến đổi ngược",
        "Inverse Transform không sinh TTR âm (< 0) và luôn hữu hạn",
        all_finite and min_pred >= 0.0 and math.isfinite(edge_pred) and edge_pred >= 0.0,
        f"TTR nhỏ nhất tập Test={min_pred:.4f}h, lớn nhất={float(np.max(y_pred)):.4f}h, ca biên đơn giản={edge_pred:.4f}h",
    )

    # 2. Dynamic Prediction Interval [Lower, Upper]
    p1_width = float(eval_df.loc[eval_df["Mức độ ưu tiên"] == "P1", "Độ rộng khoảng (giờ)"].mean())
    p34_width = float(eval_df.loc[eval_df["Mức độ ưu tiên"].isin(["P3", "P4"]), "Độ rộng khoảng (giờ)"].mean())
    unique_radii = int(eval_df["Bán kính động (giờ)"].nunique())
    p1_core_radius = prediction_adapter.dynamic_radius("P1", "Mạng lõi")
    p4_device_radius = prediction_adapter.dynamic_radius("P4", "Thiết bị đầu cuối")
    adaptive_ok = unique_radii > 1 and (p1_width > p34_width or p1_core_radius > p4_device_radius)
    record(
        "TC-V2-05",
        "2. Khoảng tin cậy động",
        "Tính thích ứng: P1/Mạng lõi có khoảng rộng hơn P3-P4/Thiết bị đầu cuối",
        adaptive_ok,
        (
            f"Số mức bán kính={unique_radii}; độ rộng TB P1={p1_width:.2f}h vs P3/P4={p34_width:.2f}h; "
            f"bán kính(P1, Mạng lõi)={p1_core_radius:.2f}h vs bán kính(P4, Thiết bị đầu cuối)={p4_device_radius:.2f}h"
        ),
    )

    record(
        "TC-V2-06",
        "2. Khoảng tin cậy động",
        f"Tỷ lệ bao phủ thực nghiệm (Coverage Rate) trên 147 ca >= {TARGET_MIN_COVERAGE * 100:.0f}% (chuẩn 85-90%)",
        coverage_rate >= TARGET_MIN_COVERAGE,
        f"Bao phủ {covered_count}/{total_count} sự cố = {coverage_rate * 100:.2f}%",
    )

    min_lower = float(eval_df["Cận dưới Lower (giờ)"].min())
    bounds_ordered = bool(
        (
            (eval_df["Cận dưới Lower (giờ)"] <= eval_df["TTR dự báo (giờ)"])
            & (eval_df["TTR dự báo (giờ)"] <= eval_df["Cận trên Upper (giờ)"])
        ).all()
    )
    edge_zero = prediction_adapter.interval_from_ttr(0.0, priority="P1", incident_type="Mạng lõi")
    edge_small = prediction_adapter.interval_from_ttr(0.1, priority="P1", incident_type="Mạng lõi")
    lower_safe = (
        min_lower >= 0.0
        and bounds_ordered
        and edge_zero["lower_hours"] == 0.0
        and edge_small["lower_hours"] == 0.0
    )
    record(
        "TC-V2-07",
        "2. Khoảng tin cậy động",
        "Chặn an toàn: Cận dưới Lower >= 0.0h và Lower <= TTR <= Upper trong mọi trường hợp",
        lower_safe,
        f"Lower nhỏ nhất={min_lower:.4f}h, đúng thứ tự={bounds_ordered}, biên(0.0h)->{edge_zero['lower_hours']:.2f}h, biên(0.1h)->{edge_small['lower_hours']:.2f}h",
    )

    # 3. System Regression: Streamlit Adapter + Full 147-ticket TreeSHAP
    shap_errors = []
    max_additivity_err = 0.0
    has_pos_and_neg_count = 0

    for idx in range(len(raw_df)):
        row = raw_df.iloc[idx]
        feats = {col: row[col] for col in prediction_service.FEATURE_COLUMNS}
        res = prediction_adapter.predict_incident_with_explanation(feats)
        if res.get("explanation_error") is not None or res.get("explanation") is None:
            shap_errors.append(f"dòng {idx + 1}: {res.get('explanation_error')}")
            continue
        exp = res["explanation"]
        err = float(exp["additivity_error_hours"])
        max_additivity_err = max(max_additivity_err, err)
        contribs = [float(c["contribution_hours"]) for c in exp["contributions"]]
        if len(contribs) != len(prediction_service.FEATURE_COLUMNS):
            shap_errors.append(f"dòng {idx + 1}: thiếu đặc trưng ({len(contribs)}/15)")
        if not all(math.isfinite(v) for v in contribs) or not math.isfinite(exp["base_value_hours"]):
            shap_errors.append(f"dòng {idx + 1}: giá trị SHAP không hữu hạn")
        if err > 0.001:
            shap_errors.append(f"dòng {idx + 1}: sai số cộng dồn={err:.6f}h")
        if any(v > 0 for v in contribs) and any(v < 0 for v in contribs):
            has_pos_and_neg_count += 1

    record(
        "TC-V2-08",
        "3. Hồi quy & TreeSHAP",
        "Tương thích Streamlit adapter & TreeSHAP trên đủ 147/147 sự cố (không lỗi toán học)",
        len(shap_errors) == 0 and has_pos_and_neg_count > 0,
        (
            f"Đã kiểm thử {len(raw_df)}/{len(raw_df)} sự cố; số lỗi={len(shap_errors)}, "
            f"sai số cộng dồn lớn nhất={max_additivity_err:.6f}h, số ca có đủ yếu tố tăng/giảm={has_pos_and_neg_count}/{len(raw_df)}"
            + (f" ({shap_errors[0]})" if shap_errors else "")
        ),
    )

    summary_df = pd.DataFrame(test_cases)
    comparison_df = pd.DataFrame(
        [
            {
                "Chỉ số đánh giá": "MAE (giờ)",
                "Mô hình v1 (Cũ)": V1_BASELINE_MAE,
                "Mô hình v2 (Mới)": round(metrics["mae"], 4),
                "Ngưỡng nghiệm thu": f"<= {TARGET_MAX_MAE:.2f}h",
                "Mức cải thiện": f"{V1_BASELINE_MAE - metrics['mae']:+.4f}h",
                "Kết quả": "PASS" if metrics["mae"] <= TARGET_MAX_MAE else "FAIL",
            },
            {
                "Chỉ số đánh giá": "RMSE (giờ)",
                "Mô hình v1 (Cũ)": V1_BASELINE_RMSE,
                "Mô hình v2 (Mới)": round(metrics["rmse"], 4),
                "Ngưỡng nghiệm thu": f"<= {TARGET_MAX_RMSE:.2f}h",
                "Mức cải thiện": f"{V1_BASELINE_RMSE - metrics['rmse']:+.4f}h",
                "Kết quả": "PASS" if metrics["rmse"] <= TARGET_MAX_RMSE else "FAIL",
            },
            {
                "Chỉ số đánh giá": "R2 Score",
                "Mô hình v1 (Cũ)": "N/A",
                "Mô hình v2 (Mới)": round(metrics["r2"], 4),
                "Ngưỡng nghiệm thu": "Chỉ số tham chiếu",
                "Mức cải thiện": "-",
                "Kết quả": "INFO",
            },
            {
                "Chỉ số đánh giá": "Coverage Rate (%)",
                "Mô hình v1 (Cũ)": "Khoảng tĩnh",
                "Mô hình v2 (Mới)": round(coverage_rate * 100.0, 2),
                "Ngưỡng nghiệm thu": ">= 85.0% (chuẩn 85-90%)",
                "Mức cải thiện": f"{covered_count}/{total_count} sự cố",
                "Kết quả": "PASS" if coverage_rate >= TARGET_MIN_COVERAGE else "FAIL",
            },
            {
                "Chỉ số đánh giá": "TTR dự báo nhỏ nhất (giờ)",
                "Mô hình v1 (Cũ)": "-",
                "Mô hình v2 (Mới)": round(min_pred, 4),
                "Ngưỡng nghiệm thu": ">= 0.0h",
                "Mức cải thiện": "-",
                "Kết quả": "PASS" if min_pred >= 0.0 else "FAIL",
            },
            {
                "Chỉ số đánh giá": "Cận dưới Lower nhỏ nhất (giờ)",
                "Mô hình v1 (Cũ)": "-",
                "Mô hình v2 (Mới)": round(min_lower, 4),
                "Ngưỡng nghiệm thu": ">= 0.0h",
                "Mức cải thiện": "-",
                "Kết quả": "PASS" if min_lower >= 0.0 else "FAIL",
            },
        ]
    )
    group_df = build_group_summary(eval_df)
    export_eval_df = eval_df.drop(columns=["_is_covered"])

    print("\n" + "=" * 105)
    print("SCRUM-47: KET QUA KIEM THU MO HINH V2, KHOANG TIN CAY DONG & HOI QUY")
    print("=" * 105)
    print(summary_df.to_string(index=False))

    print("\n--- SO SANH CHI SO (V1 vs V2) ---")
    print(comparison_df.to_string(index=False))

    passed_count = int((summary_df["Kết quả"] == "PASS").sum())
    print(f"\nTong ket: {passed_count}/{len(summary_df)} test cases PASSED.")

    REPORT_XLSX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(REPORT_XLSX_PATH, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Tong_Hop_Test_Case", index=False)
        comparison_df.to_excel(writer, sheet_name="So_Sanh_Chi_So", index=False)
        group_df.to_excel(writer, sheet_name="Phan_Tich_Khoang_Dong", index=False)
        export_eval_df.to_excel(writer, sheet_name="Chi_Tiet_147_Su_Co", index=False)

    style_workbook(REPORT_XLSX_PATH)
    print(f"Da xuat bao cao Excel: {REPORT_XLSX_PATH}")


if __name__ == "__main__":
    run_all_checks()