# Day Foundry Scheduler - Deployment Guide

The Day Foundry Scheduler is a secure, stateless microservice for schedule optimization. This guide covers deployment to multiple platforms.

## 🔒 Security Features

- **Bearer token authentication** required on ALL endpoints
- **Rate limiting** per IP and API key
- **CORS allowlist** with strict origin validation
- **No secrets in container** - all configuration via environment variables
- **Non-root container execution**
- **Comprehensive request logging** and monitoring

## 🚀 Quick Deployment

### Automatic Deployment

The simplest way to deploy is using the automated deployment script:

```bash
cd df-scheduler
chmod +x deploy.sh
./deploy.sh
```

This will:
1. Generate a secure API key automatically
2. Build and push the Docker image
3. Deploy to the first available platform (Cloud Run, Railway, or Render)
4. Provide the service URL and configuration for your Day Foundry app

### Manual Platform Selection

```bash
# Deploy to Google Cloud Run
./deploy.sh --cloud-run

# Deploy to Railway
./deploy.sh --railway

# Deploy to Render (requires Git repository)
./deploy.sh --render

# Test locally only
./deploy.sh --local
```

## 📋 Prerequisites

- **Docker** installed and running
- **Platform CLI** (optional):
  - Google Cloud SDK for Cloud Run
  - Railway CLI for Railway
  - Git repository for Render

## 🔑 API Key Management

The deployment script automatically generates a secure 64-character API key. You can also provide your own:

```bash
export SCHEDULER_API_KEY="your-secure-64-character-api-key-here"
./deploy.sh
```

**Important:** Save the API key! You'll need it to configure your Day Foundry app.

## 🌐 Platform-Specific Instructions

### Google Cloud Run

**Prerequisites:**
- Google Cloud project with billing enabled
- `gcloud` CLI installed and authenticated

**Deployment:**
```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
./deploy.sh --cloud-run
```

**Features:**
- Automatic scaling (0-10 instances)
- 1 GB memory, 1 CPU
- 300-second timeout
- Managed SSL certificates

### Railway

**Prerequisites:**
- Railway account
- Railway CLI installed

**Deployment:**
```bash
npm install -g @railway/cli
railway login
./deploy.sh --railway
```

**Features:**
- Git-based deployments
- Automatic SSL
- Built-in monitoring

### Render

**Prerequisites:**
- Render account
- Git repository (GitHub/GitLab)

**Deployment:**
```bash
./deploy.sh --render
# Then connect your Git repository to Render
```

**Features:**
- Automatic deployments from Git
- Free tier available
- Built-in SSL

## 🐳 Docker Hub

The deployment script automatically pushes images to Docker Hub as `dayfoundry/df-scheduler:latest`. You can use this for manual deployments on any Docker-compatible platform.

## 🔧 Day Foundry App Configuration

After deployment, add these environment variables to your Day Foundry app:

```bash
# From deployment-info.env file
SOLVER_URL=https://your-service-url.com
SCHEDULER_API_KEY=your-generated-api-key
```

The deployment script saves this configuration to `deployment-info.env` for easy copying.

## 📊 Monitoring and Health Checks

### Health Check Endpoint

```bash
curl -H "Authorization: Bearer $SCHEDULER_API_KEY" \
     https://your-service-url.com/health
```

### API Documentation

Visit `https://your-service-url.com/docs` for interactive API documentation.

### Metrics

```bash
curl -H "Authorization: Bearer $SCHEDULER_API_KEY" \
     https://your-service-url.com/metrics
```

## 🔐 Security Configuration

### Required Environment Variables

- `SCHEDULER_API_KEY` - Bearer token for authentication (min 32 chars)
- `CORS_ALLOWED_ORIGINS` - Comma-separated list of allowed origins

### Optional Configuration

- `DEFAULT_SOLVER_TIME_LIMIT_MS` - Default solver timeout (3000ms)
- `MAX_SOLVER_TIME_LIMIT_MS` - Maximum solver timeout (10000ms)
- `RATE_LIMIT_PER_MINUTE` - Requests per minute per client (60)
- `RATE_LIMIT_PER_HOUR` - Requests per hour per client (1000)

## 🧪 Testing Your Deployment

### Basic Health Check

```bash
curl -f -H "Authorization: Bearer $SCHEDULER_API_KEY" \
     https://your-service-url.com/health
```

### Self-Test (Development)

```bash
curl -H "Authorization: Bearer $SCHEDULER_API_KEY" \
     https://your-service-url.com/self-test
```

### Comprehensive Test Script

```bash
cd df-scheduler
chmod +x test_with_auth.sh
export SCHEDULER_API_KEY="your-api-key"
export SERVICE_URL="https://your-service-url.com"
./test_with_auth.sh
```

## 🛠 Troubleshooting

### Common Issues

1. **403 Forbidden**: Check API key is set correctly
2. **CORS Errors**: Verify origin is in allowed list
3. **Timeout**: Check solver time limits
4. **429 Rate Limited**: Reduce request frequency

### Debug Information

```bash
# Check container logs (local deployment)
docker logs df-scheduler

# Test connectivity
curl -I https://your-service-url.com/health

# Verify environment variables
curl -H "Authorization: Bearer $SCHEDULER_API_KEY" \
     https://your-service-url.com/ | jq .security
```

### Local Development

```bash
# Run locally for development
./deploy.sh --local

# Access local service
open http://localhost:8000/docs
```

## 🔄 Updates and Maintenance

### Redeploying

```bash
# Rebuild and redeploy
./deploy.sh

# Or platform-specific
./deploy.sh --cloud-run
```

### Cleanup

```bash
# Stop local containers
./deploy.sh --cleanup

# Or manually
docker stop df-scheduler
docker rm df-scheduler
```

## 📞 Support

- Check the service health endpoint
- Review container/platform logs
- Test with the included test scripts
- Verify API key and CORS configuration

## 🔗 Integration with Day Foundry

Once deployed, the scheduler integrates with Day Foundry through these endpoints:

- `POST /schedule/solve` - Main optimization endpoint
- `POST /schedule/replan` - Replan with conflicts
- `GET /schedule/check` - Validate schedule data
- `GET /health` - Service health check

All endpoints require the `Authorization: Bearer $SCHEDULER_API_KEY` header.