#!/usr/bin/env python3
"""
Configuration validation script for df-scheduler security settings.
"""

import os
import sys
from app.config import settings


def validate_security_config():
    """Validate all security-related configuration."""
    print("🔍 Validating df-scheduler security configuration...\n")
    
    issues = []
    warnings = []
    
    # 1. API Key validation
    print("1. 🔐 API Key Configuration:")
    if not settings.scheduler_api_key:
        issues.append("❌ SCHEDULER_API_KEY is not set")
        print("   ❌ SCHEDULER_API_KEY is not set")
        print("   ➡️  Set: export SCHEDULER_API_KEY='your-secure-32-character-api-key-here'")
    elif len(settings.scheduler_api_key) < 32:
        issues.append(f"❌ API key is too short ({len(settings.scheduler_api_key)} chars, minimum 32)")
        print(f"   ❌ API key is too short ({len(settings.scheduler_api_key)} chars, minimum 32)")
        print("   ➡️  Use a longer, more secure API key")
    else:
        print(f"   ✅ API key configured ({len(settings.scheduler_api_key)} characters)")
    
    # 2. CORS validation
    print("\n2. 🌐 CORS Configuration:")
    if not settings.cors_allowed_origins:
        warnings.append("⚠️  No CORS origins configured, using defaults")
        print("   ⚠️  No CORS origins configured, using defaults")
    else:
        print(f"   ✅ {len(settings.cors_allowed_origins)} CORS origins configured:")
        for origin in settings.cors_allowed_origins:
            print(f"      • {origin}")
            
            # Check for potential security issues
            if origin == "*":
                issues.append("❌ Wildcard CORS origin (*) is not secure")
                print("      ❌ Wildcard origins are not secure!")
            elif not origin.startswith(('http://', 'https://')):
                warnings.append(f"⚠️  Origin may be invalid: {origin}")
                print(f"      ⚠️  May be invalid: {origin}")
    
    # 3. Rate limiting validation
    print("\n3. 🚦 Rate Limiting Configuration:")
    print(f"   ✅ Per minute: {settings.rate_limit_per_minute} requests")
    print(f"   ✅ Burst allowance: {settings.rate_limit_burst} requests")
    print(f"   ✅ Per hour: {settings.rate_limit_per_hour} requests")
    
    if settings.rate_limit_per_minute < 10:
        warnings.append("⚠️  Very low rate limit may impact usability")
        print("   ⚠️  Very low rate limit may impact usability")
    elif settings.rate_limit_per_minute > 1000:
        warnings.append("⚠️  Very high rate limit may not provide protection")
        print("   ⚠️  Very high rate limit may not provide protection")
    
    # 4. Instance limits validation
    print("\n4. 📊 Instance Limits:")
    print(f"   ✅ Max tasks per request: {settings.max_tasks_per_request}")
    print(f"   ✅ Max events per request: {settings.max_events_per_request}")
    
    if settings.max_tasks_per_request > 500:
        warnings.append("⚠️  Very high task limit may cause performance issues")
        print("   ⚠️  Very high task limit may cause performance issues")
    
    # 5. Solver configuration
    print("\n5. ⚙️  Solver Configuration:")
    print(f"   ✅ Default timeout: {settings.default_solver_time_limit_ms}ms")
    print(f"   ✅ Max timeout: {settings.max_solver_time_limit_ms}ms")
    print(f"   ✅ Random seed: {settings.default_random_seed}")
    
    if settings.max_solver_time_limit_ms > 30000:
        warnings.append("⚠️  Very high solver timeout may impact response times")
        print("   ⚠️  Very high solver timeout may impact response times")
    
    # Summary
    print("\n" + "="*60)
    print("📋 Configuration Summary:")
    
    if not issues and not warnings:
        print("✅ All security configurations are valid!")
        return True
    
    if issues:
        print(f"❌ {len(issues)} critical issues found:")
        for issue in issues:
            print(f"   {issue}")
    
    if warnings:
        print(f"⚠️  {len(warnings)} warnings:")
        for warning in warnings:
            print(f"   {warning}")
    
    print("\n🔧 Recommended actions:")
    if issues:
        print("   1. Fix all critical issues before deployment")
        print("   2. Test with security test suite: python test_security_features.py")
    if warnings:
        print("   3. Review warnings and adjust configuration as needed")
    
    return len(issues) == 0


def show_example_config():
    """Show example configuration."""
    print("\n📝 Example Secure Configuration:")
    print("export SCHEDULER_API_KEY='df-scheduler-prod-key-32chars-min-length-req'")
    print("export CORS_ALLOWED_ORIGINS='https://dayFoundry.app,https://app.dayFoundry.com'")
    print("export RATE_LIMIT_PER_MINUTE='60'")
    print("export RATE_LIMIT_BURST='20'")
    print("export MAX_TASKS_PER_REQUEST='150'")
    print("export MAX_EVENTS_PER_REQUEST='100'")


if __name__ == "__main__":
    try:
        is_valid = validate_security_config()
        
        if "--show-example" in sys.argv:
            show_example_config()
        
        if not is_valid:
            print("\n❌ Configuration validation failed!")
            sys.exit(1)
        else:
            print("\n🚀 Configuration is ready for production!")
            sys.exit(0)
            
    except Exception as e:
        print(f"\n💥 Configuration validation error: {e}")
        sys.exit(1)