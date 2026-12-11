"""Generate the SCRUM-60 report from frozen audit and Validation outputs."""
from __future__ import annotations

import hashlib
import importlib.metadata
import subprocess
import sys
from pathlib import Path

import joblib
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import experiment_p1_software_improvements as experiment


REPORT_DIR = ROOT / "reports" / "evaluation"
REPORT_PATH = REPORT_DIR / "P1_Software_Error_Analysis.md"
RESULTS_PATH = REPORT_DIR / "p1_software_improvement_experiments.csv"
P1_AUDIT_PATH = REPORT_DIR / "p1_ticket_error_audit.csv"
SOFTWARE_AUDIT_PATH = REPORT_DIR / "software_ticket_error_audit.csv"
SUMMARY_PATH = REPORT_DIR / "p1_software_split_summary.csv"
QUALITY_PATH = REPORT_DIR / "p1_software_split_quality.csv"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _main() -> None:
    results = pd.read_csv(RESULTS_PATH)
    candidates = results.loc[
        ~results["experiment"].eq("active_log1p_baseline")
    ].copy()
    baseline = results.loc[
        results["experiment"].eq("active_log1p_baseline")
    ].iloc[0]
    best = candidates.sort_values(
        ["P1_MAE", "MAE"], ascending=[True, True], kind="stable"
    ).iloc[0]
    accepted = candidates.loc[candidates["meets_acceptance"]]

    p1_audit = pd.read_csv(P1_AUDIT_PATH)
    software_audit = pd.read_csv(SOFTWARE_AUDIT_PATH)
    summary = pd.read_csv(SUMMARY_PATH).set_index(["split", "subgroup"])
    quality = pd.read_csv(QUALITY_PATH).set_index("split")
    test_all = summary.loc[("Test", "All")]
    test_p1 = summary.loc[("Test", "P1")]
    test_software = summary.loc[("Test", "Software")]
    artifact = joblib.load(experiment.BASELINE_ARTIFACT)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    versions = {
        package: importlib.metadata.version(package)
        for package in ("numpy", "pandas", "scikit-learn", "xgboost", "joblib")
    }

    audit_paths = [
        ("P1 audit", P1_AUDIT_PATH),
        ("Software audit", SOFTWARE_AUDIT_PATH),
        ("Split summary", SUMMARY_PATH),
        ("Split quality", QUALITY_PATH),
    ]
    fingerprints = [
        ("Train CSV", experiment.TRAIN_FILE),
        ("Validation CSV", experiment.VALIDATION_FILE),
        ("Test CSV (checksum only; not parsed/scored)", experiment.TEST_FILE),
        ("Baseline artifact", experiment.BASELINE_ARTIFACT),
        ("Split-generation script", ROOT / "src" / "N34_SCRUM31_split_data.py"),
        ("RCA script", ROOT / "scripts" / "analyze_p1_software_errors.py"),
        ("Experiment script", Path(experiment.__file__).resolve()),
        ("Report generator", Path(__file__).resolve()),
        ("Experiment results CSV", RESULTS_PATH),
        *audit_paths,
    ]

    lines = [
        "# SCRUM-60: Phân tích sai số P1 và Phần mềm",
        "",
        "## 1. Bối cảnh và phạm vi",
        "",
        f"- Trên Test, audit baseline ghi nhận P1 (n={int(test_p1['n'])}) MAE {test_p1['MAE_hours']:.3f}h, RMSE {test_p1['RMSE_hours']:.3f}h, R²={test_p1['R2']:.3f}; Phần mềm (n={int(test_software['n'])}) RMSE {test_software['RMSE_hours']:.3f}h. P3/P4 là nhóm đối chiếu.",
        "- Mọi quyết định mô hình và candidate chỉ dùng Train/Validation. Test không được parse/chấm candidate; script thí nghiệm chỉ dùng byte Test để tính SHA-256.",
        "- Baseline Validation là artifact đóng băng `models/best_ttr_model.joblib`; candidate được fit trên Train. Không candidate nào đạt ngưỡng, nên không có model tối ưu được đóng gói.",
        "- Audit ticket-level đã chấm baseline trên cả ba split cho RCA. Vì vậy Test đã được quan sát để phân tích lỗi và không còn là holdout hoàn toàn chưa từng xem; kết quả Test không được dùng để chọn candidate.",
        "",
        "## 2. Phương pháp RCA và độ bao phủ",
        "",
        "- `scripts/analyze_p1_software_errors.py` đánh giá artifact baseline, tạo residual và xếp hạng sai số tuyệt đối cho từng ticket.",
        f"- Audit bao phủ P1 {int(quality['P1_n'].sum())} ticket "
        f"(Train/Validation/Test = {int(quality.loc['Train', 'P1_n'])}/"
        f"{int(quality.loc['Validation', 'P1_n'])}/{int(quality.loc['Test', 'P1_n'])}) "
        f"và Phần mềm {int(quality['Software_n'].sum())} ticket "
        f"({int(quality.loc['Train', 'Software_n'])}/"
        f"{int(quality.loc['Validation', 'Software_n'])}/"
        f"{int(quality.loc['Test', 'Software_n'])}). Giao P1 + Phần mềm có "
        f"{int(quality.loc['Train', 'P1_Software_n'])}/"
        f"{int(quality.loc['Validation', 'P1_Software_n'])}/"
        f"{int(quality.loc['Test', 'P1_Software_n'])} ticket.",
        f"- Split-quality audit ghi nhận {int(quality['duplicate_ticket_id_n'].sum())} ticket ID trùng và "
        f"{int(quality['missing_selected_feature_cells'].sum())} ô thiếu trong 15 feature được chọn trên toàn bộ split.",
        f"- Baseline Test theo audit: Overall MAE/RMSE {test_all['MAE_hours']:.3f}h/"
        f"{test_all['RMSE_hours']:.3f}h; P1 MAE/RMSE/R² "
        f"{test_p1['MAE_hours']:.3f}h/{test_p1['RMSE_hours']:.3f}h/{test_p1['R2']:.3f}; "
        f"Phần mềm MAE/RMSE/R² {test_software['MAE_hours']:.3f}h/"
        f"{test_software['RMSE_hours']:.3f}h/{test_software['R2']:.3f}.",
        "",
        "### Ticket sai số lớn nhất theo nhóm và split",
        "",
        "| Nhóm audit | Split | Ticket | Priority / incident type | TTR thực tế (h) | Dự đoán baseline (h) | Sai số tuyệt đối (h) |",
        "|---|---|---|---|---:|---:|---:|",
    ]
    for group_name, audit in (("P1", p1_audit), ("Phần mềm", software_audit)):
        for split in ("Train", "Validation", "Test"):
            row = audit.loc[audit["split"].eq(split)].sort_values(
                "absolute_error", ascending=False, kind="stable"
            ).iloc[0]
            lines.append(
                f"| {group_name} | {split} | {row['ticket_id']} | "
                f"{row['priority']} / {row['incident_type']} | "
                f"{row['target_ttr_hours']:.2f} | {row['prediction']:.2f} | "
                f"{row['absolute_error']:.2f} |"
            )

    severe = p1_audit.loc[p1_audit["ticket_id"].eq("INC001065")].iloc[0]
    opening_features = (
        f"priority={severe['priority']}; incident_type={severe['incident_type']}; "
        f"region={severe['region']}; network_layer={severe['network_layer']}; "
        f"affected_customers={int(severe['affected_customers_est_at_open'])}; "
        f"complexity={int(severe['complexity_est_at_open'])}; "
        f"weather={severe['weather_at_open']}; site_access={severe['site_access_at_open']}; "
        f"distance={severe['distance_to_site_km_est_at_open']:.1f}km; "
        f"backlog={int(severe['team_backlog_at_open'])}; "
        f"vendor_expected={int(severe['vendor_support_expected_at_open'])}; "
        f"off_hours={int(severe['is_off_hours_at_open'])}"
    )
    train_software_tail = software_audit.loc[
        software_audit["ticket_id"].eq("INC002275")
    ].iloc[0]
    validation_software_tail = software_audit.loc[
        software_audit["ticket_id"].eq("INC004538")
    ].iloc[0]
    lines += [
        "",
        "### Đặc trưng tại thời điểm mở và giới hạn giải thích",
        "",
        f"- `INC001065` (Test, P1, Phần mềm): TTR {severe['target_ttr_hours']:.2f}h, dự đoán {severe['prediction']:.2f}h, sai số tuyệt đối {severe['absolute_error']:.2f}h. Feature mở ticket ghi nhận: {opening_features}.",
        f"- Các ca Software long-tail khác: `INC002275` (Train, TTR {train_software_tail['target_ttr_hours']:.2f}h, dự đoán {train_software_tail['prediction']:.2f}h, sai số {train_software_tail['absolute_error']:.2f}h); `INC004538` (Validation, TTR {validation_software_tail['target_ttr_hours']:.2f}h, dự đoán {validation_software_tail['prediction']:.2f}h, sai số {validation_software_tail['absolute_error']:.2f}h).",
        "- Không có missing value trong 15 feature được chọn; vấn đề không phải ô dữ liệu đầu vào bị khuyết. Schema không có root cause, diễn biến xử lý, escalation, thời lượng chờ từng bên hoặc thay đổi phạm vi ảnh hưởng sau khi mở ticket. Đây là các chiều thông tin không được ghi nhận; audit không chứng minh chúng là nguyên nhân nhân quả của sai số.",
        "- Giao P1 + Phần mềm chỉ có 4/1/2 ticket ở Train/Validation/Test; Validation có 7 P1 tổng cộng. Kết luận riêng cho nhóm giao và hiệu quả P1 có độ bất định cao.",
        "",
        "## 3. Thử nghiệm và so sánh trên Validation",
        "",
        "- Đã thử trọng số P1/outlier, tương tác Priority×Complexity, Incident Type×Network Layer và Pseudo-Huber trên log1p(TTR). Candidate được so với baseline trên cùng 147 dòng Validation.",
        f"- Train OOF dùng {experiment.CV_SPLITS}-fold StratifiedKFold theo priority, shuffle=True, seed={experiment.RANDOM_SEED}; chỉ là kiểm tra độ ổn định, không thay thế đánh giá độc lập theo thời gian.",
        "- Ngưỡng định trước: P1 Validation MAE giảm ≥1.0h; Overall, Software, P2, P3/P4 MAE/RMSE không suy giảm >0.25h; P1 OOF-CV MAE phải giảm.",
        "- Cải thiện = Baseline − Candidate; số âm nghĩa là suy giảm. Candidate tốt nhất cho P1 được báo cáo minh bạch nhưng không được xem là mô hình tối ưu đã chấp nhận.",
        "",
        "| Metric (giờ) | Baseline | Candidate tốt nhất (chưa chấp nhận) | Cải thiện |",
        "|---|---:|---:|---:|",
    ]
    comparisons = [
        ("Overall MAE", "MAE"),
        ("Overall RMSE", "RMSE"),
        ("P1 MAE", "P1_MAE"),
        ("P1 RMSE", "P1_RMSE"),
        ("Software MAE", "Software_MAE"),
        ("Software RMSE", "Software_RMSE"),
        ("P3/P4 MAE", "P3_P4_MAE"),
    ]
    for label, metric in comparisons:
        base_value = float(baseline[metric])
        candidate_value = float(best[metric])
        lines.append(
            f"| {label} | {base_value:.3f} | {candidate_value:.3f} | "
            f"{base_value - candidate_value:+.3f} |"
        )
    lines += [
        "",
        f"Candidate tốt nhất: `{best['experiment']}`. P1 MAE giảm "
        f"{-best['Validation_P1_MAE_delta_vs_baseline']:+.3f}h; P1 OOF-CV delta "
        f"(candidate − baseline) {best['CV_P1_MAE_delta_vs_baseline']:+.3f}h; "
        f"Software RMSE suy giảm "
        f"{best['Validation_Software_RMSE_delta_vs_baseline']:.3f}h.",
        "",
        "### Tổng hợp các candidate",
        "",
        "| Candidate | P1 MAE | Cải thiện P1 MAE | Overall MAE | Overall RMSE | Software MAE | Software RMSE | P3/P4 MAE | P1 CV delta | Đạt ngưỡng? |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for _, row in candidates.sort_values(
        ["P1_MAE", "MAE"], ascending=[True, True], kind="stable"
    ).iterrows():
        lines.append(
            f"| {row['experiment']} | {row['P1_MAE']:.3f} | "
            f"{-row['Validation_P1_MAE_delta_vs_baseline']:+.3f} | "
            f"{row['MAE']:.3f} | {row['RMSE']:.3f} | "
            f"{row['Software_MAE']:.3f} | {row['Software_RMSE']:.3f} | "
            f"{row['P3_P4_MAE']:.3f} | {row['CV_P1_MAE_delta_vs_baseline']:+.3f} | "
            f"{'Có' if row['meets_acceptance'] else 'Không'} |"
        )

    lines += [
        "",
        "### Kết luận Validation",
        "",
        "- Candidate đứng đầu giảm P1 MAE/RMSE, nhưng Overall MAE chỉ tốt hơn 0.016h và Overall RMSE xấu hơn 0.128h; Software MAE xấu hơn 0.054h, Software RMSE xấu hơn 0.305h; P3/P4 MAE xấu hơn 0.017h.",
        "- Không candidate nào đạt đồng thời các ngưỡng. Giữ baseline; không đóng gói candidate.",
        "",
        "## 4. Đánh giá cuối trên Test",
        "",
    ]
    if accepted.empty:
        lines += [
            "- Không có candidate được chấp nhận trên Validation, do đó không chạy candidate trên Test và không có so sánh Baseline–Optimized cuối cùng trên Test.",
            "- Đây là quyết định có chủ đích để không chọn candidate chỉ nhằm tạo bảng Test. Test baseline đã được dùng cho RCA nên cần nêu rõ giới hạn holdout.",
        ]
    else:
        lines += [
            f"- Có {len(accepted)} candidate đạt ngưỡng Validation; cần khóa một cấu hình trước khi chạy Test đúng một lần.",
        ]

    lines += [
        "",
        "## 5. Giới hạn và kết luận SCRUM-60",
        "",
        "- RCA cho thấy underprediction rõ ở các long-tail, đặc biệt `INC001065`; nhưng không thể quy kết chắc chắn do thiếu thông tin cụ thể khi mở ticket. Nhận định về thông tin không được ghi nhận là giới hạn schema, không phải kết quả nhân quả.",
        "- Dữ liệu synthetic, P1 Validation n=7, và P1 + Phần mềm Validation n=1 giới hạn suy luận. Mức giảm P1 MAE 0.687h trên Validation chưa được CV củng cố.",
        "- Đã hoàn thành script phân tích, audit theo từng ticket và thí nghiệm Train/Validation. Kết quả khoa học hiện tại là chưa có candidate đủ bằng chứng; giữ baseline và không tuyên bố cải thiện P1.",
        "",
        "## 6. Tái lập",
        "",
        f"- Commit nền `{commit}` (các thay đổi trong worktree có thể chưa commit); Python {sys.version.split()[0]}; "
        + "; ".join(f"{name} {value}" for name, value in versions.items())
        + ".",
        "- Chia dữ liệu trong `src/N34_SCRUM31_split_data.py` theo chronological 70/15/15, `open_time` rồi tie-break `ticket_id`; số dòng Train/Validation/Test = 687/147/147. Train dùng fit; Validation lựa chọn; Test ngoài lựa chọn candidate.",
        f"- Seed `{experiment.RANDOM_SEED}`; target `target_ttr_hours`, fit trên log1p và inverse bằng expm1. Baseline `{artifact.get('model_name', experiment.BASELINE_ARTIFACT.name)}`; hyperparameters `{artifact.get('hyperparameters', {})}`.",
        f"- Candidate tốt nhất nhưng chưa chấp nhận: `{best['experiment']}`, thêm tương tác `incident_type × network_layer` dạng categorical; tham số `{experiment.ACTIVE_PARAMS}`. Không lưu artifact candidate.",
        "- Features: " + ", ".join(f"`{feature}`" for feature in experiment.FEATURES) + ".",
        "- Chạy trong PowerShell/venv: `& .\\.venv\\Scripts\\Activate.ps1; python scripts\\analyze_p1_software_errors.py` rồi `python scripts\\experiment_p1_software_improvements.py`.",
        "- Audit CSV: `p1_ticket_error_audit.csv`, `software_ticket_error_audit.csv`, `p1_software_split_summary.csv`, `p1_software_split_quality.csv`; kết quả thử nghiệm: `p1_software_improvement_experiments.csv` trong `reports/evaluation/`.",
        "",
        "| Tệp | SHA-256 |",
        "|---|---|",
    ]
    for label, path in fingerprints:
        lines.append(f"| {label} | `{_sha256(path)}` |")

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    _main()
