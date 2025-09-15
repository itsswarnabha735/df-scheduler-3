#!/usr/bin/env python3
"""
Test script for enhanced security features of the df-scheduler service.
Tests authentication, rate limiting, and CORS functionality.
"""

import requests
import time
import json
from typing import Dict, Any
import os


class SecurityTester:
    """Test the security features of the df-scheduler service."""
    
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json'
        }
    
    def test_authentication(self) -> Dict[str, Any]:
        """Test authentication requirements."""
        print("🔐 Testing Authentication...")
        results = {}
        
        # Test 1: No Authorization header
        try:
            response = requests.get(f"{self.base_url}/", timeout=10)
            results['no_auth'] = {
                'status_code': response.status_code,
                'expected': 401,
                'passed': response.status_code == 401
            }
            print(f"   No auth header: {response.status_code} (expected 401) - {'✅' if response.status_code == 401 else '❌'}")
        except Exception as e:
            results['no_auth'] = {'error': str(e), 'passed': False}
            print(f"   No auth header: ERROR - {e}")
        
        # Test 2: Invalid API key
        try:
            invalid_headers = {'Authorization': 'Bearer invalid-key-123'}
            response = requests.get(f"{self.base_url}/", headers=invalid_headers, timeout=10)
            results['invalid_auth'] = {
                'status_code': response.status_code,
                'expected': 401,
                'passed': response.status_code == 401
            }
            print(f"   Invalid key: {response.status_code} (expected 401) - {'✅' if response.status_code == 401 else '❌'}")
        except Exception as e:
            results['invalid_auth'] = {'error': str(e), 'passed': False}
            print(f"   Invalid key: ERROR - {e}")
        
        # Test 3: Valid API key
        try:
            response = requests.get(f"{self.base_url}/", headers=self.headers, timeout=10)
            results['valid_auth'] = {
                'status_code': response.status_code,
                'expected': 200,
                'passed': response.status_code == 200
            }
            print(f"   Valid key: {response.status_code} (expected 200) - {'✅' if response.status_code == 200 else '❌'}")
        except Exception as e:
            results['valid_auth'] = {'error': str(e), 'passed': False}
            print(f"   Valid key: ERROR - {e}")
        
        return results
    
    def test_rate_limiting(self) -> Dict[str, Any]:
        """Test rate limiting functionality."""
        print("🚦 Testing Rate Limiting...")
        results = {}
        
        # First, get current rate limit status
        try:
            response = requests.get(f"{self.base_url}/security/status", headers=self.headers, timeout=10)
            if response.status_code == 200:
                status_data = response.json()
                rate_config = status_data.get('rate_limiting', {})
                per_minute_limit = rate_config.get('per_minute_limit', 60)
                burst_limit = rate_config.get('burst_limit', 20)
                
                print(f"   Rate limits: {per_minute_limit}/min, burst: {burst_limit}")
                
                # Test rapid requests (should hit burst limit)
                rapid_requests = min(burst_limit + 5, 25)  # Don't overwhelm the server
                success_count = 0
                rate_limited_count = 0
                
                print(f"   Making {rapid_requests} rapid requests...")
                for i in range(rapid_requests):
                    try:
                        resp = requests.get(f"{self.base_url}/health", headers=self.headers, timeout=5)
                        if resp.status_code == 200:
                            success_count += 1
                        elif resp.status_code == 429:
                            rate_limited_count += 1
                        time.sleep(0.1)  # Small delay between requests
                    except Exception as e:
                        print(f"     Request {i+1} failed: {e}")
                
                results['rate_limiting'] = {
                    'rapid_requests_made': rapid_requests,
                    'successful_requests': success_count,
                    'rate_limited_requests': rate_limited_count,
                    'rate_limiting_active': rate_limited_count > 0,
                    'passed': rate_limited_count > 0  # Should hit rate limit
                }
                
                print(f"   Successful: {success_count}, Rate limited: {rate_limited_count}")
                print(f"   Rate limiting working: {'✅' if rate_limited_count > 0 else '❌'}")
                
            else:
                results['rate_limiting'] = {'error': f'Could not get rate limit status: {response.status_code}', 'passed': False}
                
        except Exception as e:
            results['rate_limiting'] = {'error': str(e), 'passed': False}
            print(f"   Rate limiting test: ERROR - {e}")
        
        return results
    
    def test_cors(self) -> Dict[str, Any]:
        """Test CORS functionality."""
        print("🌐 Testing CORS...")
        results = {}
        
        # Test 1: Allowed origin
        try:
            allowed_headers = {**self.headers, 'Origin': 'https://dayFoundry.app'}
            response = requests.get(f"{self.base_url}/", headers=allowed_headers, timeout=10)
            
            cors_headers = {
                'access-control-allow-origin': response.headers.get('access-control-allow-origin'),
                'access-control-allow-credentials': response.headers.get('access-control-allow-credentials')
            }
            
            results['allowed_origin'] = {
                'status_code': response.status_code,
                'cors_headers': cors_headers,
                'passed': response.status_code == 200
            }
            print(f"   Allowed origin: {response.status_code} - {'✅' if response.status_code == 200 else '❌'}")
            
        except Exception as e:
            results['allowed_origin'] = {'error': str(e), 'passed': False}
            print(f"   Allowed origin: ERROR - {e}")
        
        # Test 2: Preflight request
        try:
            preflight_headers = {
                'Origin': 'https://dayFoundry.app',
                'Access-Control-Request-Method': 'POST',
                'Access-Control-Request-Headers': 'Authorization, Content-Type'
            }
            response = requests.options(f"{self.base_url}/schedule/solve", headers=preflight_headers, timeout=10)
            
            results['preflight'] = {
                'status_code': response.status_code,
                'cors_headers': dict(response.headers),
                'passed': response.status_code in [200, 204]
            }
            print(f"   Preflight request: {response.status_code} - {'✅' if response.status_code in [200, 204] else '❌'}")
            
        except Exception as e:
            results['preflight'] = {'error': str(e), 'passed': False}
            print(f"   Preflight request: ERROR - {e}")
        
        return results
    
    def test_security_headers(self) -> Dict[str, Any]:
        """Test security headers."""
        print("🛡️  Testing Security Headers...")
        results = {}
        
        try:
            response = requests.get(f"{self.base_url}/", headers=self.headers, timeout=10)
            
            expected_headers = {
                'x-content-type-options': 'nosniff',
                'x-frame-options': 'DENY',
                'x-xss-protection': '1; mode=block',
                'referrer-policy': 'strict-origin-when-cross-origin'
            }
            
            headers_present = {}
            for header, expected_value in expected_headers.items():
                actual_value = response.headers.get(header, '').lower()
                expected_lower = expected_value.lower()
                headers_present[header] = {
                    'present': bool(actual_value),
                    'correct_value': actual_value == expected_lower,
                    'actual': response.headers.get(header),
                    'expected': expected_value
                }
            
            all_headers_correct = all(
                h['present'] and h['correct_value'] 
                for h in headers_present.values()
            )
            
            results['security_headers'] = {
                'headers': headers_present,
                'all_correct': all_headers_correct,
                'passed': all_headers_correct
            }
            
            print(f"   Security headers: {'✅' if all_headers_correct else '❌'}")
            for header, info in headers_present.items():
                status = '✅' if info['present'] and info['correct_value'] else '❌'
                print(f"     {header}: {status}")
                
        except Exception as e:
            results['security_headers'] = {'error': str(e), 'passed': False}
            print(f"   Security headers: ERROR - {e}")
        
        return results
    
    def run_all_tests(self) -> Dict[str, Any]:
        """Run all security tests."""
        print("🚀 Starting Security Test Suite for df-scheduler")
        print(f"   Base URL: {self.base_url}")
        print(f"   API Key: {self.api_key[:8]}...")
        print()
        
        results = {
            'authentication': self.test_authentication(),
            'rate_limiting': self.test_rate_limiting(),
            'cors': self.test_cors(),
            'security_headers': self.test_security_headers()
        }
        
        # Summary
        print("\n📊 Test Summary:")
        total_tests = 0
        passed_tests = 0
        
        for category, tests in results.items():
            if isinstance(tests, dict):
                for test_name, test_result in tests.items():
                    if isinstance(test_result, dict) and 'passed' in test_result:
                        total_tests += 1
                        if test_result['passed']:
                            passed_tests += 1
        
        print(f"   Total tests: {total_tests}")
        print(f"   Passed: {passed_tests}")
        print(f"   Failed: {total_tests - passed_tests}")
        print(f"   Success rate: {(passed_tests/total_tests*100):.1f}%")
        
        return results


if __name__ == "__main__":
    # Configuration
    base_url = os.getenv("SCHEDULER_BASE_URL", "http://localhost:8000")
    api_key = os.getenv("SCHEDULER_API_KEY")
    
    if not api_key:
        print("❌ SCHEDULER_API_KEY environment variable is required")
        print("   Example: export SCHEDULER_API_KEY='your-secret-key-here'")
        exit(1)
    
    # Run tests
    tester = SecurityTester(base_url, api_key)
    results = tester.run_all_tests()
    
    # Save results
    with open("security_test_results.json", "w") as f:
        json.dump(results, f, indent=2, default=str)
    
    print(f"\n💾 Detailed results saved to: security_test_results.json")