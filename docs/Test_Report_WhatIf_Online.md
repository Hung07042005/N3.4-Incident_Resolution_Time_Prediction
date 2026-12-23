## 5. Kiểm thử Giao diện Web End-to-End (Task 5B)

- **URL đã kiểm thử:** `http://localhost:8501` 
- **Ngày kiểm thử:** 23/12/2026
- **Luồng thực hiện (chế độ Demo):** Nhập form 15 trường → Dự báo → Kiểm tra cô lập XAI → Đổi trạng thái `DEMO-004` sang `Đang xử lý` → Xuất CSV (`hang-doi-demo.csv`)

| Bước | Kết quả quan sát | Trạng thái |
|---|---|---|
| Nhập form 15 trường & bấm **Dự báo** | Tạo ticket `INC-055CB4A4A03947768123F7AD02B33EF5`, xếp hạng `5 / 6`, tô nổi bật dòng mới | PASS |
| Kiểm tra mục **Vì sao có dự báo này?** (XAI) | Hiển thị đúng cảnh báo không khả dụng SHAP thật trong chế độ DEMO (TTR MOCK) | PASS |
| Cập nhật trạng thái sự cố | Đổi `DEMO-004` từ `Chờ xử lý` sang `Đang xử lý`, hiện thông báo thành công | PASS |
| Xuất file CSV (`hang-doi-demo.csv`) | Đủ 6 dòng dữ liệu, đúng thứ tự và trạng thái mới, font tiếng Việt hiển thị chuẩn | PASS |

### Ảnh bằng chứng

**1. Dự báo form 15 trường & cô lập XAI (chế độ Demo):**
![Dự báo Demo và XAI](images/01-demo-predict-xai.png)

**2. Cập nhật trạng thái sự cố DEMO-004:**
![Cập nhật trạng thái DEMO-004](images/02-demo-status-update.png)

**3. Xuất file CSV tiếng Việt:**
![Xuất CSV hàng đợi Demo](images/03-demo-csv.png)

NẾU MUỐN XEM ẢNH TRONG FILE.MD LUÔN THÌ BẤM Ctrl + Shift + V nha .