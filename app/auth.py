"""
Authentication and rate limiting for the Day Foundry Scheduler Service.
"""

import hashlib
from typing import Optional
from fastapi import HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import structlog

from .config import settings

logger = structlog.get_logger(__name__)
security = HTTPBearer()


class AuthenticationError(HTTPException):
    """Custom authentication error."""
    def __init__(self, detail: str = "Invalid or missing API key"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"}
        )


def verify_api_key(credentials: HTTPAuthorizationCredentials) -> str:
    """
    Verify the provided API key.
    
    Args:
        credentials: HTTP Bearer credentials
        
    Returns:
        str: The API key if valid
        
    Raises:
        AuthenticationError: If the API key is invalid
    """
    if not credentials:
        logger.warning("authentication_failed", reason="missing_credentials")
        raise AuthenticationError("Missing authorization header")
    
    provided_key = credentials.credentials
    expected_key = settings.scheduler_api_key
    
    # Use constant-time comparison to prevent timing attacks
    if not constant_time_compare(provided_key, expected_key):
        logger.warning("authentication_failed", reason="invalid_api_key")
        raise AuthenticationError("Invalid API key")
    
    return provided_key


def constant_time_compare(a: str, b: str) -> bool:
    """
    Compare two strings in constant time to prevent timing attacks.
    
    Args:
        a: First string
        b: Second string
        
    Returns:
        bool: True if strings are equal
    """
    if len(a) != len(b):
        return False
    
    result = 0
    for x, y in zip(a, b):
        result |= ord(x) ^ ord(y)
    
    return result == 0


def get_client_identifier(request: Request, api_key: Optional[str] = None) -> str:
    """
    Get a unique identifier for rate limiting.
    
    Combines IP address and API key hash for more granular rate limiting.
    
    Args:
        request: FastAPI request object
        api_key: API key if available
        
    Returns:
        str: Unique client identifier
    """
    # Get client IP (handle proxies)
    client_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if not client_ip:
        client_ip = request.headers.get("x-real-ip", "")
    if not client_ip:
        client_ip = request.client.host if request.client else "unknown"
    
    # Create identifier
    if api_key:
        # Hash the API key for privacy
        api_key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:12]
        return f"{client_ip}:{api_key_hash}"
    else:
        return f"{client_ip}:nokey"


async def get_current_api_key(credentials: HTTPAuthorizationCredentials = security) -> str:
    """
    Dependency to get and verify the current API key.
    
    Args:
        credentials: HTTP Bearer credentials
        
    Returns:
        str: The verified API key
        
    Raises:
        AuthenticationError: If authentication fails
    """
    return verify_api_key(credentials)