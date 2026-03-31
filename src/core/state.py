# src/core/state.py
from typing import TypedDict, Annotated, Optional
import operator

class MigrationState(TypedDict, total=False):
    """
    The shared state object passed between all agents in the LangGraph pipeline.
    Using total=False makes all fields optional with defaults.
    """
    # Required identifiers
    migration_id: str
    source_uri: str
    target_uri: str
    source_table_name: str
    target_table_name: str
    
    # Status tracking
    current_status: str
    
    # Data payloads (JSON strings)
    raw_profile_data: str
    semantic_context_data: str
    generated_sql: str
    mapping_dictionary: str
    
    # Error accumulation (appends via operator.add)
    errors: Annotated[list[str], operator.add]


def create_initial_state(
    source_uri: str,
    target_uri: str,
    source_table_name: str,
    target_table_name: str,
    migration_id: str = "default"
) -> MigrationState:
    """
    Factory function to create a properly initialized state.
    Ensures all required fields have safe defaults.
    """
    return {
        "migration_id": migration_id,
        "source_uri": source_uri,
        "target_uri": target_uri,
        "source_table_name": source_table_name,
        "target_table_name": target_table_name,
        "current_status": "initialized",
        "raw_profile_data": "",
        "semantic_context_data": "",
        "generated_sql": "",
        "mapping_dictionary": "",
        "errors": []
    }


def validate_state(state: MigrationState) -> tuple[bool, list[str]]:
    """
    Validate that a state object has all required fields.
    Returns (is_valid, list_of_issues).
    """
    issues = []
    
    if not state.get("source_uri"):
        issues.append("Missing source_uri")
    if not state.get("target_uri"):
        issues.append("Missing target_uri")
    if not state.get("source_table_name"):
        issues.append("Missing source_table_name")
    if not state.get("target_table_name"):
        issues.append("Missing target_table_name")
    
    return len(issues) == 0, issues