#!/usr/bin/env python3
"""
Demonstration script for conflict analysis scenarios.
Shows real-world examples of different types of scheduling conflicts.
"""

import json
from datetime import datetime, timedelta
from app.models import (
    SolveRequest, Task, Event, EstimateRange, EnergyLevel,
    Constraints, WorkHours, Preferences, StrategyType, Location
)
from app.conflict_analyzer import ConflictAnalyzer


def print_conflicts(conflicts, scenario_name):
    """Pretty print conflicts for a scenario."""
    print(f"\n{'='*60}")
    print(f"SCENARIO: {scenario_name}")
    print(f"{'='*60}")
    
    if not conflicts:
        print("✅ No conflicts detected - schedule is feasible!")
        return
    
    print(f"🚨 Found {len(conflicts)} conflicts:")
    
    for i, conflict in enumerate(conflicts, 1):
        severity_emoji = {"critical": "🔴", "major": "🟡", "minor": "🟢"}
        emoji = severity_emoji.get(conflict.severity, "⚪")
        
        print(f"\n{i}. {emoji} {conflict.severity.upper()} - {conflict.kind.value}")
        print(f"   💡 {conflict.human_hint}")
        print(f"   🔧 {conflict.next_step}")
        
        if conflict.related_task_ids:
            print(f"   📋 Tasks: {', '.join(conflict.related_task_ids)}")
        if conflict.related_event_ids:
            print(f"   📅 Events: {', '.join(conflict.related_event_ids)}")


def scenario_1_time_overload():
    """Scenario: Too many tasks for the available time."""
    analyzer = ConflictAnalyzer()
    
    tasks = [
        Task(
            id="deep_work_1",
            title="Complex Algorithm Implementation",
            est_range=EstimateRange(most=240),  # 4 hours
            energy=EnergyLevel.DEEP
        ),
        Task(
            id="deep_work_2", 
            title="System Architecture Review",
            est_range=EstimateRange(most=180),  # 3 hours
            energy=EnergyLevel.DEEP
        ),
        Task(
            id="admin_work",
            title="Team Performance Reviews",
            est_range=EstimateRange(most=120),  # 2 hours
            energy=EnergyLevel.SHALLOW
        ),
        Task(
            id="emails",
            title="Process Inbox and Emails",
            est_range=EstimateRange(most=90),   # 1.5 hours
            energy=EnergyLevel.SHALLOW
        )
        # Total: 10.5 hours needed, but only 8 hours available (9 AM - 5 PM)
    ]
    
    request = SolveRequest(
        date="2024-01-15",
        tasks=tasks,
        constraints=Constraints(
            work_hours=WorkHours(
                start_at="2024-01-15T09:00:00Z",
                end_at="2024-01-15T17:00:00Z"
            )
        ),
        preferences=Preferences(strategy=StrategyType.PROTECT_FOCUS)
    )
    
    conflicts = analyzer.analyze_conflicts(request)
    print_conflicts(conflicts, "Time Overload - Too Many Tasks")


def scenario_2_impossible_windows():
    """Scenario: Tasks with impossible time constraints."""
    analyzer = ConflictAnalyzer()
    
    tasks = [
        Task(
            id="morning_task",
            title="Client Presentation Prep",
            est_range=EstimateRange(most=120),      # Needs 2 hours
            energy=EnergyLevel.DEEP,
            earliest_start="2024-01-15T16:00:00Z",  # Can only start at 4 PM
            latest_end="2024-01-15T16:45:00Z"       # Must end by 4:45 PM (45 min window!)
        ),
        Task(
            id="past_deadline",
            title="Quarterly Report",
            est_range=EstimateRange(most=180),      # Needs 3 hours
            energy=EnergyLevel.DEEP,
            deadline="2024-01-14T18:00:00Z"         # Deadline was yesterday!
        ),
        Task(
            id="outside_hours",
            title="Weekend Task Scheduled Wrong",
            est_range=EstimateRange(most=60),
            energy=EnergyLevel.SHALLOW,
            earliest_start="2024-01-15T20:00:00Z",  # 8 PM - after work hours
            latest_end="2024-01-15T21:00:00Z"
        )
    ]
    
    request = SolveRequest(
        date="2024-01-15",
        tasks=tasks,
        constraints=Constraints(
            work_hours=WorkHours(
                start_at="2024-01-15T09:00:00Z",
                end_at="2024-01-15T17:00:00Z"
            )
        ),
        preferences=Preferences(strategy=StrategyType.HIT_DEADLINES)
    )
    
    conflicts = analyzer.analyze_conflicts(request)
    print_conflicts(conflicts, "Impossible Time Windows")


def scenario_3_conflicting_meetings():
    """Scenario: Overlapping fixed meetings."""
    analyzer = ConflictAnalyzer()
    
    events = [
        Event(
            id="standup",
            title="Daily Standup",
            start_at="2024-01-15T10:00:00Z",
            end_at="2024-01-15T10:30:00Z",
            hard=True
        ),
        Event(
            id="client_call",
            title="Client Strategy Call",
            start_at="2024-01-15T10:15:00Z",  # Overlaps with standup!
            end_at="2024-01-15T11:15:00Z",
            hard=True
        ),
        Event(
            id="all_hands",
            title="All Hands Meeting",
            start_at="2024-01-15T10:45:00Z",  # Overlaps with client call!
            end_at="2024-01-15T12:00:00Z",
            hard=True
        )
    ]
    
    tasks = [
        Task(
            id="simple_task",
            title="Code Review",
            est_range=EstimateRange(most=60),
            energy=EnergyLevel.SHALLOW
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
        preferences=Preferences(strategy=StrategyType.MINIMIZE_SWITCHES)
    )
    
    conflicts = analyzer.analyze_conflicts(request)
    print_conflicts(conflicts, "Conflicting Meetings")


def scenario_4_dependency_nightmare():
    """Scenario: Circular dependencies and impossible dependency chains."""
    analyzer = ConflictAnalyzer()
    
    # Create a dependency cycle: A → B → C → A
    tasks = [
        Task(
            id="task_a",
            title="Design Database Schema",
            est_range=EstimateRange(most=120),
            energy=EnergyLevel.DEEP,
            deps=["task_b"]  # A depends on B
        ),
        Task(
            id="task_b", 
            title="Implement API Endpoints",
            est_range=EstimateRange(most=180),
            energy=EnergyLevel.DEEP,
            deps=["task_c"]  # B depends on C
        ),
        Task(
            id="task_c",
            title="Write Integration Tests", 
            est_range=EstimateRange(most=90),
            energy=EnergyLevel.SHALLOW,
            deps=["task_a"]  # C depends on A → CYCLE!
        ),
        Task(
            id="impossible_deps",
            title="Deploy to Production",
            est_range=EstimateRange(most=30),
            energy=EnergyLevel.SHALLOW,
            deps=["task_a", "task_b", "task_c"],  # Depends on cycle!
            deadline="2024-01-15T12:00:00Z"      # Deadline at noon, but dependencies need 6.5 hours
        )
    ]
    
    request = SolveRequest(
        date="2024-01-15",
        tasks=tasks,
        constraints=Constraints(
            work_hours=WorkHours(
                start_at="2024-01-15T09:00:00Z",
                end_at="2024-01-15T17:00:00Z"
            )
        ),
        preferences=Preferences(strategy=StrategyType.HIT_DEADLINES)
    )
    
    conflicts = analyzer.analyze_conflicts(request)
    print_conflicts(conflicts, "Dependency Nightmare")


def scenario_5_travel_impossible():
    """Scenario: Tasks in distant locations requiring impossible travel."""
    analyzer = ConflictAnalyzer()
    
    # Locations across the country
    ny_location = Location(lat=40.7128, lng=-74.0060)   # New York
    la_location = Location(lat=34.0522, lng=-118.2437)  # Los Angeles  
    chicago_location = Location(lat=41.8781, lng=-87.6298)  # Chicago
    
    tasks = [
        Task(
            id="ny_meeting",
            title="NYC Client Meeting",
            est_range=EstimateRange(most=120),
            energy=EnergyLevel.SHALLOW,
            location=ny_location,
            earliest_start="2024-01-15T10:00:00Z",
            latest_end="2024-01-15T12:00:00Z"
        ),
        Task(
            id="la_presentation",
            title="LA Product Demo",
            est_range=EstimateRange(most=90),
            energy=EnergyLevel.SHALLOW, 
            location=la_location,
            earliest_start="2024-01-15T14:00:00Z",
            latest_end="2024-01-15T16:00:00Z"
        ),
        Task(
            id="chicago_workshop", 
            title="Chicago Team Workshop",
            est_range=EstimateRange(most=180),
            energy=EnergyLevel.DEEP,
            location=chicago_location,
            earliest_start="2024-01-15T13:00:00Z",
            latest_end="2024-01-15T17:00:00Z"
        )
    ]
    
    # Also add some overlapping events with locations
    events = [
        Event(
            id="ny_lunch",
            title="NYC Business Lunch", 
            start_at="2024-01-15T12:30:00Z",
            end_at="2024-01-15T13:30:00Z",
            location=ny_location,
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
        preferences=Preferences(strategy=StrategyType.TRAVEL_SMART)
    )
    
    conflicts = analyzer.analyze_conflicts(request)
    print_conflicts(conflicts, "Impossible Travel Requirements")


def scenario_6_feasible_schedule():
    """Scenario: A reasonable, feasible schedule (should have no conflicts)."""
    analyzer = ConflictAnalyzer()
    
    tasks = [
        Task(
            id="morning_focus",
            title="Write Feature Specification",
            est_range=EstimateRange(most=120),  # 2 hours
            energy=EnergyLevel.DEEP
        ),
        Task(
            id="afternoon_admin",
            title="Review Team Updates",
            est_range=EstimateRange(most=60),   # 1 hour
            energy=EnergyLevel.SHALLOW
        ),
        Task(
            id="email_batch",
            title="Process Email Backlog", 
            est_range=EstimateRange(most=45),   # 45 minutes
            energy=EnergyLevel.SHALLOW
        )
        # Total: 3 hours 45 minutes - very reasonable for an 8-hour day
    ]
    
    events = [
        Event(
            id="team_sync",
            title="Weekly Team Sync",
            start_at="2024-01-15T14:00:00Z",
            end_at="2024-01-15T15:00:00Z",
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
        preferences=Preferences(strategy=StrategyType.ENERGY_MATCH)
    )
    
    conflicts = analyzer.analyze_conflicts(request)
    print_conflicts(conflicts, "Feasible Schedule (Should Have No Conflicts)")


def main():
    """Run all conflict analysis scenarios."""
    print("🔍 CONFLICT ANALYSIS DEMONSTRATION")
    print("Testing various scheduling conflict scenarios...")
    
    scenarios = [
        scenario_1_time_overload,
        scenario_2_impossible_windows, 
        scenario_3_conflicting_meetings,
        scenario_4_dependency_nightmare,
        scenario_5_travel_impossible,
        scenario_6_feasible_schedule
    ]
    
    for scenario_func in scenarios:
        try:
            scenario_func()
        except Exception as e:
            print(f"\n❌ Error in {scenario_func.__name__}: {e}")
    
    print(f"\n{'='*60}")
    print("✅ CONFLICT ANALYSIS DEMO COMPLETE")
    print("The system can now detect and explain scheduling conflicts!")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()