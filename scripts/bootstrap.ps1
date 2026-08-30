Write-Host "=======================================================" -ForegroundColor Cyan
Write-Host "CareerAgent - Autonomous OS Monorepo Bootstrap (PowerShell)" -ForegroundColor Cyan
Write-Host "=======================================================" -ForegroundColor Cyan

Write-Host "[1/4] Installing Root & Monorepo npm dependencies..." -ForegroundColor Yellow
npm install

Write-Host "[2/4] Setting up Python environment..." -ForegroundColor Yellow
if (-not (Test-Path "apps/api/.venv")) {
    python -m venv apps/api/.venv
}
& "apps/api/.venv/Scripts/python.exe" -m pip install --upgrade pip
& "apps/api/.venv/Scripts/python.exe" -m pip install -r apps/api/requirements.txt

Write-Host "[3/4] Initializing Environment Variables (.env)..." -ForegroundColor Yellow
if (-not (Test-Path ".env")) {
    @"
ENVIRONMENT=development
LOG_LEVEL=INFO
MONGODB_URI=mongodb://localhost:27017/career_agent
AWS_REGION=us-east-1
S3_BUCKET_NAME=career-agent-artifacts-dev
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20240620-v1:0
"@ | Out-File -FilePath ".env" -Encoding utf8
    Write-Host "Created default .env file" -ForegroundColor Green
}

Write-Host "[4/4] Bootstrap complete!" -ForegroundColor Green
