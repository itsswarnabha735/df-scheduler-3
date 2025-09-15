"""
Delegation methods to add to the ScheduleOptimizer class.
"""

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