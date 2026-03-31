# src/agents/profiler.py
import json
import pandas as pd
from typing import Any
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.engine import Engine

from src.core.state import MigrationState
from src.config.settings import config


def make_json_serializable(obj: Any) -> Any:
    """Convert non-JSON-serializable objects to serializable formats."""
    try:
        if obj is None:
            return None
        elif isinstance(obj, bytes):
            return "[BINARY_DATA]"
        elif isinstance(obj, (pd.Timestamp,)):
            return str(obj)
        elif pd.isna(obj):
            return None
        elif isinstance(obj, (int, float, str, bool)):
            return obj
        else:
            # Try to convert to string as last resort
            return str(obj)
    except Exception:
        return "[UNSERIALIZABLE]"


def clean_sample_data(sample_data: list[dict]) -> list[dict]:
    """Clean sample data to ensure JSON serialization."""
    cleaned = []
    try:
        for row in sample_data:
            cleaned_row = {}
            for key, value in row.items():
                cleaned_row[str(key)] = make_json_serializable(value)
            cleaned.append(cleaned_row)
    except Exception as e:
        print(f"    [WARNING] Error cleaning sample data: {e}")
        return []
    return cleaned


def safe_get_columns(inspector, table_name: str) -> tuple[list, str | None]:
    """Safely get column information from inspector."""
    try:
        columns = inspector.get_columns(table_name)
        return columns, None
    except Exception as e:
        return [], f"Failed to get columns: {str(e)}"


def safe_get_pk(inspector, table_name: str) -> dict:
    """Safely get primary key constraint."""
    try:
        return inspector.get_pk_constraint(table_name)
    except Exception:
        return {"constrained_columns": []}


def safe_get_statistics(conn, table_name: str, col_name: str, col_type: str) -> dict:
    """Safely calculate column statistics."""
    try:
        # Skip BLOB/binary columns
        col_type_upper = str(col_type).upper()
        if any(t in col_type_upper for t in ['BLOB', 'BINARY', 'BYTEA', 'IMAGE', 'VARBINARY']):
            return {"non_nulls": "N/A (binary)", "uniques": "N/A (binary)"}
        
        query = text(f'''
            SELECT 
                COUNT("{col_name}") as non_null_count,
                COUNT(DISTINCT "{col_name}") as unique_count
            FROM "{table_name}"
        ''')
        res = conn.execute(query).fetchone()
        return {"non_nulls": res[0], "uniques": res[1]}
    except Exception as e:
        return {"non_nulls": f"Error", "uniques": "N/A", "error": str(e)[:100]}


def safe_get_sample_data(conn, table_name: str, limit: int) -> tuple[list[dict], str | None]:
    """Safely extract sample data from table."""
    try:
        sample_query = text(f'SELECT * FROM "{table_name}" LIMIT {limit}')
        df_sample = pd.read_sql(sample_query, conn)
        sample_data = df_sample.to_dict(orient="records")
        return clean_sample_data(sample_data), None
    except Exception as e:
        return [], f"Failed to get sample data: {str(e)}"


def safe_dispose_engine(engine: Engine | None) -> None:
    """Safely dispose of database engine."""
    if engine:
        try:
            engine.dispose()
        except Exception as e:
            print(f"    [WARNING] Error disposing engine: {e}")


def profiler_node(state: MigrationState) -> dict:
    """
    LangGraph node that connects to the source database, extracts the DDL,
    pushes down mathematical profiling to the server, and pulls sample data.
    
    Returns a dict with either success data or error information.
    """
    engine = None
    source_table = None
    source_uri = None
    
    try:
        # 1. Extract and validate inputs
        source_table = state.get("source_table_name", "")
        source_uri = state.get("source_uri", "")
        
        print(f"--- [AGENT] Profiler Agent Booting for table: {source_table} ---")
        
        if not source_table:
            return {
                "errors": ["Profiler Error: No source_table_name provided in state."],
                "current_status": "profiling_failed"
            }
        
        if not source_uri:
            return {
                "errors": ["Profiler Error: No source_uri provided in state."],
                "current_status": "profiling_failed"
            }
        
        # 2. Connect to database
        print(f"    [DEBUG] Connecting to: {source_uri[:50]}...")
        try:
            engine = create_engine(source_uri)
            inspector = inspect(engine)
        except Exception as e:
            return {
                "errors": [f"Profiler Error: Failed to connect to database: {str(e)}"],
                "current_status": "profiling_failed"
            }
        
        # 3. Extract schema
        print("    Extracting table schema...")
        columns, col_error = safe_get_columns(inspector, source_table)
        
        if col_error:
            return {
                "errors": [f"Profiler Error: {col_error}"],
                "current_status": "profiling_failed"
            }
        
        if not columns:
            return {
                "errors": [f"Profiler Error: Table '{source_table}' not found or has no columns."],
                "current_status": "profiling_failed"
            }
        
        print(f"    [DEBUG] Found {len(columns)} columns")
        
        # 4. Build schema DDL
        pk_constraint = safe_get_pk(inspector, source_table)
        schema_ddl = f"TABLE: {source_table}\nPRIMARY KEY: {pk_constraint.get('constrained_columns')}\nCOLUMNS:\n"
        for col in columns:
            schema_ddl += f"- {col['name']} ({col['type']})\n"
        
        # 5. Calculate statistics
        print("    Running mathematical profiling...")
        stats = {}
        sample_data = []
        
        try:
            with engine.connect() as conn:
                # Get stats for each column
                for col in columns:
                    col_name = col['name']
                    col_type = str(col.get('type', 'UNKNOWN'))
                    stats[col_name] = safe_get_statistics(conn, source_table, col_name, col_type)
                
                # Get sample data
                print(f"    Extracting {config.SAMPLE_ROW_LIMIT} sample rows...")
                sample_data, sample_error = safe_get_sample_data(
                    conn, source_table, config.SAMPLE_ROW_LIMIT
                )
                if sample_error:
                    print(f"    [WARNING] {sample_error}")
                    
        except Exception as e:
            print(f"    [WARNING] Error during profiling: {e}")
            # Continue with partial data rather than failing completely
        
        print(f"    [DEBUG] Sample data rows: {len(sample_data)}")
        print(f"    [DEBUG] Statistics columns: {len(stats)}")
        
        # 6. Package the profile
        profile_payload = {
            "schema_ddl": schema_ddl,
            "statistics": stats,
            "sample_data": sample_data
        }
        
        try:
            profile_json = json.dumps(profile_payload, default=str)
        except Exception as e:
            return {
                "errors": [f"Profiler Error: Failed to serialize profile data: {str(e)}"],
                "current_status": "profiling_failed"
            }
        
        print(f"    [DEBUG] Profile JSON length: {len(profile_json)}")
        print("    Profiling complete.")
        
        return {
            "raw_profile_data": profile_json,
            "current_status": "profiled"
        }
        
    except SQLAlchemyError as e:
        error_msg = f"Profiler Database Error: {str(e)}"
        print(f"    [ERROR] {error_msg}")
        return {
            "errors": [error_msg],
            "current_status": "profiling_failed"
        }
    except Exception as e:
        error_msg = f"Profiler System Error: {str(e)}"
        print(f"    [ERROR] {error_msg}")
        return {
            "errors": [error_msg],
            "current_status": "profiling_failed"
        }
    finally:
        # Always clean up resources
        safe_dispose_engine(engine)