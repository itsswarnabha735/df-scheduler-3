# Explainable AI System for df-scheduler

This document describes the two-layer explanation system implemented in the Day Foundry Scheduler service, providing transparency and understanding for scheduling decisions.

## Overview

The explainable AI system provides two complementary types of explanations:

1. **Structured Explanations per Block**: Detailed technical reasoning for each scheduled block
2. **Human-Readable Change Summaries**: Concise bullet points describing what changed and why

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Explainable AI Engine                    │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────────────┐  ┌─────────────────────────────────┐ │
│  │   Block Explainer   │  │    Change Summarizer           │ │
│  │                     │  │                                 │ │
│  │ • Placement Reasons │  │ • Previous vs New Plan         │ │
│  │ • Constraint        │  │ • 2-5 bullets, ≤30 words each  │ │
│  │   Influences        │  │ • Buffer Impact Analysis       │ │
│  │ • Soft Penalties    │  │ • Plain Language Explanations  │ │
│  │ • Objective Costs   │  │                                 │ │
│  └─────────────────────┘  └─────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
                                │
                                ▼
            ┌─────────────────────────────────────────┐
            │         CP-SAT Solver Results           │
            │                                         │
            │ • Scheduled Blocks                      │
            │ • Variable Assignments                  │
            │ • Constraint Satisfaction               │
            │ • Objective Function Values             │
            └─────────────────────────────────────────┘
```

## Layer 1: Structured Block Explanations

Each scheduled block includes an `ExplainDetails` object with:

### Reasons (`reasons: List[str]`)
High-level explanations for why the block was placed at its specific time:
- Focus window alignment
- Deadline urgency
- Energy optimization
- Dependency satisfaction
- Strategy-based placement

### Constraint Influences
Key constraints that influenced the scheduling decision:
- `aligned_with_focus_window`: Scheduled during preferred focus time
- `deadline_pressure`: Prioritized due to approaching deadline  
- `pinned_respected`: Position preserved as pinned by user
- `travel_clustered`: Grouped with nearby tasks to minimize travel
- `energy_matched`: Aligned with optimal energy level timing
- `dependency_ordered`: Sequenced after required prerequisite tasks
- `work_hours_respected`: Scheduled within defined work hours
- `meeting_avoided`: Placed outside no-meeting windows
- `micro_break_inserted`: Automatic break added after long work session

### Objective Costs (`costs: Dict[str, float]`)
Quantified costs incurred by the scheduling decision:
- `lateness`: Penalty for deadline violations
- `fragmentation`: Cost of splitting tasks
- `context_switch`: Cost of switching between task types
- `energy_alignment`: Cost of energy level mismatches
- `travel_penalty`: Cost of travel time between locations

### Soft Constraint Violations (`soft_constraint_hits: List[str]`)
Soft constraints that were violated with explanations:
- "Deep work scheduled outside preferred focus windows"
- "Task split despite preference for continuous blocks"
- "Deep work scheduled outside peak energy hours"

## Layer 2: Human-Readable Change Summaries

When a `previous_plan` is provided, the system generates 2-5 bullet points describing changes:

### Format Requirements
- Each bullet ≤ 30 words
- Plain language, user-centric tone
- Covers what moved, why, and buffer impact

### Example Changes
```
• Code Review moved from 10:00 to 11:00, aligned with focus window, used morning buffer
• Email Processing duration changed from 45min to 30min to accommodate priority task
• Architecture Planning split into two blocks for better deadline compliance
• Team Meeting rescheduled earlier to preserve afternoon focus time
• Travel buffer added between client visit and office return
```

### Change Types Tracked
- **Moved**: Time slot changes with reasoning
- **Resized**: Duration adjustments with impact
- **Split**: Task fragmentation with justification  
- **Removed**: Tasks no longer scheduled
- **Added**: New tasks in the schedule

### Buffer Impact Analysis
- "used morning buffer"
- "used afternoon buffer" 
- "preserved focus buffer"
- "maintained deadline buffer"

## Implementation Details

### Core Classes

#### `ExplainableAI`
Main engine class providing explanation services:
```python
class ExplainableAI:
    def generate_block_explanation(self, block, task, request, placement_context, solver_context) -> ExplainDetails
    def generate_changes_summary(self, previous_blocks, new_blocks, request, current_time) -> List[str]
```

#### `PlacementReason`
Represents why a block was placed at a specific time:
```python
@dataclass
class PlacementReason:
    reason_type: str
    weight: float
    description: str
```

#### `ConstraintInfluence`  
Represents how a constraint influenced scheduling:
```python
@dataclass
class ConstraintInfluence:
    constraint_type: str
    influence_strength: float  # 0.0 to 1.0
    description: str
```

#### `BlockChange`
Represents a change between plans:
```python
@dataclass
class BlockChange:
    change_type: str  # "moved", "resized", "split", "removed", "added"
    old_start: Optional[datetime]
    new_start: Optional[datetime]
    old_duration: Optional[int]
    new_duration: Optional[int]
    reason: str
    buffer_impact: Optional[str]
```

### Integration with CP-SAT Solver

The explanation system integrates with the OR-Tools CP-SAT solver:

1. **During Optimization**: Context is gathered about variable assignments and constraint satisfaction
2. **After Solving**: Results are analyzed to determine placement reasoning
3. **Explanation Generation**: Structured explanations are created based on solver output

### Context Collection

#### Placement Context
Information gathered during variable assignment:
- Task splitting decisions
- Context switch counts
- Focus window alignments
- Deadline proximities

#### Solver Context  
Information from the CP-SAT solver:
- Optimization time
- Solution status
- Objective function values
- Variable assignment statistics

## Usage Examples

### Basic Block Explanation
```python
explainable_ai = ExplainableAI()

explanation = explainable_ai.generate_block_explanation(
    block=scheduled_block,
    task=task_object,
    request=solve_request,
    placement_context={"is_split": False, "context_switches": 1},
    solver_context={"optimization_time_ms": 1234.5}
)

print(f"Reasons: {explanation.reasons}")
print(f"Costs: {explanation.costs}")
print(f"Violations: {explanation.soft_constraint_hits}")
```

### Change Summary Generation
```python
explainable_ai = ExplainableAI()

changes = explainable_ai.generate_changes_summary(
    previous_blocks=old_plan,
    new_blocks=new_plan,
    request=solve_request,
    current_time=datetime.now()
)

for i, change in enumerate(changes, 1):
    print(f"{i}. {change}")
```

## Strategy-Aware Explanations

The system provides different explanations based on the optimization strategy:

### `PROTECT_FOCUS`
- Emphasizes focus window preservation
- Highlights buffer maintenance
- Explains fragmentation decisions

### `HIT_DEADLINES`  
- Focuses on deadline compliance
- Explains urgency-based prioritization
- Details schedule compression

### `ENERGY_MATCH`
- Emphasizes energy level alignment
- Explains circadian optimization
- Details peak performance placement

### `TRAVEL_SMART`
- Focuses on location clustering
- Explains travel time minimization
- Details route optimization

### `MINIMIZE_SWITCHES`
- Emphasizes context preservation
- Explains task batching
- Details switching cost avoidance

## Error Handling

The explainable AI system includes robust error handling:

### Fallback Explanations
If detailed explanation generation fails, minimal fallback explanations are provided:
```python
# Fallback explanation
ExplainDetails(
    reasons=["Scheduled task for optimal workflow"],
    costs={},
    soft_constraint_hits=[]
)
```

### Graceful Degradation
- Network timeouts → Generic explanations
- Missing context → Reduced detail level
- Invalid data → Safe default responses

## Performance Considerations

### Explanation Generation Cost
- Block explanations: ~1-5ms per block
- Change summaries: ~10-50ms per comparison
- Total overhead: <2% of solve time

### Caching Strategy
- Constraint analysis results cached
- Template explanations reused
- Change patterns memoized

### Memory Usage
- Minimal additional memory overhead
- Context objects are lightweight
- Explanations generated on-demand

## Configuration

### Explanation Verbosity
```python
# Detailed explanations (default)
explainable_ai = ExplainableAI(verbosity="detailed")

# Concise explanations
explainable_ai = ExplainableAI(verbosity="concise") 

# Minimal explanations
explainable_ai = ExplainableAI(verbosity="minimal")
```

### Language Customization
```python
# Custom constraint explanations
explainable_ai.constraint_explanations.update({
    "aligned_with_focus_window": "Placed during your deep work time",
    "deadline_pressure": "Rushed due to tight deadline"
})
```

## Testing

The system includes comprehensive tests:

### Unit Tests
- Individual explanation methods
- Constraint influence calculation
- Change detection logic

### Integration Tests  
- End-to-end explanation generation
- Real solver result processing
- Error condition handling

### Test Suite
Run the test suite:
```bash
python test_explainable_ai.py
```

## Future Enhancements

### Planned Features
1. **Interactive Explanations**: User can drill down into specific reasoning
2. **Explanation Confidence**: Confidence scores for explanation quality
3. **Learning from Feedback**: Improve explanations based on user feedback
4. **Multi-language Support**: Explanations in multiple languages
5. **Visual Explanations**: Graphical representation of scheduling decisions

### Research Directions
1. **Causal Inference**: Better understanding of cause-effect relationships
2. **Counterfactual Explanations**: "What if" scenarios
3. **Personalized Explanations**: Adapt to user preferences and expertise
4. **Explanation Summarization**: Aggregate explanations across multiple schedules

## API Reference

### ExplainableAI Class

#### `generate_block_explanation(block, task, request, placement_context, solver_context) -> ExplainDetails`
Generates structured explanation for a single block.

**Parameters:**
- `block`: The scheduled block to explain
- `task`: Associated task object (optional)
- `request`: Original scheduling request
- `placement_context`: Context about placement decisions
- `solver_context`: Information from CP-SAT solver

**Returns:** `ExplainDetails` object with reasons, costs, and violations

#### `generate_changes_summary(previous_blocks, new_blocks, request, current_time) -> List[str]`
Generates human-readable summary of changes between plans.

**Parameters:**
- `previous_blocks`: Blocks from the previous plan
- `new_blocks`: Blocks from the new plan  
- `request`: Original scheduling request
- `current_time`: Current time for replan context (optional)

**Returns:** List of 2-5 bullet point strings (≤30 words each)

### Data Models

#### `ExplainDetails`
```python
class ExplainDetails(BaseModel):
    reasons: List[str] = Field(default_factory=list)
    costs: Dict[str, float] = Field(default_factory=dict)
    soft_constraint_hits: List[str] = Field(default_factory=list)
```

#### `PlacementReason`
```python
@dataclass
class PlacementReason:
    reason_type: str
    weight: float
    description: str
```

#### `ConstraintInfluence`
```python
@dataclass
class ConstraintInfluence:
    constraint_type: str
    influence_strength: float  # 0.0 to 1.0
    description: str
```

#### `BlockChange`
```python
@dataclass
class BlockChange:
    change_type: str
    old_start: Optional[datetime]
    new_start: Optional[datetime]
    old_duration: Optional[int]
    new_duration: Optional[int]
    reason: str
    buffer_impact: Optional[str]
```

## Conclusion

The explainable AI system provides comprehensive transparency into the df-scheduler's decision-making process. By offering both technical details and human-readable summaries, it enables users to understand, trust, and effectively use the scheduling recommendations.

The two-layer approach ensures that both technical users and end-users can access appropriate levels of detail, while the strategy-aware explanations provide context-sensitive reasoning that aligns with user goals and preferences.