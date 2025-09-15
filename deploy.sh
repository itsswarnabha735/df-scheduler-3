#!/bin/bash

# Day Foundry Scheduler - Enhanced Deploy Script
# Supports Cloud Run, Railway, Render, and Docker Hub deployments
# Generates secure API keys and provides deployment URLs

set -e

SERVICE_NAME="df-scheduler"
IMAGE_NAME="dayfoundry/df-scheduler"
REGION="us-central1"
DOCKER_REGISTRY="docker.io"

# Fix Dockerfile structure if needed
if [ -d "Dockerfile" ]; then
    echo "🔧 Fixing Dockerfile structure..."
    if [ -f "Dockerfile/Code-component-48-660.tsx" ]; then
        mv "Dockerfile/Code-component-48-660.tsx" "Dockerfile.backup"
        rm -rf "Dockerfile"
        mv "Dockerfile.backup" "Dockerfile"
        echo "✅ Fixed Dockerfile structure"
    fi
fi

# Ensure we have a proper Dockerfile
if [ ! -f "Dockerfile" ] && [ -f "Dockerfile.main" ]; then
    mv "Dockerfile.main" "Dockerfile"
    echo "✅ Using main Dockerfile"
fi

# Generate secure API key if not provided
if [ -z "$SCHEDULER_API_KEY" ]; then
    echo "🔑 Generating secure SCHEDULER_API_KEY..."
    
    # Try different methods to generate a secure key
    if command -v openssl >/dev/null 2>&1; then
        SCHEDULER_API_KEY=$(openssl rand -hex 32)
        echo "✅ Generated 64-character API key using openssl"
    elif command -v python3 >/dev/null 2>&1; then
        SCHEDULER_API_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")
        echo "✅ Generated 64-character API key using python"
    elif [ -f /dev/urandom ]; then
        SCHEDULER_API_KEY=$(head -c 32 /dev/urandom | base64 | tr -d "=+/" | cut -c1-64)
        echo "✅ Generated 64-character API key using /dev/urandom"
    else
        SCHEDULER_API_KEY="df-scheduler-$(date +%s)-$(head -c 16 /dev/urandom | base64 | tr -d "=+/" | cut -c1-16)"
        echo "⚠️  Generated fallback API key (consider generating a more secure one)"
    fi
    
    export SCHEDULER_API_KEY
    echo ""
    echo "🔐 Your SCHEDULER_API_KEY is:"
    echo "   $SCHEDULER_API_KEY"
    echo ""
    echo "⚠️  SAVE THIS KEY! You'll need it to configure your Day Foundry app."
    echo "   Add this to your app's environment: SOLVER_URL and SCHEDULER_API_KEY"
    echo ""
fi

if [ ${#SCHEDULER_API_KEY} -lt 32 ]; then
    echo "❌ SCHEDULER_API_KEY must be at least 32 characters long!"
    echo "Current length: ${#SCHEDULER_API_KEY}"
    exit 1
fi

# Make scripts executable
chmod +x "$0" 2>/dev/null || true
chmod +x test_with_auth.sh 2>/dev/null || true
chmod +x setup.sh 2>/dev/null || true

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to detect platform and deploy
deploy_service() {
    print_status "Starting deployment of Day Foundry Scheduler service..."
    
    # Build Docker image with security best practices
    print_status "Building Docker image with security optimizations..."
    
    # Ensure we're using the main Dockerfile
    if [ ! -f "Dockerfile" ] && [ -f "Dockerfile.main" ]; then
        cp "Dockerfile.main" "Dockerfile"
        echo "✅ Using Dockerfile.main as Dockerfile"
    fi
    
    docker build \
        --no-cache \
        --pull \
        --tag $IMAGE_NAME:latest \
        --tag $IMAGE_NAME:$(date +%Y%m%d-%H%M%S) \
        .
    
    if [ $? -eq 0 ]; then
        print_success "Docker image built successfully"
        
        # Security scan if available
        if command -v docker >/dev/null 2>&1 && docker version | grep -q "20\|21\|22\|23\|24"; then
            print_status "Running basic security check..."
            docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
                $IMAGE_NAME:latest python -c "
import os
print('✅ No secrets in ENV:', not any('key' in k.lower() and 'secret' in k.lower() for k in os.environ))
print('✅ Running as non-root:', os.getuid() != 0)
" 2>/dev/null || true
        fi
    else
        print_error "Docker build failed"
        exit 1
    fi
    
    # Push to Docker Hub first (for Render and other platforms)
    push_to_docker_hub
    
    # Check available deployment platforms
    if command_exists gcloud; then
        deploy_to_cloud_run
    elif command_exists railway; then
        deploy_to_railway
    elif [ -n "$RENDER_API_KEY" ]; then
        deploy_to_render
    else
        print_warning "No deployment platform detected. Available options:"
        echo "1. Install Google Cloud CLI for Cloud Run deployment"
        echo "2. Install Railway CLI for Railway deployment"  
        echo "3. Set RENDER_API_KEY environment variable for Render deployment"
        echo "4. Use Docker Hub image: $IMAGE_NAME:latest"
        echo ""
        print_status "Image available on Docker Hub for manual deployment"
        print_status "Running local test..."
        run_local_test
    fi
}

# Deploy to Google Cloud Run
deploy_to_cloud_run() {
    print_status "Deploying to Google Cloud Run..."
    
    # Check if gcloud is authenticated
    if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q .; then
        print_error "Please authenticate with gcloud: gcloud auth login"
        exit 1
    fi
    
    # Get project ID
    PROJECT_ID=$(gcloud config get-value project)
    if [ -z "$PROJECT_ID" ]; then
        print_error "Please set a project: gcloud config set project YOUR_PROJECT_ID"
        exit 1
    fi
    
    print_status "Deploying to project: $PROJECT_ID"
    
    # Enable required APIs
    print_status "Enabling Cloud Run API..."
    gcloud services enable run.googleapis.com --quiet
    
    # Push to Container Registry
    print_status "Pushing image to Google Container Registry..."
    docker tag $IMAGE_NAME:latest gcr.io/$PROJECT_ID/$SERVICE_NAME:latest
    docker push gcr.io/$PROJECT_ID/$SERVICE_NAME:latest
    
    # Deploy to Cloud Run
    print_status "Deploying to Cloud Run..."
    gcloud run deploy $SERVICE_NAME \
        --image gcr.io/$PROJECT_ID/$SERVICE_NAME:latest \
        --platform managed \
        --region $REGION \
        --allow-unauthenticated \
        --port 8000 \
        --memory 1Gi \
        --cpu 1 \
        --timeout 300 \
        --concurrency 100 \
        --max-instances 10 \
        --set-env-vars "SCHEDULER_API_KEY=$SCHEDULER_API_KEY,CORS_ALLOWED_ORIGINS=$CORS_ALLOWED_ORIGINS" \
        --quiet
    
    # Get service URL
    SERVICE_URL=$(gcloud run services describe $SERVICE_NAME --platform managed --region $REGION --format 'value(status.url)')
    
    print_success "🚀 Deployment completed!"
    print_success "📍 Service URL: $SERVICE_URL"
    print_success "📖 Swagger UI: $SERVICE_URL/docs"
    print_success "💚 Health check: $SERVICE_URL/health"
    print_success ""
    print_success "🔧 Day Foundry App Configuration:"
    print_success "   SOLVER_URL=$SERVICE_URL"
    print_success "   SCHEDULER_API_KEY=$SCHEDULER_API_KEY"
    print_success ""
    print_success "🧪 Test your deployment:"
    print_success "   curl -H 'Authorization: Bearer $SCHEDULER_API_KEY' $SERVICE_URL/health"
    
    # Save deployment info for app configuration
    echo "# Day Foundry Scheduler Deployment Info" > deployment-info.env
    echo "# Generated on $(date)" >> deployment-info.env
    echo "SOLVER_URL=$SERVICE_URL" >> deployment-info.env
    echo "SCHEDULER_API_KEY=$SCHEDULER_API_KEY" >> deployment-info.env
    echo "" >> deployment-info.env
    echo "# Add these environment variables to your Day Foundry app" >> deployment-info.env
    
    print_success "💾 Deployment config saved to: deployment-info.env"
}

# Deploy to Railway
deploy_to_railway() {
    print_status "Deploying to Railway..."
    
    # Check if logged in
    if ! railway whoami >/dev/null 2>&1; then
        print_error "Please login to Railway: railway login"
        exit 1
    fi
    
    # Initialize Railway project if needed
    if [ ! -f "railway.json" ]; then
        print_status "Initializing Railway project..."
        railway init
    fi
    
    # Deploy
    print_status "Deploying to Railway..."
    railway up
    
    # Get Railway deployment URL
    SERVICE_URL=""
    if command -v railway >/dev/null 2>&1; then
        # Try to get the URL from Railway
        SERVICE_URL=$(railway status --json 2>/dev/null | python3 -c "
import json, sys
try:
    data = json.load(sys.stdin)
    if 'deployments' in data and len(data['deployments']) > 0:
        print(data['deployments'][0].get('url', ''))
except:
    pass
" 2>/dev/null || echo "")
    fi
    
    print_success "🚀 Deployment completed!"
    if [ -n "$SERVICE_URL" ]; then
        print_success "📍 Service URL: $SERVICE_URL"
        print_success "📖 Swagger UI: $SERVICE_URL/docs"
        print_success "💚 Health check: $SERVICE_URL/health"
        print_success ""
        print_success "🔧 Day Foundry App Configuration:"
        print_success "   SOLVER_URL=$SERVICE_URL"
        print_success "   SCHEDULER_API_KEY=$SCHEDULER_API_KEY"
        
        # Save deployment info
        echo "# Day Foundry Scheduler Deployment Info" > deployment-info.env
        echo "# Generated on $(date)" >> deployment-info.env
        echo "SOLVER_URL=$SERVICE_URL" >> deployment-info.env
        echo "SCHEDULER_API_KEY=$SCHEDULER_API_KEY" >> deployment-info.env
        
        print_success "💾 Deployment config saved to: deployment-info.env"
    else
        print_success "Check your Railway dashboard for the service URL"
        print_success "Once deployed, configure your Day Foundry app with:"
        print_success "   SOLVER_URL=<your-railway-url>"
        print_success "   SCHEDULER_API_KEY=$SCHEDULER_API_KEY"
    fi
}

# Push to Docker Hub
push_to_docker_hub() {
    print_status "Pushing image to Docker Hub..."
    
    # Check if logged in to Docker Hub
    if ! docker info | grep -q "Username"; then
        print_warning "Not logged in to Docker Hub. Attempting login..."
        if [ -n "$DOCKER_HUB_USERNAME" ] && [ -n "$DOCKER_HUB_TOKEN" ]; then
            echo "$DOCKER_HUB_TOKEN" | docker login --username "$DOCKER_HUB_USERNAME" --password-stdin
        else
            print_status "Please login to Docker Hub: docker login"
            docker login
        fi
    fi
    
    # Push the image
    print_status "Pushing $IMAGE_NAME:latest..."
    docker push $IMAGE_NAME:latest
    
    # Push timestamped tag as well
    TIMESTAMP_TAG="${IMAGE_NAME}:$(date +%Y%m%d-%H%M%S)"
    docker tag $IMAGE_NAME:latest $TIMESTAMP_TAG
    docker push $TIMESTAMP_TAG
    
    print_success "✅ Image pushed to Docker Hub: $IMAGE_NAME:latest"
    print_success "✅ Timestamped image: $TIMESTAMP_TAG"
}

# Deploy to Render
deploy_to_render() {
    print_status "Deploying to Render..."
    
    # Create render.yaml if it doesn't exist
    if [ ! -f "render.yaml" ]; then
        create_render_config
    fi
    
    print_success "🚀 Render configuration ready!"
    print_success ""
    print_success "📋 Next steps for Render deployment:"
    print_success "1. Push your code to a Git repository (GitHub/GitLab)"
    print_success "2. Connect the repository to Render"
    print_success "3. Use the render.yaml configuration for automatic deployment"
    print_success "4. Environment variables are pre-configured in render.yaml"
    print_success ""
    print_success "🐳 Docker image available: $IMAGE_NAME:latest"
    print_success "📖 Configuration file: render.yaml"
    print_success "💾 API key saved to: deployment-info.env"
    
    # Save deployment info
    echo "# Day Foundry Scheduler Deployment Info" > deployment-info.env
    echo "# Generated on $(date)" >> deployment-info.env
    echo "SCHEDULER_API_KEY=$SCHEDULER_API_KEY" >> deployment-info.env
    echo "DOCKER_IMAGE=$IMAGE_NAME:latest" >> deployment-info.env
    echo "# SOLVER_URL=<your-render-service-url>  # Add this after deployment" >> deployment-info.env
}

# Create Render configuration
create_render_config() {
    cat > render.yaml << EOF
services:
  - type: web
    name: df-scheduler
    env: docker
    plan: starter
    dockerfilePath: ./Dockerfile
    envVars:
      - key: PORT
        value: 8000
      - key: SCHEDULER_API_KEY
        generateValue: true
      - key: CORS_ALLOWED_ORIGINS
        value: "https://dayFoundry.app,https://*.dayFoundry.app,https://*.supabase.co"
    healthCheckPath: /health
    autoDeploy: true
    # Security settings
    numInstances: 1
    maxSurge: 1
    # Resource limits for starter plan
    # startCommand: python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
EOF
}

# Run local test
run_local_test() {
    print_status "Running local test of the service..."
    
    # Stop any existing container
    docker stop $SERVICE_NAME 2>/dev/null || true
    docker rm $SERVICE_NAME 2>/dev/null || true
    
    # Run container
    print_status "Starting container on port 8000..."
    docker run -d \
        --name $SERVICE_NAME \
        -p 8000:8000 \
        -e SCHEDULER_API_KEY="$SCHEDULER_API_KEY" \
        -e CORS_ALLOWED_ORIGINS="${CORS_ALLOWED_ORIGINS:-http://localhost:3000,https://dayFoundry.app}" \
        $IMAGE_NAME:latest
    
    # Wait for service to start
    print_status "Waiting for service to start..."
    sleep 5
    
    # Test health endpoint with authentication
    if curl -f -H "Authorization: Bearer $SCHEDULER_API_KEY" http://localhost:8000/health >/dev/null 2>&1; then
        print_success "Service is running locally!"
        print_success "Swagger UI: http://localhost:8000/docs"
        print_success "Health check: http://localhost:8000/health"
        print_success "Remember to use 'Authorization: Bearer \$SCHEDULER_API_KEY' header"
        print_success ""
        print_success "🔧 Day Foundry App Configuration (for local development):"
        print_success "   SOLVER_URL=http://localhost:8000"
        print_success "   SCHEDULER_API_KEY=$SCHEDULER_API_KEY"
        print_success ""
        print_status "To stop: docker stop $SERVICE_NAME"
        print_status "To test: ./test_with_auth.sh"
        
        # Save local deployment info
        echo "# Day Foundry Scheduler - Local Development" > deployment-info.env
        echo "# Generated on $(date)" >> deployment-info.env
        echo "SOLVER_URL=http://localhost:8000" >> deployment-info.env
        echo "SCHEDULER_API_KEY=$SCHEDULER_API_KEY" >> deployment-info.env
        print_success "💾 Local config saved to: deployment-info.env"
    else
        print_error "Service health check failed"
        docker logs $SERVICE_NAME
        exit 1
    fi
}

# Cleanup function
cleanup() {
    print_status "Cleaning up..."
    docker stop $SERVICE_NAME 2>/dev/null || true
    docker rm $SERVICE_NAME 2>/dev/null || true
}

# Help function
show_help() {
    echo "Day Foundry Scheduler Deployment Script"
    echo ""
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --cloud-run     Deploy to Google Cloud Run"
    echo "  --railway       Deploy to Railway"
    echo "  --render        Deploy to Render"
    echo "  --local         Run local test only"
    echo "  --cleanup       Stop and remove local containers"
    echo "  --help          Show this help message"
    echo ""
    echo "Environment Variables:"
    echo "  RENDER_API_KEY  Required for Render deployment"
    echo ""
    echo "Prerequisites:"
    echo "  - Docker installed and running"
    echo "  - gcloud CLI (for Cloud Run)"
    echo "  - railway CLI (for Railway)"
    echo "  - Git repository (for Render)"
}

# Parse command line arguments
case "$1" in
    --cloud-run)
        if command_exists gcloud; then
            deploy_to_cloud_run
        else
            print_error "Google Cloud CLI not found. Install with: https://cloud.google.com/sdk/docs/install"
            exit 1
        fi
        ;;
    --railway)
        if command_exists railway; then
            deploy_to_railway
        else
            print_error "Railway CLI not found. Install with: npm install -g @railway/cli"
            exit 1
        fi
        ;;
    --render)
        deploy_to_render
        ;;
    --local)
        run_local_test
        ;;
    --cleanup)
        cleanup
        ;;
    --help)
        show_help
        ;;
    *)
        deploy_service
        ;;
esac