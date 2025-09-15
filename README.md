# Day Foundry Scheduler Service

A stateless microservice for schedule optimization using Google OR-Tools CP-SAT solver. This service is designed to work with the Day Foundry mobile app to provide intelligent task scheduling and optimization.

## Features

- **Stateless Design**: No database dependencies - operates purely on JSON input/output
- **CP-SAT Optimization**: Uses Google OR-Tools constraint programming for optimal scheduling
- **Conflict Analysis**: When infeasible, identifies contradictory constraints with actionable resolution steps
- **FastAPI Framework**: Modern, fast web framework with automatic OpenAPI documentation
- **Structured Logging**: JSON-formatted logs with request tracing
- **Containerized**: Docker-ready with health checks
- **Multiple Deployment Options**: Cloud Run, Railway, Render support

## API Endpoints

### `GET /`
Service information and links to documentation

### `GET /health` - **Enhanced Health Check**
Comprehensive health check endpoint with detailed system information:

**Response includes:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "uptime_seconds": 1247.32,
  "ortools_version": "9.8.3296",
  "ortools_status": "operational",
  "ortools_test_time_ms": 2.45,
  "env_flags": {
    "python_version": "3.11.6", 
    "platform": "linux",
    "api_key_configured": true,
    "cors_origins_count": 3,
    "rate_limiting_enabled": true,
    "max_tasks_per_request": 150,
    "enable_preemption": true
  },
  "last_request_time": "2024-01-15T14:30:22.123Z",
  "timestamp": "2024-01-15T14:30:25.456Z",
  "system_info": {
    "memory_usage_mb": 89.23,
    "cpu_percent": 12.5,
    "gc_collections": {"gen0": 156, "gen1": 12, "gen2": 2}
  }
}
```

### `GET /self-test` - **Built-in Self-Test** (Non-Production)
Runs comprehensive test suite using bundled fixtures to validate solver functionality:

**Query Parameters:**
- `verbose=true` - Include detailed solver outputs and timing breakdowns

**Response includes:**
```json
{
  "overall_status": "PASSED",
  "test_suite_time_ms": 1247.32,
  "summary": {
    "total_tests": 3,
    "passed_tests": 3,
    "failed_tests": 0,
    "optimal_solutions": 2,
    "feasible_solutions": 0,
    "infeasible_solutions": 1,
    "avg_solver_time_ms": 127.89
  },
  "test_results": [
    {
      "fixture_id": "simple_day",
      "name": "Simple Day", 
      "status": "passed",
      "solver_status": "OPTIMAL",
      "solver_time_ms": 45.23,
      "blocks_count": 6
    }
  ]
}
```

### `GET /metrics` - **Monitoring & Metrics**
Comprehensive metrics endpoint supporting both JSON and Prometheus formats:

**Query Parameters:**
- `format=json` (default) - JSON metrics format
- `format=prometheus` - Prometheus text format
- `endpoint=<endpoint>` - Get detailed metrics for specific endpoint

**JSON Response includes:**
```json
{
  "metrics_summary": {
    "service_info": {
      "uptime_seconds": 1247.32,
      "start_time": "2024-01-15T13:10:15.123Z",
      "last_request_time": "2024-01-15T14:30:22.123Z"
    },
    "request_metrics": {
      "total_requests": 1456,
      "requests_per_minute": 12.3,
      "avg_response_time_ms": 45.67,
      "error_rate_percent": 2.1
    },
    "solver_metrics": {
      "total_solves": 342,
      "successful_solves": 338,
      "avg_solver_time_ms": 127.89,
      "success_rate_percent": 98.8
    },
    "status_codes": {"200": 1423, "400": 21, "429": 12},
    "status_labels": {"success": 1423, "client_error": 21, "server_error": 12}
  }
}
```

**Prometheus Metrics:**
- `df_scheduler_uptime_seconds` - Service uptime
- `df_scheduler_requests_total` - Total HTTP requests
- `df_scheduler_request_duration_ms` - Request duration histograms
- `df_scheduler_solver_operations_total` - Total solver operations
- `df_scheduler_solver_duration_ms` - Solver operation duration

### `POST /optimize` - **New Strict Contract API**
Main optimization endpoint with strict request/response contracts for Day Foundry scheduling.

**Request Body**: `SolveRequest`
```json
{
  "date": "2024-01-15",
  "tasks": [
    {
      "id": "task1",
      "title": "Review project proposal",
      "est_range": {
        "min": 60,
        "most": 90,
        "max": 120
      },
      "energy": "deep",
      "deadline": "2024-01-15T16:00:00Z",
      "location": {
        "lat": 37.7749,
        "lng": -122.4194
      }
    }
  ],
  "events": [
    {
      "id": "lunch",
      "title": "Lunch break",
      "start_at": "2024-01-15T12:00:00Z",
      "end_at": "2024-01-15T13:00:00Z",
      "hard": true
    }
  ],
  "constraints": {
    "work_hours": {
      "start_at": "2024-01-15T09:00:00Z",
      "end_at": "2024-01-15T17:00:00Z"
    },
    "micro_break_every_min": 50,
    "micro_break_min": 5,
    "interruption_budget_min": 60,
    "focus_windows": [
      {
        "start_at": "2024-01-15T09:00:00Z",
        "end_at": "2024-01-15T11:00:00Z"
      }
    ],
    "timezone": "America/New_York"
  },
  "preferences": {
    "strategy": "protect_focus",
    "objective_weights": {
      "lateness": 5.0,
      "fragmentation": 3.0,
      "context_switch": 4.0,
      "buffer_preservation": 2.0,
      "energy_alignment": 6.0,
      "travel_penalty": 3.0
    },
    "allow_splitting": true
  }
}
```

**Response**: `SolveResponse`
```json
{
  "status": "OPTIMAL",
  "strategy_used": "protect_focus", 
  "solver_time_ms": 1250.5,
  "objective_scores": {
    "lateness": 0.0,
    "fragmentation": 2.5,
    "context_switch": 1.0,
    "buffer_preservation": 8.5,
    "energy_alignment": 9.2,
    "travel_penalty": 0.5,
    "total_score": 87.3
  },
  "blocks": [
    {
      "id": "block_001",
      "block_type": "deep_work",
      "task_id": "task1",
      "start_at": "2024-01-15T09:00:00Z",
      "end_at": "2024-01-15T10:30:00Z",
      "pinned": false,
      "rationale": "Scheduled Review project proposal (90 min)",
      "explain": {
        "reasons": ["Optimized placement for deep energy task"],
        "costs": {"scheduling_cost": 0.0},
        "soft_constraint_hits": []
      }
    }
  ],
  "changes": ["Added task task1 to schedule"],
  "diagnostics": {
    "seed": 42,
    "time_limit_ms": 3000,
    "model_stats": {
      "solver_status": 4,
      "objective_value": 873
    }
  }
}
```

### `POST /validate`
Validate a schedule request without running optimization. Returns detailed validation issues.

**Response**: `ValidationResponse`
```json
{
  "valid": true,
  "issues": [],
  "estimated_solve_time_ms": 1500
}
```

### `GET /schedule/strategies`
Get available optimization strategies with their default objective weights. Clients can override these weights by setting `preferences.objective_weights` in scheduling requests.

**Response**:
```json
{
  "strategies": {
    "protect_focus": {
      "name": "Protect Focus",
      "description": "High penalties for fragmentation and moving blocks out of focus_windows; preserve buffers",
      "objective_weights": {
        "lateness": 5,
        "fragmentation": 9,
        "context_switch": 8,
        "buffer_preservation": 9,
        "energy_alignment": 8,
        "travel_penalty": 4
      },
      "use_cases": ["Deep work sessions", "Creative projects", "Complex problem solving"]
    },
    "hit_deadlines": {
      "name": "Hit Deadlines", 
      "description": "High lateness penalty; allow more fragmentation if needed",
      "objective_weights": {
        "lateness": 10,
        "fragmentation": 5,
        "context_switch": 4,
        "buffer_preservation": 6,
        "energy_alignment": 5,
        "travel_penalty": 3
      },
      "use_cases": ["Deadline-driven work", "Project deliverables", "Time-sensitive tasks"]
    }
  },
  "default_strategy": "protect_focus",
  "weight_override_info": {
    "description": "Clients can override default objective weights by setting 'preferences.objective_weights' in requests",
    "weight_ranges": {
      "lateness": "0-10 (penalty for deadline violations)",
      "fragmentation": "0-10 (penalty for task splitting)",
      "context_switch": "0-10 (penalty for switching between different task types)",
      "buffer_preservation": "0-10 (reward for maintaining scheduled buffers)",
      "energy_alignment": "0-10 (reward for matching task energy to focus windows)",
      "travel_penalty": "0-10 (penalty for travel time between locations)"
    },
    "example_override": {
      "preferences": {
        "strategy": "protect_focus",
        "objective_weights": {
          "lateness": 3,
          "fragmentation": 10,
          "context_switch": 7,
          "buffer_preservation": 8,
          "energy_alignment": 9,
          "travel_penalty": 2
        }
      }
    }
  }
}
```

### Conflict Analysis

When the solver returns `INFEASIBLE`, the service automatically runs conflict analysis to identify contradictory constraints and provide actionable resolution steps.

**Example Infeasible Response**:
```json
{
  "status": "INFEASIBLE",
  "strategy_used": "protect_focus",
  "solver_time_ms": 245.7,
  "objective_scores": {...},
  "blocks": [],
  "conflicts": [
    {
      "constraint_id": "time_capacity_a1b2c3d4",
      "kind": "insufficient_time", 
      "human_hint": "Need 180 more minutes than available",
      "next_step": "Extend working hours by 180 minutes or reduce task scope",
      "related_task_ids": ["task1", "task2"],
      "related_event_ids": [],
      "severity": "critical"
    },
    {
      "constraint_id": "event_overlap_meeting1_meeting2",
      "kind": "overlap",
      "human_hint": "Events 'Standup' and 'Client Call' overlap 30min",
      "next_step": "Reschedule one event or make one non-hard constraint",
      "related_event_ids": ["meeting1", "meeting2"],
      "severity": "critical"
    }
  ],
  "diagnostics": {...}
}
```

**Conflict Types**:
- `insufficient_time`: Total task time exceeds available time
- `window_violation`: Task time windows are impossible 
- `overlap`: Hard events overlap in time
- `dependency_cycle`: Circular dependencies between tasks
- `deadline_violation`: Tasks with impossible deadlines
- `resource_conflict`: Location-based conflicts requiring impossible travel

See [CONFLICT_ANALYSIS.md](CONFLICT_ANALYSIS.md) for detailed documentation.

### `POST /optimize/legacy`
Legacy optimization endpoint for backward compatibility. Use `/optimize` for new implementations.

## Contract Specifications

### Task Object
- **id**: string - Unique task identifier
- **title**: string - Task title (min length: 1)
- **est_range**: EstimateRange - Time estimates in minutes
  - **min**: number (optional) - Minimum estimate ≥ 1
  - **most**: number (optional) - Most likely estimate ≥ 1  
  - **max**: number (optional) - Maximum estimate ≥ 1
  - *At least one estimate must be provided*
- **energy**: "deep" | "shallow" - Energy requirement level
- **deadline**: string (optional) - ISO 8601 deadline
- **earliest_start**: string (optional) - ISO 8601 earliest start
- **latest_end**: string (optional) - ISO 8601 latest end
- **deps**: string[] (optional) - Task IDs that must complete first
- **location**: Location (optional) - Geographic coordinates

### Event Object  
- **id**: string - Unique event identifier
- **title**: string - Event title (min length: 1)
- **start_at**: string - ISO 8601 start time
- **end_at**: string - ISO 8601 end time (must be after start_at)
- **hard**: boolean - Whether this is a hard constraint (default: true)
- **location**: Location (optional) - Geographic coordinates

### Block Object (Response)
- **id**: string - Unique block identifier
- **block_type**: BlockType - Type of scheduled block
  - "deep_work" | "meeting" | "admin" | "buffer" | "micro_break" | "errand" | "travel" | "prep" | "debrief"
- **task_id**: string (optional) - Associated task ID
- **event_id**: string (optional) - Associated event ID  
- **start_at**: string - ISO 8601 start time
- **end_at**: string - ISO 8601 end time
- **pinned**: boolean - Whether block is pinned (cannot be moved)
- **rationale**: string - Human-readable explanation
- **explain**: ExplainDetails - Structured reasoning
  - **reasons**: string[] - Reasons for this scheduling decision
  - **costs**: object - Objective costs incurred
  - **soft_constraint_hits**: string[] - Soft constraints violated

### Strategy Options
- **"protect_focus"**: Prioritize deep work in optimal time windows
- **"hit_deadlines"**: Prioritize tasks with approaching deadlines
- **"minimize_switches"**: Reduce context switching between task types
- **"energy_match"**: Match task energy requirements to time windows
- **"travel_smart"**: Optimize for location-based travel efficiency

### Solver Status Values
- **"OPTIMAL"**: Found the best possible solution
- **"FEASIBLE"**: Found a good solution (may not be optimal)
- **"INFEASIBLE"**: No valid schedule possible with given constraints
- **"TIME_LIMIT"**: Solver reached time limit before completion

## Quick Start

### Local Development

1. **Quick Setup**:
   ```bash
   # Run setup script to configure environment and permissions
   chmod +x setup.sh && ./setup.sh
   ```

2. **Manual Setup** (alternative):
   ```bash
   # Copy example config
   cp .env.example .env
   
   # Edit .env and set your SCHEDULER_API_KEY (minimum 32 characters)
   export SCHEDULER_API_KEY="your-secure-32-character-api-key-here"
   
   # Make scripts executable
   chmod +x deploy.sh test_with_auth.sh
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the service**:
   ```bash
   python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

5. **Open Swagger UI**:
   Visit [http://localhost:8000/docs](http://localhost:8000/docs)
   
   **Note**: All endpoints require `Authorization: Bearer <SCHEDULER_API_KEY>` header

### Docker

1. **Build and run**:
   ```bash
   docker build -t df-scheduler .
   docker run -p 8000:8000 df-scheduler
   ```

### One-Command Deployment

Set your API key and deploy:

```bash
# Set required API key (minimum 32 characters)
export SCHEDULER_API_KEY="your-secure-32-character-api-key-here"

# Optional: Set allowed CORS origins
export CORS_ALLOWED_ORIGINS="https://your-app.com,https://your-domain.com"

# Deploy
chmod +x deploy.sh
./deploy.sh
```

This will automatically detect your environment and deploy to:
- **Google Cloud Run** (if `gcloud` is installed)
- **Railway** (if `railway` CLI is installed)
- **Render** (if `RENDER_API_KEY` is set)
- **Local Docker** (as fallback)

#### Platform-Specific Deployment

**Google Cloud Run**:
```bash
./deploy.sh --cloud-run
```

**Railway**:
```bash
./deploy.sh --railway
```

**Render**:
```bash
export RENDER_API_KEY=your_api_key
./deploy.sh --render
```

**Local Only**:
```bash
./deploy.sh --local
```

## Configuration

### Environment Variables

- `PORT`: Service port (default: 8000)
- `RENDER_API_KEY`: Required for Render deployment

### Optimization Strategies

- `minimize_gaps`: Reduce gaps between tasks
- `respect_energy`: Align high-energy tasks with peak energy periods
- `maximize_focus`: Group similar tasks together
- `deadline_first`: Prioritize tasks with deadlines
- `balanced`: Balance all factors (default)

### Task Priorities

- `low`: Low priority tasks
- `medium`: Standard priority (default)
- `high`: High priority tasks
- `urgent`: Critical tasks requiring immediate attention

### Energy Levels

- `low`: Tasks requiring minimal mental energy
- `medium`: Standard tasks (default)
- `high`: Tasks requiring peak mental performance

## Integration with Day Foundry

This service is designed to be called from the Day Foundry mobile app's schedule optimization features. The app sends task lists and constraints to this service and receives back optimized schedules.

**Example Integration**:
```typescript
const optimizeSchedule = async (tasks: Task[], constraints: Constraint[]) => {
  const response = await fetch(`${SCHEDULER_SERVICE_URL}/optimize`, {
    method: 'POST',
    headers: { 
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${SCHEDULER_API_KEY}`
    },
    body: JSON.stringify({
      tasks,
      constraints,
      schedule_start: new Date().toISOString(),
      schedule_end: new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString(),
      strategy: 'balanced'
    })
  });
  
  if (!response.ok) {
    if (response.status === 401) {
      throw new Error('Invalid API key');
    } else if (response.status === 429) {
      throw new Error('Rate limit exceeded');
    }
  }
  
  return await response.json();
};
```

## Monitoring and Logging

### Enhanced Structured Logging

The service uses comprehensive structured JSON logging with detailed request tracing:

```json
{
  "timestamp": "2024-01-15T10:30:00Z",
  "level": "INFO", 
  "logger": "app.main",
  "service": "df-scheduler",
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "path": "/schedule/solve",
  "status": 200,
  "status_label": "success",
  "solver_time_ms": 127.89,
  "duration_ms": 145.2,
  "message": "request_completed"
}
```

**Log Fields:**
- `request_id` - Unique request identifier for tracing
- `path` - API endpoint path
- `status` - HTTP status code
- `status_label` - Human-readable status category
- `solver_time_ms` - OR-Tools solver execution time (solver endpoints only)
- `duration_ms` - Total request processing time

### Metrics Collection

**Real-time Metrics:**
- Request counts and rates by endpoint
- Response time percentiles (min, avg, max, p95, p99)
- Error rates and status code distributions
- OR-Tools solver performance metrics
- System resource utilization

**Prometheus Integration:**
```bash
# Get Prometheus format metrics
curl -H "Authorization: Bearer $API_KEY" \
  "$SCHEDULER_URL/metrics?format=prometheus"

# Get JSON format with endpoint details
curl -H "Authorization: Bearer $API_KEY" \
  "$SCHEDULER_URL/metrics?endpoint=POST /schedule/solve"
```

### Performance Monitoring

**Health Monitoring:**
```bash
# Comprehensive health check
curl -H "Authorization: Bearer $API_KEY" \
  "$SCHEDULER_URL/health"

# Returns: status, uptime, OR-Tools version, env flags, last request time
```

**Solver Performance:**
- Tracks solver execution time for all optimization operations
- Success/failure rates and error categorization
- Performance trends and bottleneck identification
- Resource usage monitoring (memory, CPU)

## Performance

- **Optimization Time**: Typically 10-100ms for 10-20 tasks
- **Memory Usage**: ~100MB base + ~10MB per 100 tasks
- **Concurrent Requests**: Supports up to 100 concurrent optimizations
- **Timeout**: 30-second maximum per optimization

## Security

- **✅ Bearer Token Authentication**: All endpoints require `Authorization: Bearer <SCHEDULER_API_KEY>` header
  - **401 Unauthorized** for missing/invalid API keys
  - Constant-time comparison to prevent timing attacks
  - Minimum 32-character key length requirement

- **✅ Rate Limiting**: Per IP and Per API Key with burst support
  - **Default**: 60 requests/minute with 20 burst allowance
  - **Configurable**: Via `RATE_LIMIT_PER_MINUTE` and `RATE_LIMIT_BURST` environment variables
  - **429 Too Many Requests** with `Retry-After` header when limits exceeded
  - **X-Rate-Limit-Remaining** header on all responses

- **✅ CORS Protection**: Strict origin allowlist with preflight support
  - **Explicit allowlist**: Only configured Day Foundry app origins allowed
  - **No wildcards**: Prevents unauthorized cross-origin requests
  - **Preflight handling**: OPTIONS requests validated against allowlist
  - **Cache control**: 24-hour preflight cache with `max-age`

- **✅ Security Headers**: Comprehensive security header suite
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `X-XSS-Protection: 1; mode=block`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: geolocation=(), microphone=(), camera=()`
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains`

- **✅ Request Validation & Security**
  - **Pydantic models**: Comprehensive input validation
  - **Request ID tracking**: UUID-based request tracing
  - **Structured logging**: Security events logged with context
  - **Origin validation**: Additional CORS origin checking in middleware

- **✅ Resource Protection**
  - **Instance limits**: Max 150 tasks, 100 events per request
  - **Timeout controls**: Configurable solver time limits
  - **Memory constraints**: Docker resource limits
  - **Non-root execution**: Container runs as unprivileged user

### Security Testing

Run the comprehensive security test suite:

```bash
# Set required environment variables
export SCHEDULER_API_KEY="your-secure-32-character-api-key-here"
export SCHEDULER_BASE_URL="http://localhost:8000"  # or your deployed URL

# Run security tests
python test_security_features.py
```

**Test Coverage**:
- ✅ Authentication (missing, invalid, valid API keys)
- ✅ Rate limiting (burst support, per-minute limits)
- ✅ CORS (allowed origins, preflight requests)
- ✅ Security headers (all required headers present)

### Security Configuration

```bash
# Required: API key (minimum 32 characters)
export SCHEDULER_API_KEY="your-secure-32-character-api-key-here"

# Optional: CORS allowed origins (comma-separated)
export CORS_ALLOWED_ORIGINS="https://dayFoundry.app,https://your-app.com"

# Optional: Rate limiting configuration
export RATE_LIMIT_PER_MINUTE="60"        # Requests per minute
export RATE_LIMIT_BURST="20"             # Burst allowance
export RATE_LIMIT_PER_HOUR="1000"        # Requests per hour

# Optional: Instance size limits
export MAX_TASKS_PER_REQUEST="150"
export MAX_EVENTS_PER_REQUEST="100"
```

### Security Status Endpoint

Check current security configuration and rate limit status:

```bash
curl -H "Authorization: Bearer $SCHEDULER_API_KEY" \
  "$SCHEDULER_BASE_URL/security/status"
```

**Response includes**:
- Authentication status and client identifier
- Current rate limit usage and remaining requests
- CORS configuration and current origin
- Security headers configuration

## Error Handling

The service provides detailed error responses:

```json
{
  "detail": "Invalid request: Tasks require 480 minutes but only 400 available",
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

## Built-in Self-Testing

The scheduler includes bundled test fixtures and comprehensive self-testing capabilities:

### Test Fixtures

**Bundled test cases:**
- `simple_day.json` - Basic day with one meeting + two tasks (should solve optimally)
- `heavy_day.json` - Packed day with overlapping deadlines (tests solver under pressure)
- `infeasible_day.json` - Impossible constraints (tests conflict detection)

### Self-Test Options

**CLI Mode (Standalone):**
```bash
# Run all tests with basic output
python run_self_test.py

# Run with verbose solver details
python run_self_test.py --verbose

# Output results in JSON format
python run_self_test.py --json
```

**API Endpoint (Service Running):**
```bash
# Basic self-test via API
curl -H "Authorization: Bearer $API_KEY" \
  "$SCHEDULER_URL/self-test"

# Verbose self-test with detailed outputs
curl -H "Authorization: Bearer $API_KEY" \
  "$SCHEDULER_URL/self-test?verbose=true"
```

**Test Output Example:**
```
🔬 Running df-scheduler self-tests...
   OR-Tools version: 9.8.3296
   
📋 Found 3 test cases:
   1. Simple Day - A basic day with one meeting and two tasks
   2. Heavy Day - A packed day with overlapping deadlines
   3. Infeasible Day - Impossible constraints for conflict testing

🧪 Test 1/3: Simple Day
   Status: OPTIMAL in 45.2ms
   Blocks: 6, Conflicts: 0
   ✅ Status matches expected: OPTIMAL
   ✅ Task scheduling matches expected: true
   ✅ Test PASSED

📊 Test Summary:
   Overall Status: ✅ PASSED
   Total Tests: 3
   Passed: 3, Failed: 0
   Average Solver Time: 127.8ms
```

## Development

### Project Structure

```
df-scheduler/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   ├── models.py            # Pydantic models
│   ├── scheduler.py         # OR-Tools optimization engine
│   ├── metrics.py           # Metrics collection system
│   ├── auth.py              # Authentication middleware
│   ├── rate_limiter.py      # Rate limiting implementation
│   └── logging_config.py    # Structured logging setup
├── fixtures/                # Test fixtures for self-testing
│   ├── __init__.py
│   ├── loader.py            # Fixture loading utilities
│   ├── simple_day.json      # Basic test case
│   ├── heavy_day.json       # Stress test case
│   └── infeasible_day.json  # Conflict detection test
├── Dockerfile
├── deploy.sh                # One-command deployment
├── run_self_test.py         # CLI self-test runner
├── test_fixtures.py         # Fixture validation tests
├── requirements.txt
└── README.md
```

### Adding New Features

1. **New Optimization Strategies**: Add to `OptimizationStrategy` enum and implement in `_create_objective()`
2. **New Constraints**: Add to `Constraint.type` and implement in `_add_availability_constraints()`
3. **Custom Objectives**: Modify `_create_objective()` to add new scoring mechanisms

### Testing

Test the service locally:
```bash
# Set your API key
export SCHEDULER_API_KEY="your-secure-32-character-api-key-here"

# Run test script
chmod +x test_with_auth.sh
./test_with_auth.sh

# Test security features
python test_security_features.py

# Test monitoring and metrics
python test_monitoring_features.py

# Test strategies endpoint
python test_strategies.py

# Test custom objective weights
python test_custom_weights.py

# Run built-in self-tests (CLI mode)
python run_self_test.py --verbose

# Run self-tests via API endpoint
curl -H "Authorization: Bearer $API_KEY" \
  "$SCHEDULER_URL/self-test?verbose=true"

# Or test manually:
# Health check
curl -H "Authorization: Bearer $SCHEDULER_API_KEY" http://localhost:8000/health

# Get strategies
curl -H "Authorization: Bearer $SCHEDULER_API_KEY" http://localhost:8000/schedule/strategies

# Test optimization
curl -X POST http://localhost:8000/optimize \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SCHEDULER_API_KEY" \
  -d @test_request.json
```

## License

Part of the Day Foundry project.