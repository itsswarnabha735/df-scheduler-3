#!/usr/bin/env python3
"""
Integration test for conflict analysis with the comprehensive scheduler.
Tests the end-to-end flow from SolveRequest to conflict detection.
"""

import json
from datetime import datetime, timedelta

from app.models import (
    SolveRequest, Task, Event, EstimateRange, EnergyLevel,
    Constraints, WorkHours, Preferences, StrategyType, SolverStatus
)
from app.scheduler import ScheduleOptimizer


def test_infeasible_request_returns_conflicts():
    """Test that an infeasible request returns detailed conflicts."""
    
    # Create an obviously infeasible request
    tasks = [
        Task(
            id="impossible_task_1",
            title="10-Hour Deep Work Session",
            est_range=EstimateRange(most=600),  # 10 hours
            energy=EnergyLevel.DEEP
        ),
        Task(
            id="impossible_task_2", 
            title="Another 10-Hour Session",
            est_range=EstimateRange(most=600),  # 10 hours
            energy=EnergyLevel.DEEP
        )
        # Total: 20 hours needed, but only 8 hours available
    ]
    
    # Overlapping events to make it even more impossible
    events = [
        Event(
            id="meeting1",
            title="Long Meeting 1",
            start_at="2024-01-15T10:00:00Z",
            end_at="2024-01-15T14:00:00Z",  # 4 hours
            hard=True
        ),
        Event(
            id="meeting2",
            title="Long Meeting 2", 
            start_at="2024-01-15T12:00:00Z",  # Overlaps with meeting1!
            end_at="2024-01-15T16:00:00Z",   # 4 hours
            hard=True
        )
    ]
    
    request = SolveRequest(
        date="2024-01-15",
        tasks=tasks,
        events=events,
        constraints=Constraints(
            work_hours=WorkHours(
                start_at="2024-01-15T09:00:00Z",
                end_at="2024-01-15T17:00:00Z"
            )
        ),
        preferences=Preferences(strategy=StrategyType.PROTECT_FOCUS)
    )
    
    # Create optimizer and run comprehensive solve
    optimizer = ScheduleOptimizer()
    result = optimizer.solve_comprehensive(request)
    
    print(f"Status: {result.status}")
    print(f"Number of conflicts: {len(result.conflicts) if result.conflicts else 0}")
    
    # Should be infeasible
    assert result.status == SolverStatus.INFEASIBLE
    
    # Should have conflicts
    assert result.conflicts is not None
    assert len(result.conflicts) > 0
    
    print("\nDetected conflicts:")
    for i, conflict in enumerate(result.conflicts, 1):
        print(f"{i}. {conflict.kind.value}: {conflict.human_hint}")
        print(f"   Next step: {conflict.next_step}")
        print(f"   Severity: {conflict.severity}")
        if conflict.related_task_ids:
            print(f"   Tasks: {conflict.related_task_ids}")
        if conflict.related_event_ids:
            print(f"   Events: {conflict.related_event_ids}")
        print()
    
    # Check for expected conflict types
    conflict_kinds = {c.kind.value for c in result.conflicts}
    print(f"Conflict types found: {conflict_kinds}")
    
    # Should detect insufficient time
    assert "insufficient_time" in conflict_kinds
    
    # Should detect event overlap
    assert "overlap" in conflict_kinds
    
    print("✅ Integration test passed - conflict analysis working properly!")


def test_feasible_request_no_conflicts():
    """Test that a feasible request returns no conflicts."""
    
    # Create a simple, feasible request
    tasks = [
        Task(
            id="simple_task",
            title="Code Review",
            est_range=EstimateRange(most=120),  # 2 hours
            energy=EnergyLevel.SHALLOW
        ),
        Task(
            id="admin_task",
            title="Update Documentation",
            est_range=EstimateRange(most=60),   # 1 hour
            energy=EnergyLevel.SHALLOW
        )
    ]
    
    events = [
        Event(
            id="standup",
            title="Daily Standup",
            start_at="2024-01-15T10:00:00Z",
            end_at="2024-01-15T10:30:00Z",
            hard=True
        )
    ]
    
    request = SolveRequest(
        date="2024-01-15",
        tasks=tasks,
        events=events,
        constraints=Constraints(
            work_hours=WorkHours(
                start_at="2024-01-15T09:00:00Z",
                end_at="2024-01-15T17:00:00Z"
            )
        ),
        preferences=Preferences(strategy=StrategyType.PROTECT_FOCUS)
    )
    
    # Create optimizer and run comprehensive solve
    optimizer = ScheduleOptimizer()
    result = optimizer.solve_comprehensive(request)
    
    print(f"\nFeasible test - Status: {result.status}")
    print(f"Number of blocks: {len(result.blocks)}")
    print(f"Number of conflicts: {len(result.conflicts) if result.conflicts else 0}")
    
    # Should be feasible (OPTIMAL or FEASIBLE)
    assert result.status in [SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]
    
    # Should have scheduled blocks
    assert len(result.blocks) > 0
    
    # Should have no conflicts (or only minor ones)
    if result.conflicts:
        critical_conflicts = [c for c in result.conflicts if c.severity == "critical"]
        assert len(critical_conflicts) == 0, f"Found critical conflicts in feasible schedule: {critical_conflicts}"
    
    print("✅ Feasible test passed - no critical conflicts in valid schedule!")


def main():
    """Run integration tests."""
    print("🧪 CONFLICT ANALYSIS INTEGRATION TESTS")
    print("=" * 50)
    
    try:
        print("\nTest 1: Infeasible request should return conflicts")
        test_infeasible_request_returns_conflicts()
        
        print("\nTest 2: Feasible request should have no critical conflicts")  
        test_feasible_request_no_conflicts()
        
        print("\n" + "=" * 50)
        print("🎉 ALL INTEGRATION TESTS PASSED!")
        print("✅ Conflict analysis is properly integrated with the scheduler")
        
    except Exception as e:
        print(f"\n❌ Integration test failed: {e}")
        raise


if __name__ == "__main__":
    main()