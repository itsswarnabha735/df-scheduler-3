#!/bin/bash

# Verify df-scheduler deployment on Google Cloud Run
# Usage: ./verify-deployment.sh [SERVICE_URL] [API_KEY]

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

SERVICE_URL=${1:-""}
API_KEY=${2:-""}

if [ -z "$SERVICE_URL" ] || [ -z "$API_KEY" ]; then
    echo -e "${RED}❌ Usage: ./verify-deployment.sh SERVICE_URL API_KEY${NC}"
    echo "Example: ./verify-deployment.sh https://df-scheduler-xxx-uc.a.run.app your-api-key"
    exit 1
fi

echo -e "${GREEN}🔍 Verifying df-scheduler deployment${NC}"
echo -e "${YELLOW}📍 Service URL:${NC} $SERVICE_URL"
echo -e "${YELLOW}🔑 API Key:${NC} ${API_KEY:0:8}...${API_KEY: -8}"
echo ""

# Test 1: Health check
echo -e "${YELLOW}🏥 Testing health endpoint...${NC}"
HEALTH_RESPONSE=$(curl -s -w "\n%{http_code}" -H "Authorization: Bearer $API_KEY" "$SERVICE_URL/health")
HEALTH_CODE=$(echo "$HEALTH_RESPONSE" | tail -n1)
HEALTH_BODY=$(echo "$HEALTH_RESPONSE" | head -n -1)

if [ "$HEALTH_CODE" = "200" ]; then
    echo -e "${GREEN}✅ Health check passed${NC}"
    
    # Parse health response
    STATUS=$(echo "$HEALTH_BODY" | python3 -c "import sys, json; data=json.load(sys.stdin); print(data.get('status', 'unknown'))")
    ORTOOLS_STATUS=$(echo "$HEALTH_BODY" | python3 -c "import sys, json; data=json.load(sys.stdin); print(data.get('ortools_status', 'unknown'))")
    
    echo -e "   Status: $STATUS"
    echo -e "   OR-Tools: $ORTOOLS_STATUS"
else
    echo -e "${RED}❌ Health check failed (HTTP $HEALTH_CODE)${NC}"
    echo "$HEALTH_BODY"
    exit 1
fi

echo ""

# Test 2: Service info
echo -e "${YELLOW}📋 Testing service info...${NC}"
INFO_RESPONSE=$(curl -s -w "\n%{http_code}" -H "Authorization: Bearer $API_KEY" "$SERVICE_URL/")
INFO_CODE=$(echo "$INFO_RESPONSE" | tail -n1)
INFO_BODY=$(echo "$INFO_RESPONSE" | head -n -1)

if [ "$INFO_CODE" = "200" ]; then
    echo -e "${GREEN}✅ Service info retrieved${NC}"
    
    VERSION=$(echo "$INFO_BODY" | python3 -c "import sys, json; data=json.load(sys.stdin); print(data.get('version', 'unknown'))")
    SERVICE_NAME=$(echo "$INFO_BODY" | python3 -c "import sys, json; data=json.load(sys.stdin); print(data.get('service', 'unknown'))")
    
    echo -e "   Service: $SERVICE_NAME"
    echo -e "   Version: $VERSION"
else
    echo -e "${RED}❌ Service info failed (HTTP $INFO_CODE)${NC}"
    echo "$INFO_BODY"
fi

echo ""

# Test 3: Simple schedule solve
echo -e "${YELLOW}🧮 Testing schedule solver...${NC}"

# Create a simple test request
TEST_REQUEST='{
    "date": "2024-09-15",
    "tasks": [
        {
            "id": "test-task-1",
            "title": "Test Task",
            "est_range": {"min": 30, "most": 45, "max": 60},
            "energy": "shallow",
            "deadline": null,
            "earliest_start": null,
            "latest_end": null,
            "deps": []
        }
    ],
    "events": [],
    "constraints": {
        "work_hours": {
            "start_at": "2024-09-15T09:00:00.000Z",
            "end_at": "2024-09-15T17:00:00.000Z"
        },
        "no_meeting_windows": [],
        "micro_break_every_min": 90,
        "micro_break_min": 15,
        "interruption_budget_min": 60,
        "focus_windows": [],
        "timezone": "UTC"
    },
    "preferences": {
        "strategy": "protect_focus",
        "objective_weights": {
            "lateness": 5,
            "fragmentation": 9,
            "context_switch": 8,
            "buffer_preservation": 9,
            "energy_alignment": 8,
            "travel_penalty": 4
        },
        "allow_splitting": true
    }
}'

SOLVE_RESPONSE=$(curl -s -w "\n%{http_code}" \
    -H "Authorization: Bearer $API_KEY" \
    -H "Content-Type: application/json" \
    -d "$TEST_REQUEST" \
    "$SERVICE_URL/schedule/solve")

SOLVE_CODE=$(echo "$SOLVE_RESPONSE" | tail -n1)
SOLVE_BODY=$(echo "$SOLVE_RESPONSE" | head -n -1)

if [ "$SOLVE_CODE" = "200" ]; then
    echo -e "${GREEN}✅ Schedule solve test passed${NC}"
    
    SOLVE_STATUS=$(echo "$SOLVE_BODY" | python3 -c "import sys, json; data=json.load(sys.stdin); print(data.get('status', 'unknown'))")
    BLOCKS_COUNT=$(echo "$SOLVE_BODY" | python3 -c "import sys, json; data=json.load(sys.stdin); print(len(data.get('blocks', [])))")
    
    echo -e "   Solve status: $SOLVE_STATUS"
    echo -e "   Blocks generated: $BLOCKS_COUNT"
else
    echo -e "${RED}❌ Schedule solve test failed (HTTP $SOLVE_CODE)${NC}"
    echo "$SOLVE_BODY"
fi

echo ""

# Test 4: Unauthenticated request (should fail)
echo -e "${YELLOW}🔒 Testing authentication (should fail)...${NC}"
UNAUTH_RESPONSE=$(curl -s -w "\n%{http_code}" "$SERVICE_URL/health")
UNAUTH_CODE=$(echo "$UNAUTH_RESPONSE" | tail -n1)

if [ "$UNAUTH_CODE" = "401" ]; then
    echo -e "${GREEN}✅ Authentication working (unauthenticated request properly rejected)${NC}"
else
    echo -e "${YELLOW}⚠️  Expected 401 for unauthenticated request, got $UNAUTH_CODE${NC}"
fi

echo ""
echo -e "${GREEN}🎉 Deployment verification complete!${NC}"
echo ""
echo -e "${YELLOW}📋 Integration steps:${NC}"
echo "1. In Day Foundry, set SOLVER_URL to: $SERVICE_URL"
echo "2. In Day Foundry, set SCHEDULER_API_KEY to: $API_KEY"
echo "3. Test the 'Compose Day' feature in the Schedule tab"
echo ""
echo -e "${GREEN}✅ df-scheduler is ready for use!${NC}"