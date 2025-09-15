"""
Pydantic models for the Day Foundry Scheduler Service.
Strict request/response contracts for scheduling operations.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any, Literal, Union
from pydantic import BaseModel, Field, validator
from enum import Enum


# ============================================================================
# Core Enums and Types
# ============================================================================

class BlockType(str, Enum):
    """Types of timeline blocks."""
    DEEP_WORK = "deep_work"
    MEETING = "meeting"
    ADMIN = "admin"
    BUFFER = "buffer"
    MICRO_BREAK = "micro_break"
    ERRAND = "errand"
    TRAVEL = "travel"
    PREP = "prep"
    DEBRIEF = "debrief"


class EnergyLevel(str, Enum):
    """Energy requirement levels."""
    DEEP = "deep"
    SHALLOW = "shallow"


class StrategyType(str, Enum):
    """Optimization strategy types."""
    PROTECT_FOCUS = "protect_focus"
    HIT_DEADLINES = "hit_deadlines"
    MINIMIZE_SWITCHES = "minimize_switches"
    ENERGY_MATCH = "energy_match"
    TRAVEL_SMART = "travel_smart"


class SolverStatus(str, Enum):
    """Solver status values."""
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    TIME_LIMIT = "TIME_LIMIT"


# ============================================================================
# Core Data Structures
# ============================================================================

class EstimateRange(BaseModel):
    """Time estimate range in minutes."""
    min: Optional[int] = Field(None, ge=1, description="Minimum estimate in minutes")
    most: Optional[int] = Field(None, ge=1, description="Most likely estimate in minutes")
    max: Optional[int] = Field(None, ge=1, description="Maximum estimate in minutes")
    
    @validator('max')
    def validate_range_order(cls, v, values):
        """Ensure max >= most >= min when all are provided."""
        if v is not None:
            if 'most' in values and values['most'] is not None and v < values['most']:
                raise ValueError('max must be >= most')
            if 'min' in values and values['min'] is not None and v < values['min']:
                raise ValueError('max must be >= min')
        return v
    
    @validator('most')
    def validate_most_range(cls, v, values):
        """Ensure most >= min when both are provided."""
        if v is not None and 'min' in values and values['min'] is not None:
            if v < values['min']:
                raise ValueError('most must be >= min')
        return v
    
    @validator('*', pre=True)
    def at_least_one_estimate(cls, v, values, field):
        """Ensure at least one estimate is provided."""
        if field.name == 'max':  # Check on the last field
            if not any([values.get('min'), values.get('most'), v]):
                raise ValueError('At least one of min, most, or max must be provided')
        return v


class Location(BaseModel):
    """Geographic location."""
    lat: float = Field(..., ge=-90, le=90, description="Latitude")
    lng: float = Field(..., ge=-180, le=180, description="Longitude")
    address: Optional[str] = Field(None, description="Human-readable address")


class WorkHours(BaseModel):
    """Daily work hours constraint."""
    start_at: str = Field(..., description="Start time in ISO 8601 format")
    end_at: str = Field(..., description="End time in ISO 8601 format")
    
    @validator('start_at', 'end_at')
    def validate_iso_format(cls, v):
        """Validate ISO 8601 format."""
        try:
            datetime.fromisoformat(v.replace('Z', '+00:00'))
        except ValueError:
            raise ValueError(f"Invalid ISO 8601 format: {v}")
        return v


class NoMeetingWindow(BaseModel):
    """No meeting window constraint."""
    start_at: str = Field(..., description="Start time in ISO 8601 format")
    end_at: str = Field(..., description="End time in ISO 8601 format")
    
    @validator('start_at', 'end_at')
    def validate_iso_format(cls, v):
        """Validate ISO 8601 format."""
        try:
            datetime.fromisoformat(v.replace('Z', '+00:00'))
        except ValueError:
            raise ValueError(f"Invalid ISO 8601 format: {v}")
        return v


class FocusWindow(BaseModel):
    """Focus window preference."""
    start_at: str = Field(..., description="Start time in ISO 8601 format")
    end_at: str = Field(..., description="End time in ISO 8601 format")
    
    @validator('start_at', 'end_at')
    def validate_iso_format(cls, v):
        """Validate ISO 8601 format."""
        try:
            datetime.fromisoformat(v.replace('Z', '+00:00'))
        except ValueError:
            raise ValueError(f"Invalid ISO 8601 format: {v}")
        return v


class Constraints(BaseModel):
    """Scheduling constraints."""
    work_hours: WorkHours = Field(..., description="Daily work hours")
    no_meeting_windows: List[NoMeetingWindow] = Field(
        default_factory=list, 
        description="Windows where meetings should be avoided"
    )
    micro_break_every_min: int = Field(
        default=50, 
        ge=10, 
        le=120, 
        description="Minutes between micro breaks"
    )
    micro_break_min: int = Field(
        default=5, 
        ge=1, 
        le=30, 
        description="Duration of micro breaks in minutes"
    )
    interruption_budget_min: int = Field(
        default=60, 
        ge=0, 
        le=480, 
        description="Total interruption budget in minutes"
    )
    focus_windows: List[FocusWindow] = Field(
        default_factory=list, 
        description="Preferred focus time windows"
    )
    timezone: str = Field(
        default="UTC", 
        description="IANA timezone string (e.g., 'America/New_York')"
    )


class ObjectiveWeights(BaseModel):
    """Objective function weights."""
    lateness: float = Field(default=5, ge=0, le=10, description="Weight for deadline lateness")
    fragmentation: float = Field(default=9, ge=0, le=10, description="Weight for task fragmentation")
    context_switch: float = Field(default=8, ge=0, le=10, description="Weight for context switching")
    buffer_preservation: float = Field(default=9, ge=0, le=10, description="Weight for buffer preservation")
    energy_alignment: float = Field(default=8, ge=0, le=10, description="Weight for energy alignment")
    travel_penalty: float = Field(default=4, ge=0, le=10, description="Weight for travel time penalty")


class Preferences(BaseModel):
    """Scheduling preferences."""
    strategy: StrategyType = Field(
        default=StrategyType.PROTECT_FOCUS, 
        description="Primary optimization strategy"
    )
    objective_weights: ObjectiveWeights = Field(
        default_factory=ObjectiveWeights, 
        description="Objective function weights"
    )
    allow_splitting: bool = Field(
        default=True, 
        description="Allow splitting tasks into multiple blocks"
    )


# ============================================================================
# Task and Event Models
# ============================================================================

class Task(BaseModel):
    """A task to be scheduled."""
    id: str = Field(..., description="Unique task identifier")
    title: str = Field(..., min_length=1, description="Task title")
    est_range: EstimateRange = Field(..., description="Time estimate range")
    energy: EnergyLevel = Field(..., description="Energy requirement level")
    deadline: Optional[str] = Field(None, description="Deadline in ISO 8601 format")
    earliest_start: Optional[str] = Field(None, description="Earliest start time in ISO 8601 format")
    latest_end: Optional[str] = Field(None, description="Latest end time in ISO 8601 format")
    required_window_ids: Optional[List[str]] = Field(
        None, 
        description="Required window IDs this task must be scheduled within"
    )
    deps: Optional[List[str]] = Field(
        None, 
        description="List of task IDs that must complete before this task"
    )
    location: Optional[Location] = Field(None, description="Task location")
    
    @validator('deadline', 'earliest_start', 'latest_end')
    def validate_iso_dates(cls, v):
        """Validate ISO 8601 format for date fields."""
        if v is not None:
            try:
                datetime.fromisoformat(v.replace('Z', '+00:00'))
            except ValueError:
                raise ValueError(f"Invalid ISO 8601 format: {v}")
        return v


class Event(BaseModel):
    """A fixed event (meeting, appointment)."""
    id: str = Field(..., description="Unique event identifier")
    title: str = Field(..., min_length=1, description="Event title")
    start_at: str = Field(..., description="Start time in ISO 8601 format")
    end_at: str = Field(..., description="End time in ISO 8601 format")
    location: Optional[Location] = Field(None, description="Event location")
    hard: bool = Field(default=True, description="Whether this is a hard constraint")
    
    @validator('start_at', 'end_at')
    def validate_iso_format(cls, v):
        """Validate ISO 8601 format."""
        try:
            datetime.fromisoformat(v.replace('Z', '+00:00'))
        except ValueError:
            raise ValueError(f"Invalid ISO 8601 format: {v}")
        return v
    
    @validator('end_at')
    def validate_end_after_start(cls, v, values):
        """Ensure end_at is after start_at."""
        if 'start_at' in values:
            try:
                start = datetime.fromisoformat(values['start_at'].replace('Z', '+00:00'))
                end = datetime.fromisoformat(v.replace('Z', '+00:00'))
                if end <= start:
                    raise ValueError('end_at must be after start_at')
            except ValueError as e:
                if "Invalid ISO 8601" not in str(e):
                    raise
        return v


# ============================================================================
# Response Models
# ============================================================================

class ExplainDetails(BaseModel):
    """Structured explanation for a scheduled block."""
    reasons: List[str] = Field(default_factory=list, description="Reasons for this scheduling decision")
    costs: Dict[str, float] = Field(default_factory=dict, description="Objective costs incurred")
    soft_constraint_hits: List[str] = Field(
        default_factory=list, 
        description="Soft constraints that were violated"
    )


class Block(BaseModel):
    """A scheduled time block."""
    id: str = Field(..., description="Unique block identifier")
    block_type: BlockType = Field(..., description="Type of block")
    task_id: Optional[str] = Field(None, description="Associated task ID (if applicable)")
    event_id: Optional[str] = Field(None, description="Associated event ID (if applicable)")
    start_at: str = Field(..., description="Start time in ISO 8601 format")
    end_at: str = Field(..., description="End time in ISO 8601 format")
    pinned: bool = Field(default=False, description="Whether this block is pinned")
    rationale: str = Field(..., description="Human-readable explanation")
    explain: ExplainDetails = Field(default_factory=ExplainDetails, description="Detailed explanation")
    
    @validator('start_at', 'end_at')
    def validate_iso_format(cls, v):
        """Validate ISO 8601 format."""
        try:
            datetime.fromisoformat(v.replace('Z', '+00:00'))
        except ValueError:
            raise ValueError(f"Invalid ISO 8601 format: {v}")
        return v


class ConflictKind(str, Enum):
    """Types of constraint conflicts."""
    OVERLAP = "overlap"
    WINDOW_VIOLATION = "window_violation"
    DEPENDENCY_CYCLE = "dependency_cycle"
    DEADLINE_VIOLATION = "deadline_violation"
    INSUFFICIENT_TIME = "insufficient_time"
    RESOURCE_CONFLICT = "resource_conflict"


class ConflictDetail(BaseModel):
    """Details about a scheduling conflict."""
    constraint_id: str = Field(..., description="Unique identifier for the conflicting constraint")
    kind: ConflictKind = Field(..., description="Type of conflict")
    human_hint: str = Field(..., max_length=100, description="Brief human-readable hint (≤20 words)")
    next_step: str = Field(..., max_length=200, description="Actionable resolution step")
    related_task_ids: List[str] = Field(default_factory=list, description="IDs of tasks involved in conflict")
    related_event_ids: List[str] = Field(default_factory=list, description="IDs of events involved in conflict")
    severity: Literal["critical", "major", "minor"] = Field(default="major", description="Conflict severity")
    
    # Legacy fields for backward compatibility
    task_id: Optional[str] = Field(None, description="Legacy: Primary conflicting task ID")
    event_id: Optional[str] = Field(None, description="Legacy: Primary conflicting event ID") 
    conflict_type: Optional[str] = Field(None, description="Legacy: Type of conflict")
    description: Optional[str] = Field(None, description="Legacy: Human-readable conflict description")
    suggested_resolution: Optional[str] = Field(None, description="Legacy: Suggested resolution")


class ObjectiveScores(BaseModel):
    """Objective function scores."""
    lateness: float = Field(default=0.0, description="Lateness penalty score")
    fragmentation: float = Field(default=0.0, description="Fragmentation penalty score")
    context_switch: float = Field(default=0.0, description="Context switch penalty score")
    buffer_preservation: float = Field(default=0.0, description="Buffer preservation score")
    energy_alignment: float = Field(default=0.0, description="Energy alignment score")
    travel_penalty: float = Field(default=0.0, description="Travel penalty score")
    total_score: float = Field(default=0.0, description="Total weighted score")


class DiagnosticsInfo(BaseModel):
    """Solver diagnostics information."""
    seed: int = Field(..., description="Random seed used")
    time_limit_ms: int = Field(..., description="Time limit in milliseconds")
    model_stats: Dict[str, Any] = Field(default_factory=dict, description="Solver model statistics")
    variables_count: Optional[int] = Field(None, description="Number of variables in the model")
    constraints_count: Optional[int] = Field(None, description="Number of constraints in the model")


# ============================================================================
# Main Request/Response Models
# ============================================================================

class SolveRequest(BaseModel):
    """Main request for schedule optimization."""
    date: str = Field(..., description="Target date in YYYY-MM-DD format")
    tasks: List[Task] = Field(..., description="Tasks to schedule")
    events: List[Event] = Field(default_factory=list, description="Fixed events and meetings")
    constraints: Constraints = Field(default_factory=Constraints, description="Scheduling constraints")
    preferences: Preferences = Field(default_factory=Preferences, description="Scheduling preferences")
    previous_plan: Optional[List[Block]] = Field(
        None, 
        description="Previous plan for diff explanations"
    )
    pinned_block_ids: Optional[List[str]] = Field(
        None, 
        description="IDs of blocks that should remain pinned"
    )
    random_seed: Optional[int] = Field(
        None,
        ge=0,
        description="Optional random seed for reproducible solving (defaults to server configuration)"
    )
    
    @validator('date')
    def validate_date_format(cls, v):
        """Validate YYYY-MM-DD format."""
        try:
            datetime.strptime(v, '%Y-%m-%d')
        except ValueError:
            raise ValueError('date must be in YYYY-MM-DD format')
        return v
    
    @validator('tasks')
    def validate_tasks_not_empty(cls, v):
        """Ensure at least one task is provided."""
        if not v:
            raise ValueError('At least one task must be provided')
        return v


class SolveResponse(BaseModel):
    """Response from schedule optimization."""
    status: SolverStatus = Field(..., description="Solver status")
    strategy_used: StrategyType = Field(..., description="Strategy that was used")
    solver_time_ms: float = Field(..., description="Solver execution time in milliseconds")
    objective_scores: ObjectiveScores = Field(..., description="Objective function scores")
    blocks: List[Block] = Field(..., description="Scheduled blocks")
    changes: Optional[List[str]] = Field(
        None, 
        description="Human-readable changes from previous plan"
    )
    conflicts: Optional[List[ConflictDetail]] = Field(
        None, 
        description="Detected conflicts when infeasible"
    )
    diagnostics: DiagnosticsInfo = Field(..., description="Solver diagnostics")
    
    @validator('solver_time_ms')
    def validate_positive_time(cls, v):
        """Ensure solver time is positive."""
        if v < 0:
            raise ValueError('solver_time_ms must be non-negative')
        return v


# ============================================================================
# Validation Request/Response
# ============================================================================

class ValidationIssue(BaseModel):
    """A validation issue found in the request."""
    field: str = Field(..., description="Field name with the issue")
    issue_type: str = Field(..., description="Type of validation issue")
    message: str = Field(..., description="Human-readable issue description")
    severity: Literal["error", "warning"] = Field(..., description="Issue severity")


class ValidationResponse(BaseModel):
    """Response from request validation."""
    valid: bool = Field(..., description="Whether the request is valid")
    issues: List[ValidationIssue] = Field(default_factory=list, description="Validation issues found")
    estimated_solve_time_ms: Optional[int] = Field(
        None, 
        description="Estimated solve time if valid"
    )


# ============================================================================
# Schedule Violation Models
# ============================================================================

class ViolationType(str, Enum):
    """Types of schedule violations."""
    OVERLAP = "overlap"
    OUTSIDE_WORK_HOURS = "outside_work_hours"
    BROKEN_DEPENDENCY = "broken_dependency"
    MISSING_BREAK = "missing_break"
    TRAVEL_TIME_VIOLATION = "travel_time_violation"
    DEADLINE_VIOLATION = "deadline_violation"
    ENERGY_MISMATCH = "energy_mismatch"


class ScheduleViolation(BaseModel):
    """A violation found in a schedule."""
    type: ViolationType = Field(..., description="Type of violation")
    description: str = Field(..., description="Human-readable description of the violation")
    severity: Literal["error", "warning"] = Field(..., description="Severity of the violation")
    affected_blocks: List[str] = Field(default_factory=list, description="IDs of affected blocks")
    affected_tasks: List[str] = Field(default_factory=list, description="IDs of affected tasks")
    suggested_fix: Optional[str] = Field(None, description="Suggested way to fix the violation")
    time_range: Optional[Dict[str, str]] = Field(None, description="Time range affected (start_at, end_at)")


# ============================================================================
# Health Check Response
# ============================================================================

class HealthResponse(BaseModel):
    """Health check response."""
    status: Literal["healthy", "unhealthy"] = Field(..., description="Service health status")
    timestamp: datetime = Field(..., description="Health check timestamp")
    version: str = Field(default="1.0.0", description="Service version")
    ortools_status: str = Field(..., description="OR-Tools solver status")
    api_key_configured: bool = Field(..., description="Whether API key is properly configured")
    rate_limit_active: bool = Field(..., description="Whether rate limiting is active")


# ============================================================================
# Legacy Compatibility Models (for gradual migration)
# ============================================================================

class LegacyTimeBlock(BaseModel):
    """Legacy time block format for backward compatibility."""
    start_time: datetime = Field(..., description="Block start time")
    end_time: datetime = Field(..., description="Block end time")
    task_id: str = Field(..., description="Associated task ID")
    task_title: str = Field(..., description="Task title for display")
    block_index: Optional[int] = Field(None, description="Block index if task is split")


class LegacyScheduleResponse(BaseModel):
    """Legacy response format for backward compatibility."""
    scheduled_tasks: List[LegacyTimeBlock] = Field(..., description="Successfully scheduled time blocks")
    unscheduled_tasks: List[Task] = Field(..., description="Tasks that could not be scheduled")
    solver_status: str = Field(..., description="CP-SAT solver status")
    optimization_time_ms: float = Field(..., description="Optimization time in milliseconds")
    total_scheduled_minutes: int = Field(..., description="Total minutes scheduled")
    schedule_efficiency: float = Field(..., description="Efficiency score (0-1)")
    conflicts_resolved: int = Field(default=0, description="Number of conflicts resolved")
    warnings: List[str] = Field(default_factory=list, description="Optimization warnings")