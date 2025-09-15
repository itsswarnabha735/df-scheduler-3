#!/bin/bash

# Day Foundry Scheduler - Setup Script
# Makes scripts executable and sets up the environment

set -e

echo "🔧 Setting up Day Foundry Scheduler..."

# Make scripts executable
chmod +x deploy.sh
chmod +x test_with_auth.sh
chmod +x run_self_test.py
chmod +x test_fixtures.py
echo "✅ Made scripts executable"

# Check if .env exists, if not create from example
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo "📋 Created .env from .env.example"
        echo "⚠️  Please edit .env file to set your SCHEDULER_API_KEY"
    else
        echo "⚠️  .env.example not found, creating minimal .env"
        cat > .env << EOF
# REQUIRED: Set your secure API key (minimum 32 characters)
SCHEDULER_API_KEY=your-secure-32-character-api-key-here

# Optional: Configure other settings
CORS_ALLOWED_ORIGINS=http://localhost:3000,https://dayFoundry.app
DEFAULT_SOLVER_TIME_LIMIT_MS=3000
RATE_LIMIT_PER_MINUTE=60
EOF
    fi
else
    echo "📋 .env file already exists"
fi

# Check Python installation
if command -v python3 >/dev/null 2>&1; then
    echo "✅ Python 3 found: $(python3 --version)"
else
    echo "❌ Python 3 not found. Please install Python 3.9 or higher."
    exit 1
fi

# Check Docker installation
if command -v docker >/dev/null 2>&1; then
    echo "✅ Docker found: $(docker --version)"
else
    echo "⚠️  Docker not found. Install Docker for containerized deployment."
fi

# Check if jq is available for testing
if command -v jq >/dev/null 2>&1; then
    echo "✅ jq found (for JSON testing)"
else
    echo "⚠️  jq not found. Install jq for prettier test output:"
    echo "   macOS: brew install jq"
    echo "   Ubuntu: sudo apt-get install jq"
fi

echo
echo "🚀 Setup complete! Next steps:"
echo "1. Edit .env file to set your SCHEDULER_API_KEY"
echo "2. Install Python dependencies: pip install -r requirements.txt"
echo "3. Run locally: python -m uvicorn app.main:app --reload --port 8000"
echo "4. Test fixtures: ./test_fixtures.py"
echo "5. Run self-tests: ./run_self_test.py --verbose"
echo "6. Test with: ./test_with_auth.sh"
echo "7. Deploy with: ./deploy.sh"
echo
echo "📚 Documentation: ./README.md"