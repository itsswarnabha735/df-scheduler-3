#!/bin/bash

# Debug script for df-scheduler Docker build issues

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}🔍 Debugging df-scheduler Docker build${NC}"

# Check current directory
echo -e "${YELLOW}📂 Current directory:${NC} $(pwd)"

# Check if we're in the right place
if [[ ! "$(basename $(pwd))" == "df-scheduler" ]]; then
    echo -e "${RED}❌ Not in df-scheduler directory!${NC}"
    echo "Please run: cd df-scheduler"
    exit 1
fi

# Check for required files
echo -e "${YELLOW}📋 Checking required files...${NC}"

files_to_check=("requirements.txt" "Dockerfile.main" "app/main.py" "app/__init__.py")
missing_files=()

for file in "${files_to_check[@]}"; do
    if [ -f "$file" ]; then
        echo -e "${GREEN}✅ Found: $file${NC}"
    else
        echo -e "${RED}❌ Missing: $file${NC}"
        missing_files+=("$file")
    fi
done

if [ ${#missing_files[@]} -gt 0 ]; then
    echo -e "${RED}❌ Missing files detected. Cannot proceed with build.${NC}"
    exit 1
fi

# Check Docker
echo -e "${YELLOW}🐳 Checking Docker...${NC}"
if command -v docker &> /dev/null; then
    echo -e "${GREEN}✅ Docker found: $(docker --version)${NC}"
    
    # Test Docker
    if docker info > /dev/null 2>&1; then
        echo -e "${GREEN}✅ Docker daemon is running${NC}"
    else
        echo -e "${RED}❌ Docker daemon is not running${NC}"
        echo "Please start Docker Desktop"
        exit 1
    fi
else
    echo -e "${RED}❌ Docker not found${NC}"
    echo "Please install Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

# Show directory contents
echo -e "${YELLOW}📁 Directory contents:${NC}"
ls -la

echo -e "${YELLOW}📁 App directory contents:${NC}"
ls -la app/

# Test Docker build context
echo -e "${YELLOW}🏗️  Testing Docker build context...${NC}"
PROJECT_ID=${GCP_PROJECT_ID:-"test-project"}
IMAGE_NAME="gcr.io/${PROJECT_ID}/df-scheduler"

echo -e "${YELLOW}Building with: docker build -f Dockerfile.main -t $IMAGE_NAME .${NC}"

# Try the build
docker build -f Dockerfile.main -t $IMAGE_NAME . 2>&1 | head -20

build_exit_code=${PIPESTATUS[0]}

if [ $build_exit_code -eq 0 ]; then
    echo -e "${GREEN}✅ Docker build succeeded!${NC}"
    echo -e "${YELLOW}📋 You can now run the full deployment:${NC}"
    echo "export GCP_PROJECT_ID=your-project-id"
    echo "./deploy-gcp.sh"
else
    echo -e "${RED}❌ Docker build failed${NC}"
    echo -e "${YELLOW}💡 Common solutions:${NC}"
    echo "1. Make sure you're in the df-scheduler directory: cd df-scheduler"
    echo "2. Check that Docker Desktop is running"
    echo "3. Try: docker system prune -f"
    echo "4. Restart Docker Desktop"
fi