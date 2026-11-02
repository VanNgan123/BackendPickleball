$ErrorActionPreference = "Stop"

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Error "Chưa cài Ollama. Cài từ https://ollama.com/download rồi chạy lại script này."
}

Write-Host "Đang kiểm tra dịch vụ Ollama..."
try {
    Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -Method Get | Out-Null
} catch {
    Write-Error "Ollama chưa chạy. Hãy mở ứng dụng Ollama hoặc chạy 'ollama serve' ở terminal khác."
}

Write-Host "Đang tải model chat qwen3.5:9b..."
ollama pull qwen3.5:9b
if ($LASTEXITCODE -ne 0) { throw "Không tải được qwen3.5:9b." }

Write-Host "Đang tải model embedding qwen3-embedding:0.6b..."
ollama pull qwen3-embedding:0.6b
if ($LASTEXITCODE -ne 0) { throw "Không tải được qwen3-embedding:0.6b." }

$env:PYTHONPATH = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location (Join-Path $PSScriptRoot "..")
try {
    Write-Host "Đang tạo RAG index local..."
    python -m embedding.rebuild_rag
    if ($LASTEXITCODE -ne 0) { throw "Không tạo được RAG index." }
} finally {
    Pop-Location
}

Write-Host "Hoàn tất. qwen3.5:9b và RAG local đã sẵn sàng."
