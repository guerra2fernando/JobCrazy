#!/usr/bin/env bash
set -e

echo "======================================================="
echo "CareerAgent - Autonomous OS Monorepo Bootstrap"
echo "======================================================="

echo "[1/4] Installing Root & Monorepo npm dependencies..."
npm install

echo "[2/4] Setting up Python virtual environment in apps/api..."
cd apps/api
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install -e ../../packages/schemas -e ../../packages/prompts -e ../../packages/browser || true
cd ../..

echo "[3/4] Initializing Environment Variables (.env)..."
if [ ! -f .env ]; then
  cat <<EOT > .env
ENVIRONMENT=development
LOG_LEVEL=INFO
MONGODB_URI=mongodb://localhost:27017/career_agent
AWS_REGION=us-east-1
S3_BUCKET_NAME=career-agent-artifacts-dev
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20240620-v1:0
EOT
  echo "Created default .env file"
fi

echo "[4/4] Bootstrap complete! Run 'npm run dev:web' or start FastAPI with 'python apps/api/main.py'."
