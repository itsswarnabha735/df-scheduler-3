#!/usr/bin/env python3
"""
Schedule endpoints for Day Foundry Scheduler Service.
Core schedule optimization endpoints with comprehensive OpenAPI documentation.
"""

import time
from typing import Dict, Any, List
from fastapi import HTTPException, Request, Depends
from .models import (
    SolveRequest, 
    SolveResponse, 
    ValidationResponse,
    StrategyType
)
from .auth import get_current_api_key, get_client_identifier
from .rate_limiter import check_rate_limit
from .logging_config import get_logger

logger = get_logger(__name__)


def _apply_solver_config(solve_request: SolveRequest) -> SolveRequest:
    """Apply server-side solver configuration to request."""
    from .config import settings
    
    # Apply default random seed if not provided
    if solve_request.random_seed is None:
        solve_request.random_seed = settings.default_random_seed
    
    return solve_request


def add_schedule_endpoints(app):
    """Add schedule endpoints to the FastAPI app."""
    
    @app.post("/schedule/solve",
        response_model=SolveResponse,
        tags=["Scheduling"],
        summary="Optimize Schedule",
        description="Primary schedule optimization endpoint using constraint programming"
    )
    async def solve_schedule(
        request: Request,
        solve_request: SolveRequest,
        api_key: str = Depends(get_current_api_key)
    ) -> SolveResponse:
        """
        Optimize schedule using constraint programming.
        
        This is the primary optimization endpoint that:
        - Takes tasks, events, constraints, and preferences
        - Uses Google OR-Tools CP-SAT solver for optimization
        - Returns optimized schedule or conflicts if infeasible
        - Provides explainable AI rationales for scheduling decisions
        
        **Optimization Strategies:**
        - `protect_focus`: Prioritizes uninterrupted deep work blocks
        - `hit_deadlines`: Optimizes for deadline compliance
        - `minimize_switches`: Reduces context switching between task types
        - `energy_match`: Aligns tasks with natural energy patterns
        - `travel_smart`: Optimizes for location-based efficiency
        
        **Response Status:**
        - `OPTIMAL`: Perfect solution found
        - `FEASIBLE`: Good solution found within time limit  
        - `INFEASIBLE`: No valid schedule possible (conflicts returned)
        - `TIME_LIMIT`: Partial solution found before timeout
        """
        request_id = request.state.request_id
        client_identifier = get_client_identifier(request, api_key)
        
        # Check rate limit
        await check_rate_limit(request, client_identifier)
        
        logger.info(
            "schedule_solve_started",
            request_id=request_id,
            tasks_count=len(solve_request.tasks),
            events_count=len(solve_request.events),
            strategy=solve_request.preferences.strategy.value
        )
        
        try:
            # Apply server configuration
            solve_request = _apply_solver_config(solve_request)
            
            # Get optimizer from app state
            optimizer = app.state.optimizer
            
            # Run optimization
            solve_start = time.time()
            result = optimizer.solve_comprehensive(solve_request)
            solve_time_ms = (time.time() - solve_start) * 1000
            
            # Store solver time in request state for middleware
            request.state.solver_time_ms = solve_time_ms
            
            logger.info(
                "schedule_solve_completed",
                request_id=request_id,
                status=result.status.value,
                blocks_count=len(result.blocks),
                conflicts_count=len(result.conflicts) if result.conflicts else 0,
                solver_time_ms=round(solve_time_ms, 2)
            )
            
            return result
            
        except Exception as e:
            logger.error(
                "schedule_solve_failed",
                request_id=request_id,
                error=str(e),
                error_type=type(e).__name__
            )
            raise HTTPException(
                status_code=500,
                detail=f"Schedule optimization failed: {str(e)}"
            )
    
    
    @app.post("/schedule/replan",
        response_model=SolveResponse,
        tags=["Scheduling"],
        summary="Replan Existing Schedule",
        description="Replan existing schedule with changes while preserving pinned blocks"
    )
    async def replan_schedule(
        request: Request,
        solve_request: SolveRequest,
        api_key: str = Depends(get_current_api_key)
    ) -> SolveResponse:
        """
        Replan existing schedule with changes.
        
        This endpoint specializes in updating existing schedules:
        - Preserves blocks marked as pinned
        - Generates human-readable change descriptions
        - Minimizes disruption to existing schedule
        - Optimizes only the necessary changes
        
        **Required Fields for Replanning:**
        - `previous_plan`: Array of existing blocks to compare against
        - `pinned_block_ids`: Block IDs that should remain unchanged (optional)
        
        **Change Detection:**
        The response includes a `changes` array with human-readable descriptions
        of what was modified, added, or removed from the previous plan.
        """
        request_id = request.state.request_id
        client_identifier = get_client_identifier(request, api_key)
        
        # Check rate limit
        await check_rate_limit(request, client_identifier)
        
        # Validate that previous_plan is provided for replanning
        if not solve_request.previous_plan:
            raise HTTPException(
                status_code=400,
                detail="previous_plan is required for replanning operations"
            )
        
        logger.info(
            "schedule_replan_started",
            request_id=request_id,
            tasks_count=len(solve_request.tasks),
            previous_blocks_count=len(solve_request.previous_plan),
            pinned_blocks_count=len(solve_request.pinned_block_ids or []),
            strategy=solve_request.preferences.strategy.value
        )
        
        try:
            # Apply server configuration
            solve_request = _apply_solver_config(solve_request)
            
            # Get optimizer from app state
            optimizer = app.state.optimizer
            
            # Run replanning optimization
            solve_start = time.time()
            result = optimizer.solve_comprehensive(solve_request)
            solve_time_ms = (time.time() - solve_start) * 1000
            
            # Store solver time in request state for middleware
            request.state.solver_time_ms = solve_time_ms
            
            logger.info(
                "schedule_replan_completed",
                request_id=request_id,
                status=result.status.value,
                blocks_count=len(result.blocks),
                changes_count=len(result.changes) if result.changes else 0,
                solver_time_ms=round(solve_time_ms, 2)
            )
            
            return result
            
        except Exception as e:
            logger.error(
                "schedule_replan_failed",
                request_id=request_id,
                error=str(e),
                error_type=type(e).__name__
            )
            raise HTTPException(
                status_code=500,
                detail=f"Schedule replanning failed: {str(e)}"
            )
    
    
    @app.post("/schedule/check",
        response_model=ValidationResponse,
        tags=["Scheduling"],
        summary="Validate Schedule Request",
        description="Fast validation of schedule request without optimization"
    )
    async def check_schedule_request(
        request: Request,
        solve_request: SolveRequest,
        api_key: str = Depends(get_current_api_key)
    ) -> ValidationResponse:
        """
        Validate schedule request without solving.
        
        This endpoint provides fast validation for schedule requests:
        - Validates request format and constraints
        - Checks for obvious conflicts or issues
        - Estimates solve time based on problem complexity
        - Returns detailed validation issues and warnings
        
        **Use Cases:**
        - Pre-validate requests before expensive solving
        - Check request format during development
        - Estimate solving complexity and time
        - Identify constraint conflicts early
        
        **Validation Checks:**
        - Required field validation
        - Date format verification
        - Task dependency cycle detection
        - Time window conflict detection
        - Constraint feasibility analysis
        """
        request_id = request.state.request_id
        client_identifier = get_client_identifier(request, api_key)
        
        # Check rate limit
        await check_rate_limit(request, client_identifier)
        
        logger.info(
            "schedule_check_started",
            request_id=request_id,
            tasks_count=len(solve_request.tasks),
            events_count=len(solve_request.events)
        )
        
        try:
            # Apply server configuration
            solve_request = _apply_solver_config(solve_request)
            
            # Get optimizer from app state
            optimizer = app.state.optimizer
            
            # Run validation (fast check without solving)
            validation_start = time.time()
            result = optimizer.validate_request(solve_request)
            validation_time_ms = (time.time() - validation_start) * 1000
            
            logger.info(
                "schedule_check_completed",
                request_id=request_id,
                valid=result.valid,
                issues_count=len(result.issues),
                validation_time_ms=round(validation_time_ms, 2)
            )
            
            return result
            
        except Exception as e:
            logger.error(
                "schedule_check_failed",
                request_id=request_id,
                error=str(e),
                error_type=type(e).__name__
            )
            raise HTTPException(
                status_code=500,
                detail=f"Schedule validation failed: {str(e)}"
            )
    
    
    @app.get("/schedule/strategies",
        response_model=Dict[str, Any],
        tags=["Scheduling"],
        summary="Available Optimization Strategies",
        description="List available optimization strategies with descriptions and use cases"
    )
    async def get_optimization_strategies(
        request: Request,
        api_key: str = Depends(get_current_api_key)
    ) -> Dict[str, Any]:
        """
        Get available optimization strategies.
        
        Returns detailed information about all supported optimization strategies:
        - Strategy names and descriptions
        - Best use cases for each strategy
        - Behavioral characteristics and trade-offs
        - Default objective weights
        
        **Available Strategies:**
        - **Protect Focus**: Prioritizes uninterrupted deep work blocks
        - **Hit Deadlines**: Optimizes for deadline compliance
        - **Minimize Switches**: Reduces context switching between task types  
        - **Energy Match**: Aligns tasks with natural energy patterns
        - **Travel Smart**: Optimizes for location-based efficiency
        """
        request_id = request.state.request_id
        client_identifier = get_client_identifier(request, api_key)
        
        # Check rate limit
        await check_rate_limit(request, client_identifier)
        
        logger.info("strategies_requested", request_id=request_id)
        
        from .documentation import DocumentationGenerator
        strategies = DocumentationGenerator.get_strategy_definitions()
        
        return {
            "strategies": strategies,
            "default_strategy": StrategyType.PROTECT_FOCUS.value,
            "request_id": request_id,
            "timestamp": time.time()
        }


    # Legacy endpoint for backward compatibility
    @app.post("/optimize",
        response_model=SolveResponse,
        tags=["Legacy"],
        summary="Legacy Optimization Endpoint (Deprecated)",
        description="Legacy endpoint maintained for backward compatibility. Use /schedule/solve instead.",
        deprecated=True
    )
    async def legacy_optimize(
        request: Request,
        solve_request: SolveRequest,
        api_key: str = Depends(get_current_api_key)
    ) -> SolveResponse:
        """
        Legacy optimization endpoint (deprecated).
        
        ⚠️ **Deprecated**: This endpoint is maintained for backward compatibility only.
        New implementations should use `/schedule/solve` instead.
        
        This endpoint provides the same functionality as `/schedule/solve` but may
        be removed in future versions. Please migrate to the new endpoint.
        """
        request_id = request.state.request_id
        client_identifier = get_client_identifier(request, api_key)
        
        # Check rate limit
        await check_rate_limit(request, client_identifier)
        
        logger.warning(
            "legacy_optimize_used",
            request_id=request_id,
            message="Legacy /optimize endpoint used - recommend migration to /schedule/solve"
        )
        
        # Delegate to the main solve endpoint
        return await solve_schedule(request, solve_request, api_key)