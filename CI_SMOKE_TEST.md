# CI Smoke Test System

This document describes the comprehensive smoke test system for the df-scheduler service that validates all critical endpoints after deployment.

## Overview

The CI smoke test system ensures that your deployed df-scheduler service is functioning correctly by running a comprehensive suite of tests against all critical endpoints. It's designed to catch deployment issues before they affect users.

## Test Coverage

The smoke tests validate the following critical functionality:

### 1. Health Endpoint (`GET /health`)
- ✅ Returns 200 status code
- ✅ Includes version information
- ✅ Confirms OR-Tools availability
- ✅ Response time under 10 seconds

### 2. Strategies Endpoint (`GET /schedule/strategies`)
- ✅ Returns 200 status code
- ✅ Returns exactly 5 strategies
- ✅ All expected strategies present: `protect_focus`, `hit_deadlines`, `balanced`, `minimize_fragmentation`, `maximize_deep_work`
- ✅ Each strategy has required `name` and `weights` fields
- ✅ Weights are properly structured objects

### 3. Solve Feasible (`POST /schedule/solve`)
- ✅ Uses `simple_day.json` fixture (small, achievable workload)
- ✅ Returns `FEASIBLE` or `OPTIMAL` status
- ✅ Completes within `DEFAULT_SOLVER_TIME_LIMIT_MS`
- ✅ Returns non-empty schedule array
- ✅ Schedule blocks are properly structured

### 4. Solve Infeasible (`POST /schedule/solve`)
- ✅ Uses `infeasible_day.json` fixture (impossible constraints)
- ✅ Returns `INFEASIBLE` status
- ✅ Returns populated `conflicts` array
- ✅ Conflicts have required structure (`type`, `description`)
- ✅ Demonstrates conflict detection system

### 5. Replan Strategies (`POST /schedule/replan`)
- ✅ Tests `protect_focus` strategy
- ✅ Tests `hit_deadlines` strategy
- ✅ Confirms `strategy_used` matches requested strategy
- ✅ Returns valid schedule with meaningful differences
- ✅ Demonstrates strategy application

## Files

- `ci_smoke_test.py` - Main Python test runner
- `run_ci_smoke_test.sh` - Shell wrapper with retry logic and reporting
- `.github/workflows/ci-smoke-test.yml` - GitHub Actions workflow
- `Makefile` - Development convenience targets
- `CI_SMOKE_TEST.md` - This documentation

## Quick Start

### Local Testing

```bash
# Start your local server
make dev-server

# In another terminal, run smoke tests
export DF_SCHEDULER_URL=http://localhost:8000
export DF_SCHEDULER_API_KEY=test-key
make smoke-test
```

### Production Testing

```bash
export DF_SCHEDULER_URL=https://your-deployed-service.com
export DF_SCHEDULER_API_KEY=your-production-api-key
make smoke-test
```

### Manual Script Execution

```bash
# Make script executable
chmod +x run_ci_smoke_test.sh

# Run with environment variables
DF_SCHEDULER_URL=https://your-service.com \
DF_SCHEDULER_API_KEY=your-key \
./run_ci_smoke_test.sh
```

## Environment Variables

### Required
- `DF_SCHEDULER_URL` - Base URL of the deployed service
- `DF_SCHEDULER_API_KEY` - Bearer token for API authentication

### Optional
- `DEFAULT_SOLVER_TIME_LIMIT_MS` - Solver timeout in milliseconds (default: 30000)
- `CI_RETRY_ATTEMPTS` - Number of retry attempts on failure (default: 3)
- `CI_RETRY_DELAY` - Delay between retries in seconds (default: 5)

## CI/CD Integration

### GitHub Actions

The smoke tests automatically run:

1. **After deployment** - Via `deployment_status` webhook
2. **On manual trigger** - Via `workflow_dispatch` with custom URL/key
3. **On code changes** - Via `push` to main branch (for testing)

### Setup GitHub Secrets

Add these secrets to your repository:

```
DF_SCHEDULER_URL=https://your-deployed-service.com
DF_SCHEDULER_API_KEY=your-bearer-token
```

### Other CI Systems

For Jenkins, GitLab CI, or other systems:

```bash
# Add to your pipeline after deployment step
./df-scheduler/run_ci_smoke_test.sh
```

The script exits with code 0 on success, non-zero on failure, making it CI-friendly.

## Failure Handling

### Automatic Retries
- Tests automatically retry up to 3 times (configurable)
- 5-second delay between retries (configurable)
- Useful for handling temporary network issues

### Failure Reporting
- Detailed error messages with context
- JSON report generated: `smoke_test_report.json`
- GitHub issue created automatically on failure
- Exit codes indicate specific failure types

### Common Failure Scenarios

1. **Service Not Reachable**
   - Check deployment status
   - Verify URL and network connectivity
   - Check DNS and load balancer configuration

2. **Authentication Failures**
   - Verify API key is correct
   - Check if key has proper permissions
   - Ensure Bearer token format

3. **Solver Timeouts**
   - Check OR-Tools installation
   - Verify solver performance
   - Consider increasing timeout for complex fixtures

4. **Infeasible Test Fails**
   - Verify conflict detection system is working
   - Check if infeasible fixture is truly infeasible
   - Review conflict analysis implementation

## Development

### Running Individual Tests

```python
# Run just the Python smoke test
python ci_smoke_test.py

# Run with debug output
python ci_smoke_test.py --verbose
```

### Adding New Tests

1. Add test method to `SmokeTestRunner` class
2. Add to `tests` list in `run_all_tests()`
3. Update this documentation

### Fixture Requirements

Tests depend on these fixtures in the `fixtures/` directory:
- `simple_day.json` - Small, feasible workload
- `infeasible_day.json` - Impossible constraints for conflict testing

## Monitoring and Alerts

### Success Metrics
- All tests pass within timeout
- Response times under expected thresholds
- Proper error handling for edge cases

### Alert Conditions
- Any test failure triggers alerts
- Multiple consecutive failures indicate service issues
- Timeout failures suggest performance problems

### Integration with Monitoring

```bash
# Export metrics to monitoring system
./run_ci_smoke_test.sh | tee smoke_test.log
cat smoke_test_report.json | your-metrics-ingester
```

## Troubleshooting

### "Service not reachable"
```bash
# Check if service is up
curl -I $DF_SCHEDULER_URL/health

# Check with authentication
curl -H "Authorization: Bearer $DF_SCHEDULER_API_KEY" $DF_SCHEDULER_URL/health
```

### "Fixtures not found"
```bash
# Verify fixture files exist
ls fixtures/simple_day.json fixtures/infeasible_day.json

# Check fixture format
python -m json.tool fixtures/simple_day.json
```

### "Solver timeout"
```bash
# Test with longer timeout
DEFAULT_SOLVER_TIME_LIMIT_MS=60000 ./run_ci_smoke_test.sh

# Check OR-Tools availability
curl $DF_SCHEDULER_URL/health | jq '.ortools_available'
```

### "API key issues"
```bash
# Test authentication manually
curl -H "Authorization: Bearer $DF_SCHEDULER_API_KEY" \
     -H "Content-Type: application/json" \
     $DF_SCHEDULER_URL/schedule/strategies
```

## Performance Benchmarks

Expected performance for smoke tests:

- **Health check**: < 1 second
- **Strategies**: < 1 second  
- **Simple solve**: < 5 seconds
- **Infeasible solve**: < 10 seconds
- **Replan tests**: < 10 seconds each
- **Total suite**: < 30 seconds

If tests consistently exceed these times, investigate service performance.

## Security Considerations

- API keys are never logged or exposed in output
- Tests use read-only operations where possible
- Fixtures contain no sensitive data
- Bearer tokens should be rotated regularly

## Future Enhancements

Potential improvements to the smoke test system:

1. **Load Testing** - Add basic load testing with multiple concurrent requests
2. **End-to-End** - Test complete user workflows
3. **Data Validation** - Deeper validation of response data structures
4. **Performance Regression** - Track and alert on performance degradation
5. **Chaos Testing** - Test resilience to partial failures

## Contributing

When adding new endpoints or features:

1. Add corresponding smoke test
2. Update fixtures if needed
3. Update this documentation
4. Test locally before deploying
5. Monitor initial deployments closely

The smoke test system is critical infrastructure - treat changes with appropriate care and testing.