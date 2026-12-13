"""Tạo báo cáo nghiệm thu giao diện XAI: docs/Test_Report_SCRUM61_XAI_UI.xlsx
Mã task: SCRUM-69 (Nghiệm thu cho SCRUM-61: Nâng cấp Trợ lý XAI — Sinh Tóm tắt Tiếng Việt & Cảnh báo Độ bất định)
"""
from pathlib import Path
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
EXCEL_PATH = ROOT / "docs" / "Test_Report_SCRUM61_XAI_UI.xlsx"

xai_test_cases = [
    {
        "Mã TC": "TC-XAI-01",
        "Nhóm kiểm thử": "1. Độ chính xác Tóm tắt Tiếng Việt",
        "Tên kịch bản": "Đối chiếu số giờ TTR, độ chênh lệch mức nền và Top yếu tố tăng/giảm với bảng TreeSHAP",
        "Các bước thực hiện": "1. Chuyển sang chế độ 'Mô hình thật · Lưu SQLite'\n2. Điền đủ 15 trường sự cố (P3, Đường truyền, Độ phức tạp 5, Khoảng cách 35 km...) và bấm 'Dự báo'\n3. Đối chiếu đoạn 'Tóm tắt TreeSHAP' với giá trị TTR, base_value_hours và bảng đóng góp 15 yếu tố",
        "Kết quả kỳ vọng": "Số giờ TTR, chênh lệch so với mức nền và Top 3 yếu tố tăng/giảm nổi bật trong tóm tắt khớp chính xác hoàn toàn với bảng TreeSHAP",
        "Kết quả thực tế": "Khớp 100%: TTR 39,14 giờ, cao hơn mức nền +14,69 giờ; Top yếu tố khớp bảng: Tiếp cận hiện trường (Khó, +3,09 giờ), Độ phức tạp (5, +2,91 giờ), Mức độ ưu tiên (P3, −2,86 giờ). AppTest & Playwright đều đạt",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-XAI-02",
        "Nhóm kiểm thử": "1. Độ chính xác Tóm tắt Tiếng Việt",
        "Tên kịch bản": "Ca biên: Tất cả yếu tố đóng góp đều mang dấu dương (+)",
        "Các bước thực hiện": "1. Tạo dự báo với các đóng góp > 0 (+3.5, +2.0, +1.25 giờ) và phần còn lại = 0.0\n2. Gọi build_xai_summary(prepare_explanation(...))",
        "Kết quả kỳ vọng": "Chỉ sinh câu mô tả các yếu tố làm tăng TTR, không bị cụt câu hay lỗi IndexError khi danh sách yếu tố giảm rỗng",
        "Kết quả thực tế": "Sinh đúng văn bản: 'TTR dự báo 16,75 giờ, cao hơn mức nền +6,75 giờ. Các yếu tố góp phần làm tăng thời gian xử lý dự báo nổi bật nhất gồm ...', không có câu rút ngắn thừa, không lỗi",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-XAI-03",
        "Nhóm kiểm thử": "1. Độ chính xác Tóm tắt Tiếng Việt",
        "Tên kịch bản": "Ca biên: Tất cả yếu tố đóng góp đều mang dấu âm (−)",
        "Các bước thực hiện": "1. Tạo dự báo với các đóng góp < 0 (−4.0, −1.5, −0.5 giờ) và phần còn lại = 0.0\n2. Gọi build_xai_summary(prepare_explanation(...))",
        "Kết quả kỳ vọng": "Chỉ sinh câu mô tả các yếu tố rút ngắn TTR, không bị cụt câu hay lỗi IndexError khi danh sách yếu tố tăng rỗng",
        "Kết quả thực tế": "Sinh đúng văn bản: 'TTR dự báo 14,00 giờ, thấp hơn mức nền 6,00 giờ. Các yếu tố góp phần rút ngắn thời gian xử lý dự báo nổi bật nhất gồm ...', không có lỗi",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-XAI-04",
        "Nhóm kiểm thử": "1. Độ chính xác Tóm tắt Tiếng Việt",
        "Tên kịch bản": "Ca biên: Đặc trưng đóng góp 0,00 giờ (xen kẽ và toàn bộ đều bằng 0.0)",
        "Các bước thực hiện": "1. Kiểm tra trường hợp một số hoặc toàn bộ 15 đặc trưng có contribution_hours = 0.0\n2. Gọi build_xai_summary và render_explanation",
        "Kết quả kỳ vọng": "Loại bỏ đặc trưng 0.0 khỏi Top yếu tố; khi toàn bộ bằng 0.0 hiển thị 'bằng mức nền' và câu giải thích sạch sẽ, không IndexError hay NaN%",
        "Kết quả thực tế": "Khi tất cả bằng 0.0: hiển thị 'TTR dự báo 15,00 giờ, bằng mức nền. Không có yếu tố riêng lẻ nào làm thay đổi TTR dự báo so với mức nền.' Không lỗi",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-XAI-05",
        "Nhóm kiểm thử": "1. Độ chính xác Tóm tắt Tiếng Việt",
        "Tên kịch bản": "Kiểm tra an toàn HTML / XSS escaping trong Tóm tắt và biểu đồ Waterfall",
        "Các bước thực hiện": "1. Chèn chuỗi HTML/script (<script>alert(\"xss\")</script>, <img src=x onerror=alert(1)>) vào giá trị đầu vào sự cố\n2. Gọi render_explanation và kiểm tra HTML đầu ra",
        "Kết quả kỳ vọng": "Toàn bộ ký tự đặc biệt được escape sạch (&lt;script&gt;, &lt;img...), không vỡ thẻ DOM hay thực thi HTML thô",
        "Kết quả thực tế": "html.escape() hoạt động chuẩn xác ở cả khung .xai-summary và từng thanh .factor; không tồn tại thẻ <script> hay <img> thô trong DOM",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-XAI-06",
        "Nhóm kiểm thử": "2. Cảnh báo Độ bất định Cao",
        "Tên kịch bản": "Ca kích hoạt cảnh báo: Khoảng dự báo rộng (upper - lower >= 36,62 giờ)",
        "Các bước thực hiện": "1. Nhập sự cố có khoảng dự báo rộng với mô hình thật (VD: P3 + Đường truyền hoặc P4 + Phần mềm)\n2. Kiểm tra hiển thị banner .xai-callout.xai-uncertainty trên màn hình",
        "Kết quả kỳ vọng": "Banner cảnh báo 'Độ bất định dự báo cao' hiển thị rõ ràng, nêu đúng độ rộng khoảng và mốc cảnh báo 36,62 giờ (P75 Validation)",
        "Kết quả thực tế": "Với P3 + Đường truyền (độ rộng 41,99 giờ >= 36,62 giờ) và P4 + Phần mềm (~36,62 giờ): banner vàng 'Độ bất định dự báo cao' hiển thị rõ trên màn hình",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-XAI-07",
        "Nhóm kiểm thử": "2. Cảnh báo Độ bất định Cao",
        "Tên kịch bản": "Ca không kích hoạt cảnh báo: Sự cố có khoảng dự báo hẹp (upper - lower < 36,62 giờ)",
        "Các bước thực hiện": "1. Nhập sự cố có khoảng dự báo hẹp (VD: P3 + Mạng lõi với độ rộng ~21,98 giờ; P4 + Thiết bị đầu cuối ~28,76 giờ)\n2. Kiểm tra vùng .xai-panel",
        "Kết quả kỳ vọng": "Không hiển thị nhầm banner cảnh báo 'Độ bất định dự báo cao'; vẫn hiển thị đầy đủ Tóm tắt TreeSHAP",
        "Kết quả thực tế": "Với P3 + Mạng lõi (độ rộng ~21,98 giờ < 36,62 giờ): phần tử .xai-uncertainty không xuất hiện (None), không báo nhầm",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-XAI-08",
        "Nhóm kiểm thử": "3. Chế độ Demo & Khả năng Chịu lỗi",
        "Tên kịch bản": "Chế độ Demo: Cô lập hoàn toàn, không hiển thị nhầm Tóm tắt TreeSHAP thật hay Cảnh báo bất định",
        "Các bước thực hiện": "1. Chuyển sang chế độ 'Demo · Chỉ lưu trong phiên'\n2. Bấm 'Dự báo' với dữ liệu mẫu\n3. Kiểm tra nội dung khung .xai-panel",
        "Kết quả kỳ vọng": "Không hiển thị .xai-summary hay .xai-uncertainty; hiển thị thông báo rõ ràng rằng TTR là dữ liệu MOCK, không có SHAP thật",
        "Kết quả thực tế": "Playwright và AppTest xác nhận hasSummary=False, hasUncertainty=False; hiển thị đúng thông báo 'Giải thích chưa khả dụng trong chế độ DEMO. TTR là dữ liệu MOCK...'",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-XAI-09",
        "Nhóm kiểm thử": "3. Chế độ Demo & Khả năng Chịu lỗi",
        "Tên kịch bản": "Fallback khi explanation bị thiếu (None) hoặc lỗi: Không crash, giữ nguyên thẻ TTR & khoảng tin cậy",
        "Các bước thực hiện": "1. Giả lập predict_incident_with_explanation trả về explanation=None hoặc RuntimeError / dữ liệu sai hợp đồng\n2. Chạy luồng gửi sự cố trong chế độ Thật",
        "Kết quả kỳ vọng": "Ứng dụng không crash hay văng traceback; thẻ TTR dự báo (18,50 giờ) và khoảng tin cậy (7,51 – 29,49 giờ) vẫn giữ nguyên; hiển thị thông báo 'Giải thích chưa khả dụng'",
        "Trạng thái": "PASS",
        "Kết quả thực tế": "App không có exception; thẻ TTR 18,50 giờ và khoảng 7,51 – 29,49 giờ hiển thị đầy đủ; vùng XAI hiện thông báo fallback an toàn",
    },
    {
        "Mã TC": "TC-XAI-10",
        "Nhóm kiểm thử": "4. Giao diện & Hồi quy",
        "Tên kịch bản": "Kiểm tra bố cục Responsive (Desktop 1440px & Mobile 375px) và chạy lại toàn bộ test hồi quy XAI",
        "Các bước thực hiện": "1. Kiểm tra DOM và scrollWidth/clientWidth trên Chromium ở viewport 1440x900 và 375x812\n2. Chạy pytest trên test_scrum61_xai_assistant.py, test_explanation_view.py, test_explanation_service.py, test_app_flow.py",
        "Kết quả kỳ vọng": "Khung .xai-summary và .xai-uncertainty nằm gọn trong .xai-panel, không tràn chữ (scrollWidth <= clientWidth); 100% test hồi quy đạt PASS",
        "Kết quả thực tế": "Desktop (870/870px) và Mobile 375px (317/317px) đều overflows=False, màu sắc tương phản rõ; Pytest đạt 33/33 passed và 47/47 subtests passed (15.94s)",
        "Trạng thái": "PASS",
    },
]

# Reorder keys cleanly for TC-XAI-09 (ensure consistent column order)
ordered_test_cases = []
cols = ["Mã TC", "Nhóm kiểm thử", "Tên kịch bản", "Các bước thực hiện", "Kết quả kỳ vọng", "Kết quả thực tế", "Trạng thái"]
for item in xai_test_cases:
    ordered_test_cases.append({k: item[k] for k in cols})

live_evidence_data = [
    {
        "Môi trường / Viewport": "Chromium Desktop (1440x900) - Ca rộng (P3 Đường truyền)",
        "Thành phần UI": ".xai-callout.xai-summary",
        "Kích thước (scrollW / clientW)": "870 / 870 px (overflows: False)",
        "Màu nền / Màu chữ": "rgb(244, 248, 253) / rgb(37, 72, 106)",
        "Nội dung ghi nhận thực tế": "TTR dự báo 39,14 giờ, cao hơn mức nền +14,69 giờ. Tiếp cận hiện trường (Khó, +3,09 giờ), Độ phức tạp (5, +2,91 giờ), Mức độ ưu tiên (P3, −2,86 giờ).",
        "Kết quả": "PASS",
    },
    {
        "Môi trường / Viewport": "Chromium Desktop (1440x900) - Ca rộng (P3 Đường truyền)",
        "Thành phần UI": ".xai-callout.xai-uncertainty",
        "Kích thước (scrollW / clientW)": "867 / 867 px (overflows: False)",
        "Màu nền / Màu chữ": "rgb(255, 248, 229) / rgb(112, 67, 9)",
        "Nội dung ghi nhận thực tế": "Độ bất định dự báo cao: Khoảng dự báo rộng 41,99 giờ. Mốc cảnh báo là 36,62 giờ, theo phân vị 75 trên tập Validation.",
        "Kết quả": "PASS",
    },
    {
        "Môi trường / Viewport": "Chromium Mobile (375x812) - Ca rộng (P3 Đường truyền)",
        "Thành phần UI": ".xai-summary & .xai-uncertainty",
        "Kích thước (scrollW / clientW)": "317 / 317 px & 314 / 314 px (overflows: False)",
        "Màu nền / Màu chữ": "Giữ nguyên bảng màu chuẩn, tự xuống dòng sạch",
        "Nội dung ghi nhận thực tế": "Không tràn ngang trên màn hình nhỏ 375px; đọc rõ 100% nội dung tóm tắt và cảnh báo.",
        "Kết quả": "PASS",
    },
    {
        "Môi trường / Viewport": "Chromium Desktop (1440x900) - Ca hẹp (P3 Mạng lõi)",
        "Thành phần UI": ".xai-callout.xai-uncertainty",
        "Kích thước (scrollW / clientW)": "Không hiển thị (None)",
        "Màu nền / Màu chữ": "N/A",
        "Nội dung ghi nhận thực tế": "Độ rộng khoảng ~21,98 giờ < 36,62 giờ nên không kích hoạt cảnh báo nhầm; Tóm tắt TreeSHAP hiển thị TTR 31,51 giờ chuẩn xác.",
        "Kết quả": "PASS",
    },
    {
        "Môi trường / Viewport": "Pytest Automation Suite (4 modules)",
        "Thành phần UI": "test_scrum61_xai_assistant + 3 file hồi quy",
        "Kích thước (scrollW / clientW)": "33 tests + 47 subtests",
        "Màu nền / Màu chữ": "N/A",
        "Nội dung ghi nhận thực tế": "33 passed, 47 subtests passed in 15.94s (exit code 0).",
        "Kết quả": "PASS",
    },
]

bug_log_data = [
    {
        "Mã Bug / Ghi chú": "N/A - Không phát hiện lỗi",
        "Mức độ": "None",
        "Phạm vi": "Tóm tắt TreeSHAP, Cảnh báo Bất định, Fallback & Demo Isolation, Layout Responsive",
        "Chi tiết ghi nhận": "10/10 kịch bản kiểm thử và 33/33 test tự động (47 subtests) đều đạt PASS. Văn bản tiếng Việt đúng dấu thập phân (dấu phẩy), không sai chính tả, không tràn khung DOM.",
        "Ghi chú nghiệp vụ": "Lưu ý: Sau khi SCRUM-60 tối ưu Dynamic Calibration trên best_ttr_model.joblib, bán kính P1 giảm xuống 11,21 giờ (độ rộng ~22,42 giờ < 36,62 giờ) nên P1 không còn thuộc nhóm bất định cao; các nhóm có độ rộng >= 36,62 giờ hiện tại gồm P3__Đường truyền (41,99 giờ) và P4__Phần mềm (36,62 giờ).",
        "Trạng thái": "Verified / Accepted",
    }
]


def style_excel(file_path: Path) -> None:
    wb = openpyxl.load_workbook(file_path)

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fills = {
        "XAI_Acceptance_Tests": PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid"),
        "Live_Layout_And_Summary_Log": PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid"),
        "Bug_Log": PatternFill(start_color="375623", end_color="375623", fill_type="solid"),
    }
    pass_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
    pass_font = Font(name="Calibri", size=10, bold=True, color="276A3C")

    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        ws.views.sheetView[0].showGridLines = True
        header_fill = fills.get(sheet_name, fills["XAI_Acceptance_Tests"])

        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border
        ws.row_dimensions[1].height = 28

        for row_idx in range(2, ws.max_row + 1):
            ws.row_dimensions[row_idx].height = 48 if sheet_name == "XAI_Acceptance_Tests" else 34
            for col_idx in range(1, ws.max_column + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = Font(name="Calibri", size=10)
                cell.border = thin_border
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                val_str = str(cell.value or "").strip().upper()
                if val_str == "PASS":
                    cell.fill = pass_fill
                    cell.font = pass_font
                    cell.alignment = Alignment(horizontal="center", vertical="center")

        for col in ws.columns:
            max_len = max(
                max((len(line) for line in str(cell.value or "").splitlines()), default=0)
                for cell in col
            )
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 54)

    wb.save(file_path)


def main():
    with pd.ExcelWriter(EXCEL_PATH, engine="openpyxl") as writer:
        pd.DataFrame(ordered_test_cases).to_excel(writer, sheet_name="XAI_Acceptance_Tests", index=False)
        pd.DataFrame(live_evidence_data).to_excel(writer, sheet_name="Live_Layout_And_Summary_Log", index=False)
        pd.DataFrame(bug_log_data).to_excel(writer, sheet_name="Bug_Log", index=False)
    style_excel(EXCEL_PATH)
    print(f"Created report: {EXCEL_PATH}")


if __name__ == "__main__":
    main()
