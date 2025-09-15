#!/usr/bin/env python3
"""
Metrics collection system for the Day Foundry Scheduler Service.
Provides basic Prometheus-style metrics without requiring additional dependencies.
"""

import time
import threading
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from collections import defaultdict, deque
from dataclasses import dataclass, field
import structlog

logger = structlog.get_logger(__name__)


@dataclass
class RequestMetric:
    """Individual request metric data."""
    timestamp: float
    path: str
    method: str
    status_code: int
    duration_ms: float
    solver_time_ms: Optional[float] = None
    status_label: Optional[str] = None


@dataclass
class EndpointStats:
    """Statistics for a specific endpoint."""
    request_count: int = 0
    total_duration_ms: float = 0.0
    min_duration_ms: float = float('inf')
    max_duration_ms: float = 0.0
    avg_duration_ms: float = 0.0
    status_codes: Dict[int, int] = field(default_factory=lambda: defaultdict(int))
    recent_requests: deque = field(default_factory=lambda: deque(maxlen=100))
    
    def update(self, duration_ms: float, status_code: int):
        """Update statistics with new request data."""
        self.request_count += 1
        self.total_duration_ms += duration_ms
        self.min_duration_ms = min(self.min_duration_ms, duration_ms)
        self.max_duration_ms = max(self.max_duration_ms, duration_ms)
        self.avg_duration_ms = self.total_duration_ms / self.request_count
        self.status_codes[status_code] += 1
        self.recent_requests.append({
            'timestamp': time.time(),
            'duration_ms': duration_ms,
            'status_code': status_code
        })


class MetricsCollector:
    """
    Lightweight metrics collector for tracking API performance.
    
    Collects request counts, latencies, and error rates by endpoint and status code.
    Maintains a sliding window of recent metrics for real-time monitoring.
    """
    
    def __init__(self, max_history_minutes: int = 60):
        self.max_history_minutes = max_history_minutes
        self.start_time = time.time()
        self.last_request_time = None
        
        # Thread-safe storage
        self._lock = threading.Lock()
        
        # Metrics storage
        self.request_history: List[RequestMetric] = []
        self.endpoint_stats: Dict[str, EndpointStats] = defaultdict(EndpointStats)
        self.global_stats = EndpointStats()
        
        # OR-Tools specific metrics
        self.solver_stats = {
            'total_solves': 0,
            'successful_solves': 0,
            'failed_solves': 0,
            'total_solver_time_ms': 0.0,
            'avg_solver_time_ms': 0.0,
            'min_solver_time_ms': float('inf'),
            'max_solver_time_ms': 0.0
        }
        
        # Status label tracking
        self.status_label_counts: Dict[str, int] = defaultdict(int)
        
        logger.info("metrics_collector_initialized", max_history_minutes=max_history_minutes)
    
    def record_request(
        self, 
        path: str, 
        method: str, 
        status_code: int, 
        duration_ms: float,
        solver_time_ms: Optional[float] = None,
        status_label: Optional[str] = None
    ):
        """Record a completed request with its metrics."""
        current_time = time.time()
        
        with self._lock:
            # Create request metric
            metric = RequestMetric(
                timestamp=current_time,
                path=path,
                method=method,
                status_code=status_code,
                duration_ms=duration_ms,
                solver_time_ms=solver_time_ms,
                status_label=status_label
            )
            
            # Add to history
            self.request_history.append(metric)
            self.last_request_time = current_time
            
            # Update endpoint stats
            endpoint_key = f"{method} {path}"
            self.endpoint_stats[endpoint_key].update(duration_ms, status_code)
            
            # Update global stats
            self.global_stats.update(duration_ms, status_code)
            
            # Update solver stats if applicable
            if solver_time_ms is not None:
                self._update_solver_stats(solver_time_ms, status_code)
            
            # Track status labels
            if status_label:
                self.status_label_counts[status_label] += 1
            
            # Clean old metrics
            self._cleanup_old_metrics()
        
        logger.debug(
            "request_metric_recorded",
            path=path,
            method=method,
            status_code=status_code,
            duration_ms=round(duration_ms, 2),
            solver_time_ms=round(solver_time_ms, 2) if solver_time_ms else None,
            status_label=status_label
        )
    
    def _update_solver_stats(self, solver_time_ms: float, status_code: int):
        """Update OR-Tools solver-specific statistics."""
        self.solver_stats['total_solves'] += 1
        
        if 200 <= status_code < 300:
            self.solver_stats['successful_solves'] += 1
        else:
            self.solver_stats['failed_solves'] += 1
        
        self.solver_stats['total_solver_time_ms'] += solver_time_ms
        self.solver_stats['avg_solver_time_ms'] = (
            self.solver_stats['total_solver_time_ms'] / self.solver_stats['total_solves']
        )
        self.solver_stats['min_solver_time_ms'] = min(
            self.solver_stats['min_solver_time_ms'], solver_time_ms
        )
        self.solver_stats['max_solver_time_ms'] = max(
            self.solver_stats['max_solver_time_ms'], solver_time_ms
        )
    
    def _cleanup_old_metrics(self):
        """Remove metrics older than max_history_minutes."""
        cutoff_time = time.time() - (self.max_history_minutes * 60)
        
        # Keep only recent request history
        self.request_history = [
            metric for metric in self.request_history 
            if metric.timestamp > cutoff_time
        ]
    
    def get_metrics_summary(self) -> Dict[str, Any]:
        """Get a comprehensive metrics summary."""
        with self._lock:
            current_time = time.time()
            uptime_seconds = current_time - self.start_time
            
            # Calculate request rates
            recent_requests = [
                metric for metric in self.request_history
                if metric.timestamp > current_time - 300  # Last 5 minutes
            ]
            
            requests_per_minute = len(recent_requests) * 12 if recent_requests else 0  # Extrapolate to per minute
            
            # Top endpoints by request count
            top_endpoints = sorted(
                [(endpoint, stats.request_count) for endpoint, stats in self.endpoint_stats.items()],
                key=lambda x: x[1],
                reverse=True
            )[:10]
            
            # Error rate calculation
            total_requests = self.global_stats.request_count
            error_requests = sum(
                count for status_code, count in self.global_stats.status_codes.items()
                if status_code >= 400
            )
            error_rate = (error_requests / total_requests * 100) if total_requests > 0 else 0
            
            return {
                'service_info': {
                    'uptime_seconds': round(uptime_seconds, 2),
                    'start_time': datetime.fromtimestamp(self.start_time).isoformat(),
                    'last_request_time': (
                        datetime.fromtimestamp(self.last_request_time).isoformat() 
                        if self.last_request_time else None
                    )
                },
                'request_metrics': {
                    'total_requests': total_requests,
                    'requests_per_minute': round(requests_per_minute, 1),
                    'avg_response_time_ms': round(self.global_stats.avg_duration_ms, 2),
                    'min_response_time_ms': round(self.global_stats.min_duration_ms, 2) if self.global_stats.min_duration_ms != float('inf') else 0,
                    'max_response_time_ms': round(self.global_stats.max_duration_ms, 2),
                    'error_rate_percent': round(error_rate, 2)
                },
                'status_codes': dict(self.global_stats.status_codes),
                'solver_metrics': {
                    **self.solver_stats,
                    'avg_solver_time_ms': round(self.solver_stats['avg_solver_time_ms'], 2),
                    'min_solver_time_ms': round(self.solver_stats['min_solver_time_ms'], 2) if self.solver_stats['min_solver_time_ms'] != float('inf') else 0,
                    'max_solver_time_ms': round(self.solver_stats['max_solver_time_ms'], 2),
                    'success_rate_percent': round(
                        (self.solver_stats['successful_solves'] / max(self.solver_stats['total_solves'], 1)) * 100, 2
                    )
                },
                'status_labels': dict(self.status_label_counts),
                'top_endpoints': [
                    {'endpoint': endpoint, 'request_count': count}
                    for endpoint, count in top_endpoints
                ],
                'recent_activity': {
                    'requests_last_5min': len(recent_requests),
                    'avg_response_time_5min': round(
                        sum(m.duration_ms for m in recent_requests) / len(recent_requests), 2
                    ) if recent_requests else 0
                }
            }
    
    def get_endpoint_details(self, endpoint: str = None) -> Dict[str, Any]:
        """Get detailed metrics for a specific endpoint or all endpoints."""
        with self._lock:
            if endpoint:
                if endpoint in self.endpoint_stats:
                    stats = self.endpoint_stats[endpoint]
                    return {
                        'endpoint': endpoint,
                        'request_count': stats.request_count,
                        'avg_duration_ms': round(stats.avg_duration_ms, 2),
                        'min_duration_ms': round(stats.min_duration_ms, 2) if stats.min_duration_ms != float('inf') else 0,
                        'max_duration_ms': round(stats.max_duration_ms, 2),
                        'status_codes': dict(stats.status_codes),
                        'recent_requests': list(stats.recent_requests)[-10:]  # Last 10 requests
                    }
                else:
                    return {'error': f'Endpoint {endpoint} not found'}
            else:
                # Return all endpoints
                return {
                    endpoint: {
                        'request_count': stats.request_count,
                        'avg_duration_ms': round(stats.avg_duration_ms, 2),
                        'min_duration_ms': round(stats.min_duration_ms, 2) if stats.min_duration_ms != float('inf') else 0,
                        'max_duration_ms': round(stats.max_duration_ms, 2),
                        'status_codes': dict(stats.status_codes)
                    }
                    for endpoint, stats in self.endpoint_stats.items()
                }
    
    def get_prometheus_format(self) -> str:
        """Generate metrics in Prometheus text format."""
        with self._lock:
            current_time = time.time()
            uptime = current_time - self.start_time
            
            lines = [
                "# HELP df_scheduler_uptime_seconds Total uptime in seconds",
                "# TYPE df_scheduler_uptime_seconds counter",
                f"df_scheduler_uptime_seconds {uptime:.2f}",
                "",
                "# HELP df_scheduler_requests_total Total number of HTTP requests",
                "# TYPE df_scheduler_requests_total counter",
                f"df_scheduler_requests_total {self.global_stats.request_count}",
                "",
                "# HELP df_scheduler_request_duration_ms Request duration in milliseconds",
                "# TYPE df_scheduler_request_duration_ms histogram",
            ]
            
            # Add request duration percentiles (simplified)
            if self.request_history:
                durations = sorted([m.duration_ms for m in self.request_history])
                p50_idx = len(durations) // 2
                p95_idx = int(len(durations) * 0.95)
                p99_idx = int(len(durations) * 0.99)
                
                lines.extend([
                    f'df_scheduler_request_duration_ms{{quantile="0.5"}} {durations[p50_idx]:.2f}',
                    f'df_scheduler_request_duration_ms{{quantile="0.95"}} {durations[p95_idx]:.2f}',
                    f'df_scheduler_request_duration_ms{{quantile="0.99"}} {durations[p99_idx]:.2f}',
                ])
            
            lines.extend([
                "",
                "# HELP df_scheduler_solver_operations_total Total solver operations",
                "# TYPE df_scheduler_solver_operations_total counter",
                f"df_scheduler_solver_operations_total {self.solver_stats['total_solves']}",
                "",
                "# HELP df_scheduler_solver_duration_ms Solver operation duration in milliseconds",
                "# TYPE df_scheduler_solver_duration_ms histogram",
                f'df_scheduler_solver_duration_ms_sum {self.solver_stats["total_solver_time_ms"]:.2f}',
                f'df_scheduler_solver_duration_ms_count {self.solver_stats["total_solves"]}',
            ])
            
            return "\n".join(lines)


# Global metrics collector instance
metrics_collector = MetricsCollector()


def record_request_metric(
    path: str,
    method: str,
    status_code: int,
    duration_ms: float,
    solver_time_ms: Optional[float] = None,
    status_label: Optional[str] = None
):
    """Convenience function to record a request metric."""
    metrics_collector.record_request(
        path=path,
        method=method,
        status_code=status_code,
        duration_ms=duration_ms,
        solver_time_ms=solver_time_ms,
        status_label=status_label
    )