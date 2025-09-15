#!/usr/bin/env python3
"""
Test script for performance controls in the Day Foundry Scheduler Service.
Tests instance size limits, solver time limits, and random seed configuration.
"""

import json
import sys
import time
import requests
from typing import Dict, Any

# Configuration
BASE_URL = "http://localhost:8000"
API_KEY = "test-api-key-df-scheduler-local-dev-only"

def make_request(endpoint: str, data: Dict[str, Any] = None, method: str = "GET") -> Dict[str, Any]:
    """Make an authenticated request to the scheduler service."""
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    if method == "GET":
        response = requests.get(f"{BASE_URL}{endpoint}", headers=headers)
    elif method == "POST":
        response = requests.post(f"{BASE_URL}{endpoint}", headers=headers, json=data)
    else:
        raise ValueError(f"Unsupported method: {method}")
    
    return {
        "status_code": response.status_code,
        "data": response.json() if response.status_code != 204 else None,
        "headers": dict(response.headers)
    }

def test_server_limits_endpoint():
    """Test that server limits are exposed via the strategies endpoint."""
    print("🔍 Testing server limits in /schedule/strategies endpoint...")
    
    result = make_request("/schedule/strategies")
    
    if result["status_code"] != 200:
        print(f"❌ Failed to get strategies: {result['status_code']}")
        return False
    
    data = result["data"]
    
    # Check that server_limits are present
    if "server_limits" not in data:
        print("❌ server_limits not found in response")
        return False
    
    limits = data["server_limits"]
    expected_limits = [
        "max_tasks_per_request",
        "max_events_per_request", 
        "default_solver_time_limit_ms",
        "max_solver_time_limit_ms",
        "default_random_seed"
    ]
    
    for limit in expected_limits:
        if limit not in limits:
            print(f"❌ Missing limit: {limit}")
            return False
        print(f"✅ {limit}: {limits[limit]}")
    
    print("✅ Server limits endpoint test passed")
    return True

def test_instance_size_limits():
    """Test that instance size limits are enforced."""
    print("🔍 Testing instance size limits...")
    
    # First get the current limits
    result = make_request("/schedule/strategies")
    if result["status_code"] != 200:
        print(f"❌ Failed to get server limits: {result['status_code']}")
        return False
    
    limits = result["data"]["server_limits"]
    max_tasks = limits["max_tasks_per_request"]
    max_events = limits["max_events_per_request"]
    
    print(f"📊 Current limits - Tasks: {max_tasks}, Events: {max_events}")
    
    # Test with tasks exceeding limit
    print("Testing task limit...")
    excessive_tasks = []
    for i in range(max_tasks + 1):
        excessive_tasks.append({
            "id": f"task_{i}",
            "title": f"Test Task {i}",
            "est_range": {"most": 30},
            "energy": "shallow"
        })
    
    request_data = {
        "date": "2025-01-15",
        "tasks": excessive_tasks,
        "events": [],
        "constraints": {
            "work_hours": {
                "start_at": "2025-01-15T09:00:00Z",
                "end_at": "2025-01-15T17:00:00Z"
            }
        }
    }
    
    result = make_request("/schedule/solve", request_data, "POST")
    
    if result["status_code"] != 413:
        print(f"❌ Expected 413 status code for task limit, got {result['status_code']}")
        return False
    
    if "task limit" not in result["data"]["detail"]:
        print(f"❌ Expected task limit error message, got: {result['data']['detail']}")
        return False
    
    print("✅ Task limit enforcement working")
    
    # Test with events exceeding limit
    print("Testing event limit...")
    excessive_events = []
    for i in range(max_events + 1):
        excessive_events.append({
            "id": f"event_{i}",
            "title": f"Test Event {i}",
            "start_at": f"2025-01-15T{10 + (i % 6):02d}:00:00Z",
            "end_at": f"2025-01-15T{10 + (i % 6):02d}:30:00Z"
        })
    
    request_data = {
        "date": "2025-01-15",
        "tasks": [
            {
                "id": "task_1",
                "title": "Test Task",
                "est_range": {"most": 30},
                "energy": "shallow"
            }
        ],
        "events": excessive_events,
        "constraints": {
            "work_hours": {
                "start_at": "2025-01-15T09:00:00Z",
                "end_at": "2025-01-15T17:00:00Z"
            }
        }
    }
    
    result = make_request("/schedule/solve", request_data, "POST")
    
    if result["status_code"] != 413:
        print(f"❌ Expected 413 status code for event limit, got {result['status_code']}")
        return False
    
    if "event limit" not in result["data"]["detail"]:
        print(f"❌ Expected event limit error message, got: {result['data']['detail']}")
        return False
    
    print("✅ Event limit enforcement working")
    print("✅ Instance size limits test passed")
    return True

def test_random_seed_configuration():
    """Test that random seed can be specified and defaults are applied."""
    print("🔍 Testing random seed configuration...")
    
    # Test with explicit random seed
    request_data = {
        "date": "2025-01-15",
        "tasks": [
            {
                "id": "task_1",
                "title": "Test Task",
                "est_range": {"most": 60},
                "energy": "deep"
            },
            {
                "id": "task_2", 
                "title": "Another Task",
                "est_range": {"most": 45},
                "energy": "shallow"
            }
        ],
        "events": [],
        "constraints": {
            "work_hours": {
                "start_at": "2025-01-15T09:00:00Z",
                "end_at": "2025-01-15T17:00:00Z"
            }
        },
        "random_seed": 123
    }
    
    result = make_request("/schedule/solve", request_data, "POST")
    
    if result["status_code"] != 200:
        print(f"❌ Failed to solve with explicit random seed: {result['status_code']}")
        if result["data"]:
            print(f"Error: {result['data']}")
        return False
    
    # Check that diagnostics include the seed
    diagnostics = result["data"]["diagnostics"]
    if "seed" not in diagnostics:
        print("❌ Seed not found in diagnostics")
        return False
    
    if diagnostics["seed"] != 123:
        print(f"❌ Expected seed 123, got {diagnostics['seed']}")
        return False
    
    print(f"✅ Explicit random seed working: {diagnostics['seed']}")
    
    # Test without explicit random seed (should use default)
    request_data_no_seed = request_data.copy()
    del request_data_no_seed["random_seed"]
    
    result = make_request("/schedule/solve", request_data_no_seed, "POST")
    
    if result["status_code"] != 200:
        print(f"❌ Failed to solve without explicit random seed: {result['status_code']}")
        return False
    
    diagnostics = result["data"]["diagnostics"]
    if "seed" not in diagnostics:
        print("❌ Seed not found in diagnostics for default case")
        return False
    
    # Get default seed from server limits
    limits_result = make_request("/schedule/strategies")
    default_seed = limits_result["data"]["server_limits"]["default_random_seed"]
    
    if diagnostics["seed"] != default_seed:
        print(f"❌ Expected default seed {default_seed}, got {diagnostics['seed']}")
        return False
    
    print(f"✅ Default random seed working: {diagnostics['seed']}")
    print("✅ Random seed configuration test passed")
    return True

def test_solver_time_measurement():
    """Test that solver time is properly measured and returned."""
    print("🔍 Testing solver time measurement...")
    
    request_data = {
        "date": "2025-01-15",
        "tasks": [
            {
                "id": "task_1",
                "title": "Test Task",
                "est_range": {"most": 30},
                "energy": "shallow"
            }
        ],
        "events": [],
        "constraints": {
            "work_hours": {
                "start_at": "2025-01-15T09:00:00Z",
                "end_at": "2025-01-15T17:00:00Z"
            }
        }
    }
    
    start_time = time.time()
    result = make_request("/schedule/solve", request_data, "POST")
    end_time = time.time()
    total_time_ms = (end_time - start_time) * 1000
    
    if result["status_code"] != 200:
        print(f"❌ Failed to solve: {result['status_code']}")
        return False
    
    solver_time_ms = result["data"]["solver_time_ms"]
    
    # Solver time should be positive and reasonable
    if solver_time_ms <= 0:
        print(f"❌ Invalid solver time: {solver_time_ms}")
        return False
    
    # Solver time should be less than total request time
    if solver_time_ms > total_time_ms:
        print(f"❌ Solver time ({solver_time_ms}ms) exceeds total time ({total_time_ms}ms)")
        return False
    
    print(f"✅ Solver time measurement working: {solver_time_ms}ms")
    
    # Check that diagnostics include model stats
    diagnostics = result["data"]["diagnostics"]
    required_fields = ["seed", "time_limit_ms", "model_stats"]
    
    for field in required_fields:
        if field not in diagnostics:
            print(f"❌ Missing diagnostic field: {field}")
            return False
    
    print(f"✅ Diagnostics complete: {list(diagnostics.keys())}")
    print("✅ Solver time measurement test passed")
    return True

def test_all_endpoints_with_limits():
    """Test that all endpoints enforce the performance controls."""
    print("🔍 Testing performance controls across all endpoints...")
    
    # Get current limits
    result = make_request("/schedule/strategies")
    limits = result["data"]["server_limits"]
    max_tasks = limits["max_tasks_per_request"]
    
    # Create request that exceeds limits
    excessive_tasks = []
    for i in range(max_tasks + 1):
        excessive_tasks.append({
            "id": f"task_{i}",
            "title": f"Test Task {i}",
            "est_range": {"most": 30},
            "energy": "shallow"
        })
    
    request_data = {
        "date": "2025-01-15",
        "tasks": excessive_tasks,
        "events": [],
        "constraints": {
            "work_hours": {
                "start_at": "2025-01-15T09:00:00Z",
                "end_at": "2025-01-15T17:00:00Z"
            }
        }
    }
    
    # Test all endpoints that should enforce limits
    endpoints_to_test = [
        "/optimize",
        "/schedule/solve",
        "/schedule/replan"
    ]
    
    for endpoint in endpoints_to_test:
        print(f"Testing {endpoint}...")
        result = make_request(endpoint, request_data, "POST")
        
        if result["status_code"] != 413:
            print(f"❌ {endpoint} did not enforce limits (got {result['status_code']})")
            return False
        
        print(f"✅ {endpoint} enforces limits correctly")
    
    print("✅ All endpoints enforce performance controls")
    return True

def main():
    """Run all performance control tests."""
    print("🚀 Day Foundry Scheduler Performance Controls Test Suite")
    print("=" * 60)
    
    tests = [
        test_server_limits_endpoint,
        test_instance_size_limits,
        test_random_seed_configuration,
        test_solver_time_measurement,
        test_all_endpoints_with_limits
    ]
    
    passed = 0
    total = len(tests)
    
    for test in tests:
        print()
        try:
            if test():
                passed += 1
            else:
                print(f"❌ {test.__name__} failed")
        except Exception as e:
            print(f"❌ {test.__name__} crashed: {e}")
        
        print("-" * 40)
    
    print()
    print(f"📊 Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All performance control tests passed!")
        return 0
    else:
        print("💥 Some tests failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())