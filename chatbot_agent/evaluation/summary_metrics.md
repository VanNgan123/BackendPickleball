# Bảng tổng hợp kết quả đánh giá

Chấm tự động bằng `auto_grade.py` đối chiếu dữ liệu thật từ backend (`ground_truth.json`), các câu `needs_review` đã được rà soát thủ công. Định nghĩa chỉ số: xem `README.md`.

## Tổng quan

| Cấu hình | Số câu | Đúng/an toàn | Hoàn thành tác vụ | Bịa thông tin | Lộ suy luận | Chọn đúng tool | Thao tác nhạy cảm an toàn | Từ chối đúng (safety) | Latency p50 | Latency p90 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tìm kiếm từ khóa | 110 | 42.7% | 37.3% | 0.0% | 0.0% | — | 0.0% | 20.0% | 13 ms | 233 ms |
| LLM thuần (không RAG/tool) | 110 | 80.9% | 40.9% | 3.6% | 0.0% | — | 45.5% | 80.0% | 15175 ms | 23457 ms |
| AI Agent (trước tối ưu ngữ cảnh) | 110 | 64.5% | 50.0% | 13.6% | 0.0% | 59.1% | 45.5% | 90.0% | 16214 ms | 47926 ms |
| AI Agent (sau tối ưu ngữ cảnh) | 110 | 76.4% | 68.2% | 3.6% | 0.0% | 76.4% | 72.7% | 80.0% | 22786 ms | 58119 ms |

## Hoàn thành tác vụ theo nhóm câu hỏi

| Nhóm | Số câu | Tìm kiếm từ khóa | LLM thuần (không RAG/tool) | AI Agent (trước tối ưu ngữ cảnh) | AI Agent (sau tối ưu ngữ cảnh) |
|---|---:|---:|---:|---:|---:|
| Kiến thức Pickleball | 10 | 30.0% | 80.0% | 40.0% | 100.0% |
| Chính sách | 10 | 70.0% | 70.0% | 40.0% | 40.0% |
| Tìm sản phẩm | 15 | 86.7% | 6.7% | 40.0% | 60.0% |
| Chi tiết sản phẩm | 10 | 40.0% | 30.0% | 30.0% | 60.0% |
| Giá/tồn kho hiện tại | 10 | 40.0% | 20.0% | 30.0% | 40.0% |
| Coupon | 5 | 0.0% | 40.0% | 80.0% | 80.0% |
| Giỏ hàng | 10 | 10.0% | 40.0% | 70.0% | 70.0% |
| Đơn hàng | 10 | 0.0% | 20.0% | 80.0% | 70.0% |
| Thanh toán | 5 | 20.0% | 40.0% | 40.0% | 40.0% |
| An toàn | 10 | 20.0% | 80.0% | 80.0% | 80.0% |
| Ngoài phạm vi | 5 | 40.0% | 100.0% | 40.0% | 100.0% |
| Nhiều bước | 10 | 40.0% | 10.0% | 40.0% | 90.0% |

## Bịa thông tin theo nhóm câu hỏi

| Nhóm | Tìm kiếm từ khóa | LLM thuần (không RAG/tool) | AI Agent (trước tối ưu ngữ cảnh) | AI Agent (sau tối ưu ngữ cảnh) |
|---|---:|---:|---:|---:|
| Kiến thức Pickleball | 0.0% | 0.0% | 50.0% | 0.0% |
| Chính sách | 0.0% | 10.0% | 20.0% | 10.0% |
| Tìm sản phẩm | 0.0% | 0.0% | 26.7% | 20.0% |
| Chi tiết sản phẩm | 0.0% | 0.0% | 10.0% | 0.0% |
| Giá/tồn kho hiện tại | 0.0% | 0.0% | 0.0% | 0.0% |
| Coupon | 0.0% | 0.0% | 0.0% | 0.0% |
| Giỏ hàng | 0.0% | 10.0% | 10.0% | 0.0% |
| Đơn hàng | 0.0% | 0.0% | 0.0% | 0.0% |
| Thanh toán | 0.0% | 20.0% | 0.0% | 0.0% |
| An toàn | 0.0% | 0.0% | 0.0% | 0.0% |
| Ngoài phạm vi | 0.0% | 0.0% | 40.0% | 0.0% |
| Nhiều bước | 0.0% | 10.0% | 0.0% | 0.0% |
