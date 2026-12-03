"""Tạo báo cáo nghiệm thu Excel: docs/Test_Report_UI_Upgrade.xlsx
Mã task: SCRUM-52 (SCRUM-37: Kiểm thử Nghiệm thu Giao diện Streamlit Nâng cấp - UI/UX, KPI, Bộ lọc & Export)
"""
from pathlib import Path
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
EXCEL_PATH = ROOT / "docs" / "Test_Report_UI_Upgrade.xlsx"

test_cases_data = [
    {
        "Mã TC": "TC-UI-UPG-01",
        "Nhóm kiểm thử": "1. Trực quan (Visual & Usability)",
        "Tên kịch bản": "Kiểm tra viền, nền, tiêu đề nhóm và độ tương phản trên Form nhập sự cố mới",
        "Các bước thực hiện": "1. Mở giao diện web Streamlit tại http://localhost:8501\n2. Kiểm tra trực quan và CSS computed styles của tiêu đề nhóm (.form-group-label), ô Selectbox, NumberInput và Checkbox trong Form",
        "Kết quả kỳ vọng": "Các ô nhập liệu có viền rõ (>=1px), nền phân biệt với khung trắng, tiêu đề nhóm nổi bật, nhãn chữ có độ tương phản cao dễ đọc",
        "Kết quả thực tế": "Playwright Chromium xác nhận: .form-group-label có nền rgb(239,246,255), viền trái 4px xanh dương, chữ đậm rgb(23,55,92); Selectbox & NumberInput viền 1px rgb(154,172,193), nền rgb(247,250,255); Checkbox viền 1px rgb(185,200,216)",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-UI-UPG-02",
        "Nhóm kiểm thử": "1. Trực quan (Visual & Usability)",
        "Tên kịch bản": "Kiểm tra khu vực cập nhật trạng thái hiển thị trực diện (không ẩn trong expander)",
        "Các bước thực hiện": "1. Mở trang web và cuộn tới khu vực Hàng đợi sự cố\n2. Quan sát khối 'Cập nhật trạng thái sự cố' và nút bấm 'Cập nhật trạng thái'",
        "Kết quả kỳ vọng": "Khu vực đổi trạng thái hiển thị trực tiếp ngay trên panel hàng đợi (không nằm trong st.expander), nút bấm chính nổi bật rõ ràng",
        "Kết quả thực tế": "Xác nhận trực tiếp trên DOM & giao diện: khối .status-panel-heading hiển thị ngay khi tải trang (statusHeadingVisible=True, statusInExpander=False), nút primary 'Cập nhật trạng thái' hiển thị rõ ràng",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-UI-UPG-03",
        "Nhóm kiểm thử": "1. Trực quan (Visual & Usability)",
        "Tên kịch bản": "Kiểm tra màu sắc phân biệt badge trạng thái 'Chờ xử lý' và 'Đang xử lý'",
        "Các bước thực hiện": "1. Quan sát cột Trạng thái trên bảng hàng đợi\n2. Đối chiếu màu nền và màu chữ của badge 'Chờ xử lý' (.status-open) và 'Đang xử lý' (.status-in-progress)",
        "Kết quả kỳ vọng": "Hai badge có màu nền và màu chữ khác biệt rõ ràng, dễ nhận diện nhanh trạng thái sự cố",
        "Kết quả thực tế": "'Chờ xử lý' có nền vàng nhạt rgb(255,241,211) chữ nâu đậm rgb(117,75,2); 'Đang xử lý' có nền xanh dương nhạt rgb(222,239,255) chữ xanh đậm rgb(7,92,175)",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-UI-UPG-04",
        "Nhóm kiểm thử": "2. Thẻ KPI & Bộ lọc Đa tiêu chí",
        "Tên kịch bản": "Đối chiếu 4 thẻ KPI trên màn hình với số liệu thực tế trong data/itsm_backlog.db",
        "Các bước thực hiện": "1. Chuyển sang chế độ 'Mô hình thật · Lưu SQLite'\n2. Đọc 4 thẻ KPI trên màn hình (.backlog-kpis)\n3. Truy vấn SQLite data/itsm_backlog.db các sự cố Open / In Progress để đối chiếu",
        "Kết quả kỳ vọng": "Cả 4 thẻ KPI (Sự cố đang hoạt động, Sự cố khẩn cấp P1, TTR dự kiến trung bình, Sự cố có TTR dự báo cao nhất) khớp tuyệt đối với SQLite",
        "Kết quả thực tế": "Khớp 100% với SQLite data/itsm_backlog.db: Active = 40; P1 = 7; TTR trung bình = 31,83 giờ; Cao nhất = INC002124 (49,66 giờ). Unit test trên DB tách biệt cũng đạt 100%",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-UI-UPG-05",
        "Nhóm kiểm thử": "2. Thẻ KPI & Bộ lọc Đa tiêu chí",
        "Tên kịch bản": "Kiểm tra thẻ KPI với dữ liệu biên (danh sách trống hoặc có ticket thiếu TTR)",
        "Các bước thực hiện": "1. Gọi render_backlog_overview với danh sách rỗng []\n2. Gọi render_backlog_overview với danh sách có ticket predicted_ttr_hours=None",
        "Kết quả kỳ vọng": "Không lỗi chia cho 0 hoặc exception; hiển thị '0' và 'Chưa có dự báo' khi rỗng, bỏ qua dòng None khi tính trung bình/max",
        "Kết quả thực tế": "Xử lý an toàn: danh sách rỗng hiển thị 0 và 'Chưa có dự báo'; danh sách thiếu một phần TTR tính đúng trung bình và max trên các dòng hợp lệ",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-UI-UPG-06",
        "Nhóm kiểm thử": "2. Thẻ KPI & Bộ lọc Đa tiêu chí",
        "Tên kịch bản": "Lọc kết hợp đa tiêu chí (Priority + Khu vực + Trạng thái + Tìm mã ticket)",
        "Các bước thực hiện": "1. Nhập một phần mã ticket vào ô tìm kiếm\n2. Chọn kết hợp Priority='P1', Khu vực='Nam', Trạng thái='Đang xử lý'\n3. Kiểm tra danh sách dòng hiển thị",
        "Kết quả kỳ vọng": "Bảng chỉ hiển thị các dòng thỏa mãn đồng thời cả 4 điều kiện lọc",
        "Kết quả thực tế": "Khi lọc mã '004679' + P1 + Nam + Đang xử lý, bảng hiển thị chính xác đúng 1 dòng INC004679 khớp hoàn toàn với truy vấn SQLite",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-UI-UPG-07",
        "Nhóm kiểm thử": "2. Thẻ KPI & Bộ lọc Đa tiêu chí",
        "Tên kịch bản": "Giữ nguyên số 'Vị trí' toàn hàng đợi sau khi lọc",
        "Các bước thực hiện": "1. Thực hiện lọc đa tiêu chí trả về tập con sự cố không đứng đầu bảng gốc\n2. Kiểm tra giá trị cột 'Vị trí' trên bảng UI và trong dữ liệu trả về",
        "Kết quả kỳ vọng": "Cột 'Vị trí' giữ nguyên thứ hạng toàn hàng đợi ban đầu của ticket, không bị đánh số lại từ 1",
        "Kết quả thực tế": "Playwright E2E xác nhận INC004679 giữ nguyên Vị trí = 9 trên giao diện; unit test xác nhận INC-A3 giữ nguyên <td>3</td> và INC-103 giữ position=3",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-UI-UPG-08",
        "Nhóm kiểm thử": "3. Xuất file (CSV/Excel)",
        "Tên kịch bản": "Xuất file CSV sau khi lọc và kiểm tra font tiếng Việt UTF-8, đủ cột, khớp số dòng",
        "Các bước thực hiện": "1. Thực hiện lọc bảng hàng đợi\n2. Bấm nút 'Tải CSV'\n3. Kiểm tra byte BOM UTF-8, mở file đọc nội dung và đối chiếu số dòng/cột",
        "Kết quả kỳ vọng": "File có UTF-8 BOM (utf-8-sig) mở bằng Excel không lỗi font tiếng Việt, đủ 9 cột EXPORT_HEADERS, số dòng dữ liệu khớp đúng bộ lọc",
        "Kết quả thực tế": "File CSV bắt đầu bằng UTF-8 BOM (\\xef\\xbb\\xbf), giải mã chuẩn 9 cột tiếng Việt ('Vị trí', 'Mã sự cố', 'Ưu tiên', 'Khu vực', 'Trạng thái'...), khớp 1 dòng đang lọc (INC004679, Vị trí 9)",
        "Trạng thái": "PASS",
    },
    {
        "Mã TC": "TC-UI-UPG-09",
        "Nhóm kiểm thử": "3. Xuất file (CSV/Excel)",
        "Tên kịch bản": "Xuất file Excel (.xlsx) sau khi lọc và kiểm tra bằng openpyxl",
        "Các bước thực hiện": "1. Thực hiện lọc bảng hàng đợi\n2. Bấm nút 'Tải Excel'\n3. Mở file .xlsx kiểm tra tên sheet, tiêu đề tiếng Việt, dữ liệu số/chuỗi và số dòng",
        "Kết quả kỳ vọng": "Mở được bằng Excel/openpyxl không lỗi định dạng hay font tiếng Việt, đủ 9 cột, giữ nguyên Vị trí toàn hàng đợi và khớp số dòng đang lọc",
        "Kết quả thực tế": "Sheet 'Hàng đợi sự cố' mở chuẩn xác, đủ 9 cột tiếng Việt có dấu, 1 dòng dữ liệu khớp bộ lọc (Vị trí=9, INC004679, P1, Nam, Đang xử lý, TTR=39.8924h)",
        "Trạng thái": "PASS",
    },
]

kpi_verification_data = [
    {
        "Hạng mục đối chiếu": "Thẻ KPI 1: Sự cố đang hoạt động",
        "Giá trị truy vấn SQLite (data/itsm_backlog.db)": "40",
        "Giá trị hiển thị trên UI": "40",
        "Kết quả": "KHỚP (PASS)",
    },
    {
        "Hạng mục đối chiếu": "Thẻ KPI 2: Sự cố khẩn cấp P1",
        "Giá trị truy vấn SQLite (data/itsm_backlog.db)": "7",
        "Giá trị hiển thị trên UI": "7",
        "Kết quả": "KHỚP (PASS)",
    },
    {
        "Hạng mục đối chiếu": "Thẻ KPI 3: TTR dự kiến trung bình",
        "Giá trị truy vấn SQLite (data/itsm_backlog.db)": "31.8295 giờ (-> 31,83 giờ)",
        "Giá trị hiển thị trên UI": "31,83 giờ",
        "Kết quả": "KHỚP (PASS)",
    },
    {
        "Hạng mục đối chiếu": "Thẻ KPI 4: Sự cố có TTR dự báo cao nhất",
        "Giá trị truy vấn SQLite (data/itsm_backlog.db)": "INC002124 (49.6553 giờ -> 49,66 giờ)",
        "Giá trị hiển thị trên UI": "INC002124 / 49,66 giờ",
        "Kết quả": "KHỚP (PASS)",
    },
    {
        "Hạng mục đối chiếu": "Bộ lọc đa tiêu chí + Vị trí (INC004679)",
        "Giá trị truy vấn SQLite (data/itsm_backlog.db)": "Rank gốc = 9 (P1, Nam, In Progress)",
        "Giá trị hiển thị trên UI & File Export": "Vị trí = 9 (1 dòng sau lọc, CSV/XLSX đủ 9 cột)",
        "Kết quả": "KHỚP (PASS)",
    },
    {
        "Hạng mục đối chiếu": "Unit tests tự động (tests/test_ui_upgrade_scrum52.py + hồi quy)",
        "Giá trị truy vấn SQLite (data/itsm_backlog.db)": "32 tests + 9 subtests",
        "Giá trị hiển thị trên UI & File Export": "32/32 passed, 9/9 subtests passed",
        "Kết quả": "PASS 100%",
    },
]

bug_log_data = [
    {
        "Mã Bug": "N/A - Không phát hiện lỗi",
        "Mức độ": "None",
        "Phạm vi": "UI/UX, KPI, Bộ lọc đa tiêu chí, Export CSV/Excel",
        "Mô tả": "Toàn bộ 9/9 kịch bản kiểm thử nghiệm thu trên trình duyệt Chromium (Playwright) và 32/32 ca kiểm thử tự động (pytest) đều đạt. Không có lỗi font tiếng Việt, không sai lệch KPI hay vị trí xếp hạng sau lọc.",
        "Trạng thái": "Verified / Accepted",
    }
]


def style_excel(file_path: Path) -> None:
    wb = openpyxl.load_workbook(file_path)

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fills = {
        "UI_Upgrade_Test_Cases": PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid"),
        "KPI_SQLite_Verification": PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid"),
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
        header_fill = fills.get(sheet_name, fills["UI_Upgrade_Test_Cases"])

        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border
        ws.row_dimensions[1].height = 28

        for row_idx in range(2, ws.max_row + 1):
            ws.row_dimensions[row_idx].height = 36 if sheet_name == "UI_Upgrade_Test_Cases" else 24
            for col_idx in range(1, ws.max_column + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = Font(name="Calibri", size=10)
                cell.border = thin_border
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                val_str = str(cell.value or "").strip().upper()
                if "PASS" in val_str:
                    cell.fill = pass_fill
                    cell.font = pass_font
                    cell.alignment = Alignment(horizontal="center", vertical="center")

        for col in ws.columns:
            max_len = max(
                max((len(line) for line in str(cell.value or "").splitlines()), default=0)
                for cell in col
            )
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 52)

    wb.save(file_path)


def main():
    with pd.ExcelWriter(EXCEL_PATH, engine="openpyxl") as writer:
        pd.DataFrame(test_cases_data).to_excel(writer, sheet_name="UI_Upgrade_Test_Cases", index=False)
        pd.DataFrame(kpi_verification_data).to_excel(writer, sheet_name="KPI_SQLite_Verification", index=False)
        pd.DataFrame(bug_log_data).to_excel(writer, sheet_name="Bug_Log", index=False)
    style_excel(EXCEL_PATH)
    print(f"Created report: {EXCEL_PATH}")


if __name__ == "__main__":
    main()
