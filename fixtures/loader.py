#!/usr/bin/env python3
"""
Fixture loader for df-scheduler test datasets.
Loads and validates test cases for self-testing and development.
"""

import json
import os
from typing import Dict, List, Any
from pathlib import Path

from ..app.models import SolveRequest


class FixtureLoader:
    """Loads and manages test fixtures for the df-scheduler."""
    
    def __init__(self):
        self.fixtures_dir = Path(__file__).parent
        self._fixtures_cache: Dict[str, Dict[str, Any]] = {}
    
    def get_fixture_names(self) -> List[str]:
        """Get list of available fixture names."""
        fixture_files = list(self.fixtures_dir.glob("*.json"))
        return [f.stem for f in fixture_files if f.stem != "__init__"]
    
    def load_fixture(self, name: str) -> Dict[str, Any]:
        """Load a specific fixture by name."""
        if name in self._fixtures_cache:
            return self._fixtures_cache[name]
        
        fixture_path = self.fixtures_dir / f"{name}.json"
        if not fixture_path.exists():
            raise FileNotFoundError(f"Fixture '{name}' not found at {fixture_path}")
        
        try:
            with open(fixture_path, 'r', encoding='utf-8') as f:
                fixture_data = json.load(f)
            
            self._fixtures_cache[name] = fixture_data
            return fixture_data
            
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in fixture '{name}': {e}")
    
    def get_solve_request(self, name: str) -> SolveRequest:
        """Get a validated SolveRequest from a fixture."""
        fixture = self.load_fixture(name)
        
        if 'request' not in fixture:
            raise ValueError(f"Fixture '{name}' missing 'request' field")
        
        try:
            return SolveRequest(**fixture['request'])
        except Exception as e:
            raise ValueError(f"Invalid SolveRequest in fixture '{name}': {e}")
    
    def get_fixture_metadata(self, name: str) -> Dict[str, Any]:
        """Get metadata about a fixture (name, description, expected_outcome)."""
        fixture = self.load_fixture(name)
        
        return {
            'name': fixture.get('name', name),
            'description': fixture.get('description', 'No description'),
            'expected_outcome': fixture.get('expected_outcome', {}),
            'fixture_id': name
        }
    
    def load_all_fixtures(self) -> Dict[str, Dict[str, Any]]:
        """Load all available fixtures."""
        fixtures = {}
        
        for name in self.get_fixture_names():
            try:
                fixtures[name] = self.load_fixture(name)
            except Exception as e:
                print(f"Warning: Failed to load fixture '{name}': {e}")
        
        return fixtures
    
    def validate_fixtures(self) -> Dict[str, List[str]]:
        """Validate all fixtures and return any errors."""
        validation_results = {}
        
        for name in self.get_fixture_names():
            errors = []
            
            try:
                fixture = self.load_fixture(name)
                
                # Check required fields
                if 'name' not in fixture:
                    errors.append("Missing 'name' field")
                if 'description' not in fixture:
                    errors.append("Missing 'description' field")
                if 'request' not in fixture:
                    errors.append("Missing 'request' field")
                if 'expected_outcome' not in fixture:
                    errors.append("Missing 'expected_outcome' field")
                
                # Validate SolveRequest
                if 'request' in fixture:
                    try:
                        SolveRequest(**fixture['request'])
                    except Exception as e:
                        errors.append(f"Invalid SolveRequest: {e}")
                
                validation_results[name] = errors
                
            except Exception as e:
                validation_results[name] = [f"Failed to load fixture: {e}"]
        
        return validation_results


# Global fixture loader instance
fixture_loader = FixtureLoader()


def get_all_test_cases() -> List[Dict[str, Any]]:
    """Get all test cases with metadata and solve requests."""
    test_cases = []
    
    for name in fixture_loader.get_fixture_names():
        try:
            metadata = fixture_loader.get_fixture_metadata(name)
            solve_request = fixture_loader.get_solve_request(name)
            
            test_cases.append({
                'fixture_id': name,
                'metadata': metadata,
                'solve_request': solve_request
            })
            
        except Exception as e:
            print(f"Warning: Skipping fixture '{name}' due to error: {e}")
    
    return test_cases


def get_test_case(name: str) -> Dict[str, Any]:
    """Get a specific test case by name."""
    metadata = fixture_loader.get_fixture_metadata(name)
    solve_request = fixture_loader.get_solve_request(name)
    
    return {
        'fixture_id': name,
        'metadata': metadata,
        'solve_request': solve_request
    }