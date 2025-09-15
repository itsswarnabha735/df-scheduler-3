"""
Conflict Analysis Engine for the Day Foundry Scheduler Service.
Analyzes infeasible scheduling problems to identify the smallest set of contradictory constraints.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Set, Tuple, Optional, Any
import structlog

from .models import (
    SolveRequest, Task, Event, ConflictDetail, ConflictKind,
    EnergyLevel, StrategyType, Constraints
)

logger = structlog.get_logger(__name__)


class ConflictAnalyzer:
    """Analyzes infeasible scheduling problems to identify constraint conflicts."""
    
    def __init__(self, time_resolution_minutes: int = 15):
        self.time_resolution_minutes = time_resolution_minutes
        
    def analyze_conflicts(self, request: SolveRequest) -> List[ConflictDetail]:
        """
        Analyze an infeasible scheduling request to identify conflicts.
        Returns the smallest set of contradictory constraints.
        """
        logger.info(
            "conflict_analysis_started",
            task_count=len(request.tasks),
            event_count=len(request.events),
            date=request.date
        )
        
        conflicts = []
        
        try:
            # Parse scheduling boundaries
            schedule_date = datetime.strptime(request.date, '%Y-%m-%d').date()
            work_start_dt = datetime.fromisoformat(request.constraints.work_hours.start_at.replace('Z', '+00:00'))
            work_end_dt = datetime.fromisoformat(request.constraints.work_hours.end_at.replace('Z', '+00:00'))
            
            schedule_start = datetime.combine(schedule_date, work_start_dt.time())
            schedule_end = datetime.combine(schedule_date, work_end_dt.time())
            
            # 1. Check time capacity violations (fundamental constraint)
            conflicts.extend(self._analyze_time_capacity_conflicts(request, schedule_start, schedule_end))
            
            # 2. Check task window violations
            conflicts.extend(self._analyze_window_conflicts(request.tasks, schedule_start, schedule_end))
            
            # 3. Check event overlap conflicts
            conflicts.extend(self._analyze_event_overlap_conflicts(request.events))
            
            # 4. Check dependency cycle conflicts
            conflicts.extend(self._analyze_dependency_conflicts(request.tasks))
            
            # 5. Check deadline impossibility conflicts
            conflicts.extend(self._analyze_deadline_conflicts(request.tasks, schedule_start, schedule_end))
            
            # 6. Check resource conflicts (location-based tasks)
            conflicts.extend(self._analyze_resource_conflicts(request.tasks, request.events))
            
            # Sort by severity (critical first) and remove duplicates
            conflicts = self._deduplicate_and_prioritize_conflicts(conflicts)
            
            logger.info(
                "conflict_analysis_completed",
                conflicts_found=len(conflicts),
                critical_conflicts=len([c for c in conflicts if c.severity == "critical"]),
                major_conflicts=len([c for c in conflicts if c.severity == "major"])
            )
            
            return conflicts
            
        except Exception as e:
            logger.error(
                "conflict_analysis_failed",
                error=str(e),
                error_type=type(e).__name__
            )
            # Return a generic conflict for analysis failures
            return [ConflictDetail(
                constraint_id=f"analysis_error_{uuid.uuid4().hex[:8]}",
                kind=ConflictKind.INSUFFICIENT_TIME,
                human_hint="Analysis failed - check input format",
                next_step="Verify request format and constraints are valid",
                severity="critical"
            )]
    
    def _analyze_time_capacity_conflicts(
        self, 
        request: SolveRequest, 
        schedule_start: datetime, 
        schedule_end: datetime
    ) -> List[ConflictDetail]:
        """Check if total task time exceeds available time."""
        conflicts = []
        
        # Calculate total required time
        total_task_minutes = 0
        tasks_requiring_time = []
        
        for task in request.tasks:
            duration = self._estimate_task_duration(task)
            total_task_minutes += duration
            tasks_requiring_time.append((task.id, duration))
        
        # Calculate available time
        available_minutes = (schedule_end - schedule_start).total_seconds() / 60
        
        # Account for fixed events
        event_minutes = 0
        for event in request.events:
            if event.hard:
                event_start = datetime.fromisoformat(event.start_at.replace('Z', '+00:00'))
                event_end = datetime.fromisoformat(event.end_at.replace('Z', '+00:00'))
                
                # Only count if event overlaps with work hours
                overlap_start = max(event_start, schedule_start)
                overlap_end = min(event_end, schedule_end)
                
                if overlap_start < overlap_end:
                    event_minutes += (overlap_end - overlap_start).total_seconds() / 60
        
        effective_available_minutes = available_minutes - event_minutes
        
        # Check for capacity violation
        if total_task_minutes > effective_available_minutes:
            excess_minutes = total_task_minutes - effective_available_minutes
            
            # Find the largest tasks contributing to the problem
            sorted_tasks = sorted(tasks_requiring_time, key=lambda x: x[1], reverse=True)
            major_contributors = [task_id for task_id, duration in sorted_tasks[:3]]
            
            conflicts.append(ConflictDetail(
                constraint_id=f"time_capacity_{uuid.uuid4().hex[:8]}",
                kind=ConflictKind.INSUFFICIENT_TIME,
                human_hint=f"Need {excess_minutes:.0f} more minutes than available",
                next_step=f"Extend working hours by {excess_minutes:.0f} minutes or reduce task scope",
                related_task_ids=major_contributors,
                severity="critical"
            ))
        
        return conflicts
    
    def _analyze_window_conflicts(
        self, 
        tasks: List[Task], 
        schedule_start: datetime, 
        schedule_end: datetime
    ) -> List[ConflictDetail]:
        """Check for tasks with impossible time windows."""
        conflicts = []
        
        for task in tasks:
            task_duration = self._estimate_task_duration(task)
            
            # Check earliest_start and latest_end constraints
            task_earliest = schedule_start
            task_latest = schedule_end
            
            if task.earliest_start:
                task_earliest = max(
                    task_earliest,
                    datetime.fromisoformat(task.earliest_start.replace('Z', '+00:00'))
                )
            
            if task.latest_end:
                task_latest = min(
                    task_latest,
                    datetime.fromisoformat(task.latest_end.replace('Z', '+00:00'))
                )
            
            # Check if window is too small
            available_window_minutes = (task_latest - task_earliest).total_seconds() / 60
            
            if available_window_minutes < task_duration:
                conflicts.append(ConflictDetail(
                    constraint_id=f"window_violation_{task.id}",
                    kind=ConflictKind.WINDOW_VIOLATION,
                    human_hint=f"Task '{task.title}' needs {task_duration}min but window only {available_window_minutes:.0f}min",
                    next_step="Expand time window or reduce task duration estimate",
                    related_task_ids=[task.id],
                    severity="critical" if available_window_minutes < task_duration * 0.5 else "major"
                ))
            
            # Check if window is completely outside work hours
            if task_earliest >= schedule_end or task_latest <= schedule_start:
                conflicts.append(ConflictDetail(
                    constraint_id=f"outside_work_hours_{task.id}",
                    kind=ConflictKind.WINDOW_VIOLATION,
                    human_hint=f"Task '{task.title}' window outside work hours",
                    next_step="Adjust task time constraints or extend work hours",
                    related_task_ids=[task.id],
                    severity="critical"
                ))
        
        return conflicts
    
    def _analyze_event_overlap_conflicts(self, events: List[Event]) -> List[ConflictDetail]:
        """Check for overlapping hard events."""
        conflicts = []
        
        # Sort events by start time
        sorted_events = sorted(events, key=lambda e: e.start_at)
        
        for i, event1 in enumerate(sorted_events):
            if not event1.hard:
                continue
                
            event1_start = datetime.fromisoformat(event1.start_at.replace('Z', '+00:00'))
            event1_end = datetime.fromisoformat(event1.end_at.replace('Z', '+00:00'))
            
            for j, event2 in enumerate(sorted_events[i+1:], i+1):
                if not event2.hard:
                    continue
                    
                event2_start = datetime.fromisoformat(event2.start_at.replace('Z', '+00:00'))
                event2_end = datetime.fromisoformat(event2.end_at.replace('Z', '+00:00'))
                
                # Check for overlap
                if event1_end > event2_start and event1_start < event2_end:
                    overlap_minutes = min(event1_end, event2_end) - max(event1_start, event2_start)
                    overlap_minutes = overlap_minutes.total_seconds() / 60
                    
                    conflicts.append(ConflictDetail(
                        constraint_id=f"event_overlap_{event1.id}_{event2.id}",
                        kind=ConflictKind.OVERLAP,
                        human_hint=f"Events '{event1.title}' and '{event2.title}' overlap {overlap_minutes:.0f}min",
                        next_step="Reschedule one event or make one non-hard constraint",
                        related_event_ids=[event1.id, event2.id],
                        severity="critical"
                    ))
        
        return conflicts
    
    def _analyze_dependency_conflicts(self, tasks: List[Task]) -> List[ConflictDetail]:
        """Check for dependency cycles and impossible dependency chains."""
        conflicts = []
        
        # Build dependency graph
        task_map = {task.id: task for task in tasks}
        
        # Check for cycles using DFS
        visited = set()
        rec_stack = set()
        
        def has_cycle(task_id: str, path: List[str]) -> Optional[List[str]]:
            if task_id not in task_map:
                return None
                
            if task_id in rec_stack:
                # Found cycle - return the cycle path
                cycle_start = path.index(task_id)
                return path[cycle_start:] + [task_id]
            
            if task_id in visited:
                return None
            
            visited.add(task_id)
            rec_stack.add(task_id)
            
            task = task_map[task_id]
            if task.deps:
                for dep_id in task.deps:
                    cycle = has_cycle(dep_id, path + [task_id])
                    if cycle:
                        return cycle
            
            rec_stack.remove(task_id)
            return None
        
        # Check each task for cycles
        for task in tasks:
            if task.id not in visited:
                cycle = has_cycle(task.id, [])
                if cycle:
                    cycle_task_titles = [task_map.get(tid, {}).get('title', tid) for tid in cycle[:-1]]
                    conflicts.append(ConflictDetail(
                        constraint_id=f"dependency_cycle_{uuid.uuid4().hex[:8]}",
                        kind=ConflictKind.DEPENDENCY_CYCLE,
                        human_hint=f"Circular dependency: {' → '.join(cycle_task_titles[:3])}...",
                        next_step="Remove dependency to break the cycle",
                        related_task_ids=cycle[:-1],
                        severity="critical"
                    ))
        
        # Check for deadline vs dependency conflicts
        for task in tasks:
            if task.deadline and task.deps:
                conflicts.extend(self._check_dependency_deadline_conflicts(task, task_map))
        
        return conflicts
    
    def _analyze_deadline_conflicts(
        self, 
        tasks: List[Task], 
        schedule_start: datetime, 
        schedule_end: datetime
    ) -> List[ConflictDetail]:
        """Check for impossible deadlines."""
        conflicts = []
        
        for task in tasks:
            if not task.deadline:
                continue
                
            deadline = datetime.fromisoformat(task.deadline.replace('Z', '+00:00'))
            task_duration = self._estimate_task_duration(task)
            
            # Check if deadline is before work day starts
            if deadline < schedule_start:
                conflicts.append(ConflictDetail(
                    constraint_id=f"deadline_past_{task.id}",
                    kind=ConflictKind.DEADLINE_VIOLATION,
                    human_hint=f"Task '{task.title}' deadline already passed",
                    next_step="Update deadline or remove this task",
                    related_task_ids=[task.id],
                    severity="critical"
                ))
                continue
            
            # Check if there's enough time before deadline
            available_time = (deadline - schedule_start).total_seconds() / 60
            
            if available_time < task_duration:
                shortfall_minutes = task_duration - available_time
                conflicts.append(ConflictDetail(
                    constraint_id=f"deadline_impossible_{task.id}",
                    kind=ConflictKind.DEADLINE_VIOLATION,
                    human_hint=f"Task '{task.title}' needs {shortfall_minutes:.0f}min more than deadline allows",
                    next_step="Move deadline later or reduce task duration",
                    related_task_ids=[task.id],
                    severity="critical"
                ))
        
        return conflicts
    
    def _analyze_resource_conflicts(self, tasks: List[Task], events: List[Event]) -> List[ConflictDetail]:
        """Check for location/resource conflicts."""
        conflicts = []
        
        # Group tasks and events by location
        location_items = []
        
        for task in tasks:
            if task.location:
                location_items.append({
                    'id': task.id,
                    'title': task.title,
                    'type': 'task',
                    'location': task.location,
                    'duration': self._estimate_task_duration(task)
                })
        
        for event in events:
            if event.location and event.hard:
                location_items.append({
                    'id': event.id,
                    'title': event.title,
                    'type': 'event',
                    'location': event.location,
                    'start': datetime.fromisoformat(event.start_at.replace('Z', '+00:00')),
                    'end': datetime.fromisoformat(event.end_at.replace('Z', '+00:00'))
                })
        
        # Check for items that would require impossible travel times
        # This is a simplified check - in practice would use actual travel time calculations
        distant_locations = []
        for i, item1 in enumerate(location_items):
            for item2 in location_items[i+1:]:
                distance_km = self._calculate_distance(item1['location'], item2['location'])
                if distance_km > 50:  # Arbitrary threshold for "distant"
                    distant_locations.append((item1, item2, distance_km))
        
        if distant_locations:
            # Find the most problematic distant pair
            most_distant = max(distant_locations, key=lambda x: x[2])
            item1, item2, distance = most_distant
            
            conflicts.append(ConflictDetail(
                constraint_id=f"resource_conflict_{item1['id']}_{item2['id']}",
                kind=ConflictKind.RESOURCE_CONFLICT,
                human_hint=f"Distant locations: {item1['title']} and {item2['title']} ({distance:.0f}km)",
                next_step="Allow more travel time or remove location constraints",
                related_task_ids=[item['id'] for item in [item1, item2] if item['type'] == 'task'],
                related_event_ids=[item['id'] for item in [item1, item2] if item['type'] == 'event'],
                severity="minor"
            ))
        
        return conflicts
    
    def _check_dependency_deadline_conflicts(self, task: Task, task_map: Dict[str, Task]) -> List[ConflictDetail]:
        """Check if task dependencies can complete before deadline."""
        conflicts = []
        
        if not task.deadline or not task.deps:
            return conflicts
        
        deadline = datetime.fromisoformat(task.deadline.replace('Z', '+00:00'))
        
        # Calculate total time needed for all dependencies
        total_dep_time = 0
        dep_chain = []
        
        def calculate_dep_chain_time(dep_id: str, visited: Set[str]) -> int:
            if dep_id in visited or dep_id not in task_map:
                return 0
            
            visited.add(dep_id)
            dep_task = task_map[dep_id]
            dep_chain.append(dep_id)
            
            dep_time = self._estimate_task_duration(dep_task)
            
            # Add time for dependencies of this dependency
            if dep_task.deps:
                for nested_dep in dep_task.deps:
                    dep_time += calculate_dep_chain_time(nested_dep, visited.copy())
            
            return dep_time
        
        for dep_id in task.deps:
            total_dep_time += calculate_dep_chain_time(dep_id, set())
        
        # Add time for the main task itself
        task_time = self._estimate_task_duration(task)
        total_required_time = total_dep_time + task_time
        
        # Check if we have enough time before deadline (assuming we can start now)
        now = datetime.utcnow()
        available_time = (deadline - now).total_seconds() / 60
        
        if total_required_time > available_time:
            shortfall = total_required_time - available_time
            conflicts.append(ConflictDetail(
                constraint_id=f"dependency_deadline_{task.id}",
                kind=ConflictKind.DEADLINE_VIOLATION,
                human_hint=f"Dependencies for '{task.title}' need {shortfall:.0f}min more than deadline allows",
                next_step="Move deadline later or parallelize dependencies",
                related_task_ids=[task.id] + dep_chain[:3],  # Include main task + first 3 deps
                severity="major"
            ))
        
        return conflicts
    
    def _estimate_task_duration(self, task: Task) -> int:
        """Estimate task duration in minutes using the most likely value."""
        if task.est_range.most:
            return task.est_range.most
        elif task.est_range.min and task.est_range.max:
            return (task.est_range.min + task.est_range.max) // 2
        elif task.est_range.min:
            return task.est_range.min
        elif task.est_range.max:
            return task.est_range.max
        else:
            return 60  # Default 1 hour
    
    def _calculate_distance(self, loc1, loc2) -> float:
        """Calculate straight-line distance between two locations in km."""
        import math
        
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
    
    def _deduplicate_and_prioritize_conflicts(self, conflicts: List[ConflictDetail]) -> List[ConflictDetail]:
        """Remove duplicates and prioritize conflicts by severity."""
        # Remove conflicts with duplicate constraint_ids
        seen_ids = set()
        unique_conflicts = []
        
        for conflict in conflicts:
            if conflict.constraint_id not in seen_ids:
                seen_ids.add(conflict.constraint_id)
                unique_conflicts.append(conflict)
        
        # Sort by severity (critical > major > minor) and then by kind
        severity_order = {"critical": 0, "major": 1, "minor": 2}
        
        return sorted(
            unique_conflicts,
            key=lambda c: (severity_order.get(c.severity, 2), c.kind.value)
        )