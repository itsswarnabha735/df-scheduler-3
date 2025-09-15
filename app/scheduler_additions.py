"""
Additional methods to add to the ScheduleOptimizer class.
This file contains methods that should be added to the main scheduler.py file.
"""

# These methods should be added to the ScheduleOptimizer class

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
    """Delegate to comprehensive scheduler for violation checking."""
    return self.comprehensive.check_schedule_violations(blocks, constraints, tasks, events)

def _datetime_to_slot(self, dt: datetime, time_slots: List[datetime]) -> Optional[int]:
    """Convert datetime to time slot index."""
    for i, slot_time in enumerate(time_slots):
        if abs((dt - slot_time).total_seconds()) < 60:  # Within 1 minute
            return i
    return None

def _has_circular_dependencies(self, tasks: List[Task]) -> bool:
    """Check for circular dependencies in tasks."""
    # Build dependency graph
    task_deps = {}
    for task in tasks:
        task_deps[task.id] = task.deps or []
    
    # Use DFS to detect cycles
    visited = set()
    rec_stack = set()
    
    def has_cycle(task_id):
        if task_id in rec_stack:
            return True
        if task_id in visited:
            return False
        
        visited.add(task_id)
        rec_stack.add(task_id)
        
        for dep_id in task_deps.get(task_id, []):
            if has_cycle(dep_id):
                return True
        
        rec_stack.remove(task_id)
        return False
    
    for task_id in task_deps:
        if task_id not in visited:
            if has_cycle(task_id):
                return True
    
    return False