#!/usr/bin/env python3
"""
Documentation generator for Day Foundry Scheduler Service.
Provides human-readable documentation that stays synced with OpenAPI spec.
"""

from typing import Dict, Any, List
from datetime import datetime
from .models import (
    StrategyType, 
    BlockType, 
    EnergyLevel, 
    SolverStatus, 
    ConflictKind,
    ViolationType
)
from .config import settings


class DocumentationGenerator:
    """Generates comprehensive documentation for the scheduler service."""
    
    @staticmethod
    def get_service_overview() -> Dict[str, Any]:
        """Get high-level service overview."""
        return {
            "name": "Day Foundry Scheduler",
            "version": "1.0.0",
            "description": "Stateless schedule optimization service using Google OR-Tools CP-SAT with strict contracts",
            "purpose": "Optimizes daily schedules by intelligently placing tasks around fixed events while respecting constraints and preferences",
            "key_features": [
                "Constraint-based schedule optimization using CP-SAT solver",
                "Multiple optimization strategies (focus protection, deadline-driven, etc.)",
                "Conflict detection and resolution with human-readable hints",
                "Real-time metrics and performance monitoring",
                "Comprehensive error handling and validation",
                "Bearer token authentication with rate limiting",
                "CORS support with origin allowlisting"
            ],
            "technology_stack": {
                "solver": "Google OR-Tools CP-SAT",
                "framework": "FastAPI with Pydantic",
                "validation": "Strict request/response contracts",
                "logging": "Structured logging with request tracking"
            }
        }
    
    @staticmethod
    def get_authentication_model() -> Dict[str, Any]:
        """Get authentication and security documentation."""
        return {
            "authentication": {
                "type": "Bearer Token",
                "header": "Authorization: Bearer <API_KEY>",
                "description": "All endpoints require a valid API key in the Authorization header",
                "security_features": [
                    "API key validation on every request",
                    "Client identification and tracking",
                    "Request ID generation for tracing",
                    "Comprehensive security headers",
                    "CORS origin validation"
                ]
            },
            "rate_limiting": {
                "type": "Token bucket with burst capacity",
                "limits": {
                    "requests_per_minute": settings.rate_limit_per_minute,
                    "burst_capacity": settings.rate_limit_burst
                },
                "headers": {
                    "X-Rate-Limit-Remaining": "Remaining requests in current window",
                    "Retry-After": "Seconds to wait when rate limited"
                },
                "scope": "Per API key and IP address combination"
            },
            "cors_policy": {
                "description": "Strict allowlist-based CORS with preflight support",
                "allowed_methods": ["GET", "POST", "OPTIONS"],
                "allowed_headers": [
                    "Authorization", "Content-Type", "X-Request-ID", 
                    "Accept", "Origin", "User-Agent"
                ],
                "exposed_headers": [
                    "X-Request-ID", "Retry-After", "X-Rate-Limit-Remaining"
                ],
                "credentials": True,
                "max_age": 86400
            }
        }
    
    @staticmethod
    def get_endpoint_catalog() -> Dict[str, Any]:
        """Get comprehensive endpoint documentation."""
        return {
            "core_endpoints": {
                "/": {
                    "method": "GET",
                    "description": "Service information and endpoint directory",
                    "auth_required": True,
                    "response": "Service metadata and available endpoints"
                },
                "/health": {
                    "method": "GET", 
                    "description": "Comprehensive health check with system diagnostics",
                    "auth_required": True,
                    "response": "Health status, uptime, OR-Tools status, system metrics"
                },
                "/metrics": {
                    "method": "GET",
                    "description": "Performance metrics in JSON or Prometheus format",
                    "auth_required": True,
                    "query_params": {
                        "format": "json (default) or prometheus",
                        "endpoint": "specific endpoint for detailed metrics (optional)"
                    },
                    "response": "Request metrics, timing data, error rates"
                },
                "/self-test": {
                    "method": "GET",
                    "description": "Built-in test suite runner (development use)",
                    "auth_required": True,
                    "query_params": {
                        "verbose": "boolean for detailed output"
                    },
                    "response": "Test results, solver performance, fixture validation"
                }
            },
            "scheduling_endpoints": {
                "/schedule/solve": {
                    "method": "POST",
                    "description": "Primary schedule optimization endpoint",
                    "auth_required": True,
                    "request_body": "SolveRequest with tasks, events, constraints, preferences",
                    "response": "SolveResponse with optimized schedule or conflicts",
                    "features": [
                        "Multi-strategy optimization",
                        "Constraint satisfaction with CP-SAT",
                        "Conflict detection for infeasible requests",
                        "Explainable AI rationales for decisions"
                    ]
                },
                "/schedule/replan": {
                    "method": "POST",
                    "description": "Replan existing schedule with changes",
                    "auth_required": True,
                    "request_body": "SolveRequest with previous_plan and pinned_block_ids",
                    "response": "SolveResponse with change explanations",
                    "features": [
                        "Preserves pinned blocks",
                        "Generates human-readable change descriptions",
                        "Minimizes disruption to existing schedule"
                    ]
                },
                "/schedule/check": {
                    "method": "POST",
                    "description": "Validate schedule request without solving",
                    "auth_required": True,
                    "request_body": "SolveRequest for validation",
                    "response": "ValidationResponse with issues and estimated solve time",
                    "features": [
                        "Fast validation without optimization",
                        "Detailed error and warning reporting",
                        "Solve time estimation"
                    ]
                },
                "/schedule/strategies": {
                    "method": "GET",
                    "description": "Available optimization strategies and descriptions",
                    "auth_required": True,
                    "response": "Strategy definitions, weights, and use cases"
                }
            },
            "legacy_endpoints": {
                "/optimize": {
                    "method": "POST",
                    "description": "Legacy optimization endpoint (deprecated)",
                    "auth_required": True,
                    "status": "Maintained for backward compatibility",
                    "migration_note": "Use /schedule/solve for new implementations"
                }
            }
        }
    
    @staticmethod
    def get_request_response_shapes() -> Dict[str, Any]:
        """Get detailed request/response documentation."""
        return {
            "solve_request": {
                "description": "Primary optimization request format",
                "required_fields": {
                    "date": "Target date in YYYY-MM-DD format",
                    "tasks": "Array of tasks to schedule (min 1)"
                },
                "optional_fields": {
                    "events": "Fixed events and meetings",
                    "constraints": "Scheduling constraints (work hours, breaks, etc.)",
                    "preferences": "Optimization preferences and strategy",
                    "previous_plan": "Previous schedule for diff calculations",
                    "pinned_block_ids": "Block IDs to keep unchanged",
                    "random_seed": "Seed for reproducible solving"
                },
                "validation_rules": [
                    "Date must be in YYYY-MM-DD format",
                    "At least one task must be provided",
                    "Task IDs must be unique",
                    "Time estimates must be positive",
                    "ISO 8601 format for all timestamps"
                ]
            },
            "solve_response": {
                "description": "Optimization result with schedule or conflicts",
                "always_present": {
                    "status": "OPTIMAL, FEASIBLE, INFEASIBLE, or TIME_LIMIT",
                    "strategy_used": "Strategy that was applied",
                    "solver_time_ms": "Actual solving time",
                    "objective_scores": "Breakdown of optimization scores",
                    "blocks": "Scheduled time blocks (empty if infeasible)",
                    "diagnostics": "Solver statistics and model info"
                },
                "conditional_fields": {
                    "changes": "Present when previous_plan provided",
                    "conflicts": "Present when status is INFEASIBLE"
                },
                "block_structure": {
                    "id": "Unique block identifier",
                    "block_type": "DEEP_WORK, MEETING, ADMIN, BUFFER, etc.",
                    "task_id": "Associated task (if applicable)",
                    "start_at": "Start time in ISO 8601 format",
                    "end_at": "End time in ISO 8601 format",
                    "rationale": "Human-readable explanation",
                    "explain": "Detailed reasoning and costs"
                }
            },
            "error_responses": {
                "400": "Bad Request - validation errors, malformed input",
                "401": "Unauthorized - missing or invalid API key", 
                "403": "Forbidden - CORS origin not allowed",
                "422": "Unprocessable Entity - semantic validation errors",
                "429": "Too Many Requests - rate limit exceeded",
                "500": "Internal Server Error - solver or system failure"
            }
        }
    
    @staticmethod
    def get_strategy_definitions() -> Dict[str, Any]:
        """Get optimization strategy documentation."""
        strategies = {}
        
        for strategy in StrategyType:
            if strategy == StrategyType.PROTECT_FOCUS:
                strategies[strategy.value] = {
                    "name": "Protect Focus",
                    "description": "Prioritizes uninterrupted deep work blocks",
                    "best_for": "Knowledge work, programming, creative tasks",
                    "behavior": [
                        "Groups similar tasks together",
                        "Minimizes context switching",
                        "Preserves energy alignment",
                        "Protects focus windows from meetings"
                    ],
                    "trade_offs": "May defer some deadlines to preserve focus quality"
                }
            elif strategy == StrategyType.HIT_DEADLINES:
                strategies[strategy.value] = {
                    "name": "Hit Deadlines", 
                    "description": "Prioritizes deadline compliance above all else",
                    "best_for": "Time-critical projects, client deliverables",
                    "behavior": [
                        "Schedules urgent tasks first",
                        "May fragment tasks to meet deadlines",
                        "Accepts more context switching if needed",
                        "Optimizes for deadline success rate"
                    ],
                    "trade_offs": "May reduce focus quality and increase cognitive load"
                }
            elif strategy == StrategyType.MINIMIZE_SWITCHES:
                strategies[strategy.value] = {
                    "name": "Minimize Switches",
                    "description": "Reduces context switching between different task types",
                    "best_for": "Mixed workdays with varied task types",
                    "behavior": [
                        "Batches similar task types together",
                        "Minimizes transitions between focus areas", 
                        "Considers cognitive switching costs",
                        "Groups by energy level and task type"
                    ],
                    "trade_offs": "May not optimize for individual task priorities"
                }
            elif strategy == StrategyType.ENERGY_MATCH:
                strategies[strategy.value] = {
                    "name": "Energy Match",
                    "description": "Aligns task energy requirements with natural energy patterns",
                    "best_for": "Optimizing personal productivity cycles",
                    "behavior": [
                        "Schedules deep work during peak energy",
                        "Places admin tasks during low energy",
                        "Respects focus windows and energy constraints",
                        "Considers circadian rhythm alignment"
                    ],
                    "trade_offs": "May defer urgent tasks if energy doesn't align"
                }
            elif strategy == StrategyType.TRAVEL_SMART:
                strategies[strategy.value] = {
                    "name": "Travel Smart",
                    "description": "Optimizes for location-based tasks and travel efficiency",
                    "best_for": "Field work, client visits, errands",
                    "behavior": [
                        "Groups tasks by location proximity", 
                        "Minimizes total travel time",
                        "Considers traffic and transit time",
                        "Optimizes route efficiency"
                    ],
                    "trade_offs": "May not optimize for energy or focus quality"
                }
        
        return strategies
    
    @staticmethod
    def get_limits_and_timeouts() -> Dict[str, Any]:
        """Get service limits and timeout documentation."""
        return {
            "request_limits": {
                "max_tasks_per_request": settings.max_tasks_per_request,
                "max_events_per_request": settings.max_events_per_request,
                "max_request_size": "10MB",
                "description": "Prevents resource exhaustion and ensures reasonable response times"
            },
            "solver_timeouts": {
                "default_time_limit_ms": settings.default_solver_time_limit_ms,
                "description": "Maximum time solver will spend optimizing",
                "behavior": "Returns best solution found within time limit",
                "status_on_timeout": "TIME_LIMIT with partial solution"
            },
            "http_timeouts": {
                "request_timeout": "30 seconds",
                "keep_alive_timeout": "5 seconds",
                "description": "HTTP-level timeouts for service reliability"
            },
            "rate_limits": {
                "per_minute": settings.rate_limit_per_minute,
                "burst_capacity": settings.rate_limit_burst,
                "scope": "Per API key + IP combination",
                "reset_behavior": "Token bucket replenishment"
            },
            "memory_limits": {
                "model_complexity": "Automatically scaled based on problem size",
                "garbage_collection": "Aggressive cleanup after each request",
                "monitoring": "Memory usage tracked in /metrics endpoint"
            }
        }
    
    @staticmethod
    def get_example_requests() -> Dict[str, Any]:
        """Get redacted example requests for documentation."""
        return {
            "simple_solve": {
                "description": "Basic schedule optimization with minimal configuration",
                "request": {
                    "date": "2024-01-15",
                    "tasks": [
                        {
                            "id": "task-1",
                            "title": "Review quarterly report",
                            "est_range": {"most": 120},
                            "energy": "deep"
                        },
                        {
                            "id": "task-2", 
                            "title": "Team standup prep",
                            "est_range": {"most": 30},
                            "energy": "shallow"
                        }
                    ],
                    "events": [
                        {
                            "id": "meeting-1",
                            "title": "Team standup",
                            "start_at": "2024-01-15T09:00:00Z",
                            "end_at": "2024-01-15T09:30:00Z"
                        }
                    ]
                },
                "expected_response": "OPTIMAL status with 4-6 blocks including tasks, meetings, buffers, and breaks"
            },
            "complex_solve": {
                "description": "Advanced optimization with constraints and preferences",
                "request": {
                    "date": "2024-01-15",
                    "tasks": [
                        {
                            "id": "urgent-task",
                            "title": "Client deliverable",
                            "est_range": {"min": 90, "most": 120, "max": 150},
                            "energy": "deep",
                            "deadline": "2024-01-15T16:00:00Z"
                        }
                    ],
                    "constraints": {
                        "work_hours": {
                            "start_at": "2024-01-15T08:00:00Z",
                            "end_at": "2024-01-15T17:00:00Z"
                        },
                        "no_meeting_windows": [
                            {
                                "start_at": "2024-01-15T13:00:00Z",
                                "end_at": "2024-01-15T14:00:00Z"
                            }
                        ],
                        "focus_windows": [
                            {
                                "start_at": "2024-01-15T09:00:00Z", 
                                "end_at": "2024-01-15T11:00:00Z"
                            }
                        ]
                    },
                    "preferences": {
                        "strategy": "hit_deadlines",
                        "objective_weights": {
                            "lateness": 10,
                            "fragmentation": 6
                        }
                    }
                },
                "expected_response": "Schedule optimized for deadline compliance with focus window utilization"
            },
            "replan_request": {
                "description": "Replanning with pinned blocks and change tracking",
                "request": {
                    "date": "2024-01-15",
                    "tasks": [
                        {
                            "id": "new-urgent-task",
                            "title": "Emergency bug fix",
                            "est_range": {"most": 60},
                            "energy": "deep"
                        }
                    ],
                    "previous_plan": [
                        {
                            "id": "existing-block-1",
                            "block_type": "deep_work",
                            "task_id": "existing-task",
                            "start_at": "2024-01-15T10:00:00Z",
                            "end_at": "2024-01-15T12:00:00Z",
                            "pinned": False,
                            "rationale": "Focused work session"
                        }
                    ],
                    "pinned_block_ids": ["meeting-block-1"]
                },
                "expected_response": "Optimized schedule with change descriptions and preserved pinned blocks"
            },
            "infeasible_case": {
                "description": "Request that cannot be satisfied with conflict details",
                "request": {
                    "date": "2024-01-15",
                    "tasks": [
                        {
                            "id": "impossible-task",
                            "title": "8-hour task",
                            "est_range": {"most": 480},
                            "energy": "deep",
                            "deadline": "2024-01-15T12:00:00Z"
                        }
                    ],
                    "constraints": {
                        "work_hours": {
                            "start_at": "2024-01-15T09:00:00Z",
                            "end_at": "2024-01-15T17:00:00Z"
                        }
                    }
                },
                "expected_response": "INFEASIBLE status with conflict details and resolution hints"
            }
        }
    
    @staticmethod
    def get_error_handling_guide() -> Dict[str, Any]:
        """Get error handling and troubleshooting documentation."""
        return {
            "error_categories": {
                "validation_errors": {
                    "status_codes": [400, 422],
                    "common_causes": [
                        "Invalid date formats (must be YYYY-MM-DD)",
                        "Missing required fields (date, tasks)",
                        "Invalid time estimates (must be positive)",
                        "Malformed ISO 8601 timestamps",
                        "Task ID duplicates"
                    ],
                    "resolution": "Check request format against schema documentation"
                },
                "authentication_errors": {
                    "status_codes": [401, 403],
                    "common_causes": [
                        "Missing Authorization header",
                        "Invalid API key format",
                        "CORS origin not in allowlist"
                    ],
                    "resolution": "Verify API key and request origin configuration"
                },
                "rate_limit_errors": {
                    "status_codes": [429],
                    "common_causes": [
                        "Exceeded requests per minute limit",
                        "Burst capacity exhausted"
                    ],
                    "resolution": "Implement exponential backoff using Retry-After header"
                },
                "solver_errors": {
                    "status_codes": [500],
                    "common_causes": [
                        "OR-Tools solver failure",
                        "Memory exhaustion on large problems",
                        "Internal constraint processing errors"
                    ],
                    "resolution": "Reduce problem complexity or contact support"
                }
            },
            "troubleshooting_steps": [
                "1. Check /health endpoint for service status",
                "2. Validate request format using /schedule/check",
                "3. Review error messages for specific field issues", 
                "4. Verify authentication headers and API key",
                "5. Check rate limiting headers in responses",
                "6. Use /self-test to verify solver functionality",
                "7. Monitor /metrics for performance insights"
            ],
            "debugging_features": {
                "request_ids": "Every request gets unique X-Request-ID for tracing",
                "verbose_errors": "Detailed error messages with field-level validation",
                "solver_diagnostics": "Model statistics and performance data in responses",
                "metrics_endpoint": "Real-time performance and error rate monitoring"
            }
        }
    
    @staticmethod
    def get_complete_documentation() -> Dict[str, Any]:
        """Generate complete service documentation."""
        return {
            "service_overview": DocumentationGenerator.get_service_overview(),
            "authentication": DocumentationGenerator.get_authentication_model(),
            "endpoints": DocumentationGenerator.get_endpoint_catalog(),
            "request_response_formats": DocumentationGenerator.get_request_response_shapes(),
            "optimization_strategies": DocumentationGenerator.get_strategy_definitions(),
            "limits_and_timeouts": DocumentationGenerator.get_limits_and_timeouts(),
            "example_requests": DocumentationGenerator.get_example_requests(),
            "error_handling": DocumentationGenerator.get_error_handling_guide(),
            "generated_at": datetime.utcnow().isoformat(),
            "api_version": "1.0.0"
        }


def generate_html_documentation() -> str:
    """Generate HTML documentation page."""
    doc = DocumentationGenerator.get_complete_documentation()
    
    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Day Foundry Scheduler API Documentation</title>
    <style>
        body {{ 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            line-height: 1.6; 
            color: #333; 
            max-width: 1200px; 
            margin: 0 auto; 
            padding: 20px;
            background: #f8f9fa;
        }}
        .container {{ 
            background: white; 
            padding: 30px; 
            border-radius: 8px; 
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        h1 {{ color: #2563eb; border-bottom: 3px solid #2563eb; padding-bottom: 10px; }}
        h2 {{ color: #1e40af; margin-top: 30px; }}
        h3 {{ color: #1e3a8a; }}
        .endpoint {{ 
            background: #f1f5f9; 
            padding: 15px; 
            border-radius: 6px; 
            margin: 10px 0;
            border-left: 4px solid #2563eb;
        }}
        .method {{ 
            background: #10b981; 
            color: white; 
            padding: 3px 8px; 
            border-radius: 3px; 
            font-size: 12px;
            font-weight: bold;
        }}
        .method.post {{ background: #f59e0b; }}
        code {{ 
            background: #f3f4f6; 
            padding: 2px 6px; 
            border-radius: 3px; 
            font-family: 'Monaco', 'Consolas', monospace;
        }}
        pre {{ 
            background: #1f2937; 
            color: #f9fafb; 
            padding: 15px; 
            border-radius: 6px; 
            overflow-x: auto;
            font-size: 14px;
        }}
        .strategy {{ 
            background: #ecfdf5; 
            border: 1px solid #10b981; 
            padding: 15px; 
            border-radius: 6px; 
            margin: 10px 0;
        }}
        .warning {{ 
            background: #fef3c7; 
            border: 1px solid #f59e0b; 
            padding: 10px; 
            border-radius: 4px;
            margin: 10px 0;
        }}
        .info {{ 
            background: #dbeafe; 
            border: 1px solid #2563eb; 
            padding: 10px; 
            border-radius: 4px;
            margin: 10px 0;
        }}
        ul {{ margin: 10px 0; }}
        li {{ margin: 5px 0; }}
        .toc {{ 
            background: #f8fafc; 
            padding: 20px; 
            border-radius: 6px; 
            margin-bottom: 30px;
        }}
        .toc a {{ 
            color: #2563eb; 
            text-decoration: none; 
            display: block; 
            padding: 5px 0;
        }}
        .toc a:hover {{ text-decoration: underline; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>Day Foundry Scheduler API Documentation</h1>
        
        <div class="info">
            <strong>Service Version:</strong> {doc['service_overview']['version']}<br>
            <strong>Generated:</strong> {doc['generated_at']}<br>
            <strong>Base URL:</strong> <code>https://your-scheduler-service.com</code>
        </div>

        <div class="toc">
            <h3>Table of Contents</h3>
            <a href="#overview">Service Overview</a>
            <a href="#authentication">Authentication & Security</a>
            <a href="#endpoints">API Endpoints</a>
            <a href="#strategies">Optimization Strategies</a>
            <a href="#examples">Example Requests</a>
            <a href="#errors">Error Handling</a>
            <a href="#limits">Limits & Timeouts</a>
        </div>

        <h2 id="overview">Service Overview</h2>
        <p>{doc['service_overview']['description']}</p>
        <p><strong>Purpose:</strong> {doc['service_overview']['purpose']}</p>
        
        <h3>Key Features</h3>
        <ul>
            {''.join(f'<li>{feature}</li>' for feature in doc['service_overview']['key_features'])}
        </ul>

        <h2 id="authentication">Authentication & Security</h2>
        
        <div class="endpoint">
            <h3>Bearer Token Authentication</h3>
            <p>All API endpoints require authentication using a Bearer token in the Authorization header:</p>
            <pre>Authorization: Bearer YOUR_API_KEY</pre>
        </div>

        <h3>Rate Limiting</h3>
        <ul>
            <li><strong>Limit:</strong> {doc['authentication']['rate_limiting']['limits']['requests_per_minute']} requests per minute</li>
            <li><strong>Burst:</strong> {doc['authentication']['rate_limiting']['limits']['burst_capacity']} requests</li>
            <li><strong>Scope:</strong> {doc['authentication']['rate_limiting']['scope']}</li>
        </ul>

        <h3>CORS Policy</h3>
        <p>{doc['authentication']['cors_policy']['description']}</p>
        
        <h2 id="endpoints">API Endpoints</h2>
        
        <h3>Core Endpoints</h3>
    """
    
    # Add core endpoints
    for endpoint, details in doc['endpoints']['core_endpoints'].items():
        method_class = details['method'].lower()
        html += f"""
        <div class="endpoint">
            <span class="method {method_class}">{details['method']}</span>
            <strong>{endpoint}</strong>
            <p>{details['description']}</p>
            {'<p><strong>Query Parameters:</strong></p><ul>' + ''.join(f'<li><code>{k}</code>: {v}</li>' for k, v in details.get('query_params', {}).items()) + '</ul>' if details.get('query_params') else ''}
        </div>
        """
    
    # Add scheduling endpoints
    html += f"""
        <h3>Scheduling Endpoints</h3>
    """
    
    for endpoint, details in doc['endpoints']['scheduling_endpoints'].items():
        method_class = details['method'].lower()
        html += f"""
        <div class="endpoint">
            <span class="method {method_class}">{details['method']}</span>
            <strong>{endpoint}</strong>
            <p>{details['description']}</p>
            {'<p><strong>Features:</strong></p><ul>' + ''.join(f'<li>{feature}</li>' for feature in details.get('features', [])) + '</ul>' if details.get('features') else ''}
        </div>
        """
    
    # Add strategies section
    html += f"""
        <h2 id="strategies">Optimization Strategies</h2>
        <p>The scheduler supports multiple optimization strategies, each optimized for different use cases:</p>
    """
    
    for strategy_id, strategy in doc['optimization_strategies'].items():
        html += f"""
        <div class="strategy">
            <h3>{strategy['name']}</h3>
            <p><strong>Description:</strong> {strategy['description']}</p>
            <p><strong>Best for:</strong> {strategy['best_for']}</p>
            <p><strong>Behavior:</strong></p>
            <ul>
                {''.join(f'<li>{behavior}</li>' for behavior in strategy['behavior'])}
            </ul>
            <p><strong>Trade-offs:</strong> {strategy['trade_offs']}</p>
        </div>
        """
    
    # Add examples section
    html += f"""
        <h2 id="examples">Example Requests</h2>
        <div class="warning">
            <strong>Note:</strong> These examples show redacted requests for documentation purposes. 
            Replace placeholder values with actual data for your use case.
        </div>
    """
    
    for example_id, example in doc['example_requests'].items():
        html += f"""
        <h3>{example['description']}</h3>
        <pre>{str(example['request']).replace("'", '"')}</pre>
        <p><strong>Expected Response:</strong> {example['expected_response']}</p>
        """
    
    # Add error handling section
    html += f"""
        <h2 id="errors">Error Handling</h2>
        
        <h3>HTTP Status Codes</h3>
        <ul>
    """
    
    for code, description in doc['request_response_formats']['error_responses'].items():
        html += f'<li><strong>{code}:</strong> {description}</li>'
    
    html += f"""
        </ul>
        
        <h3>Troubleshooting Steps</h3>
        <ol>
            {''.join(f'<li>{step}</li>' for step in doc['error_handling']['troubleshooting_steps'])}
        </ol>
    """
    
    # Add limits section
    html += f"""
        <h2 id="limits">Limits & Timeouts</h2>
        
        <h3>Request Limits</h3>
        <ul>
            <li><strong>Max tasks per request:</strong> {doc['limits_and_timeouts']['request_limits']['max_tasks_per_request']}</li>
            <li><strong>Max events per request:</strong> {doc['limits_and_timeouts']['request_limits']['max_events_per_request']}</li>
            <li><strong>Max request size:</strong> {doc['limits_and_timeouts']['request_limits']['max_request_size']}</li>
        </ul>
        
        <h3>Solver Timeouts</h3>
        <ul>
            <li><strong>Default time limit:</strong> {doc['limits_and_timeouts']['solver_timeouts']['default_time_limit_ms']} ms</li>
            <li><strong>Behavior:</strong> {doc['limits_and_timeouts']['solver_timeouts']['behavior']}</li>
        </ul>
        
        <div class="info">
            <strong>Need Help?</strong> Use the <code>/health</code> endpoint to check service status, 
            <code>/self-test</code> to verify functionality, and <code>/metrics</code> to monitor performance.
        </div>
    </div>
</body>
</html>
    """
    
    return html