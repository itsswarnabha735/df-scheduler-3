# Day Foundry Scheduler - Strict Request/Response Contracts

## Overview

This document defines the strict request/response contracts for the Day Foundry Scheduler service. These contracts ensure type safety, validation, and clear communication between the Day Foundry mobile app and the scheduling microservice.

## Core Philosophy

1. **Strict Validation**: All inputs are validated with detailed error reporting
2. **Type Safety**: Comprehensive Pydantic models ensure data integrity
3. **Explainable Results**: Every scheduling decision includes rationale and reasoning
4. **Timezone Awareness**: Proper handling of ISO 8601 timestamps with timezone context
5. **Extensible Design**: Easy to add new features while maintaining backward compatibility

## Main Request Contract: SolveRequest

```python
class SolveRequest(BaseModel):
    date: str                          # YYYY-MM-DD format
    tasks: List[Task]                  # Tasks to schedule (required, min 1)
    events: List[Event]                # Fixed events/meetings (optional)
    constraints: Constraints           # Scheduling constraints
    preferences: Preferences           # Optimization preferences
    previous_plan: Optional[List[Block]]  # For diff explanations
    pinned_block_ids: Optional[List[str]] # Blocks to keep pinned
```

## Main Response Contract: SolveResponse

```python
class SolveResponse(BaseModel):
    status: SolverStatus               # OPTIMAL|FEASIBLE|INFEASIBLE|TIME_LIMIT
    strategy_used: StrategyType        # Strategy that was applied
    solver_time_ms: float              # Actual solver execution time
    objective_scores: ObjectiveScores  # Detailed scoring breakdown
    blocks: List[Block]                # Scheduled blocks with explanations
    changes: Optional[List[str]]       # Human-readable diffs from previous plan
    conflicts: Optional[List[ConflictDetail]]  # Issues when infeasible
    diagnostics: DiagnosticsInfo       # Solver diagnostics and metadata
```

## Key Components

### 1. Task Definition

```python
class Task(BaseModel):
    id: str                           # Unique identifier
    title: str                        # Task name (min length: 1)
    est_range: EstimateRange          # Time estimates (min/most/max minutes)
    energy: EnergyLevel               # "deep" | "shallow"
    deadline: Optional[str]           # ISO 8601 deadline
    earliest_start: Optional[str]     # ISO 8601 earliest start
    latest_end: Optional[str]         # ISO 8601 latest end
    deps: Optional[List[str]]         # Task IDs that must complete first
    location: Optional[Location]      # Geographic coordinates
```

**EstimateRange Rules:**
- At least one of `min`, `most`, or `max` must be provided
- Values must be ≥ 1 minute
- If multiple provided: `max ≥ most ≥ min`

### 2. Event Definition

```python
class Event(BaseModel):
    id: str                          # Unique identifier
    title: str                       # Event name (min length: 1)
    start_at: str                    # ISO 8601 start time
    end_at: str                      # ISO 8601 end time (> start_at)
    hard: bool = True                # Hard constraint (immovable)
    location: Optional[Location]     # Geographic coordinates
```

### 3. Constraints Structure

```python
class Constraints(BaseModel):
    work_hours: WorkHours            # Daily work boundaries
    no_meeting_windows: List[NoMeetingWindow]  # Meeting-free periods
    micro_break_every_min: int = 50  # Minutes between micro breaks
    micro_break_min: int = 5         # Micro break duration
    interruption_budget_min: int = 60  # Total interruption allowance
    focus_windows: List[FocusWindow]  # Preferred focus periods
    timezone: str = "UTC"            # IANA timezone identifier
```

### 4. Block Output

```python
class Block(BaseModel):
    id: str                          # Unique block identifier
    block_type: BlockType            # Type of block (see enum below)
    task_id: Optional[str]           # Associated task (if applicable)
    event_id: Optional[str]          # Associated event (if applicable)
    start_at: str                    # ISO 8601 start time
    end_at: str                      # ISO 8601 end time
    pinned: bool                     # Whether block is pinned
    rationale: str                   # Human-readable explanation
    explain: ExplainDetails          # Structured reasoning
```

**Block Types:**
- `"deep_work"`: Deep focus work blocks
- `"meeting"`: Meetings and events
- `"admin"`: Administrative/shallow work
- `"buffer"`: Padding/transition time
- `"micro_break"`: Short break periods
- `"errand"`: Location-based tasks
- `"travel"`: Travel time between locations
- `"prep"`: Meeting preparation time
- `"debrief"`: Post-meeting follow-up

### 5. Objective Scores

```python
class ObjectiveScores(BaseModel):
    lateness: float                  # Deadline violation penalty
    fragmentation: float             # Task splitting penalty  
    context_switch: float            # Task type change penalty
    buffer_preservation: float       # Buffer time maintenance score
    energy_alignment: float          # Energy matching score
    travel_penalty: float            # Location change penalty
    total_score: float               # Weighted total score
```

## Validation Rules

### Request Validation

1. **Date Format**: Must be valid YYYY-MM-DD
2. **Task IDs**: Must be unique across all tasks
3. **Event IDs**: Must be unique across all events
4. **Dependencies**: No circular dependencies allowed
5. **Time Ranges**: end_at > start_at for all time ranges
6. **ISO 8601**: All datetime fields must be valid ISO 8601
7. **Estimates**: At least one estimate (min/most/max) per task

### Response Guarantees

1. **Block IDs**: All blocks have unique IDs
2. **Time Ordering**: Blocks are sorted by start time
3. **Explanations**: Every block includes rationale
4. **Status Accuracy**: Solver status reflects actual result
5. **Diagnostics**: Complete solver metadata included

## Strategy Implementations

### "protect_focus"
- Prioritizes deep work tasks in focus windows
- Maximizes energy alignment score
- Groups similar tasks together

### "hit_deadlines"  
- Prioritizes tasks with approaching deadlines
- Minimizes lateness penalty
- Schedules urgent tasks first

### "minimize_switches"
- Reduces context switching between task types
- Groups similar energy levels together
- Minimizes context_switch penalty

### "energy_match"
- Matches task energy requirements to optimal times
- Maximizes energy_alignment score
- Respects focus windows

### "travel_smart"
- Optimizes for location-based efficiency
- Minimizes travel_penalty
- Groups tasks by location when possible

## Error Handling

### Validation Errors (400)
```json
{
  "detail": "Invalid request: Task task1 has unknown prerequisite task99",
  "issues": [
    {
      "field": "tasks[0].deps",
      "issue_type": "unknown_dependency", 
      "message": "Task task1 depends on unknown task task99",
      "severity": "error"
    }
  ]
}
```

### Infeasible Schedules (200 with conflicts)
```json
{
  "status": "INFEASIBLE",
  "conflicts": [
    {
      "task_id": "task1",
      "conflict_type": "time_constraint_violation",
      "description": "Task cannot fit in available time window",
      "suggested_resolution": "Extend deadline or reduce task duration"
    }
  ]
}
```

## Integration Example

```typescript
// Day Foundry app integration
const optimizeSchedule = async (date: string, tasks: Task[], events: Event[]) => {
  const request: SolveRequest = {
    date,
    tasks,
    events,
    constraints: {
      work_hours: {
        start_at: `${date}T09:00:00Z`,
        end_at: `${date}T17:00:00Z`
      },
      micro_break_every_min: 50,
      micro_break_min: 5,
      interruption_budget_min: 60,
      focus_windows: [
        {
          start_at: `${date}T09:00:00Z`,
          end_at: `${date}T11:00:00Z`
        }
      ],
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone
    },
    preferences: {
      strategy: "protect_focus",
      objective_weights: {
        lateness: 5.0,
        fragmentation: 3.0,
        context_switch: 4.0,
        buffer_preservation: 2.0,
        energy_alignment: 6.0,
        travel_penalty: 3.0
      },
      allow_splitting: true
    }
  };

  const response = await fetch('/optimize', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${API_KEY}`
    },
    body: JSON.stringify(request)
  });

  if (!response.ok) {
    throw new Error('Optimization failed');
  }

  const result: SolveResponse = await response.json();
  return result;
};
```

## Migration Path

### Phase 1: Dual API Support
- New `/optimize` endpoint with strict contracts
- Legacy `/optimize/legacy` endpoint for backward compatibility
- Gradual client migration

### Phase 2: Enhanced Features
- Add new block types as needed
- Extend objective weights
- Add new constraint types

### Phase 3: Legacy Deprecation
- Remove legacy endpoint
- Full strict contract enforcement

## Performance Characteristics

- **Request Validation**: < 10ms for typical requests
- **Optimization Time**: 50-3000ms depending on complexity
- **Memory Usage**: ~2MB per request
- **Concurrent Requests**: Up to 100 simultaneous optimizations

## Security Considerations

- All endpoints require API key authentication
- Input validation prevents injection attacks
- Rate limiting prevents abuse
- No persistent state reduces attack surface
- Comprehensive logging for audit trails

This contract specification ensures reliable, type-safe communication between Day Foundry components while providing rich scheduling capabilities and clear error handling.