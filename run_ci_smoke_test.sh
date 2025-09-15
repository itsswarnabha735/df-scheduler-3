#!/bin/bash

# CI Smoke Test Runner for df-scheduler
# This script runs comprehensive post-deployment validation

set -euo pipefail

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if we're in the right directory
if [[ ! -f "ci_smoke_test.py" ]]; then
    log_error "ci_smoke_test.py not found. Run this script from the df-scheduler directory."
    exit 1
fi

# Set default values
DEFAULT_TIMEOUT=${DEFAULT_SOLVER_TIME_LIMIT_MS:-30000}
RETRY_ATTEMPTS=${CI_RETRY_ATTEMPTS:-3}
RETRY_DELAY=${CI_RETRY_DELAY:-5}

# Check required environment variables
if [[ -z "${DF_SCHEDULER_URL:-}" ]]; then
    log_error "DF_SCHEDULER_URL environment variable is required"
    log_info "Example: export DF_SCHEDULER_URL=https://df-scheduler.yourdomain.com"
    exit 1
fi

if [[ -z "${DF_SCHEDULER_API_KEY:-}" ]]; then
    log_error "DF_SCHEDULER_API_KEY environment variable is required"
    log_info "This should be your Bearer token for API authentication"
    exit 1
fi

log_info "Starting CI smoke test for df-scheduler"
log_info "Target URL: ${DF_SCHEDULER_URL}"
log_info "Solver timeout: ${DEFAULT_TIMEOUT}ms"
log_info "Retry attempts: ${RETRY_ATTEMPTS}"

# Function to run smoke test with retries
run_smoke_test() {
    local attempt=1
    
    while [[ $attempt -le $RETRY_ATTEMPTS ]]; do
        log_info "Smoke test attempt $attempt of $RETRY_ATTEMPTS"
        
        # Run the Python smoke test
        if python3 ci_smoke_test.py; then
            log_success "Smoke test passed on attempt $attempt"
            return 0
        else
            local exit_code=$?
            log_warning "Smoke test failed on attempt $attempt (exit code: $exit_code)"
            
            if [[ $attempt -lt $RETRY_ATTEMPTS ]]; then
                log_info "Waiting ${RETRY_DELAY} seconds before retry..."
                sleep $RETRY_DELAY
            fi
            
            ((attempt++))
        fi
    done
    
    log_error "All smoke test attempts failed after $RETRY_ATTEMPTS tries"
    return 1
}

# Function to check if service is reachable
check_service_health() {
    log_info "Checking if service is reachable..."
    
    local health_url="${DF_SCHEDULER_URL}/health"
    local max_wait=120  # 2 minutes
    local wait_time=0
    local check_interval=5
    
    while [[ $wait_time -lt $max_wait ]]; do
        if curl -s -f -H "Authorization: Bearer ${DF_SCHEDULER_API_KEY}" "$health_url" >/dev/null 2>&1; then
            log_success "Service is reachable at $health_url"
            return 0
        fi
        
        log_info "Service not ready yet, waiting ${check_interval}s... (${wait_time}s/${max_wait}s)"
        sleep $check_interval
        wait_time=$((wait_time + check_interval))
    done
    
    log_error "Service is not reachable after ${max_wait}s at $health_url"
    return 1
}

# Function to validate environment
validate_environment() {
    log_info "Validating environment..."
    
    # Check Python 3
    if ! command -v python3 &> /dev/null; then
        log_error "python3 is required but not installed"
        exit 1
    fi
    
    # Check required Python packages
    local required_packages=("requests")
    for package in "${required_packages[@]}"; do
        if ! python3 -c "import ${package}" 2>/dev/null; then
            log_error "Required Python package '${package}' is not installed"
            log_info "Install with: pip install ${package}"
            exit 1
        fi
    done
    
    # Check if fixtures directory exists
    if [[ ! -d "fixtures" ]]; then
        log_error "fixtures directory not found"
        exit 1
    fi
    
    # Check if required fixtures exist
    local required_fixtures=("simple_day.json" "infeasible_day.json")
    for fixture in "${required_fixtures[@]}"; do
        if [[ ! -f "fixtures/${fixture}" ]]; then
            log_error "Required fixture 'fixtures/${fixture}' not found"
            exit 1
        fi
    done
    
    log_success "Environment validation passed"
}

# Function to generate CI report
generate_ci_report() {
    local exit_code=$1
    local timestamp=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
    
    cat > smoke_test_report.json << EOF
{
  "timestamp": "${timestamp}",
  "service_url": "${DF_SCHEDULER_URL}",
  "test_result": $([ $exit_code -eq 0 ] && echo "\"PASS\"" || echo "\"FAIL\""),
  "exit_code": $exit_code,
  "retry_attempts": $RETRY_ATTEMPTS,
  "solver_timeout_ms": $DEFAULT_TIMEOUT
}
EOF
    
    log_info "CI report generated: smoke_test_report.json"
}

# Main execution
main() {
    local start_time=$(date +%s)
    local exit_code=0
    
    # Trap to ensure we always generate a report
    trap 'generate_ci_report $exit_code' EXIT
    
    # Validate environment first
    validate_environment
    
    # Check if service is reachable
    if ! check_service_health; then
        log_error "Service health check failed - aborting smoke tests"
        exit_code=1
        exit 1
    fi
    
    # Run the actual smoke tests
    if run_smoke_test; then
        local end_time=$(date +%s)
        local duration=$((end_time - start_time))
        
        log_success "🎉 All smoke tests PASSED! Service is ready for production."
        log_info "Total test duration: ${duration}s"
        exit_code=0
    else
        local end_time=$(date +%s)
        local duration=$((end_time - start_time))
        
        log_error "💥 Smoke tests FAILED! Do not deploy to production."
        log_info "Total test duration: ${duration}s"
        exit_code=1
    fi
    
    exit $exit_code
}

# Handle script arguments
case "${1:-}" in
    --help|-h)
        echo "CI Smoke Test Runner for df-scheduler"
        echo ""
        echo "Usage: $0 [options]"
        echo ""
        echo "Required environment variables:"
        echo "  DF_SCHEDULER_URL      - Base URL of the deployed service"
        echo "  DF_SCHEDULER_API_KEY  - Bearer token for API authentication"
        echo ""
        echo "Optional environment variables:"
        echo "  DEFAULT_SOLVER_TIME_LIMIT_MS  - Solver timeout in ms (default: 30000)"
        echo "  CI_RETRY_ATTEMPTS            - Number of retry attempts (default: 3)"
        echo "  CI_RETRY_DELAY               - Delay between retries in seconds (default: 5)"
        echo ""
        echo "Examples:"
        echo "  export DF_SCHEDULER_URL=https://df-scheduler.yourdomain.com"
        echo "  export DF_SCHEDULER_API_KEY=your-bearer-token"
        echo "  $0"
        echo ""
        exit 0
        ;;
    --validate)
        log_info "Running environment validation only..."
        validate_environment
        log_success "Environment validation completed successfully"
        exit 0
        ;;
    "")
        # No arguments - run main
        main
        ;;
    *)
        log_error "Unknown argument: $1"
        log_info "Use --help for usage information"
        exit 1
        ;;
esac