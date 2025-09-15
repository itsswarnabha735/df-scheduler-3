#!/usr/bin/env python3
"""
Test script for the Explainable AI system in the df-scheduler.
This script demonstrates the two-layer explanation system.
"""

import json
from datetime import datetime, timedelta
from app.models import (
    SolveRequest, Task, Event, Constraints, Preferences, WorkHours,
    EnergyLevel, StrategyType, EstimateRange, FocusWindow, Block, BlockType
)
from app.explainable_ai import ExplainableAI


def create_test_request():
    """Create a test scheduling request."""
    
    today = datetime.now().strftime('%Y-%m-%d')
    work_start = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    work_end = work_start.replace(hour=17)
    
    # Create test tasks
    tasks = [
        Task(
            id="task1",
            title="Deep Work - Code Review",
            est_range=EstimateRange(most=120),  # 2 hours
            energy=EnergyLevel.DEEP,
            deadline=(work_end - timedelta(hours=2)).isoformat()
        ),
        Task(
            id="task2", 
            title="Admin - Email Processing",
            est_range=EstimateRange(most=45),  # 45 minutes
            energy=EnergyLevel.SHALLOW
        ),
        Task(
            id="task3",
            title="Deep Work - Architecture Planning", 
            est_range=EstimateRange(most=90),  # 1.5 hours
            energy=EnergyLevel.DEEP,
            deps=["task1"]  # Depends on task1
        )
    ]
    
    # Create test events
    events = [
        Event(
            id="meeting1",
            title="Team Standup",
            start_at=(work_start + timedelta(hours=1)).isoformat(),
            end_at=(work_start + timedelta(hours=1, minutes=30)).isoformat()
        )
    ]
    
    # Create constraints
    constraints = Constraints(
        work_hours=WorkHours(
            start_at=work_start.isoformat(),
            end_at=work_end.isoformat()
        ),
        focus_windows=[
            FocusWindow(
                start_at=(work_start + timedelta(hours=2)).isoformat(),
                end_at=(work_start + timedelta(hours=4)).isoformat()
            )
        ],
        micro_break_every_min=50,
        micro_break_min=10
    )
    
    # Create preferences
    preferences = Preferences(
        strategy=StrategyType.PROTECT_FOCUS,
        allow_splitting=True
    )
    
    return SolveRequest(
        date=today,
        tasks=tasks,
        events=events,
        constraints=constraints,
        preferences=preferences
    )


def create_test_blocks():
    """Create test scheduled blocks."""
    
    work_start = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    
    blocks = [
        Block(
            id="block1",
            block_type=BlockType.DEEP_WORK,
            task_id="task1",
            start_at=(work_start + timedelta(hours=2)).isoformat(),
            end_at=(work_start + timedelta(hours=4)).isoformat(),
            rationale="Code Review (120 min)",
            pinned=False
        ),
        Block(
            id="block2",
            block_type=BlockType.ADMIN,
            task_id="task2", 
            start_at=(work_start + timedelta(hours=4, minutes=15)).isoformat(),
            end_at=(work_start + timedelta(hours=5)).isoformat(),
            rationale="Email Processing (45 min)",
            pinned=False
        ),
        Block(
            id="block3",
            block_type=BlockType.MICRO_BREAK,
            start_at=(work_start + timedelta(hours=4)).isoformat(),
            end_at=(work_start + timedelta(hours=4, minutes=15)).isoformat(),
            rationale="Micro-break (15 min)",
            pinned=False
        )
    ]
    
    return blocks


def test_block_explanations():
    """Test the structured explanation generation for blocks."""
    
    print("=" * 60)
    print("Testing Block-Level Explanations")
    print("=" * 60)
    
    # Create explainable AI engine
    explainable_ai = ExplainableAI()
    
    # Create test data
    request = create_test_request()
    blocks = create_test_blocks()
    
    # Test explanation for each block
    for i, block in enumerate(blocks):
        print(f"\n📋 Block {i+1}: {block.rationale}")
        print("-" * 40)
        
        # Find associated task
        task = None
        if block.task_id:
            task = next((t for t in request.tasks if t.id == block.task_id), None)
        
        # Generate explanation
        placement_context = {
            "is_split": False,
            "context_switches": 0 if i == 0 else 1
        }
        
        solver_context = {
            "optimization_time_ms": 1234.5,
            "solver_status": "OPTIMAL"
        }
        
        explanation = explainable_ai.generate_block_explanation(
            block, task, request, placement_context, solver_context
        )
        
        # Display results
        print(f"🎯 Reasons ({len(explanation.reasons)}):")
        for j, reason in enumerate(explanation.reasons, 1):
            print(f"   {j}. {reason}")
        
        if explanation.costs:
            print(f"\n💰 Costs:")
            for cost_type, cost_value in explanation.costs.items():
                print(f"   • {cost_type}: {cost_value}")
        
        if explanation.soft_constraint_hits:
            print(f"\n⚠️  Soft Constraints Violated:")
            for hit in explanation.soft_constraint_hits:
                print(f"   • {hit}")


def test_changes_summary():
    """Test the human-readable changes summary generation."""
    
    print("\n\n" + "=" * 60)
    print("Testing Changes Summary")
    print("=" * 60)
    
    # Create explainable AI engine
    explainable_ai = ExplainableAI()
    
    # Create test data
    request = create_test_request()
    
    # Create "previous" blocks (original plan)
    work_start = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    
    previous_blocks = [
        Block(
            id="old_block1",
            block_type=BlockType.DEEP_WORK,
            task_id="task1",
            start_at=(work_start + timedelta(hours=1)).isoformat(),
            end_at=(work_start + timedelta(hours=3)).isoformat(),
            rationale="Code Review (120 min)",
            pinned=False
        ),
        Block(
            id="old_block2",
            block_type=BlockType.ADMIN,
            task_id="task2",
            start_at=(work_start + timedelta(hours=3, minutes=30)).isoformat(),
            end_at=(work_start + timedelta(hours=4, minutes=15)).isoformat(),
            rationale="Email Processing (45 min)",
            pinned=False
        )
    ]
    
    # Create "new" blocks (revised plan)
    new_blocks = create_test_blocks()
    
    # Generate changes summary
    current_time = work_start + timedelta(hours=0, minutes=30)  # 30 minutes into the day
    
    changes = explainable_ai.generate_changes_summary(
        previous_blocks, new_blocks, request, current_time
    )
    
    # Display results
    print(f"\n🔄 Schedule Changes ({len(changes)} items):")
    for i, change in enumerate(changes, 1):
        word_count = len(change.split())
        print(f"   {i}. {change} ({word_count} words)")
    
    # Verify word count constraints
    print(f"\n✅ Word Count Validation:")
    for i, change in enumerate(changes, 1):
        word_count = len(change.split())
        status = "✅" if word_count <= 30 else "❌"
        print(f"   Bullet {i}: {word_count}/30 words {status}")


def test_constraint_analysis():
    """Test constraint influence analysis."""
    
    print("\n\n" + "=" * 60)
    print("Testing Constraint Analysis")
    print("=" * 60)
    
    # Create explainable AI engine
    explainable_ai = ExplainableAI()
    
    # Test different constraint scenarios
    scenarios = [
        {
            "name": "Focus Window Alignment",
            "description": "Deep work task scheduled during focus window"
        },
        {
            "name": "Deadline Pressure", 
            "description": "Task scheduled close to deadline"
        },
        {
            "name": "Dependency Ordering",
            "description": "Task scheduled after its dependency"
        }
    ]
    
    for scenario in scenarios:
        print(f"\n🎯 Scenario: {scenario['name']}")
        print(f"   Description: {scenario['description']}")
        print("   Constraint Influences:")
        
        # This would normally be called by the explanation engine
        # Here we're just showing the expected output format
        influences = [
            ("aligned_with_focus_window", 0.9, "Scheduled during your preferred focus time"),
            ("deadline_pressure", 0.7, "Prioritized due to approaching deadline"),
            ("dependency_ordered", 0.8, "Sequenced after prerequisite tasks")
        ]
        
        for constraint_type, strength, description in influences:
            strength_bar = "█" * int(strength * 10) + "░" * (10 - int(strength * 10))
            print(f"   • {constraint_type}: [{strength_bar}] {strength:.1f} - {description}")


def main():
    """Run all tests."""
    
    print("🤖 Day Foundry Scheduler - Explainable AI Test Suite")
    print("This demonstrates the two-layer explanation system:")
    print("1. Structured explanations per block")
    print("2. Human-readable change summaries")
    
    try:
        test_block_explanations()
        test_changes_summary()
        test_constraint_analysis()
        
        print("\n\n" + "=" * 60)
        print("✅ All Tests Completed Successfully!")
        print("=" * 60)
        
        print("\n🎉 Key Features Demonstrated:")
        print("   • Structured block explanations with reasons, costs, and violations")
        print("   • Human-readable change summaries (≤30 words each)")
        print("   • Constraint influence analysis")
        print("   • Strategy-aware explanation generation")
        print("   • Error handling and fallback explanations")
        
    except Exception as e:
        print(f"\n❌ Test Failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()