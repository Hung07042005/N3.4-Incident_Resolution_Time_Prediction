---
noteId: "cefd4640e0ba11f18041690d8590f1b1"
tags: []

---

# Báo cáo đánh giá Baseline N3.4

## Phạm vi và phương pháp

Báo cáo đánh giá ba artifact Baseline v1 đã lưu trên các tập Train, Validation và Test. Không huấn luyện lại mô hình hoặc fit lại bước tiền xử lý. MAE và RMSE có đơn vị giờ; giá trị thấp hơn tốt hơn. R² không có đơn vị. Validation dùng để so sánh mô hình. Test chỉ dùng để ước lượng kết quả cuối cùng, không dùng để tinh chỉnh hoặc lựa chọn mô hình.

## Chỉ số theo tập dữ liệu

```text
                        Mô hình Tập dữ liệu  Số mẫu  MAE (giờ)  RMSE (giờ)      R²
             Hồi quy tuyến tính       Train     687     7.3774     11.9184  0.4153
Dự đoán bằng giá trị trung bình       Train     687    11.0788     15.5869  0.0000
   Dummy Regressor (trung bình)       Train     687    11.0788     15.5869  0.0000
             Hồi quy tuyến tính  Validation     147     6.1422      7.7959  0.5841
Dự đoán bằng giá trị trung bình  Validation     147     9.9911     12.1961 -0.0178
   Dummy Regressor (trung bình)  Validation     147     9.9911     12.1961 -0.0178
             Hồi quy tuyến tính        Test     147     7.5463     13.7063  0.2242
Dự đoán bằng giá trị trung bình        Test     147    10.2774     15.5610 -0.0000
   Dummy Regressor (trung bình)        Test     147    10.2774     15.5610 -0.0000
```

## So sánh trên Test

```text
                        Mô hình Tập dữ liệu  Số mẫu  MAE (giờ)  RMSE (giờ)      R²
             Hồi quy tuyến tính        Test     147     7.5463     13.7063  0.2242
Dự đoán bằng giá trị trung bình        Test     147    10.2774     15.5610 -0.0000
   Dummy Regressor (trung bình)        Test     147    10.2774     15.5610 -0.0000
```

## Chênh lệch tổng quát hóa

```text
                        Mô hình     Chỉ số   Train  Validation  Validation - Train    Test  Test - Train
             Hồi quy tuyến tính  MAE (giờ)  7.3774      6.1422             -1.2352  7.5463        0.1689
             Hồi quy tuyến tính RMSE (giờ) 11.9184      7.7959             -4.1224 13.7063        1.7880
             Hồi quy tuyến tính         R²  0.4153      0.5841              0.1688  0.2242       -0.1912
Dự đoán bằng giá trị trung bình  MAE (giờ) 11.0788      9.9911             -1.0878 10.2774       -0.8014
Dự đoán bằng giá trị trung bình RMSE (giờ) 15.5869     12.1961             -3.3908 15.5610       -0.0259
Dự đoán bằng giá trị trung bình         R²  0.0000     -0.0178             -0.0178 -0.0000       -0.0000
   Dummy Regressor (trung bình)  MAE (giờ) 11.0788      9.9911             -1.0878 10.2774       -0.8014
   Dummy Regressor (trung bình) RMSE (giờ) 15.5869     12.1961             -3.3908 15.5610       -0.0259
   Dummy Regressor (trung bình)         R²  0.0000     -0.0178             -0.0178 -0.0000       -0.0000
```

## Đối chiếu với notebook huấn luyện

Các chỉ số từ artifact được đối chiếu với kết quả đã làm tròn trong notebook huấn luyện Baseline. R² trên Test của các mô hình dự đoán hằng số chỉ được mô tả là xấp xỉ 0, nên không dùng làm giá trị đối chiếu số.

```text
                        Mô hình Tập dữ liệu     Chỉ số  Tham chiếu huấn luyện  Kết quả artifact  Sai lệch tuyệt đối
             Hồi quy tuyến tính       Train  MAE (giờ)               7.377400          7.377409            0.000009
             Hồi quy tuyến tính       Train RMSE (giờ)              11.918400         11.918361            0.000039
             Hồi quy tuyến tính       Train         R²               0.415300          0.415324            0.000024
             Hồi quy tuyến tính  Validation  MAE (giờ)               6.142200          6.142175            0.000025
             Hồi quy tuyến tính  Validation RMSE (giờ)               7.795900          7.795947            0.000047
             Hồi quy tuyến tính  Validation         R²               0.584100          0.584130            0.000030
             Hồi quy tuyến tính        Test  MAE (giờ)               7.546300          7.546328            0.000028
             Hồi quy tuyến tính        Test RMSE (giờ)              13.706300         13.706323            0.000023
             Hồi quy tuyến tính        Test         R²               0.224200          0.224153            0.000047
Dự đoán bằng giá trị trung bình       Train  MAE (giờ)              11.078800         11.078836            0.000036
Dự đoán bằng giá trị trung bình       Train RMSE (giờ)              15.586900         15.586863            0.000037
Dự đoán bằng giá trị trung bình       Train         R²               0.000000          0.000000            0.000000
Dự đoán bằng giá trị trung bình  Validation  MAE (giờ)               9.991100          9.991055            0.000045
Dự đoán bằng giá trị trung bình  Validation RMSE (giờ)              12.196100         12.196063            0.000037
Dự đoán bằng giá trị trung bình  Validation         R²              -0.017800         -0.017792            0.000008
Dự đoán bằng giá trị trung bình        Test  MAE (giờ)              10.277400         10.277391            0.000009
Dự đoán bằng giá trị trung bình        Test RMSE (giờ)              15.561000         15.560960            0.000040
   Dummy Regressor (trung bình)       Train  MAE (giờ)              11.078800         11.078836            0.000036
   Dummy Regressor (trung bình)       Train RMSE (giờ)              15.586900         15.586863            0.000037
   Dummy Regressor (trung bình)       Train         R²               0.000000          0.000000            0.000000
   Dummy Regressor (trung bình)  Validation  MAE (giờ)               9.991100          9.991055            0.000045
   Dummy Regressor (trung bình)  Validation RMSE (giờ)              12.196100         12.196063            0.000037
   Dummy Regressor (trung bình)  Validation         R²              -0.017800         -0.017792            0.000008
   Dummy Regressor (trung bình)        Test  MAE (giờ)              10.277400         10.277391            0.000009
   Dummy Regressor (trung bình)        Test RMSE (giờ)              15.561000         15.560960            0.000040
```

## Phân tích lỗi và biểu đồ

Tệp CSV phân tích lỗi trên Test gồm số mẫu, MAE, RMSE và residual trung bình theo mức độ ưu tiên, loại sự cố và khoảng TTR thực tế. Các ngưỡng chia khoảng TTR được xác định từ tứ phân vị target của Train (giờ): [19.235, 27.71, 36.33].

- [TTR thực tế và dự đoán](actual_vs_predicted_test.png)
- [Phân phối residual](residual_distribution_test.png)
- [MAE theo mức độ ưu tiên](mae_by_priority_test.png)
- [MAE theo loại sự cố](mae_by_incident_type_test.png)

## Giới hạn

Kiểm toán chia tập theo thời gian ghi nhận 34 nhãn Train chưa khả dụng tại thời điểm bắt đầu Validation và 31 nhãn Validation chưa khả dụng tại thời điểm bắt đầu Test. Không thể điều chỉnh các artifact đã fit để tuân thủ những mốc thời gian này nếu không huấn luyện lại; việc đó nằm ngoài phạm vi đánh giá. Vì vậy, hãy hiểu kết quả là đánh giá hồi cứu trên các tập dữ liệu đã công bố, không phải mô phỏng nghiêm ngặt tại thời điểm triển khai. Dự đoán chỉ hỗ trợ ra quyết định của con người, không thay thế đánh giá của nhân viên vận hành.
