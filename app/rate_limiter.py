"""
Rate limiting for the Day Foundry Scheduler Service.
"""

import time
from typing import Dict, Optional
from collections import defaultdict, deque
from threading import Lock
import structlog
from fastapi import HTTPException, Request, status

from .config import settings

logger = structlog.get_logger(__name__)


class InMemoryRateLimiter:
    """
    In-memory rate limiter using sliding window algorithm with burst support.
    
    Implements rate limiting per IP and per API key with burst allowance.
    This is a simple implementation that doesn't require Redis.
    For production with multiple instances, consider using Redis.
    """
    
    def __init__(self):
        self._buckets: Dict[str, Dict[str, deque]] = defaultdict(lambda: {
            'minute': deque(),
            'hour': deque(),
            'burst_tokens': settings.rate_limit_burst,
            'last_refill': time.time()
        })
        self._lock = Lock()
    
    def is_allowed(self, identifier: str, requests_per_minute: int = None, requests_per_hour: int = None) -> bool:
        """
        Check if a request is allowed based on rate limits with burst support.
        
        Args:
            identifier: Unique client identifier (IP:API_KEY_HASH)
            requests_per_minute: Rate limit per minute (uses default if None)
            requests_per_hour: Rate limit per hour (uses default if None)
            
        Returns:
            bool: True if request is allowed
        """
        if requests_per_minute is None:
            requests_per_minute = settings.rate_limit_per_minute
        if requests_per_hour is None:
            requests_per_hour = settings.rate_limit_per_hour
        
        now = time.time()
        
        with self._lock:
            buckets = self._buckets[identifier]
            
            # Refill burst tokens based on time elapsed
            time_since_refill = now - buckets.get('last_refill', now)
            tokens_to_add = int(time_since_refill * (settings.rate_limit_burst / 60.0))  # Refill rate
            buckets['burst_tokens'] = min(
                settings.rate_limit_burst, 
                buckets.get('burst_tokens', 0) + tokens_to_add
            )
            buckets['last_refill'] = now
            
            # Clean old requests
            minute_bucket = buckets['minute']
            hour_bucket = buckets['hour']
            
            # Remove requests older than 1 minute
            while minute_bucket and now - minute_bucket[0] > 60:
                minute_bucket.popleft()
            
            # Remove requests older than 1 hour
            while hour_bucket and now - hour_bucket[0] > 3600:
                hour_bucket.popleft()
            
            # Check burst allowance first (for sudden spikes)
            if buckets['burst_tokens'] > 0:
                buckets['burst_tokens'] -= 1
                minute_bucket.append(now)
                hour_bucket.append(now)
                logger.debug(
                    "request_allowed_burst",
                    identifier=identifier,
                    remaining_burst_tokens=buckets['burst_tokens']
                )
                return True
            
            # Check standard rate limits
            if len(minute_bucket) >= requests_per_minute:
                logger.warning(
                    "rate_limit_exceeded",
                    identifier=identifier,
                    limit_type="per_minute",
                    current_count=len(minute_bucket),
                    limit=requests_per_minute,
                    burst_tokens=buckets['burst_tokens']
                )
                return False
            
            if len(hour_bucket) >= requests_per_hour:
                logger.warning(
                    "rate_limit_exceeded", 
                    identifier=identifier,
                    limit_type="per_hour",
                    current_count=len(hour_bucket),
                    limit=requests_per_hour,
                    burst_tokens=buckets['burst_tokens']
                )
                return False
            
            # Add current request
            minute_bucket.append(now)
            hour_bucket.append(now)
            
            return True
    
    def get_limits(self, identifier: str) -> Dict[str, int]:
        """
        Get current usage for an identifier.
        
        Args:
            identifier: Unique client identifier
            
        Returns:
            dict: Current usage counts
        """
        now = time.time()
        
        with self._lock:
            buckets = self._buckets[identifier]
            
            # Clean old requests
            minute_bucket = buckets['minute']
            hour_bucket = buckets['hour']
            
            while minute_bucket and now - minute_bucket[0] > 60:
                minute_bucket.popleft()
            
            while hour_bucket and now - hour_bucket[0] > 3600:
                hour_bucket.popleft()
            
            return {
                'requests_last_minute': len(minute_bucket),
                'requests_last_hour': len(hour_bucket),
                'limit_per_minute': settings.rate_limit_per_minute,
                'limit_per_hour': settings.rate_limit_per_hour,
                'burst_tokens_remaining': buckets.get('burst_tokens', 0),
                'burst_limit': settings.rate_limit_burst
            }


# Global rate limiter instance
rate_limiter = InMemoryRateLimiter()


class RateLimitExceeded(HTTPException):
    """Rate limit exceeded exception."""
    
    def __init__(self, detail: str = "Rate limit exceeded", retry_after: Optional[int] = None):
        headers = {}
        if retry_after:
            headers["Retry-After"] = str(retry_after)
        
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
            headers=headers
        )


async def check_rate_limit(request: Request, identifier: str):
    """
    Check rate limit for a request.
    
    Args:
        request: FastAPI request object
        identifier: Unique client identifier
        
    Raises:
        RateLimitExceeded: If rate limit is exceeded
    """
    if not rate_limiter.is_allowed(identifier):
        limits = rate_limiter.get_limits(identifier)
        
        # Determine retry after time
        retry_after = 60  # Default to 1 minute
        
        if limits['requests_last_minute'] >= settings.rate_limit_per_minute:
            retry_after = 60
        elif limits['requests_last_hour'] >= settings.rate_limit_per_hour:
            retry_after = 3600
        
        logger.warning(
            "rate_limit_blocked_request",
            identifier=identifier,
            limits=limits,
            retry_after=retry_after
        )
        
        raise RateLimitExceeded(
            detail=f"Rate limit exceeded. Current usage: {limits['requests_last_minute']}/{limits['limit_per_minute']} per minute, {limits['requests_last_hour']}/{limits['limit_per_hour']} per hour. Burst tokens: {limits['burst_tokens_remaining']}/{limits['burst_limit']}",
            retry_after=retry_after
        )