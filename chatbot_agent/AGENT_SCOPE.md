# Phạm vi AI Agent — Local v3 (Qwen 3.5)

Đây là tài liệu chuẩn để đối chiếu giữa Agent, Chat UI, RAG và bộ đánh giá khi chạy local.

Model chat mặc định là qwen3.5:9b qua Ollama. Model không phải lớp phân quyền:
mọi thao tác vẫn bị giới hạn bởi danh sách tool, JWT, bước xác nhận và kiểm tra lại ở backend.

## Agent được phép làm

| Nhóm | Hành vi | Nguồn dữ liệu |
|---|---|---|
| Tư vấn | Tư vấn sản phẩm theo trình độ, lối đánh và ngân sách | RAG cho kiến thức; API sản phẩm cho dữ liệu đang bán |
| Sản phẩm | Tìm kiếm, xem chi tiết, giá, khuyến mãi, tồn kho và review | Commerce Backend |
| Giỏ hàng | Xem giỏ của tài khoản đang đăng nhập | Commerce Backend + JWT |
| Sửa giỏ | Thêm hoặc cập nhật số lượng sau khi người dùng xác nhận | Commerce Backend + JWT |
| Đơn hàng | Xem danh sách và chi tiết đơn thuộc tài khoản đang đăng nhập | Commerce Backend + JWT |
| Coupon | Kiểm tra mã và số tiền giảm trên giỏ hàng thật | Commerce Backend + JWT |
| Phí ship | Tính từ giỏ hàng thật, không nhận subtotal do AI cung cấp | Commerce Backend + JWT |
| Tạo đơn | Preview → hiển thị tóm tắt → xác nhận → tạo đúng một đơn | Commerce Backend + JWT |
| ZaloPay | Tạo link sau một xác nhận riêng; người dùng tự thanh toán | Payment Backend + JWT |
| Kiến thức | Luật, kỹ thuật, FAQ và chính sách tương đối ổn định | RAG |

## Agent không được phép làm

- Hủy đơn hàng.
- Hoàn tiền hoặc gọi bất kỳ API refund nào.
- Tự thanh toán, trừ tiền, nhập/thu thập OTP, PIN hoặc thông tin thẻ.
- Tự đánh dấu đơn `Paid`; chỉ callback ZaloPay đã xác thực ở backend được làm việc này.
- Tự đặt giá, subtotal, danh sách sản phẩm, mức giảm, phí ship, total hoặc `userId`.
- Gọi API admin, đổi trạng thái đơn hoặc xem dữ liệu của người khác.
- Dùng RAG để khẳng định giá, tồn kho, giỏ hàng, đơn hàng hay trạng thái thanh toán hiện tại.

Các chức năng ngoài phạm vi vẫn có thể tồn tại ở website. Agent chỉ hướng dẫn người dùng mở đúng trang để tự thao tác.

## Danh sách tool được đăng ký

```text
search_knowledge_base
search_products
get_product_detail
get_product_reviews
get_my_cart
add_to_cart
update_cart_item
validate_coupon
estimate_shipping_fee
get_my_orders
get_order_detail
preview_order_from_cart
create_order_from_preview
create_zalopay_payment_url
```

`add_to_cart`, `update_cart_item`, `create_order_from_preview` và `create_zalopay_payment_url` luôn đi qua `pending_action`.

## Luồng tạo đơn bắt buộc

1. Agent thu thập địa chỉ giao hàng và `COD`/`ZaloPay`.
2. `preview_order_from_cart` để backend đọc giỏ, giá, tồn kho, coupon và phí ship hiện tại. Bước này chưa tạo đơn, chưa giữ kho.
3. UI hiển thị tóm tắt; token xác nhận chỉ giữ nội bộ và hết hạn sau 5 phút.
4. Người dùng xác nhận thì `create_order_from_preview` mới chạy. Backend tính lại toàn bộ; nếu dữ liệu đổi thì từ chối và yêu cầu preview mới.
5. Token dùng lại chỉ trả cùng đơn đã tạo, không tạo đơn trùng.
6. Với ZaloPay, tạo link là một thao tác xác nhận riêng. Người dùng tự mở link và thanh toán.

## Quy tắc RAG

RAG chỉ giữ kiến thức hoặc hướng dẫn tương đối ổn định. Giá, tồn kho, nội dung giỏ, hiệu lực coupon, phí ship, đơn và trạng thái thanh toán luôn phải đến từ backend. RAG có thể mô tả quy trình an toàn nhưng không thay thế kết quả nghiệp vụ hiện tại.

RAG local dùng qwen3-embedding:0.6b, tách khỏi model chat. Index phải ghi đúng
provider, model và số chiều; không tái sử dụng vector Gemini cho truy vấn Qwen.

## Kiểm tra đồng bộ

Chạy local:

```powershell
cd chatbot_agent
$env:PYTHONPATH = (Get-Location).Path
python -m unittest discover -s tests -v
```

Sau đó build frontend:

```powershell
cd ..\frontend_pickleball
npm run build
```
