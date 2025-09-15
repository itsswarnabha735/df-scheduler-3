"""
Buffer block extraction method for comprehensive scheduler.
This method should be added to the _extract_comprehensive_blocks method.
"""

def extract_buffer_blocks(solver, status, buffer_vars, time_slots, interruption_budget_min):
    """Extract interruption buffer blocks from solved model."""
    buffer_blocks = []
    
    if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        # Extract buffer blocks
        for slot_idx, buffer_var in buffer_vars.items():
            if solver.Value(buffer_var):
                # Calculate buffer duration in slots
                buffer_duration_slots = (interruption_budget_min + 15 - 1) // 15  # 15 = time_resolution_minutes
                
                start_time = time_slots[slot_idx]
                end_slot = min(slot_idx + buffer_duration_slots, len(time_slots) - 1)
                end_time = time_slots[end_slot]
                
                buffer_blocks.append(Block(
                    id=str(uuid.uuid4()),
                    block_type=BlockType.BUFFER,
                    start_at=start_time.isoformat() + 'Z',
                    end_at=end_time.isoformat() + 'Z',
                    rationale=f"Interruption buffer - {interruption_budget_min}min reserved for unexpected work"
                ))
                
                logger.info(
                    "buffer_block_extracted",
                    slot_start=slot_idx,
                    duration_slots=buffer_duration_slots,
                    start_time=start_time.isoformat(),
                    end_time=end_time.isoformat()
                )
    
    return buffer_blocks

# Extract micro-break blocks from solved model
def extract_micro_break_blocks(solver, status, micro_break_vars, time_slots, micro_break_min):
    """Extract micro-break blocks from solved model."""
    micro_break_blocks = []
    
    if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        for slot_idx, break_var in micro_break_vars.items():
            if solver.Value(break_var):
                # Calculate break duration in slots
                break_duration_slots = (micro_break_min + 15 - 1) // 15  # 15 = time_resolution_minutes
                
                start_time = time_slots[slot_idx]
                end_slot = min(slot_idx + break_duration_slots, len(time_slots) - 1)
                end_time = time_slots[end_slot]
                
                micro_break_blocks.append(Block(
                    id=str(uuid.uuid4()),
                    block_type=BlockType.MICRO_BREAK,
                    start_at=start_time.isoformat() + 'Z',
                    end_at=end_time.isoformat() + 'Z',
                    rationale=f"Micro-break - {micro_break_min}min wellness break"
                ))
                
                logger.info(
                    "micro_break_extracted",
                    slot_start=slot_idx,
                    duration_slots=break_duration_slots,
                    start_time=start_time.isoformat(),
                    end_time=end_time.isoformat()
                )
    
    return micro_break_blocks