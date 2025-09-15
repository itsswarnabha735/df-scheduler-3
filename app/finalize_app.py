#!/usr/bin/env python3
"""
Finalize the FastAPI app with schedule endpoints and OpenAPI customization.
"""

def finalize_app(app):
    """Add schedule endpoints and finalize OpenAPI configuration."""
    
    # Add schedule endpoints
    from .schedule_endpoints import add_schedule_endpoints
    add_schedule_endpoints(app)
    
    # Customize OpenAPI schema
    def custom_openapi():
        if app.openapi_schema:
            return app.openapi_schema
        
        openapi_schema = app.openapi()
        
        # Add comprehensive server information
        openapi_schema["servers"] = [
            {
                "url": "/",
                "description": "Day Foundry Scheduler Service"
            }
        ]
        
        # Add security schemes
        openapi_schema["components"]["securitySchemes"] = {
            "BearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "API Key",
                "description": "API key authentication. Include your API key as: `Authorization: Bearer YOUR_API_KEY`"
            }
        }
        
        # Apply security to all authenticated endpoints
        for path in openapi_schema["paths"]:
            for method in openapi_schema["paths"][path]:
                if method in ["get", "post", "put", "delete", "patch"]:
                    # Skip documentation endpoints (allow unauthenticated access)
                    if path in ["/readme", "/api-docs"]:
                        continue
                        
                    openapi_schema["paths"][path][method]["security"] = [
                        {"BearerAuth": []}
                    ]
                    
                    # Add rate limiting response to all endpoints
                    if "responses" not in openapi_schema["paths"][path][method]:
                        openapi_schema["paths"][path][method]["responses"] = {}
                    
                    openapi_schema["paths"][path][method]["responses"]["429"] = {
                        "description": "Too Many Requests - Rate limit exceeded",
                        "headers": {
                            "Retry-After": {
                                "description": "Seconds to wait before retrying",
                                "schema": {"type": "integer"}
                            },
                            "X-Rate-Limit-Remaining": {
                                "description": "Remaining requests in current window", 
                                "schema": {"type": "integer"}
                            }
                        },
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "detail": {"type": "string"},
                                        "retry_after": {"type": "integer"}
                                    }
                                }
                            }
                        }
                    }
        
        app.openapi_schema = openapi_schema
        return app.openapi_schema
    
    app.openapi = custom_openapi
    return app