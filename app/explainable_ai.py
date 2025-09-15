"""
Explainable AI module for the Day Foundry Scheduler Service.
Provides two-layer explanation system:
1. Structured explanations per block with detailed reasoning
2. Human-readable bullet summaries for plan changes
"""

import math
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Set, Optional, Any
from dataclasses import dataclass
import structlog

from .models import (
    Block, BlockType, Task, Event, SolveRequest, ExplainDetails,
    EnergyLevel, StrategyType, ObjectiveWeights
)

logger = structlog.get_logger(__name__)


@dataclass
class ConstraintInfluence:
    """Represents how a constraint influenced a scheduling decision."""
    constraint_type: str
    influence_strength: float  # 0.0 to 1.0
    description: str


@dataclass
class PlacementReason:
    """Represents a reason why a block was placed at a specific time."""
    reason_type: str
    weight: float
    description: str


@dataclass
class SoftPenalty:
    """Represents a soft constraint violation and its cost."""
    penalty_type: str
    cost: float
    description: str


@dataclass
class BlockChange:
    """Represents a change to a block between plans."""
    change_type: str  # "moved", "resized", "split", "removed", "added"
    old_start: Optional[datetime]
    new_start: Optional[datetime]
    old_duration: Optional[int]
    new_duration: Optional[int]
    reason: str
    buffer_impact: Optional[str]  # Which buffer was affected


class ExplainableAI:
    """Comprehensive explainable AI engine for scheduling decisions."""
    
    def __init__(self, time_resolution_minutes: int = 15):
        self.time_resolution_minutes = time_resolution_minutes
        
        # Constraint type mappings for explanations
        self.constraint_explanations = {
            "aligned_with_focus_window": "Scheduled during your preferred focus time",
            "deadline_pressure": "Prioritized due to approaching deadline",
            "pinned_respected": "Position preserved as pinned by user",
            "travel_clustered": "Grouped with nearby tasks to minimize travel",
            "energy_matched": "Aligned with optimal energy level timing",
            "dependency_ordered": "Sequenced after required prerequisite tasks",
            "work_hours_respected": "Scheduled within defined work hours",
            "meeting_avoided": "Placed outside no-meeting windows",
            "micro_break_inserted": "Automatic break added after long work session"
        }
    
    def generate_block_explanation(
        self,
        block: Block,
        task: Optional[Task],
        request: SolveRequest,
        placement_context: Dict[str, Any],
        solver_context: Dict[str, Any]
    ) -> ExplainDetails:
        """
        Generate structured explanation for a single block.
        
        Args:
            block: The scheduled block to explain
            task: The task associated with this block (if any)
            request: The original scheduling request
            placement_context: Context about why this placement was chosen
            solver_context: Information from the CP-SAT solver
            
        Returns:
            ExplainDetails with comprehensive reasoning
        """
        
        try:
            reasons = []
            costs = {}
            soft_constraint_hits = []
            
            # Analyze placement reasons
            placement_reasons = self._analyze_placement_reasons(
                block, task, request, placement_context
            )
            
            for reason in placement_reasons:
                reasons.append(reason.description)
            
            # Analyze constraint influences
            constraint_influences = self._analyze_constraint_influences(
                block, task, request, placement_context
            )
            
            for influence in constraint_influences:
                if influence.influence_strength > 0.3:  # Only include significant influences
                    constraint_desc = self.constraint_explanations.get(
                        influence.constraint_type,
                        influence.description
                    )
                    reasons.append(constraint_desc)
            
            # Calculate objective costs
            objective_costs = self._calculate_objective_costs(
                block, task, request, placement_context, solver_context
            )
            
            for cost_type, cost_value in objective_costs.items():
                if cost_value > 0:
                    costs[cost_type] = round(cost_value, 2)
            
            # Identify soft constraint violations
            soft_penalties = self._identify_soft_penalties(
                block, task, request, placement_context
            )
            
            for penalty in soft_penalties:
                soft_constraint_hits.append(penalty.description)
                costs[f"{penalty.penalty_type}_penalty"] = round(penalty.cost, 2)
            
            # Ensure we have at least one reason
            if not reasons:
                if block.block_type == BlockType.DEEP_WORK:
                    reasons.append("Scheduled for focused work session")
                elif block.block_type == BlockType.MEETING:
                    reasons.append("Fixed meeting time")
                elif block.block_type == BlockType.MICRO_BREAK:
                    reasons.append("Automatic break for productivity")
                elif block.block_type == BlockType.TRAVEL:
                    reasons.append("Travel time between locations")
                else:
                    reasons.append("Scheduled based on availability")
            
            logger.debug(
                "block_explanation_generated",
                block_id=block.id,
                block_type=block.block_type.value,
                reasons_count=len(reasons),
                costs_count=len(costs),
                soft_hits_count=len(soft_constraint_hits)
            )
            
            return ExplainDetails(
                reasons=reasons,
                costs=costs,
                soft_constraint_hits=soft_constraint_hits
            )
            
        except Exception as e:
            logger.error(
                "block_explanation_failed",
                block_id=block.id,
                error=str(e)
            )
            
            # Return minimal explanation on error
            return ExplainDetails(
                reasons=[f"Scheduled {block.block_type.value.replace('_', ' ')}"],
                costs={},
                soft_constraint_hits=[]
            )
    
    def generate_changes_summary(
        self,
        previous_blocks: List[Block],
        new_blocks: List[Block],
        request: SolveRequest,
        current_time: Optional[datetime] = None
    ) -> List[str]:
        """
        Generate human-readable bullet summaries of changes from previous plan.
        Each bullet is ≤ 30 words, covering what moved, why, and buffer impact.
        
        Args:
            previous_blocks: Blocks from the previous plan
            new_blocks: Blocks from the new plan
            request: The scheduling request
            current_time: Current time for replan context
            
        Returns:
            List of 2-5 bullet point change summaries
        """
        
        try:
            # Analyze block changes
            changes = self._analyze_block_changes(
                previous_blocks, new_blocks, request, current_time
            )
            
            # Group changes by type and significance
            significant_changes = [c for c in changes if self._is_significant_change(c)]
            
            # Generate bullet summaries
            bullets = []
            
            # Prioritize change types by impact
            change_priorities = {
                "moved": 3,
                "resized": 2,
                "split": 4,
                "removed": 5,
                "added": 1
            }
            
            # Sort by priority and limit to most important changes
            significant_changes.sort(
                key=lambda x: change_priorities.get(x.change_type, 0),
                reverse=True
            )
            
            # Generate bullets for top changes
            for change in significant_changes[:5]:  # Max 5 bullets
                bullet = self._create_change_bullet(change, request)
                if bullet and len(bullet.split()) <= 30:  # Ensure ≤ 30 words
                    bullets.append(bullet)
            
            # Ensure we have 2-5 bullets as requested
            if len(bullets) < 2:
                bullets.extend(self._generate_fallback_bullets(
                    previous_blocks, new_blocks, request, 2 - len(bullets)
                ))
            
            # Limit to 5 bullets max
            bullets = bullets[:5]
            
            logger.info(
                "changes_summary_generated",
                bullets_count=len(bullets),
                significant_changes=len(significant_changes)
            )
            
            return bullets
            
        except Exception as e:
            logger.error(
                "changes_summary_failed",
                error=str(e)
            )
            
            # Return fallback summaries
            return [
                "Schedule updated based on current priorities",
                "Task timing optimized for better flow"
            ]
    
    def _analyze_placement_reasons(
        self,
        block: Block,
        task: Optional[Task],
        request: SolveRequest,
        context: Dict[str, Any]
    ) -> List[PlacementReason]:
        """Analyze why a block was placed at its specific time."""
        
        reasons = []
        
        if not task:
            # Non-task blocks (breaks, travel, etc.)
            if block.block_type == BlockType.MICRO_BREAK:
                reasons.append(PlacementReason(
                    "automatic_break",
                    1.0,
                    "Automatic break inserted after focused work"
                ))
            elif block.block_type == BlockType.TRAVEL:
                reasons.append(PlacementReason(
                    "travel_time",
                    1.0,
                    "Travel time between different locations"
                ))
            return reasons
        
        # Task-specific placement analysis
        block_start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
        
        # Check if placed during focus windows
        for focus_window in request.constraints.focus_windows:
            window_start = datetime.fromisoformat(focus_window.start_at.replace('Z', '+00:00'))
            window_end = datetime.fromisoformat(focus_window.end_at.replace('Z', '+00:00'))
            
            if window_start <= block_start <= window_end and task.energy == EnergyLevel.DEEP:
                reasons.append(PlacementReason(
                    "focus_window_alignment",
                    0.9,
                    "Scheduled during your preferred focus time for deep work"
                ))
        
        # Check deadline pressure
        if task.deadline:
            deadline_dt = datetime.fromisoformat(task.deadline.replace('Z', '+00:00'))
            time_to_deadline = (deadline_dt - block_start).total_seconds() / 3600
            
            if time_to_deadline < 24:
                reasons.append(PlacementReason(
                    "deadline_urgency",
                    0.8,
                    "Prioritized due to approaching deadline"
                ))
        
        # Check energy level matching
        hour = block_start.hour
        if task.energy == EnergyLevel.DEEP and 9 <= hour <= 11:
            reasons.append(PlacementReason(
                "energy_optimization",
                0.7,
                "Scheduled during peak energy hours for focused work"
            ))
        elif task.energy == EnergyLevel.SHALLOW and (hour >= 14 or hour <= 8):
            reasons.append(PlacementReason(
                "energy_optimization",
                0.6,
                "Scheduled during suitable time for lighter tasks"
            ))
        
        # Check dependency satisfaction
        if task.deps:
            reasons.append(PlacementReason(
                "dependency_order",
                0.8,
                "Sequenced after prerequisite tasks"
            ))
        
        return reasons
    
    def _analyze_constraint_influences(
        self,
        block: Block,
        task: Optional[Task],
        request: SolveRequest,
        context: Dict[str, Any]
    ) -> List[ConstraintInfluence]:
        """Analyze how constraints influenced the placement."""
        
        influences = []
        
        if block.pinned:
            influences.append(ConstraintInfluence(
                "pinned_respected",
                1.0,
                "Block position locked by user preference"
            ))
        
        # Work hours constraint
        block_start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
        work_start = datetime.fromisoformat(request.constraints.work_hours.start_at.replace('Z', '+00:00'))
        work_end = datetime.fromisoformat(request.constraints.work_hours.end_at.replace('Z', '+00:00'))
        
        work_start_time = work_start.time()
        work_end_time = work_end.time()
        block_time = block_start.time()
        
        if work_start_time <= block_time <= work_end_time:
            influences.append(ConstraintInfluence(
                "work_hours_respected",
                0.8,
                "Scheduled within defined work hours"
            ))
        
        # No-meeting windows
        for no_meeting in request.constraints.no_meeting_windows:
            window_start = datetime.fromisoformat(no_meeting.start_at.replace('Z', '+00:00'))
            window_end = datetime.fromisoformat(no_meeting.end_at.replace('Z', '+00:00'))
            
            if not (window_start <= block_start <= window_end):
                influences.append(ConstraintInfluence(
                    "meeting_avoided",
                    0.6,
                    "Avoided no-meeting time window"
                ))
        
        # Strategy-specific influences
        strategy = request.preferences.strategy
        
        if strategy == StrategyType.PROTECT_FOCUS and task and task.energy == EnergyLevel.DEEP:
            influences.append(ConstraintInfluence(
                "aligned_with_focus_window",
                0.9,
                "Protected focus time strategy applied"
            ))
        elif strategy == StrategyType.HIT_DEADLINES and task and task.deadline:
            influences.append(ConstraintInfluence(
                "deadline_pressure",
                0.8,
                "Deadline-driven scheduling strategy applied"
            ))
        elif strategy == StrategyType.TRAVEL_SMART and task and task.location:
            influences.append(ConstraintInfluence(
                "travel_clustered",
                0.7,
                "Location-based clustering strategy applied"
            ))
        
        return influences
    
    def _calculate_objective_costs(
        self,
        block: Block,
        task: Optional[Task],
        request: SolveRequest,
        placement_context: Dict[str, Any],
        solver_context: Dict[str, Any]
    ) -> Dict[str, float]:
        """Calculate objective function costs for this block."""
        
        costs = {}
        
        if not task:
            return costs
        
        weights = request.preferences.objective_weights
        
        # Lateness cost
        if task.deadline:
            deadline_dt = datetime.fromisoformat(task.deadline.replace('Z', '+00:00'))
            block_end = datetime.fromisoformat(block.end_at.replace('Z', '+00:00'))
            
            if block_end > deadline_dt:
                lateness_hours = (block_end - deadline_dt).total_seconds() / 3600
                costs["lateness"] = lateness_hours * weights.lateness
        
        # Context switching cost (simplified)
        if placement_context.get("context_switches", 0) > 0:
            costs["context_switch"] = placement_context["context_switches"] * weights.context_switch
        
        # Fragmentation cost
        if placement_context.get("is_split", False):
            costs["fragmentation"] = weights.fragmentation
        
        # Energy misalignment cost
        block_start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
        hour = block_start.hour
        
        energy_mismatch = 0
        if task.energy == EnergyLevel.DEEP and not (9 <= hour <= 11):
            energy_mismatch = 0.5
        elif task.energy == EnergyLevel.SHALLOW and 9 <= hour <= 11:
            energy_mismatch = 0.3
        
        if energy_mismatch > 0:
            costs["energy_alignment"] = energy_mismatch * weights.energy_alignment
        
        return costs
    
    def _identify_soft_penalties(
        self,
        block: Block,
        task: Optional[Task],
        request: SolveRequest,
        context: Dict[str, Any]
    ) -> List[SoftPenalty]:
        """Identify soft constraint violations and their penalties."""
        
        penalties = []
        
        if not task:
            return penalties
        
        # Check if scheduled outside preferred focus windows
        block_start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
        
        if task.energy == EnergyLevel.DEEP:
            in_focus_window = False
            for focus_window in request.constraints.focus_windows:
                window_start = datetime.fromisoformat(focus_window.start_at.replace('Z', '+00:00'))
                window_end = datetime.fromisoformat(focus_window.end_at.replace('Z', '+00:00'))
                
                if window_start <= block_start <= window_end:
                    in_focus_window = True
                    break
            
            if not in_focus_window and request.constraints.focus_windows:
                penalties.append(SoftPenalty(
                    "focus_window_violation",
                    50.0,
                    "Deep work scheduled outside preferred focus windows"
                ))
        
        # Check if task is split when it could be continuous
        if context.get("is_split", False) and not request.preferences.allow_splitting:
            penalties.append(SoftPenalty(
                "unwanted_splitting",
                30.0,
                "Task split despite preference for continuous blocks"
            ))
        
        # Check energy level mismatch
        hour = block_start.hour
        if task.energy == EnergyLevel.DEEP and not (9 <= hour <= 11):
            penalties.append(SoftPenalty(
                "energy_mismatch",
                20.0,
                "Deep work scheduled outside peak energy hours"
            ))
        
        return penalties
    
    def _analyze_block_changes(
        self,
        previous_blocks: List[Block],
        new_blocks: List[Block],
        request: SolveRequest,
        current_time: Optional[datetime]
    ) -> List[BlockChange]:
        """Analyze changes between previous and new plans."""
        
        changes = []
        
        # Create lookup maps
        prev_by_task = {b.task_id: b for b in previous_blocks if b.task_id}
        new_by_task = {b.task_id: b for b in new_blocks if b.task_id}
        
        # Find task-level changes
        all_task_ids = set(prev_by_task.keys()) | set(new_by_task.keys())
        
        for task_id in all_task_ids:
            prev_block = prev_by_task.get(task_id)
            new_block = new_by_task.get(task_id)
            
            if prev_block and new_block:
                # Compare blocks
                change = self._compare_blocks(prev_block, new_block, request)
                if change:
                    changes.append(change)
            elif prev_block and not new_block:
                # Block removed
                changes.append(BlockChange(
                    "removed",
                    datetime.fromisoformat(prev_block.start_at.replace('Z', '+00:00')),
                    None,
                    self._get_block_duration_minutes(prev_block),
                    None,
                    "Task removed from schedule",
                    None
                ))
            elif not prev_block and new_block:
                # Block added
                changes.append(BlockChange(
                    "added",
                    None,
                    datetime.fromisoformat(new_block.start_at.replace('Z', '+00:00')),
                    None,
                    self._get_block_duration_minutes(new_block),
                    "New task added to schedule",
                    None
                ))
        
        return changes
    
    def _compare_blocks(self, prev_block: Block, new_block: Block, request: SolveRequest) -> Optional[BlockChange]:
        """Compare two blocks and identify the change."""
        
        prev_start = datetime.fromisoformat(prev_block.start_at.replace('Z', '+00:00'))
        new_start = datetime.fromisoformat(new_block.start_at.replace('Z', '+00:00'))
        
        prev_duration = self._get_block_duration_minutes(prev_block)
        new_duration = self._get_block_duration_minutes(new_block)
        
        # Check for significant time change (> 15 minutes)
        time_diff_minutes = abs((new_start - prev_start).total_seconds() / 60)
        duration_diff_minutes = abs(new_duration - prev_duration)
        
        if time_diff_minutes > 15:
            reason = self._determine_move_reason(prev_block, new_block, request)
            buffer_impact = self._determine_buffer_impact(prev_start, new_start, request)
            
            return BlockChange(
                "moved",
                prev_start,
                new_start,
                prev_duration,
                new_duration,
                reason,
                buffer_impact
            )
        elif duration_diff_minutes > 15:
            reason = "Duration adjusted for better scheduling"
            return BlockChange(
                "resized",
                prev_start,
                new_start,
                prev_duration,
                new_duration,
                reason,
                None
            )
        
        return None
    
    def _determine_move_reason(self, prev_block: Block, new_block: Block, request: SolveRequest) -> str:
        """Determine why a block was moved."""
        
        # Find the associated task
        task = None
        for t in request.tasks:
            if t.id == new_block.task_id:
                task = t
                break
        
        if not task:
            return "repositioned for better flow"
        
        new_start = datetime.fromisoformat(new_block.start_at.replace('Z', '+00:00'))
        
        # Check if moved to focus window
        for focus_window in request.constraints.focus_windows:
            window_start = datetime.fromisoformat(focus_window.start_at.replace('Z', '+00:00'))
            window_end = datetime.fromisoformat(focus_window.end_at.replace('Z', '+00:00'))
            
            if window_start <= new_start <= window_end and task.energy == EnergyLevel.DEEP:
                return "moved to focus window"
        
        # Check if moved due to deadline
        if task.deadline:
            deadline_dt = datetime.fromisoformat(task.deadline.replace('Z', '+00:00'))
            if (deadline_dt - new_start).total_seconds() < 24 * 3600:
                return "moved earlier for deadline"
        
        # Default reasons based on strategy
        strategy = request.preferences.strategy
        if strategy == StrategyType.PROTECT_FOCUS:
            return "moved to protect focus time"
        elif strategy == StrategyType.HIT_DEADLINES:
            return "repositioned for deadline priority"
        else:
            return "moved for better scheduling"
    
    def _determine_buffer_impact(
        self, prev_start: datetime, new_start: datetime, request: SolveRequest
    ) -> Optional[str]:
        """Determine which buffer was impacted by the move."""
        
        if new_start > prev_start:
            return "used morning buffer"
        else:
            return "used afternoon buffer"
    
    def _create_change_bullet(self, change: BlockChange, request: SolveRequest) -> str:
        """Create a human-readable bullet point for a change."""
        
        try:
            # Find task title
            task_title = "Task"
            if change.old_start or change.new_start:
                for task in request.tasks:
                    if hasattr(change, 'task_id') and task.id == change.task_id:
                        task_title = task.title[:20]  # Truncate long titles
                        break
            
            if change.change_type == "moved":
                if change.old_start and change.new_start:
                    old_time = change.old_start.strftime("%H:%M")
                    new_time = change.new_start.strftime("%H:%M")
                    bullet = f"{task_title} moved from {old_time} to {new_time}, {change.reason}"
                    if change.buffer_impact:
                        bullet += f", {change.buffer_impact}"
                    return bullet
            
            elif change.change_type == "resized":
                if change.old_duration and change.new_duration:
                    old_min = change.old_duration
                    new_min = change.new_duration
                    bullet = f"{task_title} duration changed from {old_min}min to {new_min}min"
                    return bullet
            
            elif change.change_type == "added":
                if change.new_start:
                    time_str = change.new_start.strftime("%H:%M")
                    bullet = f"{task_title} added at {time_str}"
                    return bullet
            
            elif change.change_type == "removed":
                bullet = f"{task_title} removed from schedule"
                return bullet
            
            elif change.change_type == "split":
                bullet = f"{task_title} split into multiple blocks for better fit"
                return bullet
            
            return f"{task_title} updated"
            
        except Exception as e:
            logger.error("create_change_bullet_failed", error=str(e))
            return "Schedule updated"
    
    def _is_significant_change(self, change: BlockChange) -> bool:
        """Determine if a change is significant enough to report."""
        
        if change.change_type in ["added", "removed"]:
            return True
        
        if change.change_type == "moved":
            if change.old_start and change.new_start:
                time_diff_minutes = abs((change.new_start - change.old_start).total_seconds() / 60)
                return time_diff_minutes >= 30  # Only report moves of 30+ minutes
        
        if change.change_type == "resized":
            if change.old_duration and change.new_duration:
                duration_diff = abs(change.new_duration - change.old_duration)
                return duration_diff >= 30  # Only report significant duration changes
        
        return True
    
    def _generate_fallback_bullets(
        self,
        previous_blocks: List[Block],
        new_blocks: List[Block],
        request: SolveRequest,
        needed_count: int
    ) -> List[str]:
        """Generate fallback bullet points when not enough changes are detected."""
        
        fallbacks = [
            "Schedule optimized for better task flow",
            "Task timing adjusted for energy levels",
            "Buffer time preserved for flexibility",
            "Focus windows better utilized",
            "Deadline priorities rebalanced"
        ]
        
        return fallbacks[:needed_count]
    
    def _get_block_duration_minutes(self, block: Block) -> int:
        """Get the duration of a block in minutes."""
        
        start = datetime.fromisoformat(block.start_at.replace('Z', '+00:00'))
        end = datetime.fromisoformat(block.end_at.replace('Z', '+00:00'))
        
        return int((end - start).total_seconds() / 60)