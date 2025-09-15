#!/bin/bash

# Setup script for df-scheduler CI smoke tests
# This script prepares the environment and makes scripts executable

set -euo pipefail

echo "🔧 Setting up df-scheduler CI smoke test environment..."

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "📁 Working directory: $SCRIPT_DIR"

# Make shell scripts executable
echo "📜 Making scripts executable..."
chmod +x run_ci_smoke_test.sh 2>/dev/null || echo "⚠️  Could not chmod run_ci_smoke_test.sh (may not be needed in this environment)"
chmod +x setup.sh 2>/dev/null || echo "⚠️  Could not chmod setup.sh (may not be needed)" 
chmod +x deploy.sh 2>/dev/null || echo "⚠️  Could not chmod deploy.sh (may not be needed)"
chmod +x verify-setup.sh 2>/dev/null || echo "⚠️  Could not chmod verify-setup.sh (may not be needed)"

# Check if Python 3 is available
echo "🐍 Checking Python 3..."
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version)
    echo "✅ Found: $PYTHON_VERSION"
else
    echo "❌ Python 3 not found. Please install Python 3 before running smoke tests."
    exit 1
fi

# Check/install required Python packages
echo "📦 Checking Python dependencies..."
REQUIRED_PACKAGES=("requests")

for package in "${REQUIRED_PACKAGES[@]}"; do
    if python3 -c "import $package" 2>/dev/null; then
        echo "✅ $package is installed"
    else
        echo "📥 Installing $package..."
        pip install "$package" || {
            echo "❌ Failed to install $package. Please run: pip install $package"
            exit 1
        }
    fi
done

# Verify fixtures exist
echo "📋 Checking test fixtures..."
if [[ -d "fixtures" ]]; then
    echo "✅ Fixtures directory found"
    
    REQUIRED_FIXTURES=("simple_day.json" "infeasible_day.json")
    for fixture in "${REQUIRED_FIXTURES[@]}"; do
        if [[ -f "fixtures/$fixture" ]]; then
            echo "✅ fixtures/$fixture exists"
        else
            echo "❌ Missing required fixture: fixtures/$fixture"
            exit 1
        fi
    done
else
    echo "❌ Fixtures directory not found"
    exit 1
fi

# Test basic functionality
echo "🧪 Running basic validation..."
if [[ -f "run_ci_smoke_test.sh" ]]; then
    echo "✅ Smoke test script found"
    
    # Test the validate-only mode
    if ./run_ci_smoke_test.sh --validate 2>/dev/null; then
        echo "✅ Smoke test script validation passed"
    else
        echo "⚠️  Smoke test validation failed, but script is present"
    fi
else
    echo "❌ run_ci_smoke_test.sh not found"
    exit 1
fi

echo ""
echo "🎉 CI smoke test setup completed successfully!"
echo ""
echo "Next steps:"
echo "1. Set your environment variables:"
echo "   export DF_SCHEDULER_URL=https://your-deployed-service.com"
echo "   export DF_SCHEDULER_API_KEY=your-bearer-token"
echo ""
echo "2. Run smoke tests:"
echo "   ./run_ci_smoke_test.sh"
echo ""
echo "3. For help:"
echo "   ./run_ci_smoke_test.sh --help"
echo ""
echo "📖 See CI_SMOKE_TEST.md for detailed documentation"