# Downloads only public models. The application itself never joins this bootstrap network.
param([switch]$Gpu)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
function Invoke-VitaDocker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker provisioning failed." }
}
$compose = @("compose","-p","vitalink-secure","-f","docker-compose.yml","-f","docker-compose.secure.yml")
if ($Gpu) { $compose += @("-f", "docker-compose.gpu.yml") }
if (!(Test-Path ".local-secure/api-key.txt")) {
    python scripts/prepare_secure.py
    if ($LASTEXITCODE -ne 0) { throw "Credentials unavailable. Install cryptography in the local Python environment." }
}
Invoke-VitaDocker @compose build backend frontend
Invoke-VitaDocker volume create vitalink-secure_embedding_cache
Invoke-VitaDocker volume create vitalink-secure_ollama_data
Invoke-VitaDocker run --rm -v vitalink-secure_embedding_cache:/home/appuser/.cache/huggingface vitalink-secure-backend python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3', device='cpu'); from faster_whisper import WhisperModel; WhisperModel('base',device='cpu',compute_type='int8')"
Invoke-VitaDocker run --rm -v vitalink-secure_ollama_data:/root/.ollama --entrypoint /bin/sh ollama/ollama:latest -c 'ollama serve & sleep 5; ollama pull qwen2.5:7b'
Invoke-VitaDocker @compose up -d --build --wait --wait-timeout 420
python scripts/check_secure.py
if ($LASTEXITCODE -ne 0) { throw "Secure smoke test failed." }
