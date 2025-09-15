# Performance Controls Implementation

This document describes the performance controls implemented in the Day Foundry Scheduler Service to ensure reliable operation and prevent resource exhaustion.

## Overview

The scheduler service now includes comprehensive performance controls that:

1. **Limit instance sizes** to prevent large requests from overwhelming the solver
2. **Control solver time limits** to ensure reasonable response times
3. **Support reproducible solving** via configurable random seeds
4. **Provide detailed diagnostics** including solver timing and model statistics

## Performance Controls

### 1. Instance Size Limits

The service enforces maximum limits on the number of tasks and events per request:

- **Maximum Tasks**: 150 per request (configurable via `MAX_TASKS_PER_REQUEST`)
- **Maximum Events**: 100 per request (configurable via `MAX_EVENTS_PER_REQUEST`)

When these limits are exceeded, the service returns a `413 Payload Too Large` response with a helpful error message:

```json
{
  "detail": "Request exceeds maximum task limit. Requested: 151, Maximum allowed: 150. Please reduce the number of tasks or contact support for higher limits."
}
```

### 2. Solver Time Limits

The service controls solver execution time through two parameters:

- **Default Time Limit**: 3000ms (configurable via `DEFAULT_SOLVER_TIME_LIMIT_MS`)
- **Maximum Time Limit**: 10000ms (configurable via `MAX_SOLVER_TIME_LIMIT_MS`)

The solver will use the default time limit unless overridden, and any override is capped at the maximum limit.

### 3. Random Seed Configuration

For reproducible solving, the service supports random seed configuration:

- **Default Random Seed**: 42 (configurable via `DEFAULT_RANDOM_SEED`)
- **Client Override**: Clients can specify `random_seed` in requests

Example request with custom seed:

```json
{
  "date": "2025-01-15",
  "tasks": [...],
  "events": [...],
  "constraints": {...},
  "random_seed": 123
}
```

### 4. Enhanced Diagnostics

All solve responses now include detailed diagnostics:

```json
{
  "diagnostics": {
    "seed": 42,
    "time_limit_ms": 3000,
    "model_stats": {
      "variables": 150,
      "constraints": 230
    },
    "variables_count": 150,
    "constraints_count": 230
  },
  "solver_time_ms": 234.5
}
```

## Environment Variables

Configure the performance controls using these environment variables:

```bash
# Instance size limits
MAX_TASKS_PER_REQUEST=150
MAX_EVENTS_PER_REQUEST=100

# Solver configuration
DEFAULT_SOLVER_TIME_LIMIT_MS=3000
MAX_SOLVER_TIME_LIMIT_MS=10000
DEFAULT_RANDOM_SEED=42
```

## API Endpoints

### Get Server Limits

Retrieve current server limits and configuration:

```http
GET /schedule/strategies
Authorization: Bearer <api-key>
```

Response includes `server_limits` section:

```json
{
  "server_limits": {
    "max_tasks_per_request": 150,
    "max_events_per_request": 100,
    "default_solver_time_limit_ms": 3000,
    "max_solver_time_limit_ms": 10000,
    "default_random_seed": 42,
    "max_segments_deep": 2,
    "max_segments_shallow": 4,
    "default_avg_travel_kmh": 25,
    "micro_break_every_min": 50,
    "micro_break_min": 5
  }
}
```

### Solve with Performance Controls

All solve endpoints (`/optimize`, `/schedule/solve`, `/schedule/replan`) enforce performance controls:

```http
POST /schedule/solve
Authorization: Bearer <api-key>
Content-Type: application/json

{
  "date": "2025-01-15",
  "tasks": [...],
  "events": [...],
  "constraints": {...},
  "random_seed": 123  // Optional
}
```

## Implementation Details

### Instance Size Validation

Size limits are checked early in each endpoint before solver invocation:

```python
# Check instance size limits for performance control
if len(request_data.tasks) > settings.max_tasks_per_request:
    raise HTTPException(
        status_code=413,
        detail=f"Request exceeds maximum task limit. "
               f"Requested: {len(request_data.tasks)}, "
               f"Maximum allowed: {settings.max_tasks_per_request}. "
               f"Please reduce the number of tasks or contact support for higher limits."
    )
```

### Solver Configuration

The `_apply_solver_config()` function applies server-side configuration:

```python
def _apply_solver_config(request_data: SolveRequest) -> SolveRequest:
    """Apply server-side solver configuration and performance controls."""
    modified_request = request_data.copy()
    
    # Apply random seed configuration
    if modified_request.random_seed is None:
        modified_request.random_seed = settings.default_random_seed
    
    return modified_request
```

### Timing Measurement

Solver execution time is measured and returned in responses:

```python
start_time = time.time()
result = optimizer.solve_comprehensive(request_data)
optimization_time_ms = (time.time() - start_time) * 1000

# Update the result with actual optimization time
result.solver_time_ms = optimization_time_ms
```

## Testing

### Performance Controls Test Suite

Run the comprehensive performance controls test suite:

```bash
cd df-scheduler
python test_performance_controls.py
```

This tests:
- Instance size limit enforcement
- Random seed configuration
- Solver time measurement
- Diagnostics completeness
- All endpoint consistency

### Strategy Endpoint Testing

Test the strategies endpoint including server limits:

```bash
cd df-scheduler
export SCHEDULER_API_KEY="your-api-key"
python test_strategies.py
```

## Error Handling

### 413 Payload Too Large

When instance limits are exceeded:

```json
{
  "detail": "Request exceeds maximum task limit. Requested: 151, Maximum allowed: 150. Please reduce the number of tasks or contact support for higher limits."
}
```

### Graceful Degradation

- If solver exceeds time limit, returns `TIME_LIMIT` status with partial solution
- Invalid random seeds are validated at the Pydantic model level
- Model statistics are optional in diagnostics (graceful if unavailable)

## Monitoring

### Logging

Performance controls generate structured logs:

```python
logger.info(
    "solver_config_applied",
    default_time_limit_ms=settings.default_solver_time_limit_ms,
    max_time_limit_ms=settings.max_solver_time_limit_ms,
    random_seed=modified_request.random_seed,
    task_count=len(modified_request.tasks),
    event_count=len(modified_request.events)
)
```

### Metrics

Key metrics to monitor:
- Request size distribution (tasks/events per request)
- Solver timing distribution
- 413 error rate (instance size rejections)
- TIME_LIMIT solver status frequency

## Best Practices

### For Clients

1. **Check server limits** before sending large requests
2. **Use random seeds** for reproducible testing and debugging
3. **Monitor solver timing** to understand performance patterns
4. **Handle 413 errors** gracefully by breaking large requests into smaller chunks

### For Operations

1. **Monitor resource usage** and adjust limits based on server capacity
2. **Track solver timing** to identify performance bottlenecks
3. **Set appropriate time limits** balancing solution quality and response time
4. **Configure random seeds** consistently across environments for reproducible behavior

## Future Enhancements

Potential future performance control improvements:

1. **Dynamic time limits** based on request complexity
2. **Request queuing** for large batch operations
3. **Caching** for repeated similar requests
4. **Resource-based limits** (memory, CPU) in addition to instance size
5. **Per-client limits** for multi-tenant scenarios