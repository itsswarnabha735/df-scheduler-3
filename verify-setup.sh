#!/bin/bash

# Day Foundry Scheduler - Environment Verification Script

echo "🔍 Verifying Day Foundry Scheduler setup..."
echo

# Check file structure
echo "📁 File Structure:"
echo "✅ README.md exists" && [ -f "README.md" ] || echo "❌ README.md missing"
echo "✅ requirements.txt exists" && [ -f "requirements.txt" ] || echo "❌ requirements.txt missing"
echo "✅ app/ directory exists" && [ -d "app" ] || echo "❌ app/ directory missing"
echo "✅ .dockerignore exists" && [ -f ".dockerignore" ] || echo "❌ .dockerignore missing"

# Check Dockerfile
if [ -f "Dockerfile" ]; then
    if file "Dockerfile" | grep -q "text"; then
        echo "✅ Dockerfile exists and is a text file"
    else
        echo "❌ Dockerfile exists but may be corrupted"
    fi
elif [ -f "Dockerfile.main" ]; then
    echo "⚠️  Dockerfile.main exists but needs to be renamed to Dockerfile"
else
    echo "❌ No Dockerfile found"
fi

# Check script permissions
echo
echo "🔐 Script Permissions:"
[ -x "deploy.sh" ] && echo "✅ deploy.sh is executable" || echo "⚠️  deploy.sh needs chmod +x"
[ -x "test_with_auth.sh" ] && echo "✅ test_with_auth.sh is executable" || echo "⚠️  test_with_auth.sh needs chmod +x"
[ -x "setup.sh" ] && echo "✅ setup.sh is executable" || echo "⚠️  setup.sh needs chmod +x"

# Check environment variables
echo
echo "🌍 Environment Variables:"
if [ -n "$SCHEDULER_API_KEY" ]; then
    if [ ${#SCHEDULER_API_KEY} -ge 32 ]; then
        echo "✅ SCHEDULER_API_KEY is set and has sufficient length"
    else
        echo "⚠️  SCHEDULER_API_KEY is set but too short (need ≥32 chars)"
    fi
else
    echo "⚠️  SCHEDULER_API_KEY not set in environment"
fi

# Check .env file
if [ -f ".env" ]; then
    echo "✅ .env file exists"
    if grep -q "SCHEDULER_API_KEY=" ".env"; then
        echo "✅ SCHEDULER_API_KEY found in .env"
    else
        echo "⚠️  SCHEDULER_API_KEY not found in .env"
    fi
else
    echo "⚠️  .env file missing (copy from .env.example)"
fi

# Check dependencies
echo
echo "🐍 Dependencies:"
command -v python3 >/dev/null && echo "✅ Python 3 available: $(python3 --version)" || echo "❌ Python 3 not found"
command -v pip >/dev/null && echo "✅ pip available" || echo "❌ pip not found"
command -v docker >/dev/null && echo "✅ Docker available" || echo "⚠️  Docker not found (optional)"
command -v jq >/dev/null && echo "✅ jq available (for testing)" || echo "⚠️  jq not found (install for prettier test output)"

# Python package check
echo
echo "📦 Python Packages:"
if python3 -c "import fastapi" 2>/dev/null; then
    echo "✅ FastAPI installed"
else
    echo "⚠️  FastAPI not installed (run: pip install -r requirements.txt)"
fi

if python3 -c "import ortools" 2>/dev/null; then
    echo "✅ OR-Tools installed"
else
    echo "⚠️  OR-Tools not installed (run: pip install -r requirements.txt)"
fi

echo
echo "🎯 Summary:"
echo "- Run './setup.sh' to fix missing files and permissions"
echo "- Set SCHEDULER_API_KEY in .env file (minimum 32 characters)"
echo "- Run 'pip install -r requirements.txt' to install dependencies"
echo "- Test with './test_with_auth.sh' after starting the server"
echo "- Deploy with './deploy.sh' when ready"