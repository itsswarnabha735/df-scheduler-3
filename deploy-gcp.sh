#!/bin/bash

# Deploy df-scheduler to Google Cloud Run
# This script builds and deploys the df-scheduler microservice to Google Cloud Run

set -e

# Configuration
PROJECT_ID=${GCP_PROJECT_ID:-""}
SERVICE_NAME="df-scheduler"
REGION=${GCP_REGION:-"us-central1"}
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}🚀 Deploying df-scheduler to Google Cloud Run${NC}"

# Check prerequisites
if [ -z "$PROJECT_ID" ]; then
    echo -e "${RED}❌ Error: GCP_PROJECT_ID environment variable is required${NC}"
    echo "Set it with: export GCP_PROJECT_ID=your-project-id"
    exit 1
fi

# Ensure we're in the correct directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo -e "${YELLOW}📂 Working in directory: $(pwd)${NC}"

# Verify required files exist
if [ ! -f "requirements.txt" ]; then
    echo -e "${RED}❌ Error: requirements.txt not found in current directory${NC}"
    echo "Current directory: $(pwd)"
    echo "Files in directory:"
    ls -la
    exit 1
fi

if [ ! -d "app" ]; then
    echo -e "${RED}❌ Error: app/ directory not found${NC}"
    echo "Current directory: $(pwd)"
    echo "Files in directory:"
    ls -la
    exit 1
fi

if [ ! -f "Dockerfile.main" ]; then
    echo -e "${RED}❌ Error: Dockerfile.main not found${NC}"
    echo "Current directory: $(pwd)"
    echo "Files in directory:"
    ls -la
    exit 1
fi

echo -e "${GREEN}✅ All required files found${NC}"

if ! command -v gcloud &> /dev/null; then
    echo -e "${RED}❌ Error: gcloud CLI is not installed${NC}"
    echo "Install it from: https://cloud.google.com/sdk/docs/install"
    exit 1
fi

if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Error: Docker is not installed${NC}"
    echo "Install it from: https://docs.docker.com/get-docker/"
    exit 1
fi

# Check if logged into gcloud
if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q .; then
    echo -e "${YELLOW}⚠️  Not logged into gcloud. Logging in...${NC}"
    gcloud auth login
fi

# Set the project
echo -e "${YELLOW}📋 Setting project to ${PROJECT_ID}${NC}"
gcloud config set project $PROJECT_ID

# Enable required APIs
echo -e "${YELLOW}🔧 Enabling required Google Cloud APIs...${NC}"
gcloud services enable cloudbuild.googleapis.com
gcloud services enable run.googleapis.com
gcloud services enable containerregistry.googleapis.com

# Configure Docker for GCP
echo -e "${YELLOW}🐳 Configuring Docker for Google Container Registry...${NC}"
gcloud auth configure-docker --quiet

# Build the Docker image
echo -e "${YELLOW}🏗️  Building Docker image...${NC}"
docker build -f Dockerfile.main -t $IMAGE_NAME .

# Push the image to GCR
echo -e "${YELLOW}📤 Pushing image to Google Container Registry...${NC}"
docker push $IMAGE_NAME

# Generate a random API key for the service
SCHEDULER_API_KEY=$(openssl rand -hex 32)

# Deploy to Cloud Run
echo -e "${YELLOW}🚀 Deploying to Cloud Run...${NC}"
gcloud run deploy $SERVICE_NAME \
    --image $IMAGE_NAME \
    --platform managed \
    --region $REGION \
    --allow-unauthenticated \
    --set-env-vars "SCHEDULER_API_KEY=${SCHEDULER_API_KEY}" \
    --set-env-vars "DEFAULT_SOLVER_TIME_LIMIT_MS=3000" \
    --set-env-vars "MAX_SOLVER_TIME_LIMIT_MS=10000" \
    --set-env-vars "RATE_LIMIT_PER_MINUTE=60" \
    --set-env-vars "CORS_ALLOWED_ORIGINS=*" \
    --memory 2Gi \
    --cpu 2 \
    --concurrency 100 \
    --max-instances 10 \
    --timeout 300 \
    --port 8000

# Get the service URL
SERVICE_URL=$(gcloud run services describe $SERVICE_NAME --platform managed --region $REGION --format 'value(status.url)')

echo -e "${GREEN}✅ Deployment successful!${NC}"
echo ""
echo -e "${GREEN}📍 Service URL:${NC} $SERVICE_URL"
echo -e "${GREEN}🔑 API Key:${NC} $SCHEDULER_API_KEY"
echo ""
echo -e "${YELLOW}📋 Next steps:${NC}"
echo "1. Save the API Key: $SCHEDULER_API_KEY"
echo "2. Set SOLVER_URL in your Day Foundry app to: $SERVICE_URL"
echo "3. Set SCHEDULER_API_KEY in your Day Foundry app to: $SCHEDULER_API_KEY"
echo ""
echo -e "${YELLOW}🧪 Test the deployment:${NC}"
echo "curl -H 'Authorization: Bearer $SCHEDULER_API_KEY' $SERVICE_URL/health"
echo ""
echo -e "${GREEN}🎉 df-scheduler is now deployed and ready to use!${NC}"