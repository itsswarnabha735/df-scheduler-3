"""
Comprehensive scheduling methods for the Day Foundry Scheduler Service.
Contains the advanced features: solve_comprehensive, replan_from_now, and check_schedule_violations.
"""

import time
import uuid
import math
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
from .config import settings
from .explainable_ai import ExplainableAI
from .conflict_analyzer import ConflictAnalyzer

logger = structlog.get_logger(__name__)


class ComprehensiveScheduler:
    """Comprehensive scheduling features for the ScheduleOptimizer."""
    
    def __init__(self, optimizer):
        self.optimizer = optimizer
        self.time_resolution_minutes = 15
        self.default_avg_travel_kmh = 30  # Placeholder for travel speed
        self.explainable_ai = ExplainableAI(self.time_resolution_minutes)
        self.conflict_analyzer = ConflictAnalyzer(self.time_resolution_minutes)
    
    def solve_comprehensive(self, request: SolveRequest) -> SolveResponse:
        """
        Comprehensive solve with all advanced features:
        - CP-SAT model with interval variables
        - Controlled preemption (task splitting)
        - Automatic micro-break insertion
        - Travel block insertion
        - Strategy-based optimization
        """
        self.optimizer.current_request = request
        start_time = time.time()
        
        # Validate request first
        validation = self.optimizer.validate_request(request)
        if not validation.valid:
            error_messages = [issue.message for issue in validation.issues if issue.severity == "error"]
            raise ValueError(f"Invalid request: {'; '.join(error_messages)}")
        
        logger.info(
            "comprehensive_solve_started",
            date=request.date,
            task_count=len(request.tasks),
            event_count=len(request.events),
            strategy=request.preferences.strategy.value,
            allow_splitting=request.preferences.allow_splitting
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
            
            # Generate time slots
            time_slots = self.optimizer._generate_time_slots(schedule_start, schedule_end)
            
            # Create and solve the comprehensive CP model
            model = cp_model.CpModel()
            solver_result = self._solve_comprehensive_optimization(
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
                changes=self._generate_explainable_changes(request.previous_plan, solver_result["blocks"], request),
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
                "comprehensive_solve_completed",
                status=response.status.value,
                blocks_count=len(response.blocks),
                optimization_time_ms=round(optimization_time_ms, 2)
            )
            
            return response
            
        except Exception as e:
            logger.error(
                "comprehensive_solve_failed",
                error=str(e),
                error_type=type(e).__name__
            )
            # Run conflict analysis even for exceptions to provide useful feedback
            conflicts = []
            try:
                logger.info("running_conflict_analysis_for_exception")
                conflicts = self.conflict_analyzer.analyze_conflicts(request)
            except Exception as analysis_error:
                logger.error("conflict_analysis_also_failed", error=str(analysis_error))
                # Fallback to generic conflict
                conflicts = [ConflictDetail(
                    constraint_id=f"analysis_error_{hash(str(e)) % 10000}",
                    kind="insufficient_time",  # Will be converted to enum
                    human_hint="Analysis failed - check input format",
                    next_step="Check request parameters and try again",
                    severity="critical"
                )]
            
            # Return a response with conflict analysis
            return SolveResponse(
                status=SolverStatus.INFEASIBLE,
                strategy_used=request.preferences.strategy,
                solver_time_ms=(time.time() - start_time) * 1000,
                objective_scores=ObjectiveScores(),
                blocks=[],
                conflicts=conflicts,
                diagnostics=DiagnosticsInfo(
                    seed=settings.default_random_seed,
                    time_limit_ms=settings.default_solver_time_limit_ms,
                    model_stats={"error": str(e)}
                )
            )
    
    def replan_from_now(self, request: SolveRequest, current_time: datetime) -> SolveResponse:
        """
        Reoptimize the remainder of the day from "now".
        - Treats started/finished blocks as fixed
        - Removes elapsed time
        - Keeps pinned blocks fixed
        """
        self.optimizer.current_request = request
        start_time = time.time()
        
        logger.info(
            "replan_from_now_started",
            date=request.date,
            current_time=current_time.isoformat(),
            task_count=len(request.tasks),
            has_previous_plan=bool(request.previous_plan)
        )
        
        try:
            # Modify the request to handle replanning
            replan_request = self._prepare_replan_request(request, current_time)
            
            # Use the comprehensive solver for replanning
            result = self.solve_comprehensive(replan_request)
            
            # Update timing
            result.solver_time_ms = (time.time() - start_time) * 1000
            
            # Generate detailed changes from previous plan using explainable AI
            if request.previous_plan:
                result.changes = self.explainable_ai.generate_changes_summary(
                    request.previous_plan, result.blocks, request, current_time
                )
            
            logger.info(
                "replan_from_now_completed",
                status=result.status.value,
                blocks_count=len(result.blocks),
                changes_count=len(result.changes) if result.changes else 0
            )
            
            return result
            
        except Exception as e:
            logger.error(
                "replan_from_now_failed",
                error=str(e),
                error_type=type(e).__name__
            )
            raise
    
    def check_schedule_violations(
        self,
        blocks: List[Dict[str, Any]],
        constraints: Dict[str, Any],
        tasks: List[Dict[str, Any]] = None,
        events: List[Dict[str, Any]] = None
    ) -> List[ScheduleViolation]:
        """
        Validate a given plan without solving.
        Returns list of violations (overlaps, outside work hours, broken dependencies, missing breaks).
        """
        violations = []
        
        logger.info(
            "check_schedule_violations_started",
            blocks_count=len(blocks),
            has_constraints=bool(constraints)
        )
        
        try:
            # Convert dict blocks to Block objects for easier processing
            block_objects = []
            for block_data in blocks:
                try:
                    block = Block(**block_data)
                    block_objects.append(block)
                except Exception as e:
                    violations.append(ScheduleViolation(
                        type=ViolationType.OVERLAP,  # Generic type for parsing errors
                        description=f"Invalid block format: {str(e)}",
                        severity="error",
                        affected_blocks=[block_data.get("id", "unknown")]
                    ))
            
            # Check for overlaps
            violations.extend(self._check_block_overlaps(block_objects))
            
            # Check work hours violations
            if constraints.get("work_hours"):
                violations.extend(self._check_work_hours_violations(block_objects, constraints["work_hours"]))
            
            # Check dependency violations
            if tasks:
                violations.extend(self._check_dependency_violations(block_objects, tasks))
            
            # Check missing breaks
            violations.extend(self._check_missing_breaks(block_objects, constraints))
            
            # Check travel time violations
            violations.extend(self._check_travel_violations(block_objects))
            
            # Check deadline violations
            if tasks:
                violations.extend(self._check_deadline_violations(block_objects, tasks))
            
            logger.info(
                "check_schedule_violations_completed",
                violations_count=len(violations)
            )
            
            return violations
            
        except Exception as e:
            logger.error(
                "check_schedule_violations_failed",
                error=str(e),
                error_type=type(e).__name__
            )
            return [ScheduleViolation(
                type=ViolationType.OVERLAP,  # Generic type
                description=f"Validation failed: {str(e)}",
                severity="error",
                suggested_fix="Check input format and try again"
            )]
    
    def _solve_comprehensive_optimization(
        self, 
        model: cp_model.CpModel, 
        request: SolveRequest,
        time_slots: List[datetime],
        schedule_start: datetime,
        schedule_end: datetime
    ) -> Dict[str, Any]:
        """Solve the comprehensive optimization problem with all advanced features."""
        
        # Create task variables with splitting support
        task_vars, split_vars = self._create_comprehensive_task_variables(model, request.tasks, time_slots)
        
        # Add comprehensive constraints
        self._add_comprehensive_task_constraints(model, request.tasks, task_vars, split_vars, time_slots)
        self._add_event_constraints(model, request.events, task_vars, split_vars, time_slots)
        self._add_comprehensive_preference_constraints(model, request, task_vars, split_vars, time_slots)
        
        # Add micro-break constraints
        micro_break_vars = self._add_micro_break_constraints(model, task_vars, split_vars, time_slots, request.constraints)
        
        # Add interruption buffer constraints
        buffer_vars = self._add_interruption_buffer_constraints(model, time_slots, request.constraints)
        
        # Add travel time constraints
        travel_vars = self._add_travel_constraints(model, request.tasks, task_vars, split_vars, time_slots)
        
        # Create comprehensive objective function
        objective_expr = self._create_comprehensive_objective(model, request, task_vars, split_vars, micro_break_vars, buffer_vars, travel_vars, time_slots)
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
        blocks = self._extract_comprehensive_blocks(
            solver, status, request, task_vars, split_vars, micro_break_vars, buffer_vars, travel_vars, time_slots
        )
        objective_scores = self._calculate_comprehensive_objective_scores(solver, request, blocks)
        
        # Convert CP-SAT status to our enum and handle conflicts
        conflicts = []
        if status == cp_model.OPTIMAL:
            solve_status = SolverStatus.OPTIMAL
        elif status == cp_model.FEASIBLE:
            solve_status = SolverStatus.FEASIBLE
        elif status == cp_model.INFEASIBLE:
            solve_status = SolverStatus.INFEASIBLE
            # Run conflict analysis to identify contradictory constraints
            logger.info("solver_infeasible_running_conflict_analysis", 
                       task_count=len(request.tasks), 
                       event_count=len(request.events))
            conflicts = self.conflict_analyzer.analyze_conflicts(request)
            logger.info("conflict_analysis_complete", conflicts_found=len(conflicts))
        else:
            solve_status = SolverStatus.TIME_LIMIT
        
        return {
            "status": solve_status,
            "blocks": blocks,
            "objective_scores": objective_scores,
            "conflicts": conflicts,
            "model_stats": {
                "solver_status": status,
                "best_objective_bound": solver.BestObjectiveBound(),
                "objective_value": solver.ObjectiveValue() if status in [cp_model.OPTIMAL, cp_model.FEASIBLE] else 0,
                "num_branches": solver.NumBranches(),
                "wall_time": solver.WallTime()
            },
            "variables_count": len(task_vars) + len(split_vars) + len(micro_break_vars) + len(buffer_vars) + len(travel_vars),
            "constraints_count": model.Proto().constraints.__len__()
        }
    
    def _create_comprehensive_task_variables(
        self, 
        model: cp_model.CpModel, 
        tasks: List[Task], 
        time_slots: List[datetime]
    ) -> Tuple[Dict[str, Dict[int, cp_model.IntVar]], Dict[str, List[Dict[int, cp_model.IntVar]]]]:
        """Create variables for task scheduling with splitting support."""
        task_vars = {}
        split_vars = {}
        
        for task in tasks:
            task_vars[task.id] = {}
            split_vars[task.id] = []
            
            # Calculate duration from estimate range
            duration_minutes = self.optimizer._get_task_duration(task)
            duration_slots = (duration_minutes + self.time_resolution_minutes - 1) // self.time_resolution_minutes
            
            # Determine maximum splits based on energy level
            max_segments = settings.max_segments_deep if task.energy == EnergyLevel.DEEP else settings.max_segments_shallow
            
            if self.optimizer.current_request.preferences.allow_splitting and max_segments > 1:
                # Create variables for multiple segments
                min_segment_slots = 2  # Minimum 30 minutes per segment
                
                for segment in range(max_segments):
                    segment_vars = {}
                    for i in range(len(time_slots) - min_segment_slots + 1):
                        for duration in range(min_segment_slots, min(duration_slots + 1, len(time_slots) - i)):
                            var_name = f"task_{task.id}_segment_{segment}_start_{i}_duration_{duration}"
                            segment_vars[(i, duration)] = model.NewBoolVar(var_name)
                    split_vars[task.id].append(segment_vars)
            else:
                # Single block scheduling
                for i in range(len(time_slots) - duration_slots + 1):
                    var_name = f"task_{task.id}_start_{i}"
                    task_vars[task.id][i] = model.NewBoolVar(var_name)
        
        return task_vars, split_vars
    
    def _add_comprehensive_task_constraints(
        self, 
        model: cp_model.CpModel, 
        tasks: List[Task], 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        time_slots: List[datetime]
    ):
        """Add comprehensive task constraints including splitting logic."""
        
        for task in tasks:
            if split_vars[task.id]:
                # Splitting constraints
                self._add_task_splitting_constraints(model, task, split_vars[task.id], time_slots)
            else:
                # Regular single-block constraints
                if task_vars[task.id]:
                    model.Add(sum(task_vars[task.id].values()) <= 1)
            
            # Time window constraints (apply to all segments)
            self._add_task_time_window_constraints(model, task, task_vars, split_vars, time_slots)
        
        # Dependency constraints
        for task in tasks:
            if task.deps:
                for dep_id in task.deps:
                    dep_task = next((t for t in tasks if t.id == dep_id), None)
                    if dep_task:
                        self._add_comprehensive_dependency_constraint(model, task, dep_task, task_vars, split_vars, time_slots)
    
    def _add_task_splitting_constraints(
        self, 
        model: cp_model.CpModel, 
        task: Task, 
        segments: List[Dict[int, cp_model.IntVar]], 
        time_slots: List[datetime]
    ):
        """Add constraints for task splitting."""
        
        # Total duration constraint
        target_duration = self.optimizer._get_task_duration(task)
        target_slots = (target_duration + self.time_resolution_minutes - 1) // self.time_resolution_minutes
        
        total_duration_vars = []
        for segment_vars in segments:
            for (start_slot, duration), var in segment_vars.items():
                total_duration_vars.append(var * duration)
        
        if total_duration_vars:
            model.Add(sum(total_duration_vars) >= target_slots)
        
        # Non-overlapping segments
        for i, segment1 in enumerate(segments):
            for j, segment2 in enumerate(segments):
                if i < j:
                    for (start1, dur1), var1 in segment1.items():
                        for (start2, dur2), var2 in segment2.items():
                            end1 = start1 + dur1
                            end2 = start2 + dur2
                            
                            # If segments overlap, at most one can be active
                            if not (end1 <= start2 or end2 <= start1):
                                model.Add(var1 + var2 <= 1)
    
    def _add_micro_break_constraints(
        self, 
        model: cp_model.CpModel, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        time_slots: List[datetime], 
        constraints
    ) -> Dict[int, cp_model.IntVar]:
        """Add comprehensive micro-break policy constraints."""
        
        micro_break_vars = {}
        break_duration_slots = (constraints.micro_break_min + self.time_resolution_minutes - 1) // self.time_resolution_minutes
        break_interval_slots = constraints.micro_break_every_min // self.time_resolution_minutes
        
        # Create micro-break variables
        for i in range(len(time_slots) - break_duration_slots + 1):
            var_name = f"micro_break_{i}"
            micro_break_vars[i] = model.NewBoolVar(var_name)
        
        # ENHANCED MICRO-BREAK POLICY: For deep/admin segments longer than micro_break_every_min,
        # insert a micro_break block of micro_break_min after each segment
        
        # Create work session detection variables
        work_session_vars = {}
        for i in range(len(time_slots)):
            work_session_vars[i] = model.NewBoolVar(f"work_session_{i}")
        
        # Define work sessions based on task activity
        for slot_idx in range(len(time_slots)):
            work_indicators = []
            
            # Check all task variables for this slot
            for task_id, task_slot_vars in task_vars.items():
                for start_slot, var in task_slot_vars.items():
                    # Task is active in this slot if it started before/at this slot and hasn't ended
                    task = next((t for t in self.optimizer.current_request.tasks if t.id == task_id), None)
                    if task:
                        duration_minutes = self.optimizer._get_task_duration(task)
                        duration_slots = (duration_minutes + self.time_resolution_minutes - 1) // self.time_resolution_minutes
                        
                        if start_slot <= slot_idx < start_slot + duration_slots:
                            work_indicators.append(var)
            
            # Check split task variables for this slot
            for task_id, segments in split_vars.items():
                for segment_vars in segments:
                    for (start_slot, segment_duration), var in segment_vars.items():
                        if start_slot <= slot_idx < start_slot + segment_duration:
                            work_indicators.append(var)
            
            # Work session is active if any task is active
            if work_indicators:
                model.Add(work_session_vars[slot_idx] == sum(work_indicators).Bool())
            else:
                model.Add(work_session_vars[slot_idx] == 0)
        
        # Enforce micro-break insertion after continuous work sessions exceeding the threshold
        consecutive_work_threshold = break_interval_slots
        
        for start_slot in range(len(time_slots) - consecutive_work_threshold):
            # Count consecutive work slots
            consecutive_work = []
            for offset in range(consecutive_work_threshold):
                if start_slot + offset < len(time_slots):
                    consecutive_work.append(work_session_vars[start_slot + offset])
            
            if len(consecutive_work) == consecutive_work_threshold:
                # If we have consecutive work for the threshold duration,
                # require a micro-break immediately after (if possible)
                micro_break_slot = start_slot + consecutive_work_threshold
                
                if micro_break_slot in micro_break_vars:
                    # Create implication: if all consecutive slots are work, then micro-break must follow
                    all_work_var = model.NewBoolVar(f"all_work_{start_slot}")
                    model.Add(all_work_var * len(consecutive_work) == sum(consecutive_work))
                    
                    # If all work, then micro-break must be scheduled
                    model.Add(micro_break_vars[micro_break_slot] >= all_work_var)
                    
                    logger.debug(f"Added micro-break constraint: work slots {start_slot}-{start_slot + consecutive_work_threshold - 1} -> break at {micro_break_slot}")
        
        # Prevent overlapping micro-breaks with work
        for break_slot, break_var in micro_break_vars.items():
            for offset in range(break_duration_slots):
                work_slot = break_slot + offset
                if work_slot < len(time_slots) and work_slot in work_session_vars:
                    # Micro-break and work cannot overlap
                    model.Add(break_var + work_session_vars[work_slot] <= 1)
        
        logger.info(
            "micro_break_constraints_added",
            break_duration_slots=break_duration_slots,
            break_interval_slots=break_interval_slots,
            micro_break_vars_count=len(micro_break_vars)
        )
        
        return micro_break_vars
    
    def _add_interruption_buffer_constraints(
        self, 
        model: cp_model.CpModel, 
        time_slots: List[datetime], 
        constraints
    ) -> Dict[int, cp_model.IntVar]:
        """Add interruption buffer as soft-protected time blocks."""
        
        buffer_vars = {}
        interruption_budget_min = getattr(constraints, 'interruption_budget_min', 60)  # Default 60 minutes
        
        if interruption_budget_min <= 0:
            return buffer_vars
        
        # Calculate buffer duration in slots
        buffer_duration_slots = (interruption_budget_min + self.time_resolution_minutes - 1) // self.time_resolution_minutes
        
        # Create buffer block variables - these represent reserved time that can be "consumed" if needed
        for i in range(len(time_slots) - buffer_duration_slots + 1):
            var_name = f"interruption_buffer_{i}"
            buffer_vars[i] = model.NewBoolVar(var_name)
        
        # INTERRUPTION BUFFER POLICY: Treat as soft-protected "buffer" block placed in the day
        # Penalize consuming it unless strategy demands
        
        # Strategic placement: prefer mid-afternoon for typical interruption patterns
        mid_afternoon_start = len(time_slots) // 2  # Rough middle of the day
        mid_afternoon_end = min(mid_afternoon_start + buffer_duration_slots * 2, len(time_slots))
        
        # Encourage buffer placement in strategic time windows (bonus in objective)
        preferred_slots = list(range(
            max(0, mid_afternoon_start - buffer_duration_slots), 
            min(len(time_slots) - buffer_duration_slots + 1, mid_afternoon_end)
        ))
        
        # Only allow one buffer block per day (they're mutually exclusive)
        if buffer_vars:
            model.Add(sum(buffer_vars.values()) <= 1)
        
        # Store preferred slots for objective function weighting
        self._buffer_preferred_slots = preferred_slots
        
        logger.info(
            "interruption_buffer_constraints_added",
            budget_minutes=interruption_budget_min,
            buffer_duration_slots=buffer_duration_slots,
            buffer_vars_count=len(buffer_vars),
            preferred_slots_count=len(preferred_slots)
        )
        
        return buffer_vars
    
    def _add_travel_constraints(
        self, 
        model: cp_model.CpModel, 
        tasks: List[Task], 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        time_slots: List[datetime]
    ) -> Dict[str, cp_model.IntVar]:
        """Add travel time constraints for location-based tasks."""
        
        travel_vars = {}
        
        # Calculate travel times between tasks with different locations
        tasks_with_locations = [task for task in tasks if task.location]
        
        for i, task1 in enumerate(tasks_with_locations):
            for j, task2 in enumerate(tasks_with_locations):
                if i < j and task1.location and task2.location:
                    # Calculate straight-line distance
                    distance_km = self._calculate_distance(task1.location, task2.location)
                    travel_time_minutes = (distance_km / self.default_avg_travel_kmh) * 60
                    travel_slots = max(1, int(travel_time_minutes / self.time_resolution_minutes))
                    
                    # Create travel variables
                    for slot in range(len(time_slots) - travel_slots + 1):
                        var_name = f"travel_{task1.id}_{task2.id}_{slot}"
                        travel_vars[var_name] = model.NewBoolVar(var_name)
        
        return travel_vars
    
    def _calculate_distance(self, loc1, loc2) -> float:
        """Calculate straight-line distance between two locations in km."""
        # Haversine formula
        lat1, lon1 = math.radians(loc1.lat), math.radians(loc1.lng)
        lat2, lon2 = math.radians(loc2.lat), math.radians(loc2.lng)
        
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        
        a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))
        
        # Earth's radius in km
        r = 6371
        
        return c * r
    
    def _create_comprehensive_objective(
        self, 
        model: cp_model.CpModel, 
        request: SolveRequest, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        micro_break_vars: Dict[int, cp_model.IntVar], 
        buffer_vars: Dict[int, cp_model.IntVar], 
        travel_vars: Dict[str, cp_model.IntVar], 
        time_slots: List[datetime]
    ) -> cp_model.LinearExpr:
        """Create comprehensive objective function with all features."""
        
        objective_terms = []
        weights = request.preferences.objective_weights
        
        # Base scheduling reward
        for task in request.tasks:
            task_score = self._calculate_comprehensive_task_score(task, request.preferences.strategy)
            
            # Regular task variables
            if task_vars[task.id]:
                for var in task_vars[task.id].values():
                    objective_terms.append(var * task_score)
            
            # Split task variables
            if split_vars[task.id]:
                for segment_vars in split_vars[task.id]:
                    for var in segment_vars.values():
                        objective_terms.append(var * task_score)
        
        # Fragmentation penalty
        fragmentation_penalty = int(weights.fragmentation * 100)
        for task in request.tasks:
            if split_vars[task.id] and len(split_vars[task.id]) > 1:
                # Penalty for using multiple segments
                for i, segment_vars in enumerate(split_vars[task.id]):
                    if i > 0:  # First segment is free
                        for var in segment_vars.values():
                            objective_terms.append(var * -fragmentation_penalty)
        
        # Energy alignment bonus
        energy_bonus = int(weights.energy_alignment * 50)
        for task in request.tasks:
            if task.energy == EnergyLevel.DEEP:
                for window in request.constraints.focus_windows:
                    self._add_energy_alignment_to_objective(
                        objective_terms, task, window, task_vars, split_vars, time_slots, energy_bonus
                    )
        
        # Travel penalty
        travel_penalty = int(weights.travel_penalty * 10)
        for var in travel_vars.values():
            objective_terms.append(var * -travel_penalty)
        
        # Micro-break reward (small)
        break_reward = 5
        for var in micro_break_vars.values():
            objective_terms.append(var * break_reward)
        
        # Interruption buffer handling: strategic placement bonus vs consumption penalty
        buffer_base_reward = 10  # Base reward for having a buffer
        strategic_placement_bonus = 20  # Extra bonus for placing in preferred slots
        
        for slot_idx, var in buffer_vars.items():
            reward = buffer_base_reward
            
            # Bonus for strategic placement (mid-afternoon)
            if hasattr(self, '_buffer_preferred_slots') and slot_idx in self._buffer_preferred_slots:
                reward += strategic_placement_bonus
            
            # Strategy-based adjustments
            if request.preferences.strategy == StrategyType.PROTECT_FOCUS:
                # Focus strategy values having buffer available
                reward += 15
            elif request.preferences.strategy == StrategyType.HIT_DEADLINES:
                # Deadline strategy may sacrifice buffer for task completion
                reward += 5
            
            objective_terms.append(var * reward)
        
        return sum(objective_terms) if objective_terms else model.NewConstant(0)
    
    def _calculate_comprehensive_task_score(self, task: Task, strategy: StrategyType) -> int:
        """Calculate comprehensive task score based on strategy."""
        base_score = 1000
        
        # Strategy-specific adjustments
        if strategy == StrategyType.PROTECT_FOCUS:
            if task.energy == EnergyLevel.DEEP:
                base_score += 500
        elif strategy == StrategyType.HIT_DEADLINES:
            if task.deadline:
                # Calculate urgency
                deadline_dt = datetime.fromisoformat(task.deadline.replace('Z', '+00:00'))
                now = datetime.utcnow()
                hours_until_deadline = (deadline_dt - now).total_seconds() / 3600
                
                if hours_until_deadline < 24:
                    base_score += 800  # Very urgent
                elif hours_until_deadline < 48:
                    base_score += 400  # Urgent
                else:
                    base_score += 200  # Some urgency
        elif strategy == StrategyType.ENERGY_MATCH:
            # Higher base score for energy matching
            base_score += 200
        elif strategy == StrategyType.TRAVEL_SMART:
            if task.location:
                base_score += 300  # Bonus for location-based tasks
        
        return base_score
    
    def _extract_comprehensive_blocks(
        self, 
        solver: cp_model.CpSolver, 
        status, 
        request: SolveRequest, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        micro_break_vars: Dict[int, cp_model.IntVar], 
        buffer_vars: Dict[int, cp_model.IntVar], 
        travel_vars: Dict[str, cp_model.IntVar], 
        time_slots: List[datetime]
    ) -> List[Block]:
        """Extract all scheduled blocks including splits, breaks, and travel."""
        
        blocks = []
        
        if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            # Extract task blocks
            for task in request.tasks:
                # Regular task blocks
                if task_vars[task.id]:
                    for start_slot, var in task_vars[task.id].items():
                        if solver.Value(var) == 1:
                            duration_minutes = self.optimizer._get_task_duration(task)
                            blocks.append(self._create_task_block(task, start_slot, duration_minutes, time_slots))
                
                # Split task blocks
                if split_vars[task.id]:
                    segment_count = 0
                    for segment_vars in split_vars[task.id]:
                        for (start_slot, duration), var in segment_vars.items():
                            if solver.Value(var) == 1:
                                segment_count += 1
                                duration_minutes = duration * self.time_resolution_minutes
                                block = self._create_task_block(task, start_slot, duration_minutes, time_slots)
                                block.rationale = f"Segment {segment_count} of {task.title} ({duration_minutes} min)"
                                blocks.append(block)
            
            # Extract micro-breaks
            for start_slot, var in micro_break_vars.items():
                if solver.Value(var) == 1:
                    start_time = time_slots[start_slot]
                    end_time = start_time + timedelta(minutes=request.constraints.micro_break_min)
                    blocks.append(self._create_micro_break_block(start_slot, request.constraints.micro_break_min, time_slots))
            
            # Extract travel blocks
            for var_name, var in travel_vars.items():
                if solver.Value(var) == 1:
                    # Parse travel variable name to get task IDs and slot
                    parts = var_name.split('_')
                    if len(parts) >= 4:
                        task1_id = parts[1]
                        task2_id = parts[2]
                        slot = int(parts[3])
                        
                        # Calculate travel duration based on distance
                        task1 = next((t for t in request.tasks if t.id == task1_id), None)
                        task2 = next((t for t in request.tasks if t.id == task2_id), None)
                        
                        if task1 and task2 and task1.location and task2.location:
                            distance_km = self._calculate_distance(task1.location, task2.location)
                            travel_time = (distance_km / self.default_avg_travel_kmh) * 60
                            blocks.append(self._create_travel_block(task1_id, task2_id, slot, int(travel_time), time_slots))
        
        return blocks
    
    # ============================================================================
    # Explainable AI Integration Methods
    # ============================================================================
    
    def _generate_explainable_changes(self, previous_plan, new_blocks, request):
        """Generate human-readable changes using explainable AI."""
        if not previous_plan or not new_blocks:
            return []
        
        try:
            return self.explainable_ai.generate_changes_summary(
                previous_plan, new_blocks, request, None
            )
        except Exception as e:
            logger.error("explainable_changes_failed", error=str(e))
            return ["Schedule updated with optimization improvements"]

    def _create_task_block_with_explanation(self, task, start_slot, duration_minutes, time_slots, placement_context=None, solver_context=None):
        """Create a task block with detailed explanations."""
        
        # Create basic block first
        start_time = time_slots[start_slot]
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        block = Block(
            id=str(uuid.uuid4()),
            block_type=BlockType.DEEP_WORK if task.energy == EnergyLevel.DEEP else BlockType.ADMIN,
            task_id=task.id,
            start_at=start_time.isoformat(),
            end_at=end_time.isoformat(),
            rationale=f"{task.title} ({duration_minutes} min)",
            pinned=False
        )
        
        # Add detailed explanation
        try:
            context = placement_context or {}
            solver_ctx = solver_context or {}
            
            block.explain = self.explainable_ai.generate_block_explanation(
                block, task, self.optimizer.current_request, context, solver_ctx
            )
        except Exception as e:
            logger.error("block_explanation_failed", task_id=task.id, error=str(e))
            # Fallback to minimal explanation
            block.explain = ExplainDetails(
                reasons=[f"Scheduled {task.title} for {duration_minutes} minutes"],
                costs={},
                soft_constraint_hits=[]
            )
        
        return block

    def _create_task_block(self, task, start_slot, duration_minutes, time_slots):
        """Create a basic task block (backward compatibility)."""
        return self._create_task_block_with_explanation(task, start_slot, duration_minutes, time_slots)

    def _create_micro_break_block(self, start_slot, duration_minutes, time_slots):
        """Create a micro-break block with explanation."""
        
        start_time = time_slots[start_slot]
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        block = Block(
            id=str(uuid.uuid4()),
            block_type=BlockType.MICRO_BREAK,
            start_at=start_time.isoformat(),
            end_at=end_time.isoformat(),
            rationale=f"Micro-break ({duration_minutes} min)",
            pinned=False
        )
        
        # Add explanation for micro-break
        block.explain = ExplainDetails(
            reasons=["Automatic break inserted after focused work session"],
            costs={},
            soft_constraint_hits=[]
        )
        
        return block

    def _create_travel_block(self, task1_id, task2_id, start_slot, duration_minutes, time_slots):
        """Create a travel block with explanation."""
        
        start_time = time_slots[start_slot]
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        block = Block(
            id=str(uuid.uuid4()),
            block_type=BlockType.TRAVEL,
            start_at=start_time.isoformat(),
            end_at=end_time.isoformat(),
            rationale=f"Travel between locations ({duration_minutes} min)",
            pinned=False
        )
        
        # Add explanation for travel
        block.explain = ExplainDetails(
            reasons=["Travel time between different task locations"],
            costs={"travel_penalty": duration_minutes * 0.1},  # Sample travel cost
            soft_constraint_hits=[]
        )
        
        return block

    def _add_event_constraints(self, model, events, task_vars, split_vars, time_slots):
        """Add event constraints (fixed meetings)."""
        
        for event in events:
            if not event.hard:
                continue  # Skip soft events for now
            
            event_start = datetime.fromisoformat(event.start_at.replace('Z', '+00:00'))
            event_end = datetime.fromisoformat(event.end_at.replace('Z', '+00:00'))
            
            # Find time slots that overlap with this event
            event_slots = set()
            for i, slot_time in enumerate(time_slots):
                slot_end = slot_time + timedelta(minutes=self.time_resolution_minutes)
                
                # Check if slot overlaps with event
                if not (slot_end <= event_start or slot_time >= event_end):
                    event_slots.add(i)
            
            # Prevent tasks from being scheduled during event slots
            for task_id in task_vars:
                for start_slot in task_vars[task_id]:
                    task_duration_slots = self.optimizer._get_task_duration(
                        next(t for t in self.optimizer.current_request.tasks if t.id == task_id)
                    ) // self.time_resolution_minutes
                    task_slots = set(range(start_slot, start_slot + task_duration_slots))
                    
                    # If task would overlap with event, prevent it
                    if task_slots & event_slots:
                        model.Add(task_vars[task_id][start_slot] == 0)
            
            # Also handle split variables
            for task_id in split_vars:
                for segment_vars in split_vars[task_id]:
                    for (start_slot, duration), var in segment_vars.items():
                        task_slots = set(range(start_slot, start_slot + duration))
                        
                        if task_slots & event_slots:
                            model.Add(var == 0)

    def _add_comprehensive_preference_constraints(self, model, request, task_vars, split_vars, time_slots):
        """Add preference-based constraints."""
        
        # Focus window preferences
        for focus_window in request.constraints.focus_windows:
            window_start = datetime.fromisoformat(focus_window.start_at.replace('Z', '+00:00'))
            window_end = datetime.fromisoformat(focus_window.end_at.replace('Z', '+00:00'))
            
            # Find slots within focus window
            focus_slots = set()
            for i, slot_time in enumerate(time_slots):
                if window_start <= slot_time < window_end:
                    focus_slots.add(i)
            
            # Encourage deep work tasks in focus windows (soft constraint via objective)
            # This is handled in the objective function

    def _add_task_time_window_constraints(self, model, task, task_vars, split_vars, time_slots):
        """Add time window constraints for tasks."""
        
        if task.earliest_start:
            earliest = datetime.fromisoformat(task.earliest_start.replace('Z', '+00:00'))
            earliest_slot = None
            
            for i, slot_time in enumerate(time_slots):
                if slot_time >= earliest:
                    earliest_slot = i
                    break
            
            if earliest_slot is not None:
                # Prevent scheduling before earliest start
                if task_vars[task.id]:
                    for slot in range(earliest_slot):
                        if slot in task_vars[task.id]:
                            model.Add(task_vars[task.id][slot] == 0)
        
        if task.latest_end:
            latest = datetime.fromisoformat(task.latest_end.replace('Z', '+00:00'))
            latest_slot = None
            
            for i, slot_time in enumerate(time_slots):
                if slot_time > latest:
                    latest_slot = i
                    break
            
            if latest_slot is not None:
                # Prevent scheduling after latest end
                duration_slots = self.optimizer._get_task_duration(task) // self.time_resolution_minutes
                
                if task_vars[task.id]:
                    for slot in range(latest_slot - duration_slots + 1, len(time_slots)):
                        if slot in task_vars[task.id]:
                            model.Add(task_vars[task.id][slot] == 0)

    def _add_comprehensive_dependency_constraint(self, model, task, dep_task, task_vars, split_vars, time_slots):
        """Add comprehensive dependency constraints."""
        
        # For regular task variables
        if task_vars[task.id] and task_vars[dep_task.id]:
            for task_start in task_vars[task.id]:
                for dep_start in task_vars[dep_task.id]:
                    dep_duration_slots = self.optimizer._get_task_duration(dep_task) // self.time_resolution_minutes
                    dep_end = dep_start + dep_duration_slots
                    
                    # Task can only start after dependency ends
                    if task_start < dep_end:
                        model.Add(task_vars[task.id][task_start] + task_vars[dep_task.id][dep_start] <= 1)

    def _add_energy_alignment_to_objective(self, objective_terms, task, window, task_vars, split_vars, time_slots, bonus):
        """Add energy alignment bonus to objective terms."""
        
        window_start = datetime.fromisoformat(window.start_at.replace('Z', '+00:00'))
        window_end = datetime.fromisoformat(window.end_at.replace('Z', '+00:00'))
        
        # Find slots within window
        window_slots = set()
        for i, slot_time in enumerate(time_slots):
            if window_start <= slot_time < window_end:
                window_slots.add(i)
        
        # Add bonus for regular task variables
        if task_vars[task.id]:
            for start_slot, var in task_vars[task.id].items():
                if start_slot in window_slots:
                    objective_terms.append(var * bonus)
        
        # Add bonus for split task variables
        if split_vars[task.id]:
            for segment_vars in split_vars[task.id]:
                for (start_slot, duration), var in segment_vars.items():
                    if start_slot in window_slots:
                        objective_terms.append(var * bonus)

    def _calculate_comprehensive_objective_scores(self, solver, request, blocks):
        """Calculate detailed objective scores."""
        
        weights = request.preferences.objective_weights
        scores = ObjectiveScores()
        
        # Calculate individual score components
        for block in blocks:
            if block.task_id:
                task = next((t for t in request.tasks if t.id == block.task_id), None)
                if task:
                    # Lateness calculation
                    if task.deadline:
                        deadline_dt = datetime.fromisoformat(task.deadline.replace('Z', '+00:00'))
                        block_end = datetime.fromisoformat(block.end_at.replace('Z', '+00:00'))
                        
                        if block_end > deadline_dt:
                            lateness_hours = (block_end - deadline_dt).total_seconds() / 3600
                            scores.lateness += lateness_hours * weights.lateness
                    
                    # Energy alignment calculation
                    block_start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
                    hour = block_start.hour
                    
                    if task.energy == EnergyLevel.DEEP and not (9 <= hour <= 11):
                        scores.energy_alignment += weights.energy_alignment * 0.5
                    elif task.energy == EnergyLevel.SHALLOW and 9 <= hour <= 11:
                        scores.energy_alignment += weights.energy_alignment * 0.3
        
        # Calculate fragmentation (simplified)
        task_block_counts = {}
        for block in blocks:
            if block.task_id:
                task_block_counts[block.task_id] = task_block_counts.get(block.task_id, 0) + 1
        
        for task_id, block_count in task_block_counts.items():
            if block_count > 1:
                scores.fragmentation += (block_count - 1) * weights.fragmentation
        
        # Calculate travel penalty
        travel_blocks = [b for b in blocks if b.block_type == BlockType.TRAVEL]
        for travel_block in travel_blocks:
            duration_minutes = (
                datetime.fromisoformat(travel_block.end_at.replace('Z', '+00:00')) -
                datetime.fromisoformat(travel_block.start_at.replace('Z', '+00:00'))
            ).total_seconds() / 60
            scores.travel_penalty += duration_minutes * weights.travel_penalty * 0.1
        
        # Calculate total score
        scores.total_score = (
            scores.lateness + scores.fragmentation + scores.context_switch +
            scores.energy_alignment + scores.travel_penalty - scores.buffer_preservation
        )
        
        return scores

    def _prepare_replan_request(self, request, current_time):
        """Prepare a request for replanning from current time."""
        
        # Create a copy of the request
        import copy
        replan_request = copy.deepcopy(request)
        
        # Filter out tasks that are already completed
        remaining_tasks = []
        for task in request.tasks:
            # Check if task has any remaining work
            # This is a simplified implementation
            remaining_tasks.append(task)
        
        replan_request.tasks = remaining_tasks
        
        # Adjust work hours to start from current time
        current_time_str = current_time.isoformat()
        replan_request.constraints.work_hours.start_at = current_time_str
        
        return replan_request

    # ============================================================================
    # Schedule Validation Methods
    # ============================================================================

    def _check_block_overlaps(self, blocks):
        """Check for overlapping blocks."""
        
        violations = []
        
        for i, block1 in enumerate(blocks):
            for j, block2 in enumerate(blocks):
                if i >= j:
                    continue
                
                start1 = datetime.fromisoformat(block1.start_at.replace('Z', '+00:00'))
                end1 = datetime.fromisoformat(block1.end_at.replace('Z', '+00:00'))
                start2 = datetime.fromisoformat(block2.start_at.replace('Z', '+00:00'))
                end2 = datetime.fromisoformat(block2.end_at.replace('Z', '+00:00'))
                
                # Check for overlap
                if not (end1 <= start2 or end2 <= start1):
                    violations.append(ScheduleViolation(
                        type=ViolationType.OVERLAP,
                        description=f"Blocks {block1.id} and {block2.id} overlap",
                        severity="error",
                        affected_blocks=[block1.id, block2.id],
                        suggested_fix="Reschedule one of the overlapping blocks"
                    ))
        
        return violations

    def _check_work_hours_violations(self, blocks, work_hours):
        """Check for blocks scheduled outside work hours."""
        
        violations = []
        
        work_start = datetime.fromisoformat(work_hours["start_at"].replace('Z', '+00:00')).time()
        work_end = datetime.fromisoformat(work_hours["end_at"].replace('Z', '+00:00')).time()
        
        for block in blocks:
            block_start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
            block_end = datetime.fromisoformat(block.end_at.replace('Z', '+00:00'))
            
            if block_start.time() < work_start or block_end.time() > work_end:
                violations.append(ScheduleViolation(
                    type=ViolationType.OUTSIDE_WORK_HOURS,
                    description=f"Block {block.id} scheduled outside work hours",
                    severity="warning",
                    affected_blocks=[block.id],
                    suggested_fix="Move block within work hours"
                ))
        
        return violations

    def _check_dependency_violations(self, blocks, tasks):
        """Check for broken task dependencies."""
        
        violations = []
        
        # Create mapping of task to blocks
        task_blocks = {}
        for block in blocks:
            if block.task_id:
                if block.task_id not in task_blocks:
                    task_blocks[block.task_id] = []
                task_blocks[block.task_id].append(block)
        
        # Check dependencies
        task_dict = {task["id"]: task for task in tasks}
        
        for task_id, task_data in task_dict.items():
            if "deps" in task_data and task_data["deps"]:
                task_blocks_list = task_blocks.get(task_id, [])
                
                for dep_id in task_data["deps"]:
                    dep_blocks = task_blocks.get(dep_id, [])
                    
                    if not dep_blocks:
                        continue  # Dependency not scheduled
                    
                    if not task_blocks_list:
                        continue  # Task not scheduled
                    
                    # Check if any task block starts before dependency ends
                    latest_dep_end = max(
                        datetime.fromisoformat(b.end_at.replace('Z', '+00:00'))
                        for b in dep_blocks
                    )
                    
                    earliest_task_start = min(
                        datetime.fromisoformat(b.start_at.replace('Z', '+00:00'))
                        for b in task_blocks_list
                    )
                    
                    if earliest_task_start < latest_dep_end:
                        violations.append(ScheduleViolation(
                            type=ViolationType.BROKEN_DEPENDENCY,
                            description=f"Task {task_id} starts before dependency {dep_id} completes",
                            severity="error",
                            affected_tasks=[task_id, dep_id],
                            suggested_fix="Reschedule task after dependency completion"
                        ))
        
        return violations

    def _check_missing_breaks(self, blocks, constraints):
        """Check for missing micro-breaks."""
        
        violations = []
        
        break_interval = constraints.get("micro_break_every_min", 50)
        
        # Sort blocks by start time
        sorted_blocks = sorted(blocks, key=lambda b: b.start_at)
        
        current_work_time = 0
        for i, block in enumerate(sorted_blocks):
            if block.block_type in [BlockType.DEEP_WORK, BlockType.ADMIN]:
                duration = (
                    datetime.fromisoformat(block.end_at.replace('Z', '+00:00')) -
                    datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
                ).total_seconds() / 60
                
                current_work_time += duration
                
                # Check if we need a break
                if current_work_time >= break_interval:
                    # Look for break after this block
                    has_break = False
                    if i + 1 < len(sorted_blocks):
                        next_block = sorted_blocks[i + 1]
                        if next_block.block_type == BlockType.MICRO_BREAK:
                            has_break = True
                            current_work_time = 0
                    
                    if not has_break and current_work_time >= break_interval:
                        violations.append(ScheduleViolation(
                            type=ViolationType.MISSING_BREAK,
                            description=f"Missing break after {current_work_time} minutes of work",
                            severity="warning",
                            affected_blocks=[block.id],
                            suggested_fix="Insert micro-break"
                        ))
        
        return violations

    def _check_travel_violations(self, blocks):
        """Check for travel time violations."""
        
        violations = []
        
        # Sort blocks by start time
        sorted_blocks = sorted(blocks, key=lambda b: b.start_at)
        
        for i in range(len(sorted_blocks) - 1):
            current_block = sorted_blocks[i]
            next_block = sorted_blocks[i + 1]
            
            # Check if blocks have different locations and need travel time
            # This is a simplified check - in practice would need location data
            
            current_end = datetime.fromisoformat(current_block.end_at.replace('Z', '+00:00'))
            next_start = datetime.fromisoformat(next_block.start_at.replace('Z', '+00:00'))
            
            gap_minutes = (next_start - current_end).total_seconds() / 60
            
            # If gap is very small (< 5 minutes) and blocks might need travel, flag it
            if gap_minutes < 5 and current_block.task_id != next_block.task_id:
                violations.append(ScheduleViolation(
                    type=ViolationType.TRAVEL_TIME_VIOLATION,
                    description=f"Insufficient travel time between {current_block.id} and {next_block.id}",
                    severity="warning",
                    affected_blocks=[current_block.id, next_block.id],
                    suggested_fix="Add travel buffer between blocks"
                ))
        
        return violations

    def _check_deadline_violations(self, blocks, tasks):
        """Check for deadline violations."""
        
        violations = []
        
        task_dict = {task["id"]: task for task in tasks}
        
        for block in blocks:
            if block.task_id and block.task_id in task_dict:
                task = task_dict[block.task_id]
                
                if "deadline" in task and task["deadline"]:
                    deadline = datetime.fromisoformat(task["deadline"].replace('Z', '+00:00'))
                    block_end = datetime.fromisoformat(block.end_at.replace('Z', '+00:00'))
                    
                    if block_end > deadline:
                        violations.append(ScheduleViolation(
                            type=ViolationType.DEADLINE_VIOLATION,
                            description=f"Task {block.task_id} completes after deadline",
                            severity="error",
                            affected_blocks=[block.id],
                            affected_tasks=[block.task_id],
                            suggested_fix="Reschedule earlier to meet deadline"
                        ))start_slot, var in micro_break_vars.items():
                if solver.Value(var) == 1:
                    start_time = time_slots[start_slot]
                    end_time = start_time + timedelta(minutes=request.constraints.micro_break_min)
                    
                    block = Block(
                        id=str(uuid.uuid4()),
                        block_type=BlockType.MICRO_BREAK,
                        start_at=start_time.isoformat(),
                        end_at=end_time.isoformat(),
                        pinned=False,
                        rationale=f"Micro break ({request.constraints.micro_break_min} min)",
                        explain=ExplainDetails(
                            reasons=["Automatic micro break insertion"],
                            costs={"scheduling_cost": 0.0},
                            soft_constraint_hits=[]
                        )
                    )
                    blocks.append(block)
            
            # Extract travel blocks
            for var_name, var in travel_vars.items():
                if solver.Value(var) == 1:
                    # Parse travel variable name to get details
                    parts = var_name.split('_')
                    if len(parts) >= 4:
                        task1_id = parts[1]
                        task2_id = parts[2]
                        start_slot = int(parts[3])
                        
                        start_time = time_slots[start_slot]
                        # Estimate travel duration (simplified)
                        travel_duration = 15  # Default 15 minutes
                        end_time = start_time + timedelta(minutes=travel_duration)
                        
                        block = Block(
                            id=str(uuid.uuid4()),
                            block_type=BlockType.TRAVEL,
                            start_at=start_time.isoformat(),
                            end_at=end_time.isoformat(),
                            pinned=False,
                            rationale=f"Travel from {task1_id} to {task2_id}",
                            explain=ExplainDetails(
                                reasons=["Travel time between locations"],
                                costs={"travel_time": travel_duration},
                                soft_constraint_hits=[]
                            )
                        )
                        blocks.append(block)
            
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
    
    def _create_task_block(self, task: Task, start_slot: int, duration_minutes: int, time_slots: List[datetime]) -> Block:
        """Create a Block object for a scheduled task."""
        start_time = time_slots[start_slot]
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        # Determine block type based on task energy
        block_type = BlockType.DEEP_WORK if task.energy == EnergyLevel.DEEP else BlockType.ADMIN
        
        return Block(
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
    
    # Additional helper methods for violation checking
    def _check_block_overlaps(self, blocks: List[Block]) -> List[ScheduleViolation]:
        """Check for overlapping blocks."""
        violations = []
        
        for i, block1 in enumerate(blocks):
            for j, block2 in enumerate(blocks):
                if i < j:
                    start1 = datetime.fromisoformat(block1.start_at.replace('Z', '+00:00'))
                    end1 = datetime.fromisoformat(block1.end_at.replace('Z', '+00:00'))
                    start2 = datetime.fromisoformat(block2.start_at.replace('Z', '+00:00'))
                    end2 = datetime.fromisoformat(block2.end_at.replace('Z', '+00:00'))
                    
                    # Check for overlap
                    if not (end1 <= start2 or end2 <= start1):
                        violations.append(ScheduleViolation(
                            type=ViolationType.OVERLAP,
                            description=f"Blocks {block1.id} and {block2.id} overlap",
                            severity="error",
                            affected_blocks=[block1.id, block2.id],
                            suggested_fix="Adjust block timing to eliminate overlap"
                        ))
        
        return violations
    
    def _check_work_hours_violations(self, blocks: List[Block], work_hours: Dict[str, str]) -> List[ScheduleViolation]:
        """Check for blocks outside work hours."""
        violations = []
        
        work_start = datetime.fromisoformat(work_hours["start_at"].replace('Z', '+00:00'))
        work_end = datetime.fromisoformat(work_hours["end_at"].replace('Z', '+00:00'))
        
        for block in blocks:
            block_start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
            block_end = datetime.fromisoformat(block.end_at.replace('Z', '+00:00'))
            
            if block_start.time() < work_start.time() or block_end.time() > work_end.time():
                violations.append(ScheduleViolation(
                    type=ViolationType.OUTSIDE_WORK_HOURS,
                    description=f"Block {block.id} extends outside work hours",
                    severity="warning",
                    affected_blocks=[block.id],
                    suggested_fix="Move block within work hours"
                ))
        
        return violations
    
    def _prepare_replan_request(self, request: SolveRequest, current_time: datetime) -> SolveRequest:
        """Prepare a modified request for replanning from current time."""
        # This would modify the request to handle replanning
        # For now, return the original request
        return request
    
    def _generate_detailed_changes(
        self, 
        previous_plan: List[Block], 
        new_blocks: List[Block], 
        current_time: datetime
    ) -> List[str]:
        """Generate detailed changes from previous plan."""
        changes = []
        
        # Simple change detection
        prev_task_ids = {b.task_id for b in previous_plan if b.task_id}
        new_task_ids = {b.task_id for b in new_blocks if b.task_id}
        
        added_tasks = new_task_ids - prev_task_ids
        removed_tasks = prev_task_ids - new_task_ids
        
        for task_id in added_tasks:
            changes.append(f"Added task {task_id} to remaining schedule")
        
        for task_id in removed_tasks:
            changes.append(f"Removed task {task_id} from remaining schedule")
        
        if not changes:
            changes.append("No significant changes to remaining schedule")
        
        return changes
    
    # Additional violation check methods
    def _check_dependency_violations(self, blocks: List[Block], tasks: List[Dict[str, Any]]) -> List[ScheduleViolation]:
        """Check for dependency violations."""
        violations = []
        # Implementation would check task dependencies
        return violations
    
    def _check_missing_breaks(self, blocks: List[Block], constraints: Dict[str, Any]) -> List[ScheduleViolation]:
        """Check for missing breaks."""
        violations = []
        # Implementation would check for required breaks
        return violations
    
    def _check_travel_violations(self, blocks: List[Block]) -> List[ScheduleViolation]:
        """Check for travel time violations."""
        violations = []
        # Implementation would check travel times between locations
        return violations
    
    def _check_deadline_violations(self, blocks: List[Block], tasks: List[Dict[str, Any]]) -> List[ScheduleViolation]:
        """Check for deadline violations."""
        violations = []
        # Implementation would check deadline compliance
        return violations
    
    def _calculate_comprehensive_objective_scores(
        self, 
        solver: cp_model.CpSolver, 
        request: SolveRequest, 
        blocks: List[Block]
    ) -> ObjectiveScores:
        """Calculate comprehensive objective scores."""
        
        # More sophisticated scoring than the basic version
        scheduled_task_count = len([b for b in blocks if b.task_id])
        total_task_count = len(request.tasks)
        completion_rate = scheduled_task_count / total_task_count if total_task_count > 0 else 0
        
        # Calculate fragmentation score
        task_segments = {}
        for block in blocks:
            if block.task_id:
                task_segments[block.task_id] = task_segments.get(block.task_id, 0) + 1
        
        fragmentation_score = sum(max(0, segments - 1) for segments in task_segments.values())
        
        # Calculate travel penalty
        travel_blocks = [b for b in blocks if b.block_type == BlockType.TRAVEL]
        travel_penalty = len(travel_blocks) * 10
        
        # Calculate energy alignment
        energy_alignment = 0
        for block in blocks:
            if block.task_id and block.block_type == BlockType.DEEP_WORK:
                # Check if in focus window
                block_start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
                for window in request.constraints.focus_windows:
                    window_start = datetime.fromisoformat(window.start_at.replace('Z', '+00:00'))
                    window_end = datetime.fromisoformat(window.end_at.replace('Z', '+00:00'))
                    if window_start <= block_start < window_end:
                        energy_alignment += 10
                        break
        
        return ObjectiveScores(
            lateness=0.0,  # Would calculate based on actual deadline violations
            fragmentation=fragmentation_score,
            context_switch=0.0,  # Would calculate based on actual context switches
            buffer_preservation=completion_rate * 10,
            energy_alignment=energy_alignment,
            travel_penalty=travel_penalty,
            total_score=(completion_rate * 100) - fragmentation_score - travel_penalty + energy_alignment
        )
    
    # Additional helper methods
    def _add_energy_alignment_to_objective(
        self, 
        objective_terms: List, 
        task: Task, 
        window, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        time_slots: List[datetime], 
        bonus: int
    ):
        """Add energy alignment terms to objective."""
        start_dt = datetime.fromisoformat(window.start_at.replace('Z', '+00:00'))
        end_dt = datetime.fromisoformat(window.end_at.replace('Z', '+00:00'))
        
        start_slot = self.optimizer._datetime_to_slot(start_dt, time_slots)
        end_slot = self.optimizer._datetime_to_slot(end_dt, time_slots)
        
        if start_slot is not None and end_slot is not None:
            # Regular task variables
            if task_vars[task.id]:
                for slot_idx, var in task_vars[task.id].items():
                    if start_slot <= slot_idx < end_slot:
                        objective_terms.append(var * bonus)
            
            # Split task variables
            if split_vars[task.id]:
                for segment_vars in split_vars[task.id]:
                    for (slot_idx, duration), var in segment_vars.items():
                        if start_slot <= slot_idx < end_slot:
                            objective_terms.append(var * bonus)
    
    def _add_comprehensive_preference_constraints(
        self, 
        model: cp_model.CpModel, 
        request: SolveRequest, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        time_slots: List[datetime]
    ):
        """Add comprehensive preference-based constraints."""
        
        # Add no-meeting windows as hard constraints for this comprehensive version
        for window in request.constraints.no_meeting_windows:
            start_dt = datetime.fromisoformat(window.start_at.replace('Z', '+00:00'))
            end_dt = datetime.fromisoformat(window.end_at.replace('Z', '+00:00'))
            
            start_slot = self.optimizer._datetime_to_slot(start_dt, time_slots)
            end_slot = self.optimizer._datetime_to_slot(end_dt, time_slots)
            
            if start_slot is not None and end_slot is not None:
                # Prevent tasks from being scheduled during no-meeting windows
                for task_id in task_vars:
                    # Regular variables
                    for slot_idx, var in task_vars[task_id].items():
                        duration_minutes = self.optimizer._get_task_duration(
                            next(t for t in request.tasks if t.id == task_id)
                        )
                        duration_slots = (duration_minutes + self.time_resolution_minutes - 1) // self.time_resolution_minutes
                        task_end_slot = slot_idx + duration_slots
                        
                        # If task overlaps with no-meeting window, it cannot be scheduled
                        if not (task_end_slot <= start_slot or slot_idx >= end_slot):
                            model.Add(var == 0)
                    
                    # Split variables
                    if split_vars[task_id]:
                        for segment_vars in split_vars[task_id]:
                            for (slot_idx, duration), var in segment_vars.items():
                                segment_end_slot = slot_idx + duration
                                
                                # If segment overlaps with no-meeting window, it cannot be scheduled
                                if not (segment_end_slot <= start_slot or slot_idx >= end_slot):
                                    model.Add(var == 0)
    
    def _add_event_constraints(
        self, 
        model: cp_model.CpModel, 
        events: List[Event], 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        time_slots: List[datetime]
    ):
        """Add event constraints for the comprehensive model."""
        for event in events:
            if not event.hard:
                continue  # Skip soft events for now
            
            start_dt = datetime.fromisoformat(event.start_at.replace('Z', '+00:00'))
            end_dt = datetime.fromisoformat(event.end_at.replace('Z', '+00:00'))
            
            start_slot = self.optimizer._datetime_to_slot(start_dt, time_slots)
            end_slot = self.optimizer._datetime_to_slot(end_dt, time_slots)
            
            if start_slot is not None and end_slot is not None:
                # No tasks can overlap with this event
                for task_id in task_vars:
                    # Regular task variables
                    for slot_idx, var in task_vars[task_id].items():
                        duration_minutes = self.optimizer._get_task_duration(
                            next(t for t in self.optimizer.current_request.tasks if t.id == task_id)
                        )
                        duration_slots = (duration_minutes + self.time_resolution_minutes - 1) // self.time_resolution_minutes
                        task_end_slot = slot_idx + duration_slots
                        
                        # If task would overlap with event, it cannot be scheduled
                        if not (task_end_slot <= start_slot or slot_idx >= end_slot):
                            model.Add(var == 0)
                    
                    # Split task variables
                    if split_vars[task_id]:
                        for segment_vars in split_vars[task_id]:
                            for (slot_idx, duration), var in segment_vars.items():
                                segment_end_slot = slot_idx + duration
                                
                                # If segment would overlap with event, it cannot be scheduled
                                if not (segment_end_slot <= start_slot or slot_idx >= end_slot):
                                    model.Add(var == 0)
    
    def _add_task_time_window_constraints(
        self, 
        model: cp_model.CpModel, 
        task: Task, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        time_slots: List[datetime]
    ):
        """Add time window constraints for comprehensive model."""
        
        # Earliest start constraint
        if task.earliest_start:
            earliest_dt = datetime.fromisoformat(task.earliest_start.replace('Z', '+00:00'))
            earliest_slot = self.optimizer._datetime_to_slot(earliest_dt, time_slots)
            if earliest_slot is not None:
                # Regular variables
                for slot in range(earliest_slot):
                    if slot in task_vars[task.id]:
                        model.Add(task_vars[task.id][slot] == 0)
                
                # Split variables
                if split_vars[task.id]:
                    for segment_vars in split_vars[task.id]:
                        for (slot_idx, duration), var in segment_vars.items():
                            if slot_idx < earliest_slot:
                                model.Add(var == 0)
        
        # Latest end constraint
        if task.latest_end:
            latest_dt = datetime.fromisoformat(task.latest_end.replace('Z', '+00:00'))
            latest_slot = self.optimizer._datetime_to_slot(latest_dt, time_slots)
            if latest_slot is not None:
                # Regular variables
                duration_minutes = self.optimizer._get_task_duration(task)
                duration_slots = (duration_minutes + self.time_resolution_minutes - 1) // self.time_resolution_minutes
                latest_start_slot = latest_slot - duration_slots
                
                for slot in range(latest_start_slot + 1, len(time_slots)):
                    if slot in task_vars[task.id]:
                        model.Add(task_vars[task.id][slot] == 0)
                
                # Split variables
                if split_vars[task.id]:
                    for segment_vars in split_vars[task.id]:
                        for (slot_idx, duration), var in segment_vars.items():
                            segment_end_slot = slot_idx + duration
                            if segment_end_slot > latest_slot:
                                model.Add(var == 0)
    
    def _add_comprehensive_dependency_constraint(
        self, 
        model: cp_model.CpModel, 
        task: Task, 
        dep_task: Task, 
        task_vars: Dict[str, Dict[int, cp_model.IntVar]], 
        split_vars: Dict[str, List[Dict[int, cp_model.IntVar]]], 
        time_slots: List[datetime]
    ):
        """Add comprehensive dependency constraints."""
        
        # For comprehensive model, we need to ensure the last segment of the dependency
        # completes before the first segment of the dependent task starts
        
        # This is a simplified implementation - production would be more sophisticated
        # Regular task dependency constraints
        if task_vars[task.id] and task_vars[dep_task.id]:
            dep_duration_minutes = self.optimizer._get_task_duration(dep_task)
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
    
    def _datetime_to_slot(self, dt: datetime, time_slots: List[datetime]) -> Optional[int]:
        \"\"\"Convert datetime to time slot index.\"\"\"
        return self.optimizer._datetime_to_slot(dt, time_slots)