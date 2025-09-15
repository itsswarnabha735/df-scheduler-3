#!/usr/bin/env python3
"""
CLI tool for running df-scheduler self-tests.
Can be used for development testing without requiring the full API setup.
"""

import asyncio
import time
import sys
import json
from typing import Dict, Any
from pathlib import Path

# Add the app directory to the path so we can import modules
sys.path.insert(0, str(Path(__file__).parent / "app"))

from app.scheduler import ScheduleOptimizer
from app.config import Settings
from fixtures.loader import get_all_test_cases


class SelfTestRunner:
    """CLI self-test runner for df-scheduler."""
    
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.optimizer = ScheduleOptimizer()
        self.settings = Settings()
    
    def _apply_solver_config(self, solve_request):
        """Apply server configuration to solve request."""
        # Set random seed if not specified
        if solve_request.random_seed is None:
            solve_request.random_seed = self.settings.default_random_seed
        
        return solve_request
    
    def run_all_tests(self) -> Dict[str, Any]:
        """Run all fixture tests and return results."""
        print("🔬 Running df-scheduler self-tests...")
        print(f"   OR-Tools version: {self._get_ortools_version()}")
        print(f"   Verbose mode: {self.verbose}")
        print()
        
        test_start_time = time.time()
        test_results = []
        summary_stats = {
            'total_tests': 0,
            'passed_tests': 0,
            'failed_tests': 0,
            'optimal_solutions': 0,
            'feasible_solutions': 0,
            'infeasible_solutions': 0,
            'total_solver_time_ms': 0.0,
            'avg_solver_time_ms': 0.0,
            'min_solver_time_ms': float('inf'),
            'max_solver_time_ms': 0.0
        }
        
        try:
            # Get test cases
            test_cases = get_all_test_cases()
            summary_stats['total_tests'] = len(test_cases)
            
            if not test_cases:
                print("❌ No test cases found!")
                return {'error': 'No test cases available'}
            
            print(f"📋 Found {len(test_cases)} test cases:")
            for i, test_case in enumerate(test_cases, 1):
                metadata = test_case['metadata']
                print(f"   {i}. {metadata['name']} - {metadata['description']}")
            print()
            
            # Run each test case
            for i, test_case in enumerate(test_cases, 1):
                fixture_id = test_case['fixture_id']
                metadata = test_case['metadata']
                solve_request = test_case['solve_request']
                expected = metadata.get('expected_outcome', {})
                
                print(f"🧪 Test {i}/{len(test_cases)}: {metadata['name']}")
                print(f"   Description: {metadata['description']}")
                
                test_result = {
                    'fixture_id': fixture_id,
                    'name': metadata['name'],
                    'description': metadata['description'],
                    'status': 'unknown',
                    'passed': False,
                    'solver_time_ms': 0.0,
                    'solver_status': 'UNKNOWN',
                    'blocks_count': 0,
                    'conflicts_count': 0,
                    'errors': [],
                    'warnings': []
                }
                
                try:
                    # Apply server configuration
                    solve_request = self._apply_solver_config(solve_request)
                    
                    # Run optimization
                    solve_start = time.time()
                    result = self.optimizer.solve_comprehensive(solve_request)
                    solve_time_ms = (time.time() - solve_start) * 1000
                    
                    # Record timing
                    test_result['solver_time_ms'] = solve_time_ms
                    test_result['solver_status'] = result.status.value
                    test_result['blocks_count'] = len(result.blocks)
                    test_result['conflicts_count'] = len(result.conflicts) if result.conflicts else 0
                    
                    # Update summary stats
                    summary_stats['total_solver_time_ms'] += solve_time_ms
                    summary_stats['min_solver_time_ms'] = min(summary_stats['min_solver_time_ms'], solve_time_ms)
                    summary_stats['max_solver_time_ms'] = max(summary_stats['max_solver_time_ms'], solve_time_ms)
                    
                    if result.status.value == 'OPTIMAL':
                        summary_stats['optimal_solutions'] += 1
                    elif result.status.value == 'FEASIBLE':
                        summary_stats['feasible_solutions'] += 1
                    elif result.status.value == 'INFEASIBLE':
                        summary_stats['infeasible_solutions'] += 1
                    
                    # Print basic results
                    print(f"   Status: {result.status.value} in {solve_time_ms:.1f}ms")
                    print(f"   Blocks: {len(result.blocks)}, Conflicts: {len(result.conflicts) if result.conflicts else 0}")
                    
                    # Validate against expectations
                    test_passed = True
                    
                    # Check expected status
                    if 'status' in expected:
                        if result.status.value != expected['status']:
                            error_msg = f"Expected status {expected['status']}, got {result.status.value}"
                            test_result['errors'].append(error_msg)
                            print(f"   ❌ {error_msg}")
                            test_passed = False
                        else:
                            print(f"   ✅ Status matches expected: {result.status.value}")
                    
                    # Check expected scheduling success
                    if 'should_schedule_all_tasks' in expected:
                        scheduled_task_ids = set()
                        for block in result.blocks:
                            if block.task_id:
                                scheduled_task_ids.add(block.task_id)
                        
                        all_scheduled = len(scheduled_task_ids) == len(solve_request.tasks)
                        if expected['should_schedule_all_tasks'] != all_scheduled:
                            error_msg = (f"Expected all tasks scheduled: {expected['should_schedule_all_tasks']}, "
                                       f"got: {all_scheduled} ({len(scheduled_task_ids)}/{len(solve_request.tasks)} tasks)")
                            test_result['errors'].append(error_msg)
                            print(f"   ❌ {error_msg}")
                            test_passed = False
                        else:
                            print(f"   ✅ Task scheduling matches expected: {all_scheduled}")
                    
                    # Check conflicts for infeasible cases
                    if 'conflicts_expected' in expected and expected['conflicts_expected']:
                        if not result.conflicts or len(result.conflicts) == 0:
                            error_msg = "Expected conflicts but none were returned"
                            test_result['errors'].append(error_msg)
                            print(f"   ❌ {error_msg}")
                            test_passed = False
                        else:
                            print(f"   ✅ Conflicts detected as expected: {len(result.conflicts)}")
                    
                    # Show verbose details if requested
                    if self.verbose:
                        print(f"   📊 Objective Scores:")
                        scores = result.objective_scores
                        print(f"      Lateness: {scores.lateness:.2f}")
                        print(f"      Fragmentation: {scores.fragmentation:.2f}")
                        print(f"      Context Switch: {scores.context_switch:.2f}")
                        print(f"      Total Score: {scores.total_score:.2f}")
                        
                        if result.blocks:
                            print(f"   📅 First 5 blocks:")
                            for j, block in enumerate(result.blocks[:5]):
                                print(f"      {j+1}. {block.block_type.value}: {block.start_at} - {block.end_at}")
                                if block.task_id:
                                    print(f"         Task: {block.task_id}")
                        
                        if result.conflicts:
                            print(f"   ⚠️  Conflicts:")
                            for conflict in result.conflicts[:3]:
                                print(f"      {conflict.kind.value}: {conflict.human_hint}")
                    
                    test_result['passed'] = test_passed
                    test_result['status'] = 'passed' if test_passed else 'failed'
                    
                    if test_passed:
                        summary_stats['passed_tests'] += 1
                        print(f"   ✅ Test PASSED")
                    else:
                        summary_stats['failed_tests'] += 1
                        print(f"   ❌ Test FAILED")
                    
                except Exception as e:
                    test_result['status'] = 'error'
                    test_result['passed'] = False
                    test_result['errors'].append(f"Solver error: {str(e)}")
                    summary_stats['failed_tests'] += 1
                    print(f"   💥 Test ERROR: {str(e)}")
                
                test_results.append(test_result)
                print()
            
            # Calculate summary statistics
            if summary_stats['total_tests'] > 0:
                summary_stats['avg_solver_time_ms'] = (
                    summary_stats['total_solver_time_ms'] / summary_stats['total_tests']
                )
                
                if summary_stats['min_solver_time_ms'] == float('inf'):
                    summary_stats['min_solver_time_ms'] = 0.0
            
            # Print summary
            total_test_time_ms = (time.time() - test_start_time) * 1000
            overall_passed = summary_stats['failed_tests'] == 0
            
            print("📊 Test Summary:")
            print(f"   Overall Status: {'✅ PASSED' if overall_passed else '❌ FAILED'}")
            print(f"   Total Tests: {summary_stats['total_tests']}")
            print(f"   Passed: {summary_stats['passed_tests']}")
            print(f"   Failed: {summary_stats['failed_tests']}")
            print(f"   Test Suite Time: {total_test_time_ms:.1f}ms")
            print()
            print(f"📈 Solver Performance:")
            print(f"   Optimal Solutions: {summary_stats['optimal_solutions']}")
            print(f"   Feasible Solutions: {summary_stats['feasible_solutions']}")
            print(f"   Infeasible Solutions: {summary_stats['infeasible_solutions']}")
            print(f"   Average Solver Time: {summary_stats['avg_solver_time_ms']:.1f}ms")
            print(f"   Min Solver Time: {summary_stats['min_solver_time_ms']:.1f}ms")
            print(f"   Max Solver Time: {summary_stats['max_solver_time_ms']:.1f}ms")
            
            return {
                'overall_status': 'PASSED' if overall_passed else 'FAILED',
                'test_suite_time_ms': round(total_test_time_ms, 2),
                'summary': summary_stats,
                'test_results': test_results
            }
            
        except Exception as e:
            print(f"💥 Fatal error during test execution: {e}")
            return {'error': str(e)}
    
    def _get_ortools_version(self) -> str:
        """Get OR-Tools version."""
        try:
            import ortools
            return getattr(ortools, '__version__', 'unknown')
        except (ImportError, AttributeError):
            return 'unknown'


def main():
    """Main CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Run df-scheduler self-tests')
    parser.add_argument(
        '--verbose', '-v', 
        action='store_true', 
        help='Enable verbose output with detailed solver results'
    )
    parser.add_argument(
        '--json', '-j',
        action='store_true',
        help='Output results in JSON format'
    )
    
    args = parser.parse_args()
    
    try:
        runner = SelfTestRunner(verbose=args.verbose)
        results = runner.run_all_tests()
        
        if args.json:
            print(json.dumps(results, indent=2, default=str))
        
        # Exit with appropriate code
        if 'error' in results:
            sys.exit(1)
        elif results.get('overall_status') == 'PASSED':
            sys.exit(0)
        else:
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\n🛑 Tests interrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"💥 Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()