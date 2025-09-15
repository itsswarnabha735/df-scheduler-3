# Day Foundry Scheduler - OpenAPI Documentation Implementation

## Overview

The Day Foundry Scheduler service now includes comprehensive OpenAPI documentation and human-readable documentation that stays synced with the API specification. This implementation provides multiple ways to access and understand the API.

## Documentation Features

### 1. Enhanced OpenAPI Specification (`/docs`)
- Comprehensive endpoint documentation with detailed descriptions
- Request/response schemas with examples
- Authentication requirements clearly specified
- Rate limiting information included
- OpenAPI tags for logical grouping
- Security schemes properly defined

### 2. Human-Readable Documentation (`/readme`)
- **HTML Format** (default): Beautiful, styled documentation for web browsers
- **JSON Format** (`?format=json`): Structured data for programmatic access
- Comprehensive guides and examples
- Strategy explanations with use cases
- Authentication and security model documentation
- Error handling and troubleshooting guides
- Redacted example requests for all endpoint types

### 3. Structured API Documentation (`/api-docs`)
- JSON format for programmatic consumption
- Same comprehensive content as `/readme`
- Stays automatically synced with OpenAPI spec
- Includes all endpoint details, examples, and guides

## File Structure

```
/df-scheduler/app/
├── main.py                    # Enhanced with OpenAPI metadata and tags
├── documentation.py           # Documentation generator with comprehensive content
├── schedule_endpoints.py      # Core scheduling endpoints with full documentation
├── finalize_app.py           # OpenAPI customization and endpoint registration
├── models.py                 # Pydantic models (unchanged)
└── ...
```

## Key Implementation Details

### OpenAPI Enhancements
- **Comprehensive descriptions**: Every endpoint has detailed descriptions with use cases
- **Proper tagging**: Endpoints are organized into logical groups (Service Info, Scheduling, Monitoring, Legacy)
- **Security documentation**: Bearer token authentication clearly documented
- **Rate limiting**: 429 responses and headers documented for all endpoints
- **Contact and license info**: Professional API metadata included

### Documentation Generator
- **Modular design**: Separate methods for different documentation sections
- **Automatic sync**: Documentation stays current with code changes
- **Multiple formats**: Supports both human-readable HTML and structured JSON
- **Comprehensive coverage**: Includes authentication, strategies, examples, and troubleshooting

### Schedule Endpoints
- **Full CRUD operations**: Solve, replan, check, and strategies endpoints
- **Comprehensive validation**: Input validation with detailed error messages
- **Performance monitoring**: Solver timing and metrics tracking
- **Legacy support**: Backward compatibility with deprecation warnings

## Available Endpoints

### Service Information
- `GET /` - Service directory with endpoint listing
- `GET /readme` - Human-readable documentation (HTML/JSON)
- `GET /api-docs` - Structured API documentation (JSON)
- `GET /health` - Comprehensive health check with diagnostics
- `GET /docs` - Interactive OpenAPI documentation
- `GET /redoc` - Alternative OpenAPI documentation

### Core Scheduling
- `POST /schedule/solve` - Primary optimization endpoint
- `POST /schedule/replan` - Replan with change tracking
- `POST /schedule/check` - Fast validation without solving
- `GET /schedule/strategies` - Available optimization strategies

### Monitoring & Diagnostics
- `GET /metrics` - Performance metrics (JSON/Prometheus)
- `GET /self-test` - Built-in test suite runner

### Legacy Compatibility
- `POST /optimize` - Deprecated endpoint (redirects to `/schedule/solve`)

## Authentication & Security

All endpoints (except documentation) require Bearer token authentication:
```
Authorization: Bearer YOUR_API_KEY
```

Rate limiting is applied per API key + IP combination:
- Requests per minute: Configurable (default varies by deployment)
- Burst capacity: Configurable (default varies by deployment)
- Headers: `X-Rate-Limit-Remaining`, `Retry-After`

## Documentation Access

### For Developers
- Visit `/readme` in a web browser for comprehensive human-readable documentation
- Use `/docs` for interactive API exploration with try-it-out functionality
- Access `/api-docs` for programmatic documentation consumption

### For Integration
- Use the OpenAPI spec from `/docs` for client code generation
- Reference `/schedule/strategies` for available optimization strategies
- Use `/schedule/check` for request validation during development

## Example Usage

### Get Human-Readable Documentation
```bash
curl https://your-scheduler-service.com/readme
# Returns HTML documentation for browser viewing

curl https://your-scheduler-service.com/readme?format=json
# Returns structured JSON documentation
```

### Get API Reference
```bash
curl https://your-scheduler-service.com/api-docs
# Returns comprehensive API documentation in JSON format
```

### Access Interactive Documentation
Visit `https://your-scheduler-service.com/docs` in a web browser for the full OpenAPI interface.

## Maintenance

The documentation system is designed to stay automatically synchronized:

1. **OpenAPI spec**: Automatically generated from FastAPI decorators and Pydantic models
2. **Human-readable docs**: Generated from the same source data as OpenAPI spec
3. **Examples**: Maintained in the documentation generator for consistency
4. **Strategy definitions**: Pulled from the same enums used by the solver

To add new documentation:
1. Update endpoint decorators in the relevant endpoint files
2. Add new sections to `DocumentationGenerator` as needed
3. Update examples in the documentation generator
4. The OpenAPI spec and human-readable docs will automatically reflect changes

## Benefits

1. **Developer Experience**: Multiple documentation formats for different use cases
2. **API Discovery**: Clear endpoint directory and comprehensive examples
3. **Integration Support**: OpenAPI spec enables client code generation
4. **Troubleshooting**: Detailed error handling and debugging information
5. **Maintenance**: Documentation stays synced automatically with code changes
6. **Professional Presentation**: Styled HTML documentation with proper branding

The implementation provides a complete documentation solution that scales with the API and provides excellent developer experience for both human and programmatic consumption.