#!/usr/bin/env python3
"""
Test script to verify the strategies endpoint returns the correct objective weights.
"""

import json
import requests
import os
from pprint import pprint

def test_strategies_endpoint():
    """Test the /schedule/strategies endpoint."""
    
    # Get API key from environment
    api_key = os.getenv('SCHEDULER_API_KEY')
    if not api_key:
        print("Error: SCHEDULER_API_KEY environment variable not set")
        return
    
    # Configuration
    base_url = os.getenv('SCHEDULER_BASE_URL', 'http://localhost:8000')
    
    print(f"Testing strategies endpoint at {base_url}")
    print(f"Using API key: {api_key[:10]}...")
    
    try:
        # Test the strategies endpoint
        response = requests.get(
            f"{base_url}/schedule/strategies",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
        )
        
        print(f"\nResponse status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("\n=== Strategies Response ===")
            
            # Check if strategies are present
            if "strategies" in data:
                for strategy_name, strategy_info in data["strategies"].items():
                    print(f"\n{strategy_name.upper()}:")
                    print(f"  Name: {strategy_info['name']}")
                    print(f"  Description: {strategy_info['description']}")
                    print(f"  Objective Weights:")
                    for weight_name, weight_value in strategy_info['objective_weights'].items():
                        print(f"    {weight_name}: {weight_value}")
                    print(f"  Use Cases: {', '.join(strategy_info['use_cases'])}")
            
            # Check weight override information
            if "weight_override_info" in data:
                print(f"\n=== Weight Override Info ===")
                override_info = data["weight_override_info"]
                print(f"Description: {override_info['description']}")
                print(f"Weight Ranges:")
                for weight, description in override_info['weight_ranges'].items():
                    print(f"  {weight}: {description}")
                print(f"Example Override: {json.dumps(override_info['example_override'], indent=2)}")
            
            # Verify the expected weights for each strategy
            expected_weights = {
                "protect_focus": {
                    "lateness": 5, "fragmentation": 9, "context_switch": 8,
                    "buffer_preservation": 9, "energy_alignment": 8, "travel_penalty": 4
                },
                "hit_deadlines": {
                    "lateness": 10, "fragmentation": 5, "context_switch": 4,
                    "buffer_preservation": 6, "energy_alignment": 5, "travel_penalty": 3
                },
                "minimize_switches": {
                    "lateness": 6, "fragmentation": 7, "context_switch": 10,
                    "buffer_preservation": 7, "energy_alignment": 6, "travel_penalty": 4
                },
                "energy_match": {
                    "lateness": 6, "fragmentation": 6, "context_switch": 6,
                    "buffer_preservation": 6, "energy_alignment": 10, "travel_penalty": 3
                },
                "travel_smart": {
                    "lateness": 6, "fragmentation": 6, "context_switch": 6,
                    "buffer_preservation": 6, "energy_alignment": 6, "travel_penalty": 9
                }
            }
            
            print(f"\n=== Validation ===")
            validation_passed = True
            
            for strategy_name, expected in expected_weights.items():
                if strategy_name in data["strategies"]:
                    actual = data["strategies"][strategy_name]["objective_weights"]
                    for weight_name, expected_value in expected.items():
                        if weight_name in actual:
                            if actual[weight_name] == expected_value:
                                print(f"✓ {strategy_name}.{weight_name}: {actual[weight_name]} (correct)")
                            else:
                                print(f"✗ {strategy_name}.{weight_name}: expected {expected_value}, got {actual[weight_name]}")
                                validation_passed = False
                        else:
                            print(f"✗ {strategy_name}.{weight_name}: missing")
                            validation_passed = False
                else:
                    print(f"✗ Strategy {strategy_name}: missing")
                    validation_passed = False
            
            # Check server limits
            if "server_limits" in data:
                print(f"\n=== Server Limits ===\")
                limits = data["server_limits"]
                expected_limits = [
                    "max_segments_deep", "max_segments_shallow",
                    "default_solver_time_limit_ms", "max_solver_time_limit_ms",
                    "max_tasks_per_request", "max_events_per_request",
                    "default_random_seed", "default_avg_travel_kmh",
                    "micro_break_every_min", "micro_break_min"
                ]
                
                for limit in expected_limits:
                    if limit in limits:
                        print(f"✓ {limit}: {limits[limit]}")
                    else:
                        print(f"✗ {limit}: missing")
                        validation_passed = False
            else:
                print(f"\n✗ server_limits section missing")
                validation_passed = False
            
            if validation_passed:
                print(f"\n🎉 All objective weights and server limits are correctly configured!")
            else:
                print(f"\n❌ Some configuration is incorrect.")
            
        else:
            print(f"Error: {response.text}")
    
    except requests.exceptions.RequestException as e:
        print(f"Request failed: {e}")
    except Exception as e:
        print(f"Test failed: {e}")

def test_performance_controls():
    """Test performance controls functionality."""
    api_key = os.getenv('SCHEDULER_API_KEY')
    if not api_key:
        print("Error: SCHEDULER_API_KEY environment variable not set")
        return
    
    base_url = os.getenv('SCHEDULER_BASE_URL', 'http://localhost:8000')
    
    print(f"\n=== Testing Performance Controls ===")
    
    try:
        # First get the current limits
        response = requests.get(
            f"{base_url}/schedule/strategies",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
        )
        
        if response.status_code != 200:
            print(f"❌ Failed to get server limits: {response.status_code}")
            return
        
        limits = response.json()["server_limits"]
        max_tasks = limits["max_tasks_per_request"]
        max_events = limits["max_events_per_request"]
        
        print(f"Current limits - Tasks: {max_tasks}, Events: {max_events}")
        
        # Test with tasks exceeding limit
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
        
        response = requests.post(
            f"{base_url}/schedule/solve",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=request_data
        )
        
        if response.status_code == 413:
            print("✓ Task limit enforcement working")
        else:
            print(f"✗ Expected 413 for task limit, got {response.status_code}")
        
        # Test with events exceeding limit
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
        
        response = requests.post(
            f"{base_url}/schedule/solve",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=request_data
        )
        
        if response.status_code == 413:
            print("✓ Event limit enforcement working")
        else:
            print(f"✗ Expected 413 for event limit, got {response.status_code}")
        
        # Test random seed configuration
        request_data = {
            "date": "2025-01-15",
            "tasks": [
                {
                    "id": "task_1",
                    "title": "Test Task",
                    "est_range": {"most": 60},
                    "energy": "deep"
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
        
        response = requests.post(
            f"{base_url}/schedule/solve",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=request_data
        )
        
        if response.status_code == 200:
            data = response.json()
            if "diagnostics" in data and "seed" in data["diagnostics"]:
                if data["diagnostics"]["seed"] == 123:
                    print("✓ Random seed configuration working")
                else:
                    print(f"✗ Expected seed 123, got {data['diagnostics']['seed']}")
            else:
                print("✗ Diagnostics or seed missing from response")
        else:
            print(f"✗ Failed to test random seed: {response.status_code}")
        
        print("Performance controls testing completed")
        
    except Exception as e:
        print(f"Performance controls test failed: {e}")

if __name__ == "__main__":
    test_strategies_endpoint()
    test_performance_controls()