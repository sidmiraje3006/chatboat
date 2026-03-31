# src/agents/validator.py
from typing import Any

from src.core.state import MigrationState


def safe_create_engine(uri: str):
    """Safely create a database engine."""
    try:
        from sqlalchemy import create_engine
        return create_engine(uri), None
    except ImportError as e:
        return None, f"SQLAlchemy not available: {str(e)}"
    except Exception as e:
        return None, f"Failed to create engine: {str(e)}"


def safe_validate_sql(engine, sql_script: str) -> tuple[bool, str | None]:
    """
    Safely validate SQL by executing in a rolled-back transaction.
    Returns (success, error_message).
    """
    try:
        from sqlalchemy import text
        
        with engine.connect() as conn:
            with conn.begin() as trans:
                print("    Executing dry-run on target database...")
                conn.execute(text(sql_script))
                # CRITICAL: Rollback to prevent any changes
                trans.rollback()
        
        return True, None
        
    except Exception as e:
        return False, str(e)


def safe_dispose_engine(engine) -> None:
    """Safely dispose of database engine."""
    if engine:
        try:
            engine.dispose()
        except Exception as e:
            print(f"    [WARNING] Error disposing engine: {e}")


def validator_node(state: MigrationState) -> dict:
    """
    LangGraph node that acts as a deterministic SQL compiler check.
    It runs the AI-generated SQL inside a rolled-back transaction to 
    guarantee syntax and type safety without moving real data.
    
    Returns a dict with validation status or error information.
    """
    target_table = state.get("target_table_name", "Unknown")
    target_uri = state.get("target_uri", "")
    
    print(f"--- [AGENT] Validator Agent verifying SQL for: {target_table} ---")
    
    engine = None
    
    try:
        # 1. Validate inputs
        sql_script = state.get("generated_sql", "")
        
        if not sql_script:
            return {
                "errors": ["Validator Error: No SQL script found in the state."],
                "current_status": "validation_failed"
            }
        
        if not target_uri:
            return {
                "errors": ["Validator Error: No target_uri provided in state."],
                "current_status": "validation_failed"
            }
        
        print(f"    [DEBUG] SQL script length: {len(sql_script)}")
        print(f"    [DEBUG] Target URI: {target_uri[:50]}...")
        
        # 2. Create database engine
        engine, engine_error = safe_create_engine(target_uri)
        
        if engine_error:
            return {
                "errors": [f"Validator Error: {engine_error}"],
                "current_status": "validation_failed"
            }
        
        # 3. Validate SQL
        success, validation_error = safe_validate_sql(engine, sql_script)
        
        if success:
            print("    [SUCCESS] SQL passed database engine validation.")
            return {"current_status": "validation_passed"}
        else:
            error_msg = f"Database Execution Error: {validation_error}"
            print(f"    [FAILED] Caught SQL error: {error_msg[:100]}...")
            return {
                "errors": [error_msg],
                "current_status": "validation_failed"
            }
            
    except Exception as e:
        error_msg = f"Validator System Error: {str(e)}"
        print(f"    [ERROR] {error_msg}")
        return {
            "errors": [error_msg],
            "current_status": "validation_failed"
        }
    finally:
        safe_dispose_engine(engine)