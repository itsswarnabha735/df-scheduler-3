#!/bin/bash

# Test script for df-scheduler with authentication
# Make sure to set SCHEDULER_API_KEY environment variable

if [ -z "$SCHEDULER_API_KEY" ]; then
    echo "Please set SCHEDULER_API_KEY environment variable"
    echo "Example: export SCHEDULER_API_KEY='your-secure-32-char-api-key'"
    exit 1
fi

BASE_URL=${1:-http://localhost:8000}

echo "Testing df-scheduler with authentication..."
echo "Base URL: $BASE_URL"
echo "API Key: ${SCHEDULER_API_KEY:0:8}..."
echo

# Test health endpoint
echo "Testing health endpoint..."
curl -X GET "$BASE_URL/health" \
  -H "Authorization: Bearer $SCHEDULER_API_KEY" \
  -H "Content-Type: application/json" \
  | jq '.' || echo "Health check failed"

echo -e "\n\nTesting optimization endpoint..."

# Test optimization endpoint with sample data
curl -X POST "$BASE_URL/optimize" \
  -H "Authorization: Bearer $SCHEDULER_API_KEY" \
  -H "Content-Type: application/json" \
  -d @test_request.json \
  | jq '.' || echo "Optimization test failed"

echo -e "\n\nTesting validation endpoint..."

# Test validation endpoint
curl -X POST "$BASE_URL/validate" \
  -H "Authorization: Bearer $SCHEDULER_API_KEY" \
  -H "Content-Type: application/json" \
  -d @test_request.json \
  | jq '.' || echo "Validation test failed"

echo -e "\n\nTesting rate limiting (multiple quick requests)..."

# Test rate limiting by making multiple requests quickly
for i in {1..5}; do
  echo "Request $i:"
  curl -X GET "$BASE_URL/" \
    -H "Authorization: Bearer $SCHEDULER_API_KEY" \
    -w "Status: %{http_code}, Time: %{time_total}s\n" \
    -s -o /dev/null
done

echo -e "\nTesting without authentication (should fail)..."

# Test without auth header (should return 401)
curl -X GET "$BASE_URL/health" \
  -H "Content-Type: application/json" \
  -w "Status: %{http_code}\n" \
  -s -o /dev/null

echo -e "\nTesting with invalid API key (should fail)..."

# Test with invalid API key (should return 401)
curl -X GET "$BASE_URL/health" \
  -H "Authorization: Bearer invalid-key" \
  -H "Content-Type: application/json" \
  -w "Status: %{http_code}\n" \
  -s -o /dev/null

echo -e "\nAll tests completed!"