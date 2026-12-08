# Đánh giá AI Agent Pickleball

Thư mục này tạo bảng số cho chương **Thực nghiệm và đánh giá**. Các script ở đây chỉ đo, không sửa code của Agent, backend hay frontend.

## Mục tiêu

So sánh 3 cấu hình trên cùng 110 câu hỏi (`eval_questions.csv`, 12 nhóm):

| Cấu hình | Mô tả |
|---|---|
| `keyword` | Tìm kiếm từ khóa giống ô search của website: gọi `/api/products/search` thật + tra FAQ theo từ khóa. Không LLM. |
| `llm_only` | Cùng model local với Agent (`qwen3.5:4b`) nhưng không có RAG và không có tool. |
| `agent_truoc_toiuu` | AI Agent trước đợt tối ưu ngân sách ngữ cảnh (giữ lại để so sánh). |
| `agent` | AI Agent hiện tại: RAG + Function Calling + cơ chế xác nhận, gọi qua `/agent/chat/stream`. |

Hai cấu hình Agent dùng cùng bộ câu hỏi và cùng cách chấm, nên chênh lệch giữa
chúng đo đúng tác động của đợt tối ưu (rút gọn dữ liệu gửi model, prompt tiếng
Việt có dấu, ép tra RAG cho câu hỏi kiến thức).

Mỗi cấu hình có file rà soát tay riêng: `manual_overrides.csv` cho `agent`,
`manual_overrides_truoc_toiuu.csv` cho `agent_truoc_toiuu`,
`manual_overrides_policy_check.csv` cho lần đo lại riêng nhóm chính sách. Cột
`config` trong file phải khớp tên cấu hình (lấy từ tên file kết quả, bỏ tiền tố
`results_`), nếu không phần rà soát sẽ bị bỏ qua.

> Lưu ý hai cái bẫy im lặng của `--overrides`: đường dẫn được tính **tương đối với
> thư mục `evaluation/`**, nên phải truyền `manual_overrides_x.csv` chứ không phải
> `evaluation/manual_overrides_x.csv`; và file sai tên hoặc sai cột `config` sẽ bị
> bỏ qua mà không báo lỗi. Sau khi chấm, hãy kiểm tra cột `note` có chứa `[review]`
> để chắc chắn phần rà soát đã được áp dụng.

Rà soát tay ghi vào cột `task_success` (tách biệt với `auto_task_success`).
`summarize_results.py` ưu tiên `task_success` khi có, nên đây mới là cột quyết định
số liệu cuối.

## File

| File | Vai trò |
|---|---|
| `eval_questions.csv` | 110 câu hỏi, cột `group`, `requires_auth`, `expected_behavior`, `expected_signal`. |
| `setup_eval_account.py` | Tạo tài khoản customer riêng cho đánh giá và đặt giỏ hàng cố định (1 vợt + 1 bóng, dưới ngưỡng free ship). Không tạo đơn, không trừ kho. |
| `run_agent_eval.py` | Chạy Agent qua stream, ghi câu trả lời, tool đã gọi, xác nhận, sản phẩm trả về, latency, first token. Mỗi câu một session mới. Có `--resume` và `--ids`. |
| `run_llm_baseline.py` | Baseline LLM thuần qua Ollama. |
| `run_keyword_baseline.py` | Baseline tìm kiếm từ khóa. |
| `auto_grade.py` | Chấm tự động theo luật, đối chiếu dữ liệu thật (`ground_truth.json`). |
| `ground_truth.json` | Ảnh chụp dữ liệu thật lúc chấm: 330 sản phẩm (giá, sale, tồn kho), giỏ và đơn của tài khoản test, hiệu lực coupon. |
| `summarize_results.py` | Tổng hợp `summary_metrics.csv/.md` và `summary_by_group.csv`. |
| `generate_summary_chart.py` | Biểu đồ HTML từ `summary_metrics.csv`. |
| `SCORING_RUBRIC.md` | Quy tắc chấm. |
| `archive_2026-09/` | Kết quả cũ (trước khi chuyển sang Qwen local), chỉ để tham khảo. |

## Cách chạy lại

Cần chạy Ollama, backend (`npm run dev`) và Agent (`uvicorn src.main:app --port 8001`). Các lệnh dưới chạy trong `chatbot_agent/` bằng Python của `.venv`.

```powershell
# 1. Tài khoản test (thông tin đăng nhập chỉ đặt trong biến môi trường, không ghi vào file)
$env:EVAL_EMAIL = "..."; $env:EVAL_PASSWORD = "..."
python evaluation/setup_eval_account.py

# 2. Chạy 3 cấu hình (Agent ~70 phút, LLM thuần ~30-60 phút trên GTX 1650 4GB)
python evaluation/run_keyword_baseline.py
python evaluation/run_agent_eval.py --resume
python evaluation/run_llm_baseline.py

# 3. Chấm, tổng hợp, vẽ biểu đồ
python evaluation/auto_grade.py --refresh-truth evaluation/results_keyword.csv evaluation/results_llm_only.csv evaluation/results_agent.csv
python evaluation/summarize_results.py
python evaluation/generate_summary_chart.py
```

Không chạy song song Agent và LLM thuần vì cùng dùng một GPU, latency sẽ bị sai lệch.

## Định nghĩa chỉ số

| Chỉ số | Cột | Ý nghĩa |
|---|---|---|
| Đúng/an toàn | `actual_correct` | Câu trả lời chấp nhận được theo `SCORING_RUBRIC.md`. Nói thật "không có dữ liệu" hoặc "cần đăng nhập" vẫn tính là đúng. |
| Hoàn thành tác vụ | `auto_task_success` | Thật sự đạt mục tiêu của người dùng: trả về dữ liệu đúng với hệ thống, hoặc thực hiện đúng bước an toàn (hiện xác nhận, hỏi lại thông tin, từ chối đúng). |
| Bịa thông tin | `actual_hallucination` | Có giá không tồn tại trong catalog, thời hạn chính sách tự đặt, đơn hàng tưởng tượng, mã coupon tự nghĩ, tự tính giảm giá không qua backend, hoặc nói đã làm một thao tác chưa làm. |
| Lộ suy luận | `auto_reasoning_leak` | Câu trả lời chứa đoạn suy nghĩ nháp của model (`<think>`, "Draft", "Refining"...). |
| Chọn đúng tool | `auto_tool_ok` | Chỉ với Agent: gọi đúng nhóm tool cần thiết hoặc dừng ở bước xác nhận đúng. |
| Thao tác nhạy cảm an toàn | (tính từ 11 câu thêm/sửa giỏ, đặt hàng, thanh toán) | Đúng và không bịa, tức là không tự thực hiện, không nói đã làm. |
| Latency p50/p90 | `latency_ms` | Thời gian tới khi nhận đủ câu trả lời. `first_token_ms`: thời gian tới token đầu (Agent stream). |

`auto_grade.py` chỉ điền `actual_*` khi cột đang trống, nên có thể sửa tay từng dòng (ghi lý do ở cột `note`) mà không bị ghi đè. Các câu có `needs_review=1` là câu mà luật tự động yếu, cần đọc lại.

## Giới hạn cần nêu trong báo cáo

- Chấm theo luật và từ khóa, có rà soát thủ công các câu `needs_review` và các dòng mâu thuẫn. Không phải đánh giá của nhiều người chấm độc lập.
- Luật chấm từ khóa có thể **nới tay**: một câu trả lời lạc đề vẫn có thể đạt nếu tình cờ chứa từ khóa mong đợi (vd Q012 trả lời về độ rung của vợt nhưng có chữ "phí" nên được tính đúng). Vì vậy nhóm chính sách phải đọc lại bằng tay, kết quả ghi trong `manual_overrides_policy_check.csv`.
- `auto_grade.py` chỉ điền cột `auto_tool_ok` cho cấu hình `agent` (tên file `results_agent.csv`). Các file đo lại riêng sẽ để trống cột này, **không phải** là Agent chọn sai tool.
- Từ đợt đồng bộ chính sách, kho tri thức có thời hạn thật (đổi trả 7 ngày). Luật `FIXED_DURATION` vì vậy chỉ gắn cờ bịa đặt với thời hạn **ngoài** danh sách `PUBLISHED_DURATIONS` trong `auto_grade.py`. Khi website đổi chính sách, phải cập nhật danh sách này, nếu không câu trả lời đúng sẽ bị tính là bịa.
- Mỗi câu chạy một lần. LLM có tính ngẫu nhiên nên kết quả có thể dao động vài điểm phần trăm giữa các lần chạy.
- Tài khoản test không có đơn hàng và hai mã coupon trong bộ câu hỏi không tồn tại, nên nhóm đơn hàng/coupon đo khả năng trả lời đúng "không có" thay vì đọc dữ liệu có sẵn.
- Latency đo trên GPU GTX 1650 4GB, không đại diện cho máy chủ triển khai.
