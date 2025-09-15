FROM python:3.11-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PORT=8000

# Default configuration (override with environment variables)
ENV DEFAULT_SOLVER_TIME_LIMIT_MS=3000
ENV MAX_SOLVER_TIME_LIMIT_MS=10000
ENV DEFAULT_RANDOM_SEED=42
ENV ENABLE_PREEMPTION=true
ENV MAX_SEGMENTS_DEEP=2
ENV MAX_SEGMENTS_SHALLOW=4
ENV DEFAULT_MICRO_BREAK_EVERY_MIN=50
ENV DEFAULT_MICRO_BREAK_MIN=5
ENV DEFAULT_INTERRUPT_BUFFER_MIN=60
ENV DEFAULT_AVG_TRAVEL_KMH=25
ENV RATE_LIMIT_PER_MINUTE=60
ENV RATE_LIMIT_PER_HOUR=1000

# Create app directory
WORKDIR /app

# Install system dependencies for OR-Tools
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/

# Create non-root user for security
RUN useradd --create-home --shell /bin/bash appuser
RUN chown -R appuser:appuser /app
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/health', timeout=5, headers={'Authorization': 'Bearer ${SCHEDULER_API_KEY}'})"

# Expose port
EXPOSE $PORT

# Run the application
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]