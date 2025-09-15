#!/usr/bin/env python3
"""
Comprehensive test suite for the conflict analysis system.
Tests all conflict detection scenarios and edge cases.
"""

import json
import pytest
from datetime import datetime, timedelta
from typing import List

from app.models import (
    SolveRequest, Task, Event, EstimateRange, EnergyLevel, 
    Constraints, WorkHours, Preferences, StrategyType,
    Location, ConflictDetail, ConflictKind
)
from app.conflict_analyzer import ConflictAnalyzer


class TestConflictAnalyzer:
    """Test suite for the ConflictAnalyzer class."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.analyzer = ConflictAnalyzer()
        
        # Base date for testing
        self.test_date = "2024-01-15"
        self.work_start = "2024-01-15T09:00:00Z"
        self.work_end = "2024-01-15T17:00:00Z"
        
        # Base constraints
        self.base_constraints = Constraints(
            work_hours=WorkHours(start_at=self.work_start, end_at=self.work_end)
        )
        
        # Base preferences
        self.base_preferences = Preferences(strategy=StrategyType.PROTECT_FOCUS)
    
    def test_time_capacity_conflict(self):
        """Test detection of insufficient time capacity."""
        # Create tasks that require more time than available
        tasks = [
            Task(
                id="task1",
                title="Long Deep Work",
                est_range=EstimateRange(most=240),  # 4 hours
                energy=EnergyLevel.DEEP
            ),
            Task(
                id="task2", 
                title="Another Long Task",
                est_range=EstimateRange(most=300),  # 5 hours
                energy=EnergyLevel.SHALLOW
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        # Should detect time capacity conflict
        capacity_conflicts = [c for c in conflicts if c.kind == ConflictKind.INSUFFICIENT_TIME]
        assert len(capacity_conflicts) > 0
        assert capacity_conflicts[0].severity == "critical"
        assert "more minutes than available" in capacity_conflicts[0].human_hint
        assert "Extend working hours" in capacity_conflicts[0].next_step
    
    def test_window_violation_conflict(self):
        """Test detection of impossible time windows."""
        # Create task with window that's too small
        tasks = [
            Task(
                id="task1",
                title="Impossible Task",
                est_range=EstimateRange(most=120),  # 2 hours needed
                energy=EnergyLevel.DEEP,
                earliest_start="2024-01-15T16:00:00Z",  # Can only start at 4 PM
                latest_end="2024-01-15T16:30:00Z"       # Must end by 4:30 PM (only 30 min window)
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        # Should detect window violation
        window_conflicts = [c for c in conflicts if c.kind == ConflictKind.WINDOW_VIOLATION]
        assert len(window_conflicts) > 0
        assert window_conflicts[0].severity == "critical"
        assert "task1" in window_conflicts[0].related_task_ids
    
    def test_event_overlap_conflict(self):
        """Test detection of overlapping hard events."""
        events = [
            Event(
                id="event1",
                title="Meeting A",
                start_at="2024-01-15T10:00:00Z",
                end_at="2024-01-15T11:00:00Z",
                hard=True
            ),
            Event(
                id="event2",
                title="Meeting B", 
                start_at="2024-01-15T10:30:00Z",
                end_at="2024-01-15T11:30:00Z",
                hard=True
            )
        ]
        
        tasks = [
            Task(
                id="task1",
                title="Simple Task",
                est_range=EstimateRange(most=60),
                energy=EnergyLevel.SHALLOW
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            events=events,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        # Should detect event overlap
        overlap_conflicts = [c for c in conflicts if c.kind == ConflictKind.OVERLAP]
        assert len(overlap_conflicts) > 0
        assert overlap_conflicts[0].severity == "critical"
        assert len(overlap_conflicts[0].related_event_ids) == 2
        assert "30min" in overlap_conflicts[0].human_hint
    
    def test_dependency_cycle_conflict(self):
        """Test detection of circular dependencies."""
        tasks = [
            Task(
                id="task1",
                title="Task A",
                est_range=EstimateRange(most=60),
                energy=EnergyLevel.SHALLOW,
                deps=["task2"]  # A depends on B
            ),
            Task(
                id="task2",
                title="Task B",
                est_range=EstimateRange(most=60), 
                energy=EnergyLevel.SHALLOW,
                deps=["task3"]  # B depends on C
            ),
            Task(
                id="task3",
                title="Task C",
                est_range=EstimateRange(most=60),
                energy=EnergyLevel.SHALLOW,
                deps=["task1"]  # C depends on A -> cycle!
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        # Should detect dependency cycle
        cycle_conflicts = [c for c in conflicts if c.kind == ConflictKind.DEPENDENCY_CYCLE]
        assert len(cycle_conflicts) > 0
        assert cycle_conflicts[0].severity == "critical"
        assert "Circular dependency" in cycle_conflicts[0].human_hint
        assert len(cycle_conflicts[0].related_task_ids) >= 3
    
    def test_deadline_violation_conflict(self):
        """Test detection of impossible deadlines."""
        # Create task with deadline in the past
        past_deadline = (datetime.utcnow() - timedelta(hours=1)).isoformat() + "Z"
        
        tasks = [
            Task(
                id="task1",
                title="Overdue Task",
                est_range=EstimateRange(most=60),
                energy=EnergyLevel.SHALLOW,
                deadline=past_deadline
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        # Should detect deadline violation
        deadline_conflicts = [c for c in conflicts if c.kind == ConflictKind.DEADLINE_VIOLATION]
        assert len(deadline_conflicts) > 0
        assert deadline_conflicts[0].severity == "critical"
        assert "deadline already passed" in deadline_conflicts[0].human_hint
    
    def test_resource_conflict(self):
        """Test detection of distant location conflicts."""
        # Create tasks in very distant locations
        location_ny = Location(lat=40.7128, lng=-74.0060)  # New York
        location_la = Location(lat=34.0522, lng=-118.2437)  # Los Angeles
        
        tasks = [
            Task(
                id="task1",
                title="NYC Meeting",
                est_range=EstimateRange(most=60),
                energy=EnergyLevel.SHALLOW,
                location=location_ny
            ),
            Task(
                id="task2",
                title="LA Meeting", 
                est_range=EstimateRange(most=60),
                energy=EnergyLevel.SHALLOW,
                location=location_la
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        # Should detect resource conflict due to distance
        resource_conflicts = [c for c in conflicts if c.kind == ConflictKind.RESOURCE_CONFLICT]
        assert len(resource_conflicts) > 0
        assert resource_conflicts[0].severity in ["minor", "major"]
        assert "Distant locations" in resource_conflicts[0].human_hint
    
    def test_multiple_conflict_types(self):
        """Test handling of multiple simultaneous conflicts."""
        # Create a request with multiple types of conflicts
        past_deadline = (datetime.utcnow() - timedelta(hours=1)).isoformat() + "Z"
        
        tasks = [
            # Time capacity issue (too many big tasks)
            Task(
                id="task1",
                title="Huge Task 1",
                est_range=EstimateRange(most=300),  # 5 hours
                energy=EnergyLevel.DEEP
            ),
            Task(
                id="task2", 
                title="Huge Task 2",
                est_range=EstimateRange(most=300),  # 5 hours  
                energy=EnergyLevel.DEEP
            ),
            # Deadline violation
            Task(
                id="task3",
                title="Overdue Task",
                est_range=EstimateRange(most=60),
                energy=EnergyLevel.SHALLOW,
                deadline=past_deadline
            ),
            # Dependency cycle
            Task(
                id="task4",
                title="Task A",
                est_range=EstimateRange(most=30),
                energy=EnergyLevel.SHALLOW,
                deps=["task5"]
            ),
            Task(
                id="task5",
                title="Task B", 
                est_range=EstimateRange(most=30),
                energy=EnergyLevel.SHALLOW,
                deps=["task4"]  # Cycle!
            )
        ]
        
        # Overlapping events
        events = [
            Event(
                id="event1",
                title="Conflict Meeting 1",
                start_at="2024-01-15T14:00:00Z",
                end_at="2024-01-15T15:00:00Z", 
                hard=True
            ),
            Event(
                id="event2",
                title="Conflict Meeting 2",
                start_at="2024-01-15T14:30:00Z",
                end_at="2024-01-15T15:30:00Z",
                hard=True
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            events=events,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        # Should detect multiple types of conflicts
        conflict_kinds = {c.kind for c in conflicts}
        
        assert ConflictKind.INSUFFICIENT_TIME in conflict_kinds
        assert ConflictKind.DEADLINE_VIOLATION in conflict_kinds
        assert ConflictKind.DEPENDENCY_CYCLE in conflict_kinds
        assert ConflictKind.OVERLAP in conflict_kinds
        
        # Critical conflicts should be listed first
        critical_conflicts = [c for c in conflicts if c.severity == "critical"]
        assert len(critical_conflicts) > 0
        
        # Ensure conflicts are properly prioritized
        for i in range(len(conflicts) - 1):
            current_severity = conflicts[i].severity
            next_severity = conflicts[i + 1].severity
            
            severity_order = {"critical": 0, "major": 1, "minor": 2}
            assert severity_order[current_severity] <= severity_order[next_severity]
    
    def test_no_conflicts_scenario(self):
        """Test that feasible schedules don't generate conflicts."""
        # Create a simple, feasible request
        tasks = [
            Task(
                id="task1",
                title="Simple Task",
                est_range=EstimateRange(most=60),  # 1 hour
                energy=EnergyLevel.SHALLOW
            ),
            Task(
                id="task2",
                title="Another Simple Task", 
                est_range=EstimateRange(most=60),  # 1 hour
                energy=EnergyLevel.SHALLOW
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        # Should have no conflicts (or only minor ones)
        critical_conflicts = [c for c in conflicts if c.severity == "critical"]
        major_conflicts = [c for c in conflicts if c.severity == "major"]
        
        assert len(critical_conflicts) == 0
        assert len(major_conflicts) == 0
    
    def test_conflict_details_format(self):
        """Test that conflict details follow the required format."""
        # Create a simple conflict scenario
        tasks = [
            Task(
                id="task1",
                title="Impossible Task",
                est_range=EstimateRange(most=600),  # 10 hours > work day
                energy=EnergyLevel.DEEP
            )
        ]
        
        request = SolveRequest(
            date=self.test_date,
            tasks=tasks,
            constraints=self.base_constraints,
            preferences=self.base_preferences
        )
        
        conflicts = self.analyzer.analyze_conflicts(request)
        
        assert len(conflicts) > 0
        
        for conflict in conflicts:
            # Check required fields
            assert conflict.constraint_id is not None
            assert len(conflict.constraint_id) > 0
            assert conflict.kind in ConflictKind
            assert conflict.human_hint is not None
            assert len(conflict.human_hint) <= 100  # ≤20 words ≈ 100 chars
            assert conflict.next_step is not None
            assert len(conflict.next_step) <= 200
            assert conflict.severity in ["critical", "major", "minor"]
            
            # Check word count in human_hint (approximately ≤20 words)
            word_count = len(conflict.human_hint.split())
            assert word_count <= 25  # Allow some flexibility
            
            # Ensure related IDs are lists
            assert isinstance(conflict.related_task_ids, list)
            assert isinstance(conflict.related_event_ids, list)


def test_integration_with_comprehensive_scheduler():
    """Test that conflict analysis integrates properly with the scheduler."""
    # This would be an integration test in a real scenario
    # For now, just verify the conflict analyzer can be instantiated
    analyzer = ConflictAnalyzer()
    assert analyzer is not None
    assert analyzer.time_resolution_minutes == 15


if __name__ == "__main__":
    # Run a quick test
    test_analyzer = TestConflictAnalyzer()
    test_analyzer.setup_method()
    
    print("Running conflict analysis tests...")
    
    try:
        test_analyzer.test_time_capacity_conflict()
        print("✅ Time capacity conflict test passed")
        
        test_analyzer.test_window_violation_conflict()
        print("✅ Window violation test passed")
        
        test_analyzer.test_event_overlap_conflict()
        print("✅ Event overlap test passed")
        
        test_analyzer.test_dependency_cycle_conflict()
        print("✅ Dependency cycle test passed")
        
        test_analyzer.test_deadline_violation_conflict()
        print("✅ Deadline violation test passed")
        
        test_analyzer.test_resource_conflict()
        print("✅ Resource conflict test passed")
        
        test_analyzer.test_multiple_conflict_types()
        print("✅ Multiple conflict types test passed")
        
        test_analyzer.test_no_conflicts_scenario()
        print("✅ No conflicts scenario test passed")
        
        test_analyzer.test_conflict_details_format()
        print("✅ Conflict details format test passed")
        
        print("\n🎉 All conflict analysis tests passed!")
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        raise