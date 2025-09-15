#!/usr/bin/env python3
"""
Test script to demonstrate using custom objective weights in scheduling requests.
"""

import json
import requests
import os
from datetime import datetime, timedelta

def test_custom_weights():
    """Test scheduling with custom objective weights."""
    
    # Get API key from environment
    api_key = os.getenv('SCHEDULER_API_KEY')
    if not api_key:
        print("Error: SCHEDULER_API_KEY environment variable not set")
        return
    
    # Configuration
    base_url = os.getenv('SCHEDULER_BASE_URL', 'http://localhost:8000')
    
    print(f"Testing custom weights at {base_url}")
    print(f"Using API key: {api_key[:10]}...")
    
    # Create test request with custom weights
    tomorrow = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
    work_start = f"{tomorrow}T09:00:00Z"
    work_end = f"{tomorrow}T17:00:00Z"
    
    # Test request with custom weights (emphasis on minimizing fragmentation)
    request_data = {
        "date": tomorrow,
        "tasks": [
            {
                "id": "task1",
                "title": "Deep work on project",
                "est_range": {"most": 180},  # 3 hours
                "energy": "deep",
                "deadline": f"{tomorrow}T16:00:00Z"
            },
            {
                "id": "task2", 
                "title": "Email processing",
                "est_range": {"most": 60},  # 1 hour
                "energy": "shallow"
            },
            {
                "id": "task3",
                "title": "Team meeting prep",
                "est_range": {"most": 45},  # 45 minutes
                "energy": "shallow",
                "deadline": f"{tomorrow}T14:00:00Z"
            }
        ],
        "events": [
            {
                "id": "meeting1",
                "title": "Team standup",
                "start_at": f"{tomorrow}T10:00:00Z",
                "end_at": f"{tomorrow}T10:30:00Z"
            }
        ],
        "constraints": {
            "work_hours": {
                "start_at": work_start,
                "end_at": work_end
            },
            "focus_windows": [
                {
                    "start_at": f"{tomorrow}T09:00:00Z",
                    "end_at": f"{tomorrow}T12:00:00Z"
                }
            ]
        },
        "preferences": {
            "strategy": "protect_focus",
            "allow_splitting": True,
            # Custom weights - heavily penalize fragmentation
            "objective_weights": {
                "lateness": 7,
                "fragmentation": 10,  # Maximum penalty for splitting
                "context_switch": 8,
                "buffer_preservation": 9,
                "energy_alignment": 10,  # Maximum reward for energy alignment
                "travel_penalty": 2
            }
        }
    }
    
    try:
        print(f"\n=== Test 1: Custom weights (anti-fragmentation) ===")
        response = requests.post(
            f"{base_url}/schedule/solve",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=request_data
        )
        
        print(f"Response status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"Status: {result['status']}")
            print(f"Strategy used: {result['strategy_used']}")
            print(f"Solver time: {result['solver_time_ms']:.2f}ms")
            print(f"Blocks scheduled: {len(result['blocks'])}")
            
            # Show objective scores
            scores = result['objective_scores']
            print(f"\nObjective Scores:")
            for score_name, score_value in scores.items():
                print(f"  {score_name}: {score_value}")
            
            # Show scheduled blocks
            print(f"\nScheduled Blocks:")
            for i, block in enumerate(result['blocks']):
                start_time = datetime.fromisoformat(block['start_at'].replace('Z', '+00:00'))
                end_time = datetime.fromisoformat(block['end_at'].replace('Z', '+00:00'))
                print(f"  {i+1}. {block['block_type']} - {start_time.strftime('%H:%M')} to {end_time.strftime('%H:%M')}")
                print(f"      {block['rationale']}")
        else:
            print(f"Error: {response.text}")
        
        # Test 2: Different strategy with different custom weights
        print(f"\n=== Test 2: Custom weights (deadline-focused) ===")
        request_data["preferences"]["strategy"] = "hit_deadlines"
        request_data["preferences"]["objective_weights"] = {
            "lateness": 10,  # Maximum penalty for lateness
            "fragmentation": 3,  # Allow more fragmentation
            "context_switch": 2,
            "buffer_preservation": 4,
            "energy_alignment": 5,
            "travel_penalty": 1
        }
        
        response = requests.post(
            f"{base_url}/schedule/solve",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=request_data
        )
        
        print(f"Response status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"Status: {result['status']}")
            print(f"Strategy used: {result['strategy_used']}")
            print(f"Solver time: {result['solver_time_ms']:.2f}ms")
            print(f"Blocks scheduled: {len(result['blocks'])}")
            
            # Show objective scores for comparison
            scores = result['objective_scores']
            print(f"\nObjective Scores:")
            for score_name, score_value in scores.items():
                print(f"  {score_name}: {score_value}")
        else:
            print(f"Error: {response.text}")
    
    except requests.exceptions.RequestException as e:
        print(f"Request failed: {e}")
    except Exception as e:
        print(f"Test failed: {e}")

if __name__ == "__main__":
    test_custom_weights()