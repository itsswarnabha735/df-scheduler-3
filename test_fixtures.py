#!/usr/bin/env python3
"""
Simple test script to verify fixture loading and validation.
"""

import sys
from pathlib import Path

# Add app directory to path
app_dir = Path(__file__).parent / "app"
sys.path.insert(0, str(app_dir))

from fixtures.loader import fixture_loader, get_all_test_cases


def test_fixture_loading():
    """Test that all fixtures can be loaded and validated."""
    print("🧪 Testing fixture loading...")
    
    # Test fixture names
    names = fixture_loader.get_fixture_names()
    print(f"   Found {len(names)} fixtures: {names}")
    
    # Test loading each fixture
    for name in names:
        try:
            fixture = fixture_loader.load_fixture(name)
            print(f"   ✅ Loaded {name}: {fixture.get('name', 'Unknown')}")
            
            # Test SolveRequest validation
            solve_request = fixture_loader.get_solve_request(name)
            print(f"      - Tasks: {len(solve_request.tasks)}")
            print(f"      - Events: {len(solve_request.events)}")
            print(f"      - Strategy: {solve_request.preferences.strategy}")
            
        except Exception as e:
            print(f"   ❌ Failed to load {name}: {e}")
    
    # Test validation
    print("\n🔍 Validating fixtures...")
    validation_results = fixture_loader.validate_fixtures()
    
    for name, errors in validation_results.items():
        if errors:
            print(f"   ❌ {name}: {len(errors)} errors")
            for error in errors:
                print(f"      - {error}")
        else:
            print(f"   ✅ {name}: Valid")
    
    # Test get_all_test_cases
    print("\n📋 Testing test case extraction...")
    try:
        test_cases = get_all_test_cases()
        print(f"   ✅ Extracted {len(test_cases)} test cases")
        
        for test_case in test_cases:
            metadata = test_case['metadata']
            print(f"      - {metadata['name']}: {metadata['description'][:50]}...")
            
    except Exception as e:
        print(f"   ❌ Failed to extract test cases: {e}")


if __name__ == "__main__":
    test_fixture_loading()