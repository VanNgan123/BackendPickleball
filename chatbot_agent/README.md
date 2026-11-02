# Pickleball AI Agent — Local Qwen 3.5

AI Agent mặc định chạy hoàn toàn local bằng:

- Chat và function calling: qwen3.5:9b.
- RAG embedding: qwen3-embedding:0.6b.
- Runtime model: Ollama tại http://127.0.0.1:11434.
- Dữ liệu thương mại: REST API backend hiện có.

Gemini không còn bắt buộc. Agent khởi động không cần API_KEY_CHAT; chỉ dùng Gemini khi người vận hành chủ động cấu hình.

## Phạm vi an toàn

| Chức năng | Trạng thái | Nguồn quyết định |
|---|---|---|
| Tư vấn sản phẩm/kiến thức | Bật | Qwen + RAG/Product API |
| Giá, khuyến mãi, tồn kho, review | Bật | Commerce Backend |
| Xem giỏ/đơn của tôi | Bật, cần đăng nhập | Backend + JWT |
| Kiểm tra coupon/phí ship | Bật, cần đăng nhập | Backend tính từ giỏ thật |
| Tạo đơn | Bật, preview và xác nhận hai bước | Backend + JWT |
| Tạo link ZaloPay | Bật, xác nhận riêng | Payment Backend |
| AI tự thanh toán/trừ tiền | Tắt | Không có tool |
| AI hủy đơn/hoàn tiền | Tắt | Không có tool |

Model local chỉ đề xuất tool. Backend vẫn tự đọc giỏ, giá, tồn kho, coupon, phí ship và kiểm tra token xác nhận. Đổi từ Gemini sang Qwen không nới quyền của Agent.

## Cài lần đầu trên Windows

1. Cài và mở Ollama.
2. Trong chatbot_agent, cài thư viện Python:

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
~~~

3. Chạy script chuẩn bị model và RAG:

~~~powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_ollama.ps1
~~~

Script sẽ tải qwen3.5:9b, tải qwen3-embedding:0.6b và tạo file RAG local từ chatbot_data_pickleball.csv.

Nếu muốn chạy thủ công:

~~~powershell
ollama pull qwen3.5:9b
ollama pull qwen3-embedding:0.6b
$env:PYTHONPATH = (Get-Location).Path
python -m embedding.rebuild_rag
~~~

## Cấu hình

Gói cập nhật không chép đè .env. Cấu hình mặc định đã là local nên có thể chạy ngay sau khi Ollama và các model sẵn sàng.

Nếu muốn khai báo rõ, thêm vào chatbot_agent/.env:

~~~env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_CHAT_MODEL=qwen3.5:9b
OLLAMA_THINK=false
OLLAMA_NUM_CTX=4096
OLLAMA_KEEP_ALIVE=1h
OLLAMA_EMBEDDING_KEEP_ALIVE=0

EMBEDDING_PROVIDER=ollama
OLLAMA_EMBEDDING_MODEL=qwen3-embedding:0.6b
RAG_AUTO_REBUILD=true
RAG_THRESHOLD=0.35
RAG_TOP_K=3

BACKEND_URL=http://localhost:3001
MAX_TOOL_ITERATIONS=3
MAX_HISTORY_TURNS=8
MAX_OUTPUT_TOKENS=512
MODEL_WARMUP=true
MODEL_TIMEOUT_SECONDS=120
~~~

RAG_AUTO_REBUILD=true cho phép Agent tự tạo lại index khi file chưa có hoặc được tạo bởi model embedding khác. Nên chạy python -m embedding.rebuild_rag trước để lần hỏi đầu tiên không phải chờ.

### Gemini tùy chọn

Chỉ chuyển hẳn sang Gemini khi cần:

~~~env
LLM_PROVIDER=gemini
EMBEDDING_PROVIDER=gemini
API_KEY_CHAT=your_new_key
~~~

Hoặc cho phép gửi yêu cầu lên Gemini khi Ollama lỗi:

~~~env
LLM_PROVIDER=ollama
LLM_FALLBACK_PROVIDER=gemini
API_KEY_CHAT=your_new_key
~~~

Mặc định LLM_FALLBACK_PROVIDER để trống nên dữ liệu chat không tự rời máy.

## Chạy local

Mở ba cửa sổ terminal.

Backend:

~~~powershell
cd learn-backend
npm run dev
~~~

Agent:

~~~powershell
cd chatbot_agent
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Get-Location).Path
python -m uvicorn src.main:app --host 127.0.0.1 --port 8001
~~~

Frontend:

~~~powershell
cd frontend_pickleball
npm run dev
~~~

Mở http://localhost:5173. Health check Agent: http://127.0.0.1:8001/. Kết quả health check hiển thị provider/model đang cấu hình nhưng không lộ secret.

ChatWidget dùng `POST /agent/chat/stream` để nhận SSE có các sự kiện `session`,
`status`, `token`, `result` và `error`. Người dùng có thể dừng sinh bằng cách hủy
request; server sẽ hủy tác vụ tương ứng. Endpoint `POST /agent/chat` cũ vẫn được
giữ để tương thích với script đánh giá. Khi `MODEL_WARMUP=true`, Agent nạp model
nền lúc khởi động và health check báo `model_loaded` cùng `warmup_error`.

## RAG local

Index Qwen nằm mặc định tại embedding/qa_with_embeddings_qwen3.parquet. File Gemini cũ không bị sửa và không được dùng khi EMBEDDING_PROVIDER=ollama.

Tạo lại index sau khi sửa CSV:

~~~powershell
cd chatbot_agent
$env:PYTHONPATH = (Get-Location).Path
python -m embedding.rebuild_rag
~~~

Không dùng chung một file vector giữa hai model embedding. Agent kiểm tra embedding_provider, embedding_model và số chiều trước khi truy vấn.

## Kiểm thử

~~~powershell
cd chatbot_agent
$env:PYTHONPATH = (Get-Location).Path
python -m unittest discover -s tests -v
~~~

Các test provider dùng mock HTTP, không tải model, không gọi Gemini và không tiêu tốn quota.

## Xử lý lỗi nhanh

- Không kết nối được Ollama: mở ứng dụng Ollama hoặc chạy ollama serve.
- Model not found: chạy lại hai lệnh ollama pull.
- RAG báo sai model/số chiều: chạy python -m embedding.rebuild_rag.
- Máy thiếu RAM/VRAM: giữ OLLAMA_NUM_CTX ở 4096, đóng ứng dụng nặng và giữ nguyên lớp xác nhận an toàn.
- Port 11434 bị đổi: cập nhật OLLAMA_BASE_URL.

Phần deploy/Docker không thuộc bản cập nhật này.
