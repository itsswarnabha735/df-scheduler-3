"""
Configuration management for the Day Foundry Scheduler Service.
"""

import os
from typing import List, Optional
from pydantic import BaseSettings, validator


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Security
    scheduler_api_key: str = os.getenv("SCHEDULER_API_KEY", "")
    cors_allowed_origins: List[str] = []
    
    # Solver Configuration
    default_solver_time_limit_ms: int = int(os.getenv("DEFAULT_SOLVER_TIME_LIMIT_MS", "3000"))
    max_solver_time_limit_ms: int = int(os.getenv("MAX_SOLVER_TIME_LIMIT_MS", "10000"))
    default_random_seed: int = int(os.getenv("DEFAULT_RANDOM_SEED", "42"))
    enable_preemption: bool = os.getenv("ENABLE_PREEMPTION", "true").lower() == "true"
    
    # Task Segmentation
    max_segments_deep: int = int(os.getenv("MAX_SEGMENTS_DEEP", "2"))
    max_segments_shallow: int = int(os.getenv("MAX_SEGMENTS_SHALLOW", "4"))
    
    # Break Configuration
    default_micro_break_every_min: int = int(os.getenv("DEFAULT_MICRO_BREAK_EVERY_MIN", "50"))
    default_micro_break_min: int = int(os.getenv("DEFAULT_MICRO_BREAK_MIN", "5"))
    default_interrupt_buffer_min: int = int(os.getenv("DEFAULT_INTERRUPT_BUFFER_MIN", "60"))
    
    # Travel/Transportation
    default_avg_travel_kmh: int = int(os.getenv("DEFAULT_AVG_TRAVEL_KMH", "25"))
    
    # Rate Limiting - Per IP and Per API Key
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
    rate_limit_burst: int = int(os.getenv("RATE_LIMIT_BURST", "20"))
    rate_limit_per_hour: int = int(os.getenv("RATE_LIMIT_PER_HOUR", "1000"))
    
    # Redis (for rate limiting)
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379")
    
    # Instance Size Limits
    max_tasks_per_request: int = int(os.getenv("MAX_TASKS_PER_REQUEST", "150"))
    max_events_per_request: int = int(os.getenv("MAX_EVENTS_PER_REQUEST", "100"))
    
    class Config:
        env_file = ".env"
        case_sensitive = False
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Parse CORS origins from comma-separated string
        cors_origins_str = os.getenv("CORS_ALLOWED_ORIGINS", "")
        if cors_origins_str:
            # Parse and validate CORS origins
            origins = [origin.strip() for origin in cors_origins_str.split(",") if origin.strip()]
            # Basic validation - ensure they're valid URLs or patterns
            validated_origins = []
            for origin in origins:
                if origin.startswith(('http://', 'https://')) or origin.startswith(('http://*.', 'https://*.')):
                    validated_origins.append(origin)
                else:
                    print(f"Warning: Skipping invalid CORS origin: {origin}")
            self.cors_allowed_origins = validated_origins
        else:
            # Default allowed origins for Day Foundry
            self.cors_allowed_origins = [
                "http://localhost:3000",
                "http://localhost:5173", 
                "https://dayFoundry.app",
                "https://*.dayFoundry.app",
                "https://*.supabase.co"
            ]
    
    @validator('scheduler_api_key')
    def validate_api_key(cls, v):
        if not v:
            raise ValueError("SCHEDULER_API_KEY environment variable is required")
        if len(v) < 32:
            raise ValueError("SCHEDULER_API_KEY must be at least 32 characters long")
        return v
    
    @validator('default_solver_time_limit_ms', 'max_solver_time_limit_ms')
    def validate_time_limits(cls, v):
        if v <= 0:
            raise ValueError("Time limits must be positive")
        return v
    
    @validator('max_solver_time_limit_ms')
    def validate_max_time_limit(cls, v, values):
        if 'default_solver_time_limit_ms' in values and v < values['default_solver_time_limit_ms']:
            raise ValueError("max_solver_time_limit_ms must be >= default_solver_time_limit_ms")
        return v
    
    @validator('max_tasks_per_request', 'max_events_per_request')
    def validate_positive_limits(cls, v):
        if v <= 0:
            raise ValueError("Instance size limits must be positive")
        return v


# Global settings instance
settings = Settings()