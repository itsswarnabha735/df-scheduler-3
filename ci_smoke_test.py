#!/usr/bin/env python3
"""
CI Smoke Test for df-scheduler service
Runs comprehensive post-deployment validation of all critical endpoints.
"""

import os
import sys
import json
import time
import requests
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from fixtures.loader import load_fixture

@dataclass
class TestResult:
    name: str
    passed: bool
    duration_ms: int
    error: Optional[str] = None
    details: Optional[Dict[str, Any]] = None

class SmokeTestRunner:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json'
        })
        self.results: List[TestResult] = []
        self.default_timeout = int(os.getenv('DEFAULT_SOLVER_TIME_LIMIT_MS', '30000')) / 1000  # Convert to seconds
        
    def log(self, message: str, level: str = "INFO"):
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
        print(f"[{timestamp}] [{level}] {message}")
        
    def run_test(self, name: str, test_func) -> TestResult:
        """Run a single test and capture result"""
        self.log(f"Running test: {name}")
        start_time = time.time()
        
        try:
            test_func()
            duration_ms = int((time.time() - start_time) * 1000)
            result = TestResult(name=name, passed=True, duration_ms=duration_ms)
            self.log(f"✅ {name} PASSED ({duration_ms}ms)")
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            result = TestResult(name=name, passed=False, duration_ms=duration_ms, error=str(e))
            self.log(f"❌ {name} FAILED ({duration_ms}ms): {str(e)}", "ERROR")
            
        self.results.append(result)
        return result
        
    def test_health_endpoint(self):
        """Test GET /health returns 200 with version and OR-Tools availability"""
        response = self.session.get(f"{self.base_url}/health", timeout=10)
        
        if response.status_code != 200:
            raise Exception(f"Health check failed with status {response.status_code}")
            
        health_data = response.json()
        
        # Verify required fields
        required_fields = ['version', 'ortools_available']
        for field in required_fields:
            if field not in health_data:
                raise Exception(f"Health response missing required field: {field}")
                
        if not health_data.get('ortools_available'):
            raise Exception("OR-Tools is not available according to health check")
            
        self.log(f"Health check passed - Version: {health_data.get('version')}, OR-Tools: {health_data.get('ortools_available')}")
        
    def test_strategies_endpoint(self):
        """Test GET /schedule/strategies returns all five strategies and weights"""
        response = self.session.get(f"{self.base_url}/schedule/strategies", timeout=10)
        
        if response.status_code != 200:
            raise Exception(f"Strategies endpoint failed with status {response.status_code}")
            
        strategies = response.json()
        
        # Verify it's a list
        if not isinstance(strategies, list):
            raise Exception("Strategies response should be a list")
            
        # Verify we have exactly 5 strategies
        if len(strategies) != 5:
            raise Exception(f"Expected 5 strategies, got {len(strategies)}")
            
        # Verify each strategy has required fields
        expected_strategies = {
            'protect_focus', 'hit_deadlines', 'balanced', 
            'minimize_fragmentation', 'maximize_deep_work'
        }
        found_strategies = set()
        
        for strategy in strategies:
            if not isinstance(strategy, dict):
                raise Exception("Each strategy should be an object")
                
            if 'name' not in strategy:
                raise Exception("Strategy missing 'name' field")
                
            if 'weights' not in strategy:
                raise Exception(f"Strategy '{strategy['name']}' missing 'weights' field")
                
            if not isinstance(strategy['weights'], dict):
                raise Exception(f"Strategy '{strategy['name']}' weights should be an object")
                
            found_strategies.add(strategy['name'])
            
        # Verify all expected strategies are present
        missing = expected_strategies - found_strategies
        if missing:
            raise Exception(f"Missing expected strategies: {missing}")
            
        self.log(f"Strategies endpoint passed - Found all 5 strategies: {sorted(found_strategies)}")
        
    def test_solve_feasible(self):
        """Test POST /schedule/solve with a small fixture → expect FEASIBLE or OPTIMAL"""
        try:
            # Load simple fixture
            fixture = load_fixture('simple_day')
        except Exception as e:
            raise Exception(f"Failed to load simple_day fixture: {e}")
            
        response = self.session.post(
            f"{self.base_url}/schedule/solve",
            json=fixture,
            timeout=self.default_timeout + 5  # Add 5s buffer for network
        )
        
        if response.status_code != 200:
            raise Exception(f"Solve endpoint failed with status {response.status_code}: {response.text}")
            
        result = response.json()
        
        # Verify response structure
        if 'status' not in result:
            raise Exception("Solve response missing 'status' field")
            
        status = result['status']
        if status not in ['FEASIBLE', 'OPTIMAL']:
            raise Exception(f"Expected FEASIBLE or OPTIMAL status for simple fixture, got: {status}")
            
        # Verify we have a schedule
        if 'schedule' not in result:
            raise Exception("Solve response missing 'schedule' field")
            
        schedule = result['schedule']
        if not isinstance(schedule, list):
            raise Exception("Schedule should be a list")
            
        if len(schedule) == 0:
            raise Exception("Schedule should not be empty for feasible solution")
            
        self.log(f"Feasible solve test passed - Status: {status}, Schedule blocks: {len(schedule)}")
        
    def test_solve_infeasible(self):
        """Test POST /schedule/solve with an infeasible fixture → expect INFEASIBLE with conflicts"""
        try:
            # Load infeasible fixture
            fixture = load_fixture('infeasible_day')
        except Exception as e:
            raise Exception(f"Failed to load infeasible_day fixture: {e}")
            
        response = self.session.post(
            f"{self.base_url}/schedule/solve",
            json=fixture,
            timeout=self.default_timeout + 5  # Add 5s buffer for network
        )
        
        if response.status_code != 200:
            raise Exception(f"Solve endpoint failed with status {response.status_code}: {response.text}")
            
        result = response.json()
        
        # Verify response structure
        if 'status' not in result:
            raise Exception("Solve response missing 'status' field")
            
        status = result['status']
        if status != 'INFEASIBLE':
            raise Exception(f"Expected INFEASIBLE status for infeasible fixture, got: {status}")
            
        # Verify we have conflicts
        if 'conflicts' not in result:
            raise Exception("Infeasible response missing 'conflicts' field")
            
        conflicts = result['conflicts']
        if not isinstance(conflicts, list):
            raise Exception("Conflicts should be a list")
            
        if len(conflicts) == 0:
            raise Exception("Conflicts array should not be empty for infeasible solution")
            
        # Verify each conflict has required structure
        for i, conflict in enumerate(conflicts):
            if not isinstance(conflict, dict):
                raise Exception(f"Conflict {i} should be an object")
                
            required_fields = ['type', 'description']
            for field in required_fields:
                if field not in conflict:
                    raise Exception(f"Conflict {i} missing required field: {field}")
                    
        self.log(f"Infeasible solve test passed - Status: {status}, Conflicts found: {len(conflicts)}")
        
    def test_replan_strategies(self):
        """Test POST /schedule/replan with protect_focus and hit_deadlines strategies"""
        try:
            # Load a fixture that can be replanned
            fixture = load_fixture('simple_day')
        except Exception as e:
            raise Exception(f"Failed to load simple_day fixture: {e}")
            
        # Test protect_focus strategy
        self._test_replan_strategy(fixture, 'protect_focus')
        
        # Test hit_deadlines strategy  
        self._test_replan_strategy(fixture, 'hit_deadlines')
        
    def _test_replan_strategy(self, fixture: Dict[str, Any], strategy: str):
        """Test a specific replan strategy"""
        replan_request = {
            **fixture,
            'strategy': strategy
        }
        
        response = self.session.post(
            f"{self.base_url}/schedule/replan",
            json=replan_request,
            timeout=self.default_timeout + 5
        )
        
        if response.status_code != 200:
            raise Exception(f"Replan endpoint failed for {strategy} with status {response.status_code}: {response.text}")
            
        result = response.json()
        
        # Verify response structure
        required_fields = ['status', 'strategy_used', 'schedule']
        for field in required_fields:
            if field not in result:
                raise Exception(f"Replan response missing '{field}' field")
                
        # Verify strategy was applied
        if result['strategy_used'] != strategy:
            raise Exception(f"Expected strategy_used to be '{strategy}', got '{result['strategy_used']}'")
            
        # Verify we have a schedule
        schedule = result['schedule']
        if not isinstance(schedule, list):
            raise Exception("Replan schedule should be a list")
            
        self.log(f"Replan test passed for {strategy} - Status: {result['status']}, Blocks: {len(schedule)}")
        
    def run_all_tests(self) -> bool:
        """Run all smoke tests and return True if all pass"""
        self.log("Starting CI smoke test suite for df-scheduler")
        self.log(f"Target URL: {self.base_url}")
        self.log(f"Solver timeout: {self.default_timeout}s")
        
        # Define all tests
        tests = [
            ("Health Endpoint", self.test_health_endpoint),
            ("Strategies Endpoint", self.test_strategies_endpoint),
            ("Solve Feasible", self.test_solve_feasible),
            ("Solve Infeasible", self.test_solve_infeasible),
            ("Replan Strategies", self.test_replan_strategies),
        ]
        
        # Run each test
        for test_name, test_func in tests:
            self.run_test(test_name, test_func)
            
        # Print summary
        self.print_summary()
        
        # Return whether all tests passed
        return all(result.passed for result in self.results)
        
    def print_summary(self):
        """Print test results summary"""
        total_tests = len(self.results)
        passed_tests = sum(1 for r in self.results if r.passed)
        failed_tests = total_tests - passed_tests
        total_duration = sum(r.duration_ms for r in self.results)
        
        self.log("=" * 60)
        self.log("SMOKE TEST SUMMARY")
        self.log("=" * 60)
        self.log(f"Total tests: {total_tests}")
        self.log(f"Passed: {passed_tests}")
        self.log(f"Failed: {failed_tests}")
        self.log(f"Total duration: {total_duration}ms")
        self.log("=" * 60)
        
        if failed_tests > 0:
            self.log("FAILED TESTS:")
            for result in self.results:
                if not result.passed:
                    self.log(f"❌ {result.name}: {result.error}")
                    
        self.log("DETAILED RESULTS:")
        for result in self.results:
            status = "✅ PASS" if result.passed else "❌ FAIL"
            self.log(f"{status} {result.name} ({result.duration_ms}ms)")
            
def main():
    """Main entry point for CI smoke test"""
    # Get configuration from environment
    base_url = os.getenv('DF_SCHEDULER_URL')
    api_key = os.getenv('DF_SCHEDULER_API_KEY')
    
    if not base_url:
        print("ERROR: DF_SCHEDULER_URL environment variable is required")
        sys.exit(1)
        
    if not api_key:
        print("ERROR: DF_SCHEDULER_API_KEY environment variable is required") 
        sys.exit(1)
        
    # Run smoke tests
    runner = SmokeTestRunner(base_url, api_key)
    
    try:
        success = runner.run_all_tests()
        
        if success:
            print("\n🎉 All smoke tests PASSED! Service is ready for production.")
            sys.exit(0)
        else:
            print("\n💥 Some smoke tests FAILED! Do not deploy to production.")
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\n⚠️ Smoke tests interrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n💥 Smoke test runner failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()