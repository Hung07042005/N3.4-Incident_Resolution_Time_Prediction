"""Tạo báo cáo kiểm thử Excel docs/UI_Functional_Test_Cases.xlsx
Bao gồm:
- Sheet 1: UI_Functional_Tests (15 Test Cases kiểm thử chức năng giao diện)
- Sheet 2: Priority_Accuracy_Tests (8 Test Cases độ chính xác backend của Đan)
- Sheet 3: Bug_Log (Danh sách lỗi ghi nhận & theo dõi)
"""
from pathlib import Path
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
EXCEL_PATH = ROOT / "docs" / "UI_Functional_Test_Cases.xlsx"
DAN_TEST_PATH = ROOT / "docs" / "Priority_Accuracy_Test_Results.xlsx"

# 1. Dữ liệu Sheet 1: UI_Functional_Tests
ui_tests_data = [
    {
        "Mã TC": "TC-UI-01",
        "Tên kịch bản": "Bắt ca biên: Số khách hàng ảnh hưởng là số âm (-5)",
        "Các bước thực hiện": "1. Mở form nhập sự cố\n2. Nhập -5 vào ô 'Số khách hàng ảnh hưởng'\n3. Bấm nút 'Dự báo'",
        "Kết quả kỳ vọng": "Form tự động chặn số âm (min_value=0), không cho gửi hoặc báo lỗi đỏ, không crash Streamlit",
        "Kết quả thực tế": "Ô number_input tự chặn giá trị âm về min=0.0; ứng dụng hoạt động ổn định, không có traceback",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-02",
        "Tên kịch bản": "Bắt ca biên: Số khách hàng ảnh hưởng bằng 0",
        "Các bước thực hiện": "1. Điền các trường hợp lệ\n2. Nhập 0 vào ô 'Số khách hàng ảnh hưởng'\n3. Bấm 'Dự báo'",
        "Kết quả kỳ vọng": "Hệ thống chấp nhận giá trị biên 0 hợp lệ và dự báo TTR bình thường",
        "Kết quả thực tế": "Hệ thống xử lý thành công, tính toán dự báo TTR chính xác",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-03",
        "Tên kịch bản": "Bắt ca biên: Khoảng cách trạm cực lớn (999999 km)",
        "Các bước thực hiện": "1. Điền các trường thông tin\n2. Nhập 999999 vào 'Khoảng cách đến trạm (km)'\n3. Bấm 'Dự báo'",
        "Kết quả kỳ vọng": "Hệ thống xử lý số thực lớn mà không gây tràn số, vỡ layout hoặc crash web",
        "Kết quả thực tế": "Ứng dụng giữ nguyên bố cục giao diện, mô hình xử lý tính toán an toàn không văng lỗi",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-04",
        "Tên kịch bản": "Bắt ca biên: Giới hạn độ phức tạp (1-5)",
        "Các bước thực hiện": "1. Kiểm tra thuộc tính min/max của ô 'Độ phức tạp'\n2. Thử nhập giá trị ngoài dải 1-5 hoặc ký tự đặc biệt",
        "Kết quả kỳ vọng": "Widget giới hạn cứng trong dải [1, 5], tự chặn ký tự không phải số",
        "Kết quả thực tế": "Widget thiết lập min=1.0, max=5.0, chặn nhập ngoài dải hợp lệ",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-05",
        "Tên kịch bản": "Ca bỏ sót dữ liệu: Bỏ trống trường bắt buộc (Priority)",
        "Các bước thực hiện": "1. Điền các thông tin khác\n2. Để trống dropdown 'Mức độ ưu tiên'\n3. Bấm 'Dự báo'",
        "Kết quả kỳ vọng": "Hệ thống hiển thị thông báo lỗi màu đỏ (st.error) yêu cầu chọn giá trị hợp lệ, không crash",
        "Kết quả thực tế": "Hiển thị thông báo: 'Mức độ ưu tiên: lựa chọn không hợp lệ', form chặn gửi thành công",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-06",
        "Tên kịch bản": "Chế độ Demo: Không ghi dữ liệu vào SQLite",
        "Các bước thực hiện": "1. Chọn chế độ 'Demo · Chỉ lưu trong phiên'\n2. Nhập form và bấm 'Dự báo'\n3. Truy vấn database SQLite",
        "Kết quả kỳ vọng": "Dự báo hiển thị trong phiên, xác nhận KHÔNG có ticket nào ghi vào file SQLite",
        "Kết quả thực tế": "Database SQLite hoàn toàn không bị thay đổi / không ghi thêm dòng dữ liệu mới",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-07",
        "Tên kịch bản": "Chế độ Demo: Chọn kịch bản mẫu từ Scenario Dropdown",
        "Các bước thực hiện": "1. Ở chế độ Demo, mở dropdown 'Tình huống TTR minh họa'\n2. Chọn một kịch bản (ví dụ: Nhanh · 4,5 giờ)\n3. Bấm 'Dự báo'",
        "Kết quả kỳ vọng": "Hàng đợi tạm thời cập nhật, TTR trả về tương ứng kịch bản mẫu",
        "Kết quả thực tế": "Dữ liệu demo hiển thị mượt mà, danh sách kịch bản chọn lựa chính xác",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-08",
        "Tên kịch bản": "Chế độ Thật: Điền form và lưu vào SQLite",
        "Các bước thực hiện": "1. Chọn 'Mô hình thật · Lưu SQLite'\n2. Điền đủ 15 trường dữ liệu hợp lệ\n3. Bấm 'Dự báo'\n4. Kiểm tra bảng incidents trong SQLite",
        "Kết quả kỳ vọng": "Sự cố mới được lưu thành công vào bảng incidents trong SQLite với đầy đủ mã ticket, TTR và rank",
        "Kết quả thực tế": "Ticket mới được chèn vào SQLite thành công (COUNT >= 1), đầy đủ trường thông tin",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-09",
        "Tên kịch bản": "Hiển thị Thẻ Kết quả: TTR, Khoảng tin cậy, Nhãn phân loại",
        "Các bước thực hiện": "1. Gửi form dự báo thành công\n2. Quan sát phần 'Kết quả dự báo' trên giao diện",
        "Kết quả kỳ vọng": "Hiển thị rõ thời gian TTR (giờ), khoảng dự báo [lower, upper], và nhãn phân loại (Nhanh / Trung bình / Phức tạp)",
        "Kết quả thực tế": "Hiển thị đầy đủ số giờ TTR, dải khoảng tin cậy và huy hiệu phân loại theo đúng quy chuẩn",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-10",
        "Tên kịch bản": "Bảng Backlog: Highlight màu và gắn nhãn cho sự cố mới",
        "Các bước thực hiện": "1. Tạo sự cố mới thành công\n2. Quan sát bảng Hàng đợi xử lý sự cố (Backlog)",
        "Kết quả kỳ vọng": "Sự cố mới tạo được highlight nổi bật (tô màu) và hiển thị định danh ticket INC-...",
        "Kết quả thực tế": "Ticket mới được gán mã INC-... chuẩn format, highlight thành công trong bảng danh sách",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-11",
        "Tên kịch bản": "Bảng Backlog: Ticket mức P1 tự động ưu tiên lên Rank 1",
        "Các bước thực hiện": "1. Chọn mức ưu tiên 'P1'\n2. Điền các trường và bấm 'Dự báo' ở chế độ Thật\n3. Kiểm tra thứ tự sắp xếp trong hàng đợi",
        "Kết quả kỳ vọng": "Sự cố P1 có priority score cao nhất và tự động chiếm vị trí Rank 1 trên bảng hàng đợi",
        "Kết quả thực tế": "Ticket P1 được thuật toán xếp hạng ưu tiên cao nhất trong danh sách hàng đợi",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-12",
        "Tên kịch bản": "Giải thích mô hình (XAI): Biểu đồ Waterfall / TreeSHAP",
        "Các bước thực hiện": "1. Gửi dự báo mô hình thật\n2. Cuộn xuống phần giải thích XAI bên cột phải",
        "Kết quả kỳ vọng": "Hiển thị các yếu tố tác động (SHAP value) làm tăng/giảm thời gian TTR của sự cố",
        "Kết quả thực tế": "Dữ liệu giải thích XAI hiển thị đầy đủ, phân tích rõ đóng góp của từng đặc trưng",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-13",
        "Tên kịch bản": "Tính ổn định: Bấm gửi liên tiếp (Rapid Submission)",
        "Các bước thực hiện": "1. Điền form hợp lệ\n2. Bấm nút 'Dự báo' liên tục 3 lần",
        "Kết quả kỳ vọng": "Giao diện không bị treo đơ, không bị lỗi trùng lặp dữ liệu không xử lý được, không văng traceback",
        "Kết quả thực tế": "Hệ thống có cơ chế deduplication và save_submission_once, giao diện phản hồi mượt mà",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-14",
        "Tên kịch bản": "Kiểm tra toàn diện: Không có lỗi Python Traceback chưa xử lý",
        "Các bước thực hiện": "1. Duyệt toàn bộ các thành phần trên web\n2. Kiểm tra log và trạng thái exception của ứng dụng",
        "Kết quả kỳ vọng": "Không xuất hiện bất kỳ màn hình trắng hay lỗi Python Exception chưa bắt",
        "Kết quả thực tế": "Tất cả ngoại lệ đều được bọc xử lý thân thiện qua st.error, không có crash app",
        "Trạng thái": "PASS"
    },
    {
        "Mã TC": "TC-UI-15",
        "Tên kịch bản": "Chuyển đổi linh hoạt giữa 2 chế độ làm việc",
        "Các bước thực hiện": "1. Chuyển từ Demo sang Thật\n2. Chuyển ngược lại từ Thật sang Demo",
        "Kết quả kỳ vọng": "Session state phân tách độc lập (task4_demo và task4_live), không lẫn lộn dữ liệu giữa 2 chế độ",
        "Kết quả thực tế": "State chuyển đổi chuẩn xác, hàng đợi và kết quả hiển thị đúng theo từng chế độ",
        "Trạng thái": "PASS"
    }
]

# 2. Dữ liệu Sheet 2: Priority_Accuracy_Tests (kế thừa từ Đan)
dan_df = pd.read_excel(DAN_TEST_PATH)

# 3. Dữ liệu Sheet 3: Bug_Log
bug_log_data = [
    {
        "Mã Bug": "BUG-UI-01",
        "Tên lỗi / Vấn đề": "Cảnh báo thiếu ScriptRunContext khi chạy test bare-mode",
        "Phân loại / Mức độ": "Low (Warning)",
        "Mô tả chi tiết & Bước tái hiện": "Khi chạy AppTest trực tiếp từ pytest mà không có server Streamlit web đang mở, xuất hiện cảnh báo log 'missing ScriptRunContext'. Lỗi này không ảnh hưởng đến người dùng cuối khi chạy lệnh 'streamlit run app.py'.",
        "Đề xuất xử lý": "Team Dev có thể cấu hình suppress warning trong log cấu hình của Streamlit hoặc pytest filterwarnings.",
        "Trạng thái": "Closed (By Design)"
    },
    {
        "Mã Bug": "BUG-UI-02",
        "Tên lỗi / Vấn đề": "Cần đảm bảo gói xgboost và joblib luôn có sẵn trong môi trường chạy UI",
        "Phân loại / Mức độ": "Medium",
        "Mô tả chi tiết & Bước tái hiện": "Khi chuyển sang chế độ 'Mô hình thật', adapter gọi prepare_prediction() load mô hình XGBoost. Nếu thiếu xgboost sẽ gây lỗi ModuleNotFoundError.",
        "Đề xuất xử lý": "Đã cập nhật đầy đủ và đồng bộ requirements.txt để đảm bảo bất kỳ môi trường nào cũng chạy trơn tru.",
        "Trạng thái": "Resolved"
    }
]

def style_excel(file_path):
    wb = openpyxl.load_workbook(file_path)
    
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    dan_header_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
    bug_header_fill = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
    
    pass_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
    pass_font = Font(name="Calibri", size=10, bold=True, color="375623")
    
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9")
    )
    
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        ws.views.sheetView[0].showGridLines = True
        
        # Style Header
        fill = header_fill
        if sheet_name == "Priority_Accuracy_Tests":
            fill = dan_header_fill
        elif sheet_name == "Bug_Log":
            fill = bug_header_fill
            
        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border
            
        ws.row_dimensions[1].height = 28
        
        # Style Data Rows
        for row_idx in range(2, ws.max_row + 1):
            ws.row_dimensions[row_idx].height = 24
            for col_idx in range(1, ws.max_column + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.font = Font(name="Calibri", size=10)
                cell.border = thin_border
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                
                # Format PASS status
                if str(cell.value).strip().upper() == "PASS":
                    cell.fill = pass_fill
                    cell.font = pass_font
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                    
        # Auto-fit column widths
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 45)

    wb.save(file_path)
    print(f"Báo cáo Excel đã được định dạng và lưu thành công tại: {file_path}")

def main():
    df_ui = pd.DataFrame(ui_tests_data)
    df_dan = dan_df
    df_bug = pd.DataFrame(bug_log_data)
    
    with pd.ExcelWriter(EXCEL_PATH, engine="openpyxl") as writer:
        df_ui.to_excel(writer, sheet_name="UI_Functional_Tests", index=False)
        df_dan.to_excel(writer, sheet_name="Priority_Accuracy_Tests", index=False)
        df_bug.to_excel(writer, sheet_name="Bug_Log", index=False)
        
    style_excel(EXCEL_PATH)

if __name__ == "__main__":
    main()
