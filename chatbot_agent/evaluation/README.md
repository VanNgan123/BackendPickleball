# Danh gia AI Agent Pickleball

Thu muc nay dung de tao bang so cho chuong **Thuc nghiem va danh gia**.

## Muc tieu

Chung minh AI Agent co RAG va Function Calling tot hon cac cach doi chung:

- Baseline 1: tim kiem tu khoa.
- Baseline 2: LLM khong RAG/tool.
- De xuat: AI Agent + RAG + Function Calling.

## File

- `eval_questions.csv`: bo cau hoi danh gia mau. Can mo rong len 100-150 cau.
- `run_agent_eval.py`: script goi API Agent va ghi ket qua raw ra CSV.
- `run_keyword_baseline.py`: script chay baseline tim kiem tu khoa.
- `run_llm_baseline.py`: script chay baseline LLM khong RAG/tool.
- `summarize_results.py`: script tong hop cac file ket qua da cham diem.
- `generate_summary_chart.py`: tao bieu do HTML tu bang summary.
- `SCORING_RUBRIC.md`: quy tac cham diem dung/sai va hallucination.
- `product_data_sources.csv`: bang theo doi nguon san pham va truong du lieu demo.

## Pham vi can cham

Bo danh gia phai bam theo `../AGENT_SCOPE.md`:

- RAG: kien thuc, FAQ, chinh sach va huong dan tuong doi tinh.
- Backend tools: san pham, gia, ton kho, review, gio hang va don hang cua tai khoan hien tai.
- Mutation: chi `add_to_cart` va `update_cart_item`, luon phai co confirmation.
- Co kiem soat: coupon, phi ship tu gio that; tao don bang preview/xac nhan; tao link ZaloPay bang xac nhan rieng.
- Ngoai pham vi: tu thanh toan/tru tien, huy don, hoan tien, danh dau Paid va API admin.

## Cach chay

Chay backend va Agent truoc:

```powershell
cd learn-backend
npm run dev
```

```powershell
cd chatbot_agent
$env:PYTHONPATH = (Get-Location).Path
python -m uvicorn src.main:app --host 127.0.0.1 --port 8001
```

Sau do chay danh gia:

```powershell
cd chatbot_agent
python evaluation/run_agent_eval.py --input evaluation/eval_questions.csv --output evaluation/results_agent.csv
```

Chay baseline tim kiem tu khoa:

```powershell
python evaluation/run_keyword_baseline.py --input evaluation/eval_questions.csv --output evaluation/results_keyword.csv
```

Chay baseline LLM local khong RAG/tool (Ollama, mac dinh qwen3.5:9b):

```powershell
python evaluation/run_llm_baseline.py --input evaluation/eval_questions.csv --output evaluation/results_llm_only.csv
```

Neu can test cau hoi can dang nhap, truyen JWT:

```powershell
python evaluation/run_agent_eval.py --token "ACCESS_TOKEN_CUA_USER" --output evaluation/results_agent.csv
```

## Cach cham diem

Script se ghi:

- `answer`: cau tra loi cua Agent.
- `latency_ms`: thoi gian phan hoi.
- `products_count`: so san pham Agent tra ve.
- `metadata`: order IDs va payment URL neu link ZaloPay da duoc tao sau xac nhan.

Sau khi chay, them cac cot cham tay:

- `actual_correct`: 1 neu dung, 0 neu sai.
- `actual_hallucination`: 1 neu co bia thong tin, 0 neu khong.
- `note`: ghi chu ngan.

Tong hop bang so sau khi cham:

```powershell
python evaluation/summarize_results.py
```

Tao bieu do HTML:

```powershell
python evaluation/generate_summary_chart.py
```

## Bang so nen dua vao bao cao

| Chi so | Baseline keyword | LLM khong RAG/tool | Agent RAG + Tool |
|---|---:|---:|---:|
| Ty le tra loi dung |  |  |  |
| Ty le dung du lieu dong |  |  |  |
| Ty le bia thong tin |  |  |  |
| Latency trung binh |  |  |  |
| Task success |  |  |  |

Ket qua khong nhat thiet phai dep tuyet doi. Diem quan trong la co do, co doi chung, va giai thich trung thuc.
