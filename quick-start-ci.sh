#!/bin/bash

# Quick Start Script for df-scheduler CI Smoke Tests
# This script sets up everything you need to run the smoke tests

set -euo pipefail

echo "🚀 df-scheduler CI Smoke Test Quick Start"
echo "========================================"

# Colors for output  
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
log_warning() { echo -e "${YELLOW}[WARNING]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Check if we're in the df-scheduler directory
if [[ ! -f "ci_smoke_test.py" ]] || [[ ! -f "run_ci_smoke_test.sh" ]]; then
    log_error "This script must be run from the df-scheduler directory"
    log_info "Please cd to the df-scheduler directory and try again"
    exit 1
fi

log_info "Step 1: Making scripts executable..."
chmod +x run_ci_smoke_test.sh 2>/dev/null && log_success "✅ run_ci_smoke_test.sh is now executable" || log_warning "Could not make run_ci_smoke_test.sh executable"
chmod +x setup.sh 2>/dev/null && log_success "✅ setup.sh is now executable" || log_warning "setup.sh not found or couldn't chmod"
chmod +x deploy.sh 2>/dev/null && log_success "✅ deploy.sh is now executable" || log_warning "deploy.sh not found or couldn't chmod"
chmod +x verify-setup.sh 2>/dev/null && log_success "✅ verify-setup.sh is now executable" || log_warning "verify-setup.sh not found or couldn't chmod"

log_info "Step 2: Checking Python environment..."
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version)
    log_success "✅ Found: $PYTHON_VERSION"
else
    log_error "❌ Python 3 not found. Please install Python 3."
    exit 1
fi

log_info "Step 3: Installing Python dependencies..."
if pip install requests >/dev/null 2>&1; then
    log_success "✅ Python requests library installed"
else
    log_warning "⚠️  Could not install requests library. You may need to install it manually: pip install requests"
fi

log_info "Step 4: Validating test fixtures..."
if [[ -d "fixtures" ]] && [[ -f "fixtures/simple_day.json" ]] && [[ -f "fixtures/infeasible_day.json" ]]; then
    log_success "✅ Test fixtures are present"
else
    log_error "❌ Required test fixtures not found"
    log_info "Please ensure fixtures/simple_day.json and fixtures/infeasible_day.json exist"
    exit 1
fi

echo ""
log_success "🎉 Quick setup completed!"
echo ""

# Prompt for environment variables if not set
if [[ -z "${DF_SCHEDULER_URL:-}" ]]; then
    echo "📝 Environment Setup"
    echo "==================="
    echo ""
    read -p "Enter your df-scheduler URL (e.g., https://df-scheduler.yourdomain.com): " SCHEDULER_URL
    if [[ -n "$SCHEDULER_URL" ]]; then
        export DF_SCHEDULER_URL="$SCHEDULER_URL"
        log_success "✅ DF_SCHEDULER_URL set to: $SCHEDULER_URL"
    else
        log_warning "⚠️  No URL provided. You'll need to set DF_SCHEDULER_URL later."
    fi
else
    log_success "✅ DF_SCHEDULER_URL already set: $DF_SCHEDULER_URL"
fi

if [[ -z "${DF_SCHEDULER_API_KEY:-}" ]]; then
    echo ""
    read -s -p "Enter your API key (Bearer token): " API_KEY
    echo ""
    if [[ -n "$API_KEY" ]]; then
        export DF_SCHEDULER_API_KEY="$API_KEY"
        log_success "✅ DF_SCHEDULER_API_KEY set (hidden for security)"
    else
        log_warning "⚠️  No API key provided. You'll need to set DF_SCHEDULER_API_KEY later."
    fi
else
    log_success "✅ DF_SCHEDULER_API_KEY already set"
fi

echo ""
echo "🎯 Ready to run smoke tests!"
echo "============================="

if [[ -n "${DF_SCHEDULER_URL:-}" ]] && [[ -n "${DF_SCHEDULER_API_KEY:-}" ]]; then
    echo ""
    read -p "Run smoke tests now? (y/N): " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        log_info "🧪 Running smoke tests..."
        if ./run_ci_smoke_test.sh; then
            log_success "🎉 All smoke tests PASSED!"
        else
            log_error "💥 Some smoke tests FAILED. Check the output above."
            exit 1
        fi
    else
        echo ""
        log_info "No problem! Run smoke tests later with:"
        echo "  ./run_ci_smoke_test.sh"
    fi
else
    echo ""
    log_info "To run smoke tests, first set your environment variables:"
    echo ""
    echo "  export DF_SCHEDULER_URL=https://your-deployed-service.com"
    echo "  export DF_SCHEDULER_API_KEY=your-bearer-token"
    echo ""
    echo "Then run:"
    echo "  ./run_ci_smoke_test.sh"
fi

echo ""
log_info "📖 For more information, see CI_SMOKE_TEST.md"
log_info "🔧 For help with the smoke test script: ./run_ci_smoke_test.sh --help"

echo ""
echo "🎯 Summary of available commands:"
echo "================================="
echo "• ./run_ci_smoke_test.sh           - Run full smoke test suite"
echo "• ./run_ci_smoke_test.sh --validate - Just validate environment"
echo "• ./run_ci_smoke_test.sh --help     - Show detailed help"
echo "• make smoke-test                   - Run via Makefile"
echo "• make setup                        - Re-run setup steps"