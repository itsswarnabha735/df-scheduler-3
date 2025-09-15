"""
Schedule optimization engine using Google OR-Tools CP-SAT.
Implements strict contract-based scheduling for Day Foundry.
"""

import time
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Set, Optional, Any
from ortools.sat.python import cp_model
import structlog

from .models import (
    SolveRequest, SolveResponse, ValidationResponse, ValidationIssue,
    Task, Event, Block, BlockType, SolverStatus, StrategyType,
    ObjectiveScores, DiagnosticsInfo, ConflictDetail, ExplainDetails,
    EnergyLevel, EstimateRange, ScheduleViolation, ViolationType
)
from .comprehensive_scheduler import ComprehensiveScheduler
from .config import settings

logger = structlog.get_logger(__name__)


class ScheduleOptimizer:
    """Schedule optimizer using CP-SAT solver with strict contracts."""
    
    def __init__(self):
        self.time_resolution_minutes = 15  # 15-minute time slots
        self.current_request: Optional[SolveRequest] = None
        self.comprehensive = ComprehensiveScheduler(self)
    
    def validate_request(self, request: SolveRequest) -> ValidationResponse:
        """Validate a schedule request with detailed issue reporting."""
        issues = []
        
        try:
            # Validate date format
            schedule_date = datetime.strptime(request.date, '%Y-%m-%d').date()
        except ValueError:
            issues.append(ValidationIssue(
                field="date",
                issue_type="format_error",
                message="Date must be in YYYY-MM-DD format",
                severity="error"
            ))
            return ValidationResponse(valid=False, issues=issues)
        
        # Validate tasks
        task_ids = set()
        for i, task in enumerate(request.tasks):
            # Check for duplicate task IDs
            if task.id in task_ids:
                issues.append(ValidationIssue(
                    field=f"tasks[{i}].id",
                    issue_type="duplicate_id",
                    message=f"Duplicate task ID: {task.id}",
                    severity="error"
                ))
            task_ids.add(task.id)
            
            # Validate estimate range
            if not any([task.est_range.min, task.est_range.most, task.est_range.max]):
                issues.append(ValidationIssue(
                    field=f"tasks[{i}].est_range",
                    issue_type="missing_estimate",
                    message=f"Task {task.id} must have at least one estimate (min, most, or max)",
                    severity="error"
                ))
            
            # Check dependencies
            if task.deps:
                for dep_id in task.deps:
                    if dep_id not in task_ids and dep_id not in [t.id for t in request.tasks]:
                        issues.append(ValidationIssue(
                            field=f"tasks[{i}].deps",
                            issue_type="unknown_dependency",
                            message=f"Task {task.id} depends on unknown task {dep_id}",
                            severity="error"
                        ))
        
        # Check for circular dependencies
        if self._has_circular_dependencies(request.tasks):
            issues.append(ValidationIssue(
                field="tasks",
                issue_type="circular_dependency",
                message="Circular dependencies detected in task prerequisites",
                severity="error"
            ))
        
        # Validate events
        event_ids = set()
        for i, event in enumerate(request.events):
            if event.id in event_ids:
                issues.append(ValidationIssue(
                    field=f"events[{i}].id",
                    issue_type="duplicate_id",
                    message=f"Duplicate event ID: {event.id}",
                    severity="error"
                ))
            event_ids.add(event.id)
        
        # Validate time constraints
        try:
            work_start = datetime.fromisoformat(request.constraints.work_hours.start_at.replace('Z', '+00:00'))
            work_end = datetime.fromisoformat(request.constraints.work_hours.end_at.replace('Z', '+00:00'))
            
            if work_end <= work_start:
                issues.append(ValidationIssue(
                    field="constraints.work_hours",
                    issue_type="invalid_time_range",
                    message="Work hours end_at must be after start_at",
                    severity="error"
                ))
        except ValueError as e:
            issues.append(ValidationIssue(
                field="constraints.work_hours",
                issue_type="invalid_datetime",
                message=f"Invalid work hours datetime format: {str(e)}",
                severity="error"
            ))
        
        # Estimate solve time
        estimated_solve_time_ms = None
        if len(issues) == 0 or all(issue.severity == "warning" for issue in issues):
            # Simple heuristic for solve time estimation
            task_count = len(request.tasks)
            event_count = len(request.events)
            complexity_factor = task_count + (event_count * 0.5)
            estimated_solve_time_ms = min(int(complexity_factor * 50), settings.max_solver_time_limit_ms)
        
        return ValidationResponse(
            valid=all(issue.severity != "error" for issue in issues),
            issues=issues,
            estimated_solve_time_ms=estimated_solve_time_ms
        )
    
    def optimize_schedule(self, request: SolveRequest) -> SolveResponse:
        """
        Optimize the schedule using CP-SAT solver.
        """
        self.current_request = request
        start_time = time.time()
        
        # Validate request first
        validation = self.validate_request(request)
        if not validation.valid:
            error_messages = [issue.message for issue in validation.issues if issue.severity == "error"]
            raise ValueError(f"Invalid request: {'; '.join(error_messages)}")
        
        logger.info(
            "optimization_started",
            date=request.date,
            task_count=len(request.tasks),
            event_count=len(request.events),
            strategy=request.preferences.strategy.value
        )
        
        try:
            # Parse the target date and create time boundaries
            schedule_date = datetime.strptime(request.date, '%Y-%m-%d').date()
            
            # Extract work hours for the day
            work_start_dt = datetime.fromisoformat(request.constraints.work_hours.start_at.replace('Z', '+00:00'))
            work_end_dt = datetime.fromisoformat(request.constraints.work_hours.end_at.replace('Z', '+00:00'))
            
            # Combine with schedule date
            schedule_start = datetime.combine(schedule_date, work_start_dt.time())
            schedule_end = datetime.combine(schedule_date, work_end_dt.time())
            
            # Handle timezone if specified
            # For simplicity, we'll work in the specified timezone
            # In production, this would need more sophisticated timezone handling
            
            # Generate time slots
            time_slots = self._generate_time_slots(schedule_start, schedule_end)
            
            # Create and solve the CP model
            model = cp_model.CpModel()
            solver_result = self._solve_optimization(
                model, request, time_slots, schedule_start, schedule_end
            )
            
            optimization_time_ms = (time.time() - start_time) * 1000
            
            # Build the response
            response = SolveResponse(
                status=solver_result["status"],
                strategy_used=request.preferences.strategy,
                solver_time_ms=optimization_time_ms,
                objective_scores=solver_result["objective_scores"],
                blocks=solver_result["blocks"],
                changes=self._generate_changes(request.previous_plan, solver_result["blocks"]),
                conflicts=solver_result.get("conflicts"),
                diagnostics=DiagnosticsInfo(
                    seed=settings.default_random_seed,
                    time_limit_ms=settings.default_solver_time_limit_ms,
                    model_stats=solver_result.get("model_stats", {}),
                    variables_count=solver_result.get("variables_count"),
                    constraints_count=solver_result.get("constraints_count")
                )
            )
            
            logger.info(
                "optimization_completed",
                status=response.status.value,
                blocks_count=len(response.blocks),
                optimization_time_ms=round(optimization_time_ms, 2)
            )
            
            return response
            
        except Exception as e:
            logger.error(
                "optimization_failed",
                error=str(e),
                error_type=type(e).__name__
            )
            # Return a minimal response indicating failure
            return SolveResponse(
                status=SolverStatus.INFEASIBLE,
                strategy_used=request.preferences.strategy,
                solver_time_ms=(time.time() - start_time) * 1000,
                objective_scores=ObjectiveScores(),
                blocks=[],
                conflicts=[ConflictDetail(
                    conflict_type="optimization_error",
                    description=f"Optimization failed: {str(e)}",
                    suggested_resolution="Check request parameters and try again"
                )],
                diagnostics=DiagnosticsInfo(
                    seed=settings.default_random_seed,
                    time_limit_ms=settings.default_solver_time_limit_ms,
                    model_stats={"error": str(e)}
                )
            )
    
    def _solve_optimization(
        self, 
        model: cp_model.CpModel, 
        request: SolveRequest,
        time_slots: List[datetime],
        schedule_start: datetime,
        schedule_end: datetime
    ) -> Dict[str, Any]:
        """Solve the optimization problem and return results."""
        
        # Create task variables
        task_vars = self._create_task_variables(model, request.tasks, time_slots)
        
        # Add constraints
        self._add_task_constraints(model, request.tasks, task_vars, time_slots)
        self._add_event_constraints(model, request.events, task_vars, time_slots)
        self._add_preference_constraints(model, request, task_vars, time_slots)
        
        # Create objective function
        objective_expr = self._create_objective(model, request, task_vars, time_slots)
        model.Maximize(objective_expr)
        
        # Configure and run solver
        solver = cp_model.CpSolver()
        
        # Apply settings
        timeout_ms = min(settings.default_solver_time_limit_ms, settings.max_solver_time_limit_ms)
        solver.parameters.max_time_in_seconds = timeout_ms / 1000.0
        solver.parameters.random_seed = settings.default_random_seed
        
        if settings.enable_preemption:
            solver.parameters.use_phase_saving = True
            solver.parameters.use_pb_resolution = True
        
        # Solve the model
        status = solver.Solve(model)
        
        # Process results
        blocks = self._extract_blocks(solver, status, request, task_vars, time_slots)
        objective_scores = self._calculate_objective_scores(solver, request, blocks)
        
        # Convert CP-SAT status to our enum
        if status == cp_model.OPTIMAL:
            solve_status = SolverStatus.OPTIMAL
        elif status == cp_model.FEASIBLE:
            solve_status = SolverStatus.FEASIBLE
        elif status == cp_model.INFEASIBLE:
            solve_status = SolverStatus.INFEASIBLE
        else:
            solve_status = SolverStatus.TIME_LIMIT
        
        return {
            "status": solve_status,
            "blocks": blocks,
            "objective_scores": objective_scores,
            "model_stats": {
                "solver_status": status,
                "best_objective_bound": solver.BestObjectiveBound(),
                "objective_value": solver.ObjectiveValue() if status in [cp_model.OPTIMAL, cp_model.FEASIBLE] else 0,
                "num_branches": solver.NumBranches(),
                "wall_time": solver.WallTime()
            },
            "variables_count": len(task_vars),
            "constraints_count": model.Proto().constraints.__len__()
        }
    
    def _generate_time_slots(self, start: datetime, end: datetime) -> List[datetime]:
        """Generate time slots for the optimization period."""
        slots = []
        current = start
        while current < end:
            slots.append(current)
            current += timedelta(minutes=self.time_resolution_minutes)
        return slots
    
    def _create_task_variables(
        self, 
        model: cp_model.CpModel, 
        tasks: List[Task], 
        time_slots: List[datetime]
    ) -> Dict[str, Dict[int, cp_model.IntVar]]:
        """Create binary variables for task scheduling."""
        task_vars = {}
        
        for task in tasks:
            task_vars[task.id] = {}
            
            # Calculate duration from estimate range
            duration_minutes = self._get_task_duration(task)
            duration_slots = (duration_minutes + self.time_resolution_minutes - 1) // self.time_resolution_minutes
            
            # Create variables for each possible start time
            for i in range(len(time_slots) - duration_slots + 1):
                var_name = f"task_{task.id}_start_{i}"
                task_vars[task.id][i] = model.NewBoolVar(var_name)
        
        return task_vars
    
    def _get_task_duration(self, task: Task) -> int:
        """Get the duration for a task from its estimate range."""
        # Use 'most' if available, otherwise use 'max', then 'min'
        if task.est_range.most is not None:
            return task.est_range.most
        elif task.est_range.max is not None:
            return task.est_range.max
        elif task.est_range.min is not None:
            return task.est_range.min
        else:
            # This should be caught by validation, but provide a fallback
            return 30  # 30 minute default
    
    def _add_task_constraints(
        self, 
        model: cp_model.CpModel, 
        tasks: List[Task], 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ):
        """Add task-specific constraints."""
        
        for task in tasks:
            # Each task can start at most once
            model.Add(sum(task_vars[task.id].values()) <= 1)
            
            # Time window constraints
            if task.earliest_start:
                earliest_dt = datetime.fromisoformat(task.earliest_start.replace('Z', '+00:00'))
                earliest_slot = self._datetime_to_slot(earliest_dt, time_slots)
                if earliest_slot is not None:
                    for slot in range(earliest_slot):
                        if slot in task_vars[task.id]:
                            model.Add(task_vars[task.id][slot] == 0)
            
            if task.latest_end:
                latest_dt = datetime.fromisoformat(task.latest_end.replace('Z', '+00:00'))
                duration_minutes = self._get_task_duration(task)
                latest_start_dt = latest_dt - timedelta(minutes=duration_minutes)
                latest_start_slot = self._datetime_to_slot(latest_start_dt, time_slots)
                if latest_start_slot is not None:
                    for slot in range(latest_start_slot + 1, len(time_slots)):
                        if slot in task_vars[task.id]:
                            model.Add(task_vars[task.id][slot] == 0)
        
        # Dependency constraints
        for task in tasks:
            if task.deps:
                for dep_id in task.deps:
                    dep_task = next((t for t in tasks if t.id == dep_id), None)
                    if dep_task:
                        self._add_dependency_constraint(model, task, dep_task, task_vars, time_slots)
    
    def _add_dependency_constraint(
        self, 
        model: cp_model.CpModel, 
        task: Task, 
        dep_task: Task, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ):
        """Add constraint that dependency must complete before task starts."""
        dep_duration_minutes = self._get_task_duration(dep_task)
        dep_duration_slots = (dep_duration_minutes + self.time_resolution_minutes - 1) // self.time_resolution_minutes
        
        for task_start_slot in task_vars[task.id]:
            for dep_start_slot in task_vars[dep_task.id]:
                dep_end_slot = dep_start_slot + dep_duration_slots
                
                # If both tasks are scheduled, dependency must end before task starts
                if dep_end_slot > task_start_slot:
                    model.Add(
                        task_vars[task.id][task_start_slot] + 
                        task_vars[dep_task.id][dep_start_slot] <= 1
                    )
    
    def _add_event_constraints(
        self, 
        model: cp_model.CpModel, 
        events: List[Event], 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ):
        """Add constraints for fixed events."""
        for event in events:
            if not event.hard:
                continue  # Skip soft events for now
            
            start_dt = datetime.fromisoformat(event.start_at.replace('Z', '+00:00'))
            end_dt = datetime.fromisoformat(event.end_at.replace('Z', '+00:00'))
            
            start_slot = self._datetime_to_slot(start_dt, time_slots)
            end_slot = self._datetime_to_slot(end_dt, time_slots)
            
            if start_slot is not None and end_slot is not None:
                # No tasks can overlap with this event
                for task_id, task_starts in task_vars.items():
                    task = next(t for t in self.current_request.tasks if t.id == task_id)
                    duration_minutes = self._get_task_duration(task)
                    duration_slots = (duration_minutes + self.time_resolution_minutes - 1) // self.time_resolution_minutes
                    
                    for start_time_slot, var in task_starts.items():
                        task_end_slot = start_time_slot + duration_slots
                        
                        # If task would overlap with event, it cannot be scheduled
                        if not (task_end_slot <= start_slot or start_time_slot >= end_slot):
                            model.Add(var == 0)
    
    def _add_preference_constraints(
        self, 
        model: cp_model.CpModel, 
        request: SolveRequest, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ):
        """Add preference-based constraints."""
        
        # Add no-meeting windows
        for window in request.constraints.no_meeting_windows:
            start_dt = datetime.fromisoformat(window.start_at.replace('Z', '+00:00'))
            end_dt = datetime.fromisoformat(window.end_at.replace('Z', '+00:00'))
            
            start_slot = self._datetime_to_slot(start_dt, time_slots)
            end_slot = self._datetime_to_slot(end_dt, time_slots)
            
            if start_slot is not None and end_slot is not None:
                # Discourage scheduling tasks during no-meeting windows
                # (This could be implemented as soft constraints in a more sophisticated model)
                pass
    
    def _create_objective(
        self, 
        model: cp_model.CpModel, 
        request: SolveRequest, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ) -> cp_model.LinearExpr:
        """Create the optimization objective function."""
        objective_terms = []
        
        # Base scheduling reward
        for task in request.tasks:
            task_score = self._calculate_task_score(task, request.preferences.strategy)
            for var in task_vars[task.id].values():
                objective_terms.append(var * task_score)
        
        # Energy alignment
        self._add_energy_alignment_terms(
            objective_terms, request, task_vars, time_slots
        )
        
        # Deadline proximity
        self._add_deadline_terms(
            objective_terms, request, task_vars, time_slots
        )
        
        return sum(objective_terms) if objective_terms else model.NewConstant(0)
    
    def _calculate_task_score(self, task: Task, strategy: StrategyType) -> int:
        """Calculate base score for scheduling a task."""
        base_score = 1000  # High base score for scheduling any task
        
        # Strategy-specific scoring
        if strategy == StrategyType.HIT_DEADLINES:
            if task.deadline:
                base_score += 500  # Bonus for tasks with deadlines
        elif strategy == StrategyType.PROTECT_FOCUS:
            if task.energy == EnergyLevel.DEEP:
                base_score += 300  # Bonus for deep work tasks
        
        return base_score
    
    def _add_energy_alignment_terms(
        self, 
        objective_terms: List, 
        request: SolveRequest, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ):
        """Add energy alignment terms to objective."""
        for task in request.tasks:
            if task.energy == EnergyLevel.DEEP:
                # Bonus for scheduling deep work during focus windows
                for window in request.constraints.focus_windows:
                    start_dt = datetime.fromisoformat(window.start_at.replace('Z', '+00:00'))
                    end_dt = datetime.fromisoformat(window.end_at.replace('Z', '+00:00'))
                    
                    start_slot = self._datetime_to_slot(start_dt, time_slots)
                    end_slot = self._datetime_to_slot(end_dt, time_slots)
                    
                    if start_slot is not None and end_slot is not None:
                        for slot_idx, var in task_vars[task.id].items():
                            if start_slot <= slot_idx < end_slot:
                                weight = int(request.preferences.objective_weights.energy_alignment * 10)
                                objective_terms.append(var * weight)
    
    def _add_deadline_terms(
        self, 
        objective_terms: List, 
        request: SolveRequest, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ):
        """Add deadline-related terms to objective."""
        for task in request.tasks:
            if task.deadline:
                deadline_dt = datetime.fromisoformat(task.deadline.replace('Z', '+00:00'))
                
                # Penalty for scheduling closer to deadline
                for slot_idx, var in task_vars[task.id].items():
                    slot_time = time_slots[slot_idx]
                    time_to_deadline = (deadline_dt - slot_time).total_seconds() / 3600  # hours
                    
                    if time_to_deadline > 0:
                        # Bonus for scheduling well before deadline
                        bonus = min(50, int(time_to_deadline * 5))
                        objective_terms.append(var * bonus)
    
    def _extract_blocks(
        self, 
        solver: cp_model.CpSolver, 
        status, 
        request: SolveRequest, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ) -> List[Block]:
        """Extract scheduled blocks from the solver solution."""
        blocks = []
        
        if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            # Add scheduled tasks
            for task in request.tasks:
                for start_slot, var in task_vars[task.id].items():
                    if solver.Value(var) == 1:
                        start_time = time_slots[start_slot]
                        duration_minutes = self._get_task_duration(task)
                        end_time = start_time + timedelta(minutes=duration_minutes)
                        
                        # Determine block type based on task energy
                        block_type = BlockType.DEEP_WORK if task.energy == EnergyLevel.DEEP else BlockType.ADMIN
                        
                        block = Block(
                            id=str(uuid.uuid4()),
                            block_type=block_type,
                            task_id=task.id,
                            start_at=start_time.isoformat(),
                            end_at=end_time.isoformat(),
                            pinned=False,
                            rationale=f"Scheduled {task.title} ({duration_minutes} min)",
                            explain=ExplainDetails(
                                reasons=[f"Optimized placement for {task.energy.value} energy task"],
                                costs={"scheduling_cost": 0.0},
                                soft_constraint_hits=[]
                            )
                        )
                        blocks.append(block)
                        break
            
            # Add fixed events as blocks
            for event in request.events:
                block = Block(
                    id=str(uuid.uuid4()),
                    block_type=BlockType.MEETING,
                    event_id=event.id,
                    start_at=event.start_at,
                    end_at=event.end_at,
                    pinned=True,
                    rationale=f"Fixed event: {event.title}",
                    explain=ExplainDetails(
                        reasons=["Fixed calendar event"],
                        costs={"scheduling_cost": 0.0},
                        soft_constraint_hits=[]
                    )
                )
                blocks.append(block)
            
            # Sort blocks by start time
            blocks.sort(key=lambda b: datetime.fromisoformat(b.start_at.replace('Z', '+00:00')))
        
        return blocks
    
    def _calculate_objective_scores(
        self, 
        solver: cp_model.CpSolver, 
        request: SolveRequest, 
        blocks: List[Block]
    ) -> ObjectiveScores:
        """Calculate objective function scores."""
        
        # Simple implementation - in production this would be more sophisticated
        scheduled_task_count = len([b for b in blocks if b.task_id])
        total_task_count = len(request.tasks)
        
        completion_rate = scheduled_task_count / total_task_count if total_task_count > 0 else 0
        
        return ObjectiveScores(
            lateness=0.0,  # Would calculate based on deadline violations
            fragmentation=0.0,  # Would calculate based on task splitting
            context_switch=0.0,  # Would calculate based on task type changes
            buffer_preservation=completion_rate * 10,  # Simple metric
            energy_alignment=completion_rate * 8,  # Simple metric
            travel_penalty=0.0,  # Would calculate based on location changes
            total_score=completion_rate * 100
        )
    
    def solve_comprehensive(self, request: SolveRequest) -> SolveResponse:
        """Delegate to comprehensive scheduler for advanced features."""
        return self.comprehensive.solve_comprehensive(request)
    
    def replan_from_now(self, request: SolveRequest, current_time: datetime) -> SolveResponse:
        """Delegate to comprehensive scheduler for replanning."""
        return self.comprehensive.replan_from_now(request, current_time)
    
    def check_schedule_violations(
        self,
        blocks: List[Dict[str, Any]],
        constraints: Dict[str, Any],
        tasks: List[Dict[str, Any]] = None,
        events: List[Dict[str, Any]] = None
    ) -> List[ScheduleViolation]:
        """Delegate to comprehensive scheduler for validation."""
        return self.comprehensive.check_schedule_violations(blocks, constraints, tasks, events)
    
    def _generate_changes(
        self, 
        previous_plan: Optional[List[Block]], 
        new_blocks: List[Block]
    ) -> Optional[List[str]]:
        """Generate human-readable changes from previous plan."""
        if not previous_plan:
            return None
        
        changes = []
        
        # Simple change detection - in production this would be more sophisticated
        prev_task_ids = {b.task_id for b in previous_plan if b.task_id}
        new_task_ids = {b.task_id for b in new_blocks if b.task_id}
        
        added_tasks = new_task_ids - prev_task_ids
        removed_tasks = prev_task_ids - new_task_ids
        
        for task_id in added_tasks:
            changes.append(f"Added task {task_id} to schedule")
        
        for task_id in removed_tasks:
            changes.append(f"Removed task {task_id} from schedule")
        
        if not changes:
            changes.append("No significant changes from previous plan")
        
        return changes
    
    def _datetime_to_slot(self, dt: datetime, time_slots: List[datetime]) -> Optional[int]:
        """Convert datetime to time slot index."""
        for i, slot in enumerate(time_slots):
            if slot <= dt < slot + timedelta(minutes=self.time_resolution_minutes):
                return i
        return None
    
    def _has_circular_dependencies(self, tasks: List[Task]) -> bool:
        """Check for circular dependencies in task prerequisites."""
        # Build dependency graph
        graph = {task.id: task.deps or [] for task in tasks}
        
        # DFS to detect cycles
        def has_cycle(node, visited, rec_stack):
            visited.add(node)
            rec_stack.add(node)
            
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    if has_cycle(neighbor, visited, rec_stack):
                        return True
                elif neighbor in rec_stack:
                    return True
            
            rec_stack.remove(node)
            return False
        
        visited = set()
        for task_id in graph:
            if task_id not in visited:
                if has_cycle(task_id, visited, set()):
                    return True
        
        return False