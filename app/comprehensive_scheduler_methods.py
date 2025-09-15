"""
Additional methods for comprehensive scheduler to support explainable AI.
These methods will be added to the main comprehensive_scheduler.py file.
"""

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
                task_duration_slots = self.optimizer._get_task_duration_slots(task_id)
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
    replan_request = request.copy(deep=True)
    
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
                    ))
    
    return violations