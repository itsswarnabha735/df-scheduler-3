# Makefile for df-scheduler development and testing

.PHONY: help setup install test smoke-test validate format lint deploy clean

# Default target
help:
	@echo "Available targets:"
	@echo "  setup        - Set up CI environment and make scripts executable"
	@echo "  install      - Install dependencies"
	@echo "  test         - Run unit tests"
	@echo "  smoke-test   - Run post-deploy smoke tests"
	@echo "  validate     - Validate environment for smoke tests"
	@echo "  format       - Format code with black"
	@echo "  lint         - Run linting with flake8"
	@echo "  deploy       - Deploy to production"
	@echo "  dev-server   - Run development server"
	@echo "  clean        - Clean up generated files"
	@echo ""
	@echo "Environment variables for smoke tests:"
	@echo "  DF_SCHEDULER_URL      - Service URL (required)"
	@echo "  DF_SCHEDULER_API_KEY  - API key (required)"

# Set up CI environment and make scripts executable
setup:
	@echo "🔧 Setting up df-scheduler CI environment..."
	@chmod +x setup_ci.sh 2>/dev/null || true
	@chmod +x run_ci_smoke_test.sh 2>/dev/null || true  
	@chmod +x setup.sh 2>/dev/null || true
	@chmod +x deploy.sh 2>/dev/null || true
	@chmod +x verify-setup.sh 2>/dev/null || true
	@if [ -f "setup_ci.sh" ]; then ./setup_ci.sh; else echo "setup_ci.sh not found, continuing..."; fi

# Install dependencies
install:
	pip install -r requirements.txt
	pip install black flake8 pytest requests

# Run unit tests
test:
	python -m pytest test_*.py -v

# Run smoke tests (requires deployed service)
smoke-test:
	@echo "Running post-deployment smoke tests..."
	@if [ -z "$(DF_SCHEDULER_URL)" ]; then \
		echo "Error: DF_SCHEDULER_URL environment variable is required"; \
		echo "Example: make smoke-test DF_SCHEDULER_URL=https://your-service.com DF_SCHEDULER_API_KEY=your-key"; \
		exit 1; \
	fi
	@if [ -z "$(DF_SCHEDULER_API_KEY)" ]; then \
		echo "Error: DF_SCHEDULER_API_KEY environment variable is required"; \
		exit 1; \
	fi
	@chmod +x run_ci_smoke_test.sh 2>/dev/null || true
	./run_ci_smoke_test.sh

# Validate environment for smoke tests
validate:
	@echo "Validating environment for smoke tests..."
	@chmod +x run_ci_smoke_test.sh 2>/dev/null || true
	./run_ci_smoke_test.sh --validate

# Format code
format:
	black app/ test_*.py *.py

# Lint code
lint:
	flake8 app/ test_*.py *.py --max-line-length=100 --ignore=E203,W503

# Run development server
dev-server:
	python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Deploy to production (placeholder - customize for your deployment method)
deploy:
	@echo "Deploying to production..."
	@echo "Note: Customize this target for your specific deployment method"
	@echo "After deployment, run: make smoke-test DF_SCHEDULER_URL=<deployed-url> DF_SCHEDULER_API_KEY=<api-key>"

# Local testing targets
test-local:
	@echo "Running local tests with fixtures..."
	python test_fixtures.py
	python test_strategies.py
	python test_conflict_analysis.py

# Quick health check of local server
health-check:
	@echo "Checking local server health..."
	curl -s http://localhost:8000/health | python -m json.tool

# Generate API documentation
docs:
	@echo "API docs available at: http://localhost:8000/docs"
	@echo "Human-readable docs: http://localhost:8000/readme"
	@echo "OpenAPI JSON: http://localhost:8000/api-docs"

# Clean up generated files
clean:
	rm -f smoke_test_report.json
	rm -rf __pycache__/
	rm -rf app/__pycache__/
	rm -rf .pytest_cache/
	find . -name "*.pyc" -delete

# Example usage
example:
	@echo "Example smoke test usage:"
	@echo ""
	@echo "1. Setup environment:"
	@echo "   make setup"
	@echo ""
	@echo "2. For local development:"
	@echo "   make dev-server"
	@echo "   # In another terminal:"
	@echo "   make smoke-test DF_SCHEDULER_URL=http://localhost:8000 DF_SCHEDULER_API_KEY=test-key"
	@echo ""
	@echo "3. For production deployment:"
	@echo "   make smoke-test DF_SCHEDULER_URL=https://your-deployed-service.com DF_SCHEDULER_API_KEY=prod-key"
	@echo ""
	@echo "4. For CI/CD integration:"
	@echo "   export DF_SCHEDULER_URL=https://your-service.com"
	@echo "   export DF_SCHEDULER_API_KEY=your-api-key"
	@echo "   make smoke-test"