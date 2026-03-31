# src/core/graph.py
from typing import Literal

from src.core.state import MigrationState

# Safely import LangGraph components
try:
    from langgraph.graph import StateGraph, START, END
    LANGGRAPH_AVAILABLE = True
except ImportError as e:
    print(f"[Graph] WARNING: LangGraph not available: {e}")
    LANGGRAPH_AVAILABLE = False
    StateGraph = None
    START = None
    END = None

# Safely import agent nodes
try:
    from src.agents.profiler import profiler_node
except ImportError as e:
    print(f"[Graph] WARNING: Profiler agent not available: {e}")
    profiler_node = None

try:
    from src.agents.redactor import redactor_node
except ImportError as e:
    print(f"[Graph] WARNING: Redactor agent not available: {e}")
    redactor_node = None

try:
    from src.agents.context import context_node
except ImportError as e:
    print(f"[Graph] WARNING: Context agent not available: {e}")
    context_node = None

try:
    from src.agents.column_mapper import mapper_node
except ImportError as e:
    print(f"[Graph] WARNING: Mapper agent not available: {e}")
    mapper_node = None

try:
    from src.agents.validator import validator_node
except ImportError as e:
    print(f"[Graph] WARNING: Validator agent not available: {e}")
    validator_node = None


def route_after_mapper(state: MigrationState) -> Literal["validator", "__end__"]:
    """
    The Confidence Gate: Decides if mapping goes to validation or human review.
    """
    try:
        status = state.get("current_status", "")
        
        if status == "mapping_generated":
            return "validator"
        elif status == "low_confidence":
            print("    [SUPERVISOR] Pausing for Human Review...")
            return END
        elif status == "mapping_failed":
            print("    [SUPERVISOR] Mapping failed, ending pipeline...")
            return END
        
        # Default: try validation
        return "validator"
        
    except Exception as e:
        print(f"    [SUPERVISOR] Error in routing: {e}")
        return END


def route_after_validator(state: MigrationState) -> Literal["mapper", "__end__"]:
    """
    The Self-Correcting Loop with a Circuit Breaker.
    """
    try:
        status = state.get("current_status", "")
        errors = state.get("errors", [])
        error_count = len(errors)
        
        if status == "validation_failed":
            # Circuit breaker: prevent infinite loops
            if error_count >= 3:
                print(f"    [SUPERVISOR] FATAL: Validation failed {error_count} times. Halting pipeline.")
                return END
            
            print("    [SUPERVISOR] SQL Failed. Routing back to Mapper for rewrite...")
            return "mapper"
            
        elif status == "validation_passed":
            print("    [SUPERVISOR] SQL Passed! Migration ready.")
            return END
        
        # Default: end
        return END
        
    except Exception as e:
        print(f"    [SUPERVISOR] Error in routing: {e}")
        return END


def create_fallback_node(node_name: str):
    """Create a fallback node that returns an error when the real node isn't available."""
    def fallback_node(state: MigrationState) -> dict:
        error_msg = f"{node_name} agent is not available"
        print(f"--- [AGENT] {node_name} - NOT AVAILABLE ---")
        return {
            "errors": [error_msg],
            "current_status": f"{node_name.lower()}_failed"
        }
    return fallback_node


# Build the workflow graph
app = None

if LANGGRAPH_AVAILABLE and StateGraph:
    try:
        workflow = StateGraph(MigrationState)
        
        # Add nodes (use fallbacks if real nodes aren't available)
        workflow.add_node("profiler", profiler_node or create_fallback_node("Profiler"))
        workflow.add_node("redactor", redactor_node or create_fallback_node("Redactor"))
        workflow.add_node("context", context_node or create_fallback_node("Context"))
        workflow.add_node("mapper", mapper_node or create_fallback_node("Mapper"))
        workflow.add_node("validator", validator_node or create_fallback_node("Validator"))
        
        # Define the linear pipeline
        workflow.add_edge(START, "profiler")
        workflow.add_edge("profiler", "redactor")
        workflow.add_edge("redactor", "context")
        workflow.add_edge("context", "mapper")
        
        # Define conditional routing
        workflow.add_conditional_edges(
            "mapper",
            route_after_mapper,
            {
                "validator": "validator",
                END: END
            }
        )
        
        workflow.add_conditional_edges(
            "validator",
            route_after_validator,
            {
                "mapper": "mapper",
                END: END
            }
        )
        
        # Compile the graph
        app = workflow.compile()
        print("[Graph] Workflow compiled successfully")
        
    except Exception as e:
        print(f"[Graph] ERROR: Failed to compile workflow: {e}")
        app = None
else:
    print("[Graph] WARNING: LangGraph not available, workflow not created")


def run_migration(state: MigrationState) -> dict:
    """
    Safe wrapper to run the migration pipeline.
    Returns the final state or an error dict.
    """
    if not app:
        return {
            "errors": ["Migration pipeline not available. Check LangGraph installation."],
            "current_status": "pipeline_unavailable"
        }
    
    try:
        final_state = app.invoke(state)
        return final_state
    except Exception as e:
        return {
            "errors": [f"Pipeline execution error: {str(e)}"],
            "current_status": "pipeline_failed"
        }