# Conflict Analysis System

The Day Foundry Scheduler Service now includes a comprehensive conflict analysis system that activates when the CP-SAT solver returns `INFEASIBLE`. Instead of simply returning "schedule not possible," the system analyzes the constraints to identify the smallest set of contradictory requirements and provides actionable resolution steps.

## Overview

When a scheduling request cannot be satisfied, the conflict analyzer performs a systematic analysis to identify:

1. **Root causes** - The fundamental constraints that make the schedule impossible
2. **Constraint conflicts** - Specific contradictions between requirements
3. **Actionable resolutions** - Concrete steps to resolve each conflict

## Conflict Types

The system detects six primary types of conflicts:

### 1. Insufficient Time (`insufficient_time`)
- **Detection**: Total task duration exceeds available working hours
- **Analysis**: Accounts for fixed events and calculates exact time shortfall
- **Resolution**: Extend working hours, reduce task scope, or allow splitting

**Example**:
```json
{
  "constraint_id": "time_capacity_a1b2c3d4",
  "kind": "insufficient_time", 
  "human_hint": "Need 180 more minutes than available",
  "next_step": "Extend working hours by 180 minutes or reduce task scope",
  "related_task_ids": ["task1", "task2", "task3"],
  "severity": "critical"
}
```

### 2. Window Violations (`window_violation`)
- **Detection**: Task time windows are too small or outside work hours
- **Analysis**: Compares required duration vs. available window time
- **Resolution**: Expand time windows or adjust work hours

**Example**:
```json
{
  "constraint_id": "window_violation_task123",
  "kind": "window_violation",
  "human_hint": "Task 'Client Prep' needs 120min but window only 45min",
  "next_step": "Expand time window or reduce task duration estimate", 
  "related_task_ids": ["task123"],
  "severity": "critical"
}
```

### 3. Event Overlaps (`overlap`)
- **Detection**: Multiple hard events scheduled for same time
- **Analysis**: Calculates exact overlap duration and affected events
- **Resolution**: Reschedule events or make one non-hard constraint

**Example**:
```json
{
  "constraint_id": "event_overlap_meeting1_meeting2",
  "kind": "overlap",
  "human_hint": "Events 'Standup' and 'Client Call' overlap 30min",
  "next_step": "Reschedule one event or make one non-hard constraint",
  "related_event_ids": ["meeting1", "meeting2"],
  "severity": "critical"
}
```

### 4. Dependency Cycles (`dependency_cycle`)
- **Detection**: Circular dependencies between tasks (A→B→C→A)
- **Analysis**: Uses depth-first search to identify cycle paths
- **Resolution**: Remove specific dependency to break the cycle

**Example**:
```json
{
  "constraint_id": "dependency_cycle_e5f6g7h8",
  "kind": "dependency_cycle", 
  "human_hint": "Circular dependency: Design → Code → Test → Design",
  "next_step": "Remove dependency to break the cycle",
  "related_task_ids": ["design_task", "code_task", "test_task"],
  "severity": "critical"
}
```

### 5. Deadline Violations (`deadline_violation`)
- **Detection**: Tasks with impossible deadlines or dependency chains
- **Analysis**: Calculates time needed vs. time available before deadline
- **Resolution**: Move deadlines or parallelize dependencies

**Example**:
```json
{
  "constraint_id": "deadline_impossible_task456",
  "kind": "deadline_violation",
  "human_hint": "Task 'Report' needs 120min more than deadline allows", 
  "next_step": "Move deadline later or reduce task duration",
  "related_task_ids": ["task456"],
  "severity": "critical"
}
```

### 6. Resource Conflicts (`resource_conflict`)
- **Detection**: Tasks requiring impossible travel between distant locations
- **Analysis**: Calculates distances and identifies problematic location pairs
- **Resolution**: Allow more travel time or remove location constraints

**Example**:
```json
{
  "constraint_id": "resource_conflict_task1_task2",
  "kind": "resource_conflict",
  "human_hint": "Distant locations: NYC Meeting and LA Demo (2445km)",
  "next_step": "Allow more travel time or remove location constraints",
  "related_task_ids": ["nyc_task", "la_task"],
  "severity": "minor"
}
```

## Conflict Analysis Process

When the CP-SAT solver returns `INFEASIBLE`, the system:

1. **Validates Time Capacity**: Checks if total task time exceeds available time
2. **Analyzes Time Windows**: Examines task earliest_start/latest_end constraints
3. **Detects Event Overlaps**: Identifies conflicting hard events
4. **Checks Dependencies**: Uses graph algorithms to find cycles
5. **Validates Deadlines**: Compares deadlines against required time
6. **Examines Resources**: Analyzes location-based conflicts

## Conflict Resolution Guidance

### Severity Levels

- **Critical**: Fundamental impossibilities that prevent any schedule
- **Major**: Significant constraints that heavily limit scheduling options  
- **Minor**: Preferences that may cause suboptimal but feasible schedules

### Next Steps Format

Each conflict includes an actionable `next_step` field with specific guidance:

- **Time conflicts**: "Extend working hours by X minutes"
- **Window conflicts**: "Expand time window or reduce duration"
- **Overlaps**: "Reschedule one event or make one non-hard"
- **Cycles**: "Remove dependency to break the cycle"
- **Deadlines**: "Move deadline later or parallelize work"
- **Resources**: "Allow more travel time or adjust locations"

## API Integration

### Request/Response

The conflict analysis integrates seamlessly with existing endpoints:

```http
POST /schedule/solve
```

**Response** (when infeasible):
```json
{
  "status": "INFEASIBLE",
  "strategy_used": "protect_focus",
  "solver_time_ms": 245.7,
  "objective_scores": {...},
  "blocks": [],
  "conflicts": [
    {
      "constraint_id": "time_capacity_a1b2c3d4", 
      "kind": "insufficient_time",
      "human_hint": "Need 180 more minutes than available",
      "next_step": "Extend working hours by 180 minutes or reduce task scope",
      "related_task_ids": ["task1", "task2"],
      "related_event_ids": [],
      "severity": "critical"
    }
  ],
  "diagnostics": {...}
}
```

### Backward Compatibility

Legacy fields are maintained for backward compatibility:
- `conflict_type` (mapped from `kind`)
- `description` (mapped from `human_hint`)
- `suggested_resolution` (mapped from `next_step`)

## Usage Examples

### Scenario 1: Time Overload

**Problem**: 10 hours of tasks, 8-hour work day
**Detection**: `insufficient_time` conflict
**Resolution**: "Extend working hours by 120 minutes or reduce task scope"

### Scenario 2: Impossible Windows  

**Problem**: 2-hour task in 30-minute window
**Detection**: `window_violation` conflict
**Resolution**: "Expand time window or reduce task duration estimate"

### Scenario 3: Meeting Conflicts

**Problem**: Two meetings scheduled for overlapping times
**Detection**: `overlap` conflict  
**Resolution**: "Reschedule one event or make one non-hard constraint"

## Technical Implementation

### Conflict Analyzer

The `ConflictAnalyzer` class performs the analysis:

```python
from app.conflict_analyzer import ConflictAnalyzer

analyzer = ConflictAnalyzer()
conflicts = analyzer.analyze_conflicts(solve_request)
```

### Integration Points

1. **Comprehensive Scheduler**: Automatically runs conflict analysis on `INFEASIBLE`
2. **Exception Handling**: Provides conflicts even when optimization fails
3. **Logging**: Structured logging of conflict detection process

### Performance

- **Analysis Time**: Typically 5-50ms additional overhead
- **Memory Usage**: Minimal impact, reuses existing request data
- **Caching**: No caching needed as analysis is request-specific

## Testing

### Unit Tests

```bash
python test_conflict_analysis.py
```

Tests all conflict types with comprehensive scenarios.

### Integration Tests

```bash  
python test_integration.py
```

Verifies end-to-end integration with the scheduler.

### Scenario Demonstrations

```bash
python test_conflict_scenarios.py
```

Shows real-world conflict examples with explanations.

## Configuration

No additional configuration required. The conflict analyzer uses the same settings as the main scheduler:

- Time resolution: 15 minutes
- Distance thresholds: Configurable in analyzer
- Severity classification: Built into conflict logic

## Benefits

1. **User Experience**: Clear explanations instead of generic "infeasible" errors
2. **Debugging**: Precise identification of constraint conflicts  
3. **Productivity**: Actionable steps to resolve scheduling issues
4. **Transparency**: Full visibility into why schedules fail

## Future Enhancements

- **Conflict Prioritization**: Advanced algorithms to find minimal conflict sets
- **Auto-Resolution**: Suggest specific parameter adjustments
- **Constraint Relaxation**: Identify which constraints could be softened
- **Visual Conflict Maps**: Graphical representation of constraint relationships

The conflict analysis system transforms scheduling failures from frustrating dead-ends into clear, actionable feedback that helps users understand and resolve constraint conflicts efficiently.