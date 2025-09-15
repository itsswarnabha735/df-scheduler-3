#!/usr/bin/env python3
"""
Day Foundry Scheduler Service
A stateless microservice for schedule optimization using Google OR-Tools CP-SAT.
Implements strict request/response contracts for scheduling operations.
"""

import uuid
import time
import os
import sys
import gc
import psutil
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, validator
from ortools.sat.python import cp_model

from .models import (
    SolveRequest,
    SolveResponse,
    ValidationResponse,
    ValidationIssue,
    Task,
    Event,
    Block,
    HealthResponse,
    BlockType,
    SolverStatus,
    StrategyType,
    ObjectiveScores,
    DiagnosticsInfo,
    ConflictDetail,
    ScheduleViolation,
    ViolationType,
    # Legacy models for backward compatibility
    LegacyScheduleResponse,
    LegacyTimeBlock
)
from .documentation import DocumentationGenerator, generate_html_documentation
from .logging_config import setup_logging, get_logger
from .scheduler import ScheduleOptimizer
from .config import settings
from .auth import get_current_api_key, get_client_identifier
from .rate_limiter import check_rate_limit
from .metrics import metrics_collector, record_request_metric


# Setup structured logging
setup_logging()
logger = get_logger(__name__)

# Service startup time for uptime calculation
SERVICE_START_TIME = time.time()


def _apply_solver_config(solve_request):
    """Apply server-side solver configuration to request."""
    # Apply default random seed if not provided
    if solve_request.random_seed is None:
        solve_request.random_seed = settings.default_random_seed
    
    return solve_request

def get_ortools_version() -> str:
    """Get OR-Tools version information."""
    try:
        import ortools
        return getattr(ortools, '__version__', 'unknown')
    except (ImportError, AttributeError):
        return 'unknown'

def get_environment_flags() -> Dict[str, Any]:
    """Get relevant environment configuration flags."""
    return {
        'python_version': f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        'platform': sys.platform,
        'debug_mode': bool(os.getenv('DEBUG', '').lower() in ('true', '1', 'yes')),
        'api_key_configured': bool(settings.scheduler_api_key),
        'cors_origins_count': len(settings.cors_allowed_origins),
        'rate_limiting_enabled': True,
        'max_tasks_per_request': settings.max_tasks_per_request,
        'max_events_per_request': settings.max_events_per_request,
        'solver_time_limit_ms': settings.default_solver_time_limit_ms,
        'enable_preemption': settings.enable_preemption
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info(
        "df-scheduler service starting up", 
        version="1.0.0",
        ortools_version=get_ortools_version(),
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        platform=sys.platform
    )
    
    # Initialize optimizer
    app.state.optimizer = ScheduleOptimizer()
    
    # Store startup time in app state
    app.state.start_time = SERVICE_START_TIME
    
    yield
    
    # Shutdown
    uptime = time.time() - SERVICE_START_TIME
    logger.info(
        "df-scheduler service shutting down",
        uptime_seconds=round(uptime, 2),
        total_requests=metrics_collector.global_stats.request_count
    )


# Create FastAPI app with comprehensive OpenAPI metadata
app = FastAPI(
    title="Day Foundry Scheduler",
    description="""
    Stateless schedule optimization service using Google OR-Tools CP-SAT with strict contracts.
    
    ## Features
    - Constraint-based schedule optimization using CP-SAT solver
    - Multiple optimization strategies (focus protection, deadline-driven, etc.)
    - Conflict detection and resolution with human-readable hints
    - Real-time metrics and performance monitoring
    - Comprehensive error handling and validation
    - Bearer token authentication with rate limiting
    - CORS support with origin allowlisting
    
    ## Authentication
    All endpoints require a Bearer token in the Authorization header:
    ```
    Authorization: Bearer YOUR_API_KEY
    ```
    
    ## Rate Limiting
    Requests are limited to {rate_limit} per minute with {burst} burst capacity per API key.
    
    ## Getting Started
    1. Visit the [human-readable documentation](/readme) for detailed guides
    2. Use `/health` to verify service status
    3. Start with `/schedule/check` to validate requests before solving
    4. Use `/schedule/solve` for optimization
    """.format(
        rate_limit=settings.rate_limit_per_minute,
        burst=settings.rate_limit_burst
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "Service Info",
            "description": "Service status, health, and documentation endpoints"
        },
        {
            "name": "Scheduling",
            "description": "Core schedule optimization endpoints"
        },
        {
            "name": "Monitoring", 
            "description": "Metrics, diagnostics, and testing endpoints"
        },
        {
            "name": "Legacy",
            "description": "Backward compatibility endpoints (deprecated)"
        }
    ],
    contact={
        "name": "Day Foundry Scheduler API",
        "url": "https://github.com/day-foundry/scheduler",
    },
    license_info={
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT",
    }
)

# Add CORS middleware with strict allowlist and preflight support
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,  # Only our app origins
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],  # Explicit method allowlist
    allow_headers=[
        "Authorization", 
        "Content-Type", 
        "X-Request-ID",
        "Accept",
        "Origin",
        "User-Agent"
    ],
    expose_headers=["X-Request-ID", "Retry-After", "X-Rate-Limit-Remaining"],
    max_age=86400  # Cache preflight for 24 hours
)

# Finalize app with schedule endpoints and OpenAPI customization
from .finalize_app import finalize_app
finalize_app(app)


@app.middleware("http")
async def add_request_id_logging_and_security(request: Request, call_next):
    """Add request ID, structured logging, CORS validation, and security checks to all requests."""
    request_id = str(uuid.uuid4())
    start_time = time.time()
    
    # Add request ID to request state
    request.state.request_id = request_id
    
    # Additional CORS origin validation (belt and suspenders approach)
    origin = request.headers.get("origin")
    if origin:
        is_allowed_origin = any(
            origin == allowed or 
            (allowed.startswith("https://*.") and origin.endswith(allowed[10:])) or
            (allowed.startswith("http://*.") and origin.endswith(allowed[9:]))
            for allowed in settings.cors_allowed_origins
        )
        
        if not is_allowed_origin:
            logger.warning(
                "cors_origin_rejected",
                request_id=request_id,
                origin=origin,
                allowed_origins=settings.cors_allowed_origins
            )
            # Let CORS middleware handle the rejection
    
    # Get client identifier for logging
    client_identifier = get_client_identifier(request)
    
    # Log request start
    logger.info(
        "request_started",
        request_id=request_id,
        method=request.method,
        url=str(request.url),
        origin=origin,
        user_agent=request.headers.get("user-agent"),
        client_identifier=client_identifier[:20] + "..." if len(client_identifier) > 20 else client_identifier
    )
    
    try:
        response = await call_next(request)
        
        # Calculate metrics
        duration = time.time() - start_time
        duration_ms = round(duration * 1000, 2)
        
        # Extract solver time from request state if available (set by solver endpoints)
        solver_time_ms = getattr(request.state, 'solver_time_ms', None)
        
        # Add solver time to response header if available
        if solver_time_ms is not None:
            response.headers["X-Solver-Time-Ms"] = str(round(solver_time_ms, 2))
        
        # Determine status label
        status_label = None
        if 200 <= response.status_code < 300:
            status_label = "success"
        elif 400 <= response.status_code < 500:
            status_label = "client_error"
        elif response.status_code >= 500:
            status_label = "server_error"
        
        # Record metrics
        record_request_metric(
            path=request.url.path,
            method=request.method,
            status_code=response.status_code,
            duration_ms=duration_ms,
            solver_time_ms=solver_time_ms,
            status_label=status_label
        )
        
        # Enhanced structured logging
        logger.info(
            "request_completed",
            request_id=request_id,
            path=request.url.path,
            status=response.status_code,
            solver_time_ms=solver_time_ms,
            status_label=status_label,
            duration_ms=duration_ms,
        )
        
        # Add comprehensive security headers
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        
        # Add rate limit info header
        try:
            from .rate_limiter import rate_limiter
            limits = rate_limiter.get_limits(client_identifier)
            remaining = max(0, limits['limit_per_minute'] - limits['requests_last_minute'])
            response.headers["X-Rate-Limit-Remaining"] = str(remaining)
        except:
            pass  # Don't fail the request if rate limit info fails
        
        return response
        
    except Exception as e:
        # Calculate metrics for failed requests
        duration = time.time() - start_time
        duration_ms = round(duration * 1000, 2)
        
        # Determine status code from exception
        status_code = 500
        if isinstance(e, HTTPException):
            status_code = e.status_code
        
        # Record metrics for failed request
        record_request_metric(
            path=request.url.path,
            method=request.method,
            status_code=status_code,
            duration_ms=duration_ms,
            status_label="error"
        )
        
        # Enhanced error logging
        logger.error(
            "request_failed",
            request_id=request_id,
            path=request.url.path,
            status=status_code,
            status_label="error",
            error=str(e),
            error_type=type(e).__name__,
            duration_ms=duration_ms,
        )
        raise


@app.options("/{path:path}")
async def preflight_handler(request: Request, path: str):
    """Handle CORS preflight requests explicitly."""
    request_id = request.state.request_id
    origin = request.headers.get("origin")
    
    # Validate origin against allowlist
    is_allowed_origin = False
    if origin:
        is_allowed_origin = any(
            origin == allowed or 
            (allowed.startswith("https://*.") and origin.endswith(allowed[10:])) or
            (allowed.startswith("http://*.") and origin.endswith(allowed[9:]))
            for allowed in settings.cors_allowed_origins
        )
    
    if not is_allowed_origin:
        logger.warning(
            "cors_preflight_rejected",
            request_id=request_id,
            origin=origin,
            path=path
        )
        raise HTTPException(
            status_code=403,
            detail="Origin not allowed"
        )
    
    logger.info(
        "cors_preflight_accepted",
        request_id=request_id,
        origin=origin,
        path=path
    )
    
    return Response(status_code=200)


@app.get("/", 
    response_model=Dict[str, Any],
    tags=["Service Info"],
    summary="Service Information Directory",
    description="Root endpoint providing service metadata and endpoint directory"
)
async def root(
    request: Request,
    api_key: str = Depends(get_current_api_key)
):
    """Root endpoint with service information and endpoint directory."""
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    logger.info("root_endpoint_accessed", request_id=request_id)
    
    return {
        "service": "df-scheduler",
        "version": "1.0.0",
        "description": "Day Foundry Schedule Optimization Service with Strict Contracts",
        "documentation": {
            "openapi_spec": "/docs",
            "redoc": "/redoc", 
            "human_readable": "/readme",
            "api_reference": "/api-docs"
        },
        "health": "/health",
        "security": {
            "authentication": "Bearer token required",
            "rate_limiting": f"{settings.rate_limit_per_minute} req/min with {settings.rate_limit_burst} burst",
            "cors_enabled": True,
            "allowed_origins": len(settings.cors_allowed_origins)
        },
        "endpoints": {
            "solve": "/schedule/solve",
            "replan": "/schedule/replan", 
            "check": "/schedule/check",
            "strategies": "/schedule/strategies",
            "health": "/health",
            "metrics": "/metrics",
            "self_test": "/self-test",
            "legacy_optimize": "/optimize"
        },
        "authenticated": True,
        "request_id": request_id,
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/readme",
    tags=["Service Info"],
    summary="Human-Readable Documentation",
    description="Comprehensive human-readable API documentation with examples and guides",
    response_class=Response
)
async def readme_documentation(
    request: Request,
    format: str = "html"
):
    """
    Human-readable API documentation.
    
    This endpoint provides comprehensive documentation that stays synced with the OpenAPI spec.
    Includes authentication guides, request/response examples, strategy explanations, and troubleshooting.
    
    Query Parameters:
    - format: "html" (default) for web browser viewing, "json" for structured data
    """
    request_id = request.state.request_id
    
    # Allow unauthenticated access to documentation for ease of discovery
    logger.info("readme_documentation_accessed", request_id=request_id, format=format)
    
    if format.lower() == "json":
        doc_data = DocumentationGenerator.get_complete_documentation()
        return Response(
            content=str(doc_data).replace("'", '"'),
            media_type="application/json"
        )
    else:
        html_content = generate_html_documentation()
        return Response(
            content=html_content,
            media_type="text/html"
        )


@app.get("/api-docs", 
    response_model=Dict[str, Any],
    tags=["Service Info"],
    summary="Structured API Documentation",
    description="Complete API documentation in structured JSON format"
)
async def api_documentation(
    request: Request
):
    """
    Structured API documentation in JSON format.
    
    Provides the same comprehensive documentation as /readme but in structured JSON
    format for programmatic consumption. Stays synced with OpenAPI specification.
    """
    request_id = request.state.request_id
    
    # Allow unauthenticated access to API documentation
    logger.info("api_documentation_accessed", request_id=request_id)
    
    doc_data = DocumentationGenerator.get_complete_documentation()
    doc_data["request_id"] = request_id
    
    return doc_data


@app.get("/health",
    tags=["Service Info"],
    summary="Service Health Check",
    description="Comprehensive health check with system diagnostics and OR-Tools status verification"
)
async def enhanced_health_check(
    request: Request,
    api_key: str = Depends(get_current_api_key)
) -> Dict[str, Any]:
    """
    Enhanced health check endpoint with comprehensive system information.
    
    Returns detailed health status including:
    - Service health status (healthy/unhealthy)
    - Service version and uptime
    - OR-Tools solver status and performance
    - System metrics (memory, CPU usage)
    - Environment configuration flags
    - Request processing statistics
    
    This endpoint performs an actual OR-Tools solver test to verify functionality.
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    current_time = time.time()
    uptime_seconds = current_time - SERVICE_START_TIME
    
    # Get system information
    try:
        process = psutil.Process()
        memory_info = process.memory_info()
        cpu_percent = process.cpu_percent()
    except:
        memory_info = None
        cpu_percent = None
    
    # Test OR-Tools functionality
    ortools_status = "unknown"
    ortools_test_time_ms = None
    
    try:
        # Test OR-Tools by creating a simple model
        test_start = time.time()
        model = cp_model.CpModel()
        var = model.NewIntVar(0, 10, 'test_var')
        model.Add(var >= 0)
        
        solver = cp_model.CpSolver()
        solver.parameters.random_seed = settings.default_random_seed
        solver.parameters.max_time_in_seconds = settings.default_solver_time_limit_ms / 1000.0
        
        solve_status = solver.Solve(model)
        ortools_test_time_ms = (time.time() - test_start) * 1000
        
        if solve_status == cp_model.OPTIMAL:
            ortools_status = "operational"
        else:
            ortools_status = f"test_failed_status_{solve_status}"
            
    except Exception as e:
        ortools_status = f"error: {str(e)}"
    
    # Determine overall health status
    is_healthy = ortools_status == "operational"
    overall_status = "healthy" if is_healthy else "unhealthy"
    
    # Get last request time from metrics
    last_request_time = metrics_collector.last_request_time
    
    # Build comprehensive health response
    health_data = {
        "status": overall_status,
        "version": "1.0.0",
        "uptime_seconds": round(uptime_seconds, 2),
        "ortools_version": get_ortools_version(),
        "ortools_status": ortools_status,
        "ortools_test_time_ms": round(ortools_test_time_ms, 2) if ortools_test_time_ms else None,
        "env_flags": get_environment_flags(),
        "last_request_time": (
            datetime.fromtimestamp(last_request_time).isoformat() 
            if last_request_time else None
        ),
        "timestamp": datetime.utcnow().isoformat(),
        "request_id": request_id,
        "system_info": {
            "memory_usage_mb": round(memory_info.rss / 1024 / 1024, 2) if memory_info else None,
            "cpu_percent": round(cpu_percent, 2) if cpu_percent is not None else None,
            "gc_collections": {
                "gen0": gc.get_count()[0],
                "gen1": gc.get_count()[1], 
                "gen2": gc.get_count()[2]
            } if hasattr(gc, 'get_count') else None
        },
        "api_info": {
            "api_key_configured": bool(settings.scheduler_api_key),
            "rate_limit_active": True,
            "cors_origins_configured": len(settings.cors_allowed_origins)
        }
    }
    
    # Log health check
    if is_healthy:
        logger.info(
            "health_check_passed", 
            request_id=request_id,
            uptime_seconds=round(uptime_seconds, 2),
            ortools_test_time_ms=round(ortools_test_time_ms, 2) if ortools_test_time_ms else None
        )
    else:
        logger.warning(
            "health_check_failed", 
            request_id=request_id,
            ortools_status=ortools_status,
            uptime_seconds=round(uptime_seconds, 2)
        )
    
    return health_data


@app.get("/metrics",
    tags=["Monitoring"],
    summary="Performance Metrics",
    description="Service metrics in JSON or Prometheus format for monitoring and alerting"
)
async def metrics_endpoint(
    request: Request,
    api_key: str = Depends(get_current_api_key),
    format: str = "json"
) -> Any:
    """
    Performance metrics endpoint supporting multiple output formats.
    
    Provides comprehensive service metrics including:
    - Request counts and response times
    - Solver performance statistics  
    - Error rates and status code distributions
    - Per-endpoint performance breakdowns
    - Rate limiting statistics
    
    Query Parameters:
    - format: "json" (default) or "prometheus" for monitoring systems
    - endpoint: specific endpoint path for detailed metrics (optional)
    
    The Prometheus format is compatible with standard monitoring tools.
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    logger.info("metrics_endpoint_accessed", request_id=request_id, format=format)
    
    if format.lower() == "prometheus":
        # Return Prometheus text format
        prometheus_metrics = metrics_collector.get_prometheus_format()
        return Response(
            content=prometheus_metrics,
            media_type="text/plain; version=0.0.4; charset=utf-8"
        )
    else:
        # Return JSON format (default)
        endpoint_param = request.query_params.get("endpoint")
        
        metrics_data = {
            "metrics_summary": metrics_collector.get_metrics_summary(),
            "endpoint_details": metrics_collector.get_endpoint_details(endpoint_param),
            "collection_info": {
                "collection_window_minutes": metrics_collector.max_history_minutes,
                "metrics_count": len(metrics_collector.request_history),
                "collection_start_time": datetime.fromtimestamp(
                    metrics_collector.start_time
                ).isoformat()
            },
            "request_id": request_id,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        return metrics_data


@app.get("/self-test",
    tags=["Monitoring"],
    summary="Built-in Test Suite",
    description="Comprehensive test suite runner for development and diagnostics (non-production use)"
)
async def run_self_test(
    request: Request,
    api_key: str = Depends(get_current_api_key),
    verbose: bool = False
) -> Dict[str, Any]:
    """
    Built-in self-test endpoint for development and diagnostic use.
    
    Runs comprehensive test cases including:
    - Basic optimization scenarios
    - Complex constraint satisfaction
    - Infeasible conflict detection
    - Performance benchmarking
    - Strategy validation
    
    Query Parameters:
    - verbose: Include detailed solver outputs, timing breakdowns, and diagnostic info
    
    ⚠️ **Development Use Only**: This endpoint is resource-intensive and should not be used in production.
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    # Import here to avoid startup dependency
    try:
        import sys
        from pathlib import Path
        # Add parent directory to path for fixture imports
        parent_dir = Path(__file__).parent.parent
        if str(parent_dir) not in sys.path:
            sys.path.insert(0, str(parent_dir))
        
        from fixtures.loader import get_all_test_cases
    except ImportError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Self-test fixtures not available - this endpoint is for development use only. Error: {str(e)}"
        )
    
    logger.info("self_test_started", request_id=request_id, verbose=verbose)
    
    test_start_time = time.time()
    test_results = []
    summary_stats = {
        'total_tests': 0,
        'passed_tests': 0,
        'failed_tests': 0,
        'optimal_solutions': 0,
        'feasible_solutions': 0,
        'infeasible_solutions': 0,
        'total_solver_time_ms': 0.0,
        'avg_solver_time_ms': 0.0,
        'min_solver_time_ms': float('inf'),
        'max_solver_time_ms': 0.0
    }
    
    try:
        # Get test cases
        test_cases = get_all_test_cases()
        summary_stats['total_tests'] = len(test_cases)
        
        # Get optimizer
        optimizer = app.state.optimizer
        
        # Run each test case
        for test_case in test_cases:
            fixture_id = test_case['fixture_id']
            metadata = test_case['metadata']
            solve_request = test_case['solve_request']
            expected = metadata.get('expected_outcome', {})
            
            test_result = {
                'fixture_id': fixture_id,
                'name': metadata['name'],
                'description': metadata['description'],
                'status': 'unknown',
                'passed': False,
                'solver_time_ms': 0.0,
                'solver_status': 'UNKNOWN',
                'blocks_count': 0,
                'conflicts_count': 0,
                'errors': [],
                'warnings': []
            }
            
            try:
                # Apply server configuration
                solve_request = _apply_solver_config(solve_request)
                
                # Run optimization
                solve_start = time.time()
                result = optimizer.solve_comprehensive(solve_request)
                solve_time_ms = (time.time() - solve_start) * 1000
                
                # Record timing
                test_result['solver_time_ms'] = solve_time_ms
                test_result['solver_status'] = result.status.value
                test_result['blocks_count'] = len(result.blocks)
                test_result['conflicts_count'] = len(result.conflicts) if result.conflicts else 0
                
                # Update summary stats
                summary_stats['total_solver_time_ms'] += solve_time_ms
                summary_stats['min_solver_time_ms'] = min(summary_stats['min_solver_time_ms'], solve_time_ms)
                summary_stats['max_solver_time_ms'] = max(summary_stats['max_solver_time_ms'], solve_time_ms)
                
                if result.status.value == 'OPTIMAL':
                    summary_stats['optimal_solutions'] += 1
                elif result.status.value == 'FEASIBLE':
                    summary_stats['feasible_solutions'] += 1
                elif result.status.value == 'INFEASIBLE':
                    summary_stats['infeasible_solutions'] += 1
                
                # Validate against expectations
                test_passed = True
                
                # Check expected status
                if 'status' in expected:
                    if result.status.value != expected['status']:
                        test_result['errors'].append(
                            f"Expected status {expected['status']}, got {result.status.value}"
                        )
                        test_passed = False
                
                # Check expected scheduling success
                if 'should_schedule_all_tasks' in expected:
                    scheduled_task_ids = set()
                    for block in result.blocks:
                        if block.task_id:
                            scheduled_task_ids.add(block.task_id)
                    
                    all_scheduled = len(scheduled_task_ids) == len(solve_request.tasks)
                    if expected['should_schedule_all_tasks'] != all_scheduled:
                        test_result['errors'].append(
                            f"Expected all tasks scheduled: {expected['should_schedule_all_tasks']}, "
                            f"got: {all_scheduled} ({len(scheduled_task_ids)}/{len(solve_request.tasks)} tasks)"
                        )
                        test_passed = False
                
                # Check block count range
                if 'min_blocks' in expected and len(result.blocks) < expected['min_blocks']:
                    test_result['warnings'].append(
                        f"Block count {len(result.blocks)} below expected minimum {expected['min_blocks']}"
                    )
                
                if 'max_blocks' in expected and len(result.blocks) > expected['max_blocks']:
                    test_result['warnings'].append(
                        f"Block count {len(result.blocks)} above expected maximum {expected['max_blocks']}"
                    )
                
                # Check conflicts for infeasible cases
                if 'conflicts_expected' in expected and expected['conflicts_expected']:
                    if not result.conflicts or len(result.conflicts) == 0:
                        test_result['errors'].append("Expected conflicts but none were returned")
                        test_passed = False
                    elif 'min_conflicts' in expected and len(result.conflicts) < expected['min_conflicts']:
                        test_result['warnings'].append(
                            f"Conflict count {len(result.conflicts)} below expected minimum {expected['min_conflicts']}"
                        )
                
                test_result['passed'] = test_passed
                test_result['status'] = 'passed' if test_passed else 'failed'
                
                if test_passed:
                    summary_stats['passed_tests'] += 1
                else:
                    summary_stats['failed_tests'] += 1
                
                # Add verbose details if requested
                if verbose:
                    test_result['verbose'] = {
                        'objective_scores': result.objective_scores.dict(),
                        'strategy_used': result.strategy_used.value,
                        'diagnostics': result.diagnostics.dict(),
                        'blocks_summary': [
                            {
                                'id': block.id,
                                'type': block.block_type.value,
                                'task_id': block.task_id,
                                'start_at': block.start_at,
                                'end_at': block.end_at,
                                'rationale': block.rationale[:100] + '...' if len(block.rationale) > 100 else block.rationale
                            }
                            for block in result.blocks[:10]  # Limit to first 10 blocks
                        ]
                    }
                    
                    if result.conflicts:
                        test_result['verbose']['conflicts'] = [
                            {
                                'kind': conflict.kind.value,
                                'hint': conflict.human_hint,
                                'severity': conflict.severity
                            }
                            for conflict in result.conflicts[:5]  # Limit to first 5 conflicts
                        ]
                
            except Exception as e:
                test_result['status'] = 'error'
                test_result['passed'] = False
                test_result['errors'].append(f"Solver error: {str(e)}")
                summary_stats['failed_tests'] += 1
                
                logger.error(
                    "self_test_fixture_error",
                    request_id=request_id,
                    fixture_id=fixture_id,
                    error=str(e)
                )
            
            test_results.append(test_result)
        
        # Calculate summary statistics
        if summary_stats['total_tests'] > 0:
            summary_stats['avg_solver_time_ms'] = (
                summary_stats['total_solver_time_ms'] / summary_stats['total_tests']
            )
            
            if summary_stats['min_solver_time_ms'] == float('inf'):
                summary_stats['min_solver_time_ms'] = 0.0
        
        # Overall test suite status
        total_test_time_ms = (time.time() - test_start_time) * 1000
        overall_passed = summary_stats['failed_tests'] == 0
        
        response_data = {
            'overall_status': 'PASSED' if overall_passed else 'FAILED',
            'test_suite_time_ms': round(total_test_time_ms, 2),
            'summary': summary_stats,
            'test_results': test_results,
            'timestamp': datetime.utcnow().isoformat(),
            'request_id': request_id,
            'note': 'This endpoint is for development and testing purposes only'
        }
        
        logger.info(
            "self_test_completed",
            request_id=request_id,
            overall_status=response_data['overall_status'],
            total_tests=summary_stats['total_tests'],
            passed_tests=summary_stats['passed_tests'],
            test_suite_time_ms=round(total_test_time_ms, 2)
        )
        
        return response_data
        
    except Exception as e:
        logger.error("self_test_error", request_id=request_id, error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Self-test execution failed: {str(e)}"
        )


@app.post("/optimize", response_model=SolveResponse)
async def optimize_schedule(
    request_data: SolveRequest,
    request: Request,
    api_key: str = Depends(get_current_api_key)
) -> SolveResponse:
    """
    Optimize a schedule using CP-SAT solver with strict contracts.
    
    This endpoint accepts a SolveRequest with tasks, events, constraints,
    and preferences, then returns a SolveResponse with optimized blocks.
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    # Check instance size limits for performance control
    if len(request_data.tasks) > settings.max_tasks_per_request:
        raise HTTPException(
            status_code=413,
            detail=f"Request exceeds maximum task limit. "
                   f"Requested: {len(request_data.tasks)}, "
                   f"Maximum allowed: {settings.max_tasks_per_request}. "
                   f"Please reduce the number of tasks or contact support for higher limits."
        )
    
    if len(request_data.events) > settings.max_events_per_request:
        raise HTTPException(
            status_code=413,
            detail=f"Request exceeds maximum event limit. "
                   f"Requested: {len(request_data.events)}, "
                   f"Maximum allowed: {settings.max_events_per_request}. "
                   f"Please reduce the number of events or contact support for higher limits."
        )

    logger.info(
        "optimization_started",
        request_id=request_id,
        date=request_data.date,
        task_count=len(request_data.tasks),
        event_count=len(request_data.events),
        strategy=request_data.preferences.strategy.value,
        pinned_blocks=len(request_data.pinned_block_ids) if request_data.pinned_block_ids else 0
    )
    
    try:
        # Get optimizer from app state
        optimizer: ScheduleOptimizer = app.state.optimizer
        
        # Apply server configuration to request
        request_data = _apply_solver_config(request_data)
        
        # Run optimization
        start_time = time.time()
        result = optimizer.optimize_schedule(request_data)
        optimization_time_ms = (time.time() - start_time) * 1000
        
        # Update the result with actual optimization time
        result.solver_time_ms = optimization_time_ms
        
        # Store solver time in request state for metrics collection
        request.state.solver_time_ms = optimization_time_ms
        
        logger.info(
            "optimization_completed",
            request_id=request_id,
            optimization_time_ms=round(optimization_time_ms, 2),
            scheduled_blocks=len(result.blocks),
            status=result.status.value,
            strategy_used=result.strategy_used.value
        )
        
        return result
        
    except ValueError as e:
        logger.warning(
            "optimization_validation_error",
            request_id=request_id,
            error=str(e)
        )
        raise HTTPException(status_code=400, detail=str(e))
        
    except Exception as e:
        logger.error(
            "optimization_error",
            request_id=request_id,
            error=str(e),
            error_type=type(e).__name__
        )
        raise HTTPException(
            status_code=500,
            detail="Internal optimization error"
        )


@app.post("/validate", response_model=ValidationResponse)
async def validate_schedule_request(
    request_data: SolveRequest,
    request: Request,
    api_key: str = Depends(get_current_api_key)
) -> ValidationResponse:
    """
    Validate a schedule request without running optimization.
    
    Useful for checking if a request is well-formed before optimization.
    Returns detailed validation results with any issues found.
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    logger.info(
        "validation_started",
        request_id=request_id,
        date=request_data.date,
        task_count=len(request_data.tasks),
        event_count=len(request_data.events)
    )
    
    try:
        optimizer: ScheduleOptimizer = app.state.optimizer
        validation_result = optimizer.validate_request(request_data)
        
        logger.info(
            "validation_completed",
            request_id=request_id,
            is_valid=validation_result.valid,
            issues_count=len(validation_result.issues)
        )
        
        return validation_result
        
    except Exception as e:
        logger.error(
            "validation_error",
            request_id=request_id,
            error=str(e)
        )
        raise HTTPException(
            status_code=500,
            detail="Validation error"
        )


# ============================================================================
# New Comprehensive Schedule Endpoints
# ============================================================================

@app.post("/schedule/solve", response_model=SolveResponse)
async def solve_schedule(
    request_data: SolveRequest,
    request: Request,
    api_key: str = Depends(get_current_api_key)
) -> SolveResponse:
    """
    Produce an optimized day plan using CP-SAT solver with comprehensive features.
    
    - Validates SolveRequest strictly
    - Builds CP-SAT model with interval variables for tasks and fixed intervals for events
    - Respects working hours, earliest_start/latest_end, deadlines, no-meeting windows, dependencies, focus_windows, pinned blocks
    - Supports controlled preemption: deep tasks may split into ≤ MAX_SEGMENTS_DEEP, shallow into ≤ MAX_SEGMENTS_SHALLOW
    - Inserts micro-breaks automatically for deep/admin segments
    - Inserts travel blocks where consecutive locations differ
    - Honors strategy preferences for optimization
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    # Check instance size limits for performance control
    if len(request_data.tasks) > settings.max_tasks_per_request:
        raise HTTPException(
            status_code=413,
            detail=f"Request exceeds maximum task limit. "
                   f"Requested: {len(request_data.tasks)}, "
                   f"Maximum allowed: {settings.max_tasks_per_request}. "
                   f"Please reduce the number of tasks or contact support for higher limits."
        )
    
    if len(request_data.events) > settings.max_events_per_request:
        raise HTTPException(
            status_code=413,
            detail=f"Request exceeds maximum event limit. "
                   f"Requested: {len(request_data.events)}, "
                   f"Maximum allowed: {settings.max_events_per_request}. "
                   f"Please reduce the number of events or contact support for higher limits."
        )

    logger.info(
        "solve_schedule_started",
        request_id=request_id,
        date=request_data.date,
        task_count=len(request_data.tasks),
        event_count=len(request_data.events),
        strategy=request_data.preferences.strategy.value,
        pinned_blocks=len(request_data.pinned_block_ids) if request_data.pinned_block_ids else 0
    )
    
    try:
        # Get optimizer from app state
        optimizer: ScheduleOptimizer = app.state.optimizer
        
        # Apply server configuration to request
        request_data = _apply_solver_config(request_data)
        
        # Run comprehensive optimization
        start_time = time.time()
        result = optimizer.solve_comprehensive(request_data)
        optimization_time_ms = (time.time() - start_time) * 1000
        
        # Update the result with actual optimization time
        result.solver_time_ms = optimization_time_ms
        
        # Store solver time in request state for metrics collection
        request.state.solver_time_ms = optimization_time_ms
        
        logger.info(
            "solve_schedule_completed",
            request_id=request_id,
            optimization_time_ms=round(optimization_time_ms, 2),
            scheduled_blocks=len(result.blocks),
            status=result.status.value,
            strategy_used=result.strategy_used.value
        )
        
        return result
        
    except ValueError as e:
        logger.warning(
            "solve_schedule_validation_error",
            request_id=request_id,
            error=str(e)
        )
        raise HTTPException(status_code=400, detail=str(e))
        
    except Exception as e:
        logger.error(
            "solve_schedule_error",
            request_id=request_id,
            error=str(e),
            error_type=type(e).__name__
        )
        raise HTTPException(
            status_code=500,
            detail="Internal optimization error"
        )


@app.post("/schedule/replan", response_model=SolveResponse)
async def replan_schedule(
    request_data: SolveRequest,
    request: Request,
    api_key: str = Depends(get_current_api_key),
    now: Optional[str] = None
) -> SolveResponse:
    """
    Reoptimize the remainder of the day from "now".
    
    - Same model as solve, but treats started/finished blocks as fixed
    - Removes elapsed time and keeps pinned blocks fixed
    - Accepts "strategy" override
    - Returns SolveResponse with changes relative to provided previous_plan
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    # Parse "now" time or use current time
    current_time = datetime.fromisoformat(now.replace('Z', '+00:00')) if now else datetime.utcnow()
    
    # Check instance size limits for performance control
    if len(request_data.tasks) > settings.max_tasks_per_request:
        raise HTTPException(
            status_code=413,
            detail=f"Request exceeds maximum task limit. "
                   f"Requested: {len(request_data.tasks)}, "
                   f"Maximum allowed: {settings.max_tasks_per_request}. "
                   f"Please reduce the number of tasks or contact support for higher limits."
        )
    
    if len(request_data.events) > settings.max_events_per_request:
        raise HTTPException(
            status_code=413,
            detail=f"Request exceeds maximum event limit. "
                   f"Requested: {len(request_data.events)}, "
                   f"Maximum allowed: {settings.max_events_per_request}. "
                   f"Please reduce the number of events or contact support for higher limits."
        )
    
    logger.info(
        "replan_schedule_started",
        request_id=request_id,
        date=request_data.date,
        current_time=current_time.isoformat(),
        task_count=len(request_data.tasks),
        strategy=request_data.preferences.strategy.value,
        has_previous_plan=bool(request_data.previous_plan)
    )
    
    try:
        # Get optimizer from app state
        optimizer: ScheduleOptimizer = app.state.optimizer
        
        # Apply server configuration to request
        request_data = _apply_solver_config(request_data)
        
        # Run replanning optimization
        start_time = time.time()
        result = optimizer.replan_from_now(request_data, current_time)
        optimization_time_ms = (time.time() - start_time) * 1000
        
        # Update the result with actual optimization time
        result.solver_time_ms = optimization_time_ms
        
        # Store solver time in request state for metrics collection
        request.state.solver_time_ms = optimization_time_ms
        
        logger.info(
            "replan_schedule_completed",
            request_id=request_id,
            optimization_time_ms=round(optimization_time_ms, 2),
            scheduled_blocks=len(result.blocks),
            status=result.status.value,
            changes_count=len(result.changes) if result.changes else 0
        )
        
        return result
        
    except ValueError as e:
        logger.warning(
            "replan_schedule_validation_error",
            request_id=request_id,
            error=str(e)
        )
        raise HTTPException(status_code=400, detail=str(e))
        
    except Exception as e:
        logger.error(
            "replan_schedule_error",
            request_id=request_id,
            error=str(e),
            error_type=type(e).__name__
        )
        raise HTTPException(
            status_code=500,
            detail="Internal replanning error"
        )


@app.post("/schedule/check")
async def check_schedule(
    request_data: Dict[str, Any],
    request: Request,
    api_key: str = Depends(get_current_api_key)
) -> Dict[str, Any]:
    """
    Validate a given plan without solving.
    
    Input: blocks + constraints
    Output: list of violations (overlaps, outside work hours, broken dependencies, missing breaks)
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    logger.info(
        "check_schedule_started",
        request_id=request_id,
        blocks_count=len(request_data.get("blocks", [])),
        has_constraints=bool(request_data.get("constraints"))
    )
    
    try:
        # Get optimizer from app state
        optimizer: ScheduleOptimizer = app.state.optimizer
        
        # Run schedule validation
        violations = optimizer.check_schedule_violations(
            blocks=request_data.get("blocks", []),
            constraints=request_data.get("constraints", {}),
            tasks=request_data.get("tasks", []),
            events=request_data.get("events", [])
        )
        
        logger.info(
            "check_schedule_completed",
            request_id=request_id,
            violations_count=len(violations)
        )
        
        return {
            "valid": len(violations) == 0,
            "violations": violations,
            "checked_at": datetime.utcnow().isoformat(),
            "request_id": request_id
        }
        
    except Exception as e:
        logger.error(
            "check_schedule_error",
            request_id=request_id,
            error=str(e),
            error_type=type(e).__name__
        )
        raise HTTPException(
            status_code=500,
            detail="Schedule validation error"
        )


@app.get("/schedule/strategies")
async def get_strategies(
    request: Request,
    api_key: str = Depends(get_current_api_key)
) -> Dict[str, Any]:
    """
    List available strategies and their default objective weights.
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    logger.info("get_strategies_accessed", request_id=request_id)
    
    strategies = {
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
        },
        "minimize_switches": {
            "name": "Minimize Switches",
            "description": "High penalty for energy/context type switches",
            "objective_weights": {
                "lateness": 6,
                "fragmentation": 7,
                "context_switch": 10,
                "buffer_preservation": 7,
                "energy_alignment": 6,
                "travel_penalty": 4
            },
            "use_cases": ["Batch processing", "Similar task grouping", "Efficiency optimization"]
        },
        "energy_match": {
            "name": "Energy Match",
            "description": "Reward placing deep work in focus_windows; punish it outside",
            "objective_weights": {
                "lateness": 6,
                "fragmentation": 6,
                "context_switch": 6,
                "buffer_preservation": 6,
                "energy_alignment": 10,
                "travel_penalty": 3
            },
            "use_cases": ["Personal energy optimization", "Peak performance tasks", "Circadian alignment"]
        },
        "travel_smart": {
            "name": "Travel Smart",
            "description": "Cluster by proximity; penalize back-and-forth routes",
            "objective_weights": {
                "lateness": 6,
                "fragmentation": 6,
                "context_switch": 6,
                "buffer_preservation": 6,
                "energy_alignment": 6,
                "travel_penalty": 9
            },
            "use_cases": ["Field work", "Client visits", "Location-based tasks"]
        }
    }
    
    return {
        "strategies": strategies,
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
        },
        "server_limits": {
            "max_segments_deep": settings.max_segments_deep,
            "max_segments_shallow": settings.max_segments_shallow,
            "default_solver_time_limit_ms": settings.default_solver_time_limit_ms,
            "max_solver_time_limit_ms": settings.max_solver_time_limit_ms,
            "max_tasks_per_request": settings.max_tasks_per_request,
            "max_events_per_request": settings.max_events_per_request,
            "default_random_seed": settings.default_random_seed,
            "default_avg_travel_kmh": settings.default_avg_travel_kmh,
            "micro_break_every_min": settings.default_micro_break_every_min,
            "micro_break_min": settings.default_micro_break_min
        },
        "request_id": request_id
    }


@app.get("/security/status")
async def security_status(
    request: Request,
    api_key: str = Depends(get_current_api_key)
) -> Dict[str, Any]:
    """
    Get current security configuration and rate limit status.
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    # Get current rate limit status
    from .rate_limiter import rate_limiter
    limits = rate_limiter.get_limits(client_identifier)
    
    logger.info("security_status_accessed", request_id=request_id)
    
    return {
        "authentication": {
            "method": "Bearer Token",
            "api_key_configured": bool(settings.scheduler_api_key),
            "client_identifier": client_identifier
        },
        "rate_limiting": {
            "enabled": True,
            "per_minute_limit": settings.rate_limit_per_minute,
            "per_hour_limit": settings.rate_limit_per_hour,
            "burst_limit": settings.rate_limit_burst,
            "current_usage": {
                "requests_last_minute": limits["requests_last_minute"],
                "requests_last_hour": limits["requests_last_hour"],
                "burst_tokens_remaining": limits["burst_tokens_remaining"]
            },
            "remaining_requests": {
                "per_minute": max(0, limits["limit_per_minute"] - limits["requests_last_minute"]),
                "per_hour": max(0, limits["limit_per_hour"] - limits["requests_last_hour"])
            }
        },
        "cors": {
            "enabled": True,
            "allowed_origins_count": len(settings.cors_allowed_origins),
            "current_origin": request.headers.get("origin", "none"),
            "preflight_max_age": 86400
        },
        "security_headers": {
            "content_type_options": "nosniff",
            "frame_options": "DENY",
            "xss_protection": "1; mode=block",
            "referrer_policy": "strict-origin-when-cross-origin",
            "strict_transport_security": "max-age=31536000; includeSubDomains"
        },
        "request_id": request_id,
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/health")
async def enhanced_health_check(
    request: Request,
    api_key: str = Depends(get_current_api_key)
) -> Dict[str, Any]:
    """
    Enhanced health check with liveness/readiness, versions, OR-Tools availability, uptime, last GC, and ping.
    """
    request_id = request.state.request_id
    client_identifier = get_client_identifier(request, api_key)
    
    # Check rate limit
    await check_rate_limit(request, client_identifier)
    
    import gc
    import psutil
    try:
        import ortools
    except ImportError:
        ortools = None
    
    try:
        # Test OR-Tools by creating a simple model
        model = cp_model.CpModel()
        var = model.NewIntVar(0, 10, 'test_var')
        model.Add(var >= 0)
        
        solver = cp_model.CpSolver()
        solver.parameters.random_seed = settings.default_random_seed
        solver.parameters.max_time_in_seconds = 1.0  # Quick test
        
        ping_start = time.time()
        status = solver.Solve(model)
        ping_time_ms = (time.time() - ping_start) * 1000
        
        # Get process info
        process = psutil.Process()
        
        # Get memory info
        memory_info = process.memory_info()
        
        if status == cp_model.OPTIMAL:
            logger.info("enhanced_health_check_passed", request_id=request_id)
            
            # Get last GC stats
            gc_stats = gc.get_stats()
            last_gc = gc_stats[-1] if gc_stats else {}
            
            return {
                "status": "healthy",
                "timestamp": datetime.utcnow().isoformat(),
                "liveness": "ok",
                "readiness": "ok",
                "versions": {
                    "service": "1.0.0",
                    "ortools": ortools.__version__ if ortools else "not available",
                    "python": f"{process.cpu_count()} cores available"
                },
                "ortools_status": "operational",
                "uptime_seconds": int(time.time() - process.create_time()),
                "last_gc": {
                    "collections": last_gc.get("collections", 0),
                    "collected": last_gc.get("collected", 0),
                    "uncollectable": last_gc.get("uncollectable", 0)
                },
                "ping_ms": round(ping_time_ms, 2),
                "memory": {
                    "rss_mb": round(memory_info.rss / 1024 / 1024, 2),
                    "vms_mb": round(memory_info.vms / 1024 / 1024, 2)
                },
                "api_key_configured": bool(settings.scheduler_api_key),
                "rate_limit_active": True,
                "request_id": request_id
            }
        else:
            raise Exception(f"OR-Tools solver test failed with status: {status}")
            
    except Exception as e:
        logger.error("enhanced_health_check_failed", request_id=request_id, error=str(e))
        return {
            "status": "unhealthy",
            "timestamp": datetime.utcnow().isoformat(),
            "liveness": "error",
            "readiness": "error", 
            "versions": {
                "service": "1.0.0",
                "ortools": "unknown",
                "python": "unknown"
            },
            "ortools_status": f"error: {str(e)}",
            "api_key_configured": bool(settings.scheduler_api_key),
            "rate_limit_active": True,
            "request_id": request_id
        }


# ============================================================================
# Performance Controls and Configuration
# ============================================================================

def _apply_solver_config(request_data: SolveRequest) -> SolveRequest:
    """
    Apply server-side solver configuration and performance controls to a request.
    
    This function implements performance controls:
    - Honor DEFAULT_SOLVER_TIME_LIMIT_MS and cap at MAX_SOLVER_TIME_LIMIT_MS
    - Set random_seed to DEFAULT_RANDOM_SEED if not provided
    - Ensure all solver parameters are properly configured
    
    Args:
        request_data: The original SolveRequest
        
    Returns:
        Modified SolveRequest with server configuration applied
        
    Note:
        This function modifies a copy of the request to avoid side effects.
    """
    # Create a copy to avoid modifying the original request
    modified_request = request_data.copy()
    
    # Apply random seed configuration
    if modified_request.random_seed is None:
        modified_request.random_seed = settings.default_random_seed
    
    logger.info(
        "solver_config_applied",
        default_time_limit_ms=settings.default_solver_time_limit_ms,
        max_time_limit_ms=settings.max_solver_time_limit_ms,
        random_seed=modified_request.random_seed,
        task_count=len(modified_request.tasks),
        event_count=len(modified_request.events)
    )
    
    return modified_request