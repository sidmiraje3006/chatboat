# src/agents/context.py
import json
from typing import Any

from src.core.state import MigrationState
from src.config.settings import config
from src.schemas.context_schema import TableContextOutput
from src.prompts.context_prompt import context_prompt_template


def safe_parse_profile(raw_profile: str) -> tuple[dict | None, str | None]:
    """Safely parse profile JSON string."""
    try:
        if not raw_profile:
            return None, "No raw_profile_data provided"
        return json.loads(raw_profile), None
    except json.JSONDecodeError as e:
        return None, f"Invalid JSON: {str(e)}"
    except Exception as e:
        return None, f"Parse error: {str(e)}"


def safe_get_llm():
    """Safely initialize the Anthropic LLM."""
    try:
        from langchain_anthropic import ChatAnthropic
        
        if not config.ANTHROPIC_API_KEY:
            return None, "ANTHROPIC_API_KEY not configured"
        
        llm_kwargs = {
            "api_key": config.ANTHROPIC_API_KEY,
            "model": "claude-opus-4-5",
            "max_tokens": 8192,
            "temperature": 0
        }
        
        # Only add base_url if it's set
        if config.ANTHROPIC_API_BASE:
            llm_kwargs["base_url"] = config.ANTHROPIC_API_BASE
        
        llm = ChatAnthropic(**llm_kwargs)
        return llm, None
        
    except ImportError as e:
        return None, f"Failed to import ChatAnthropic: {str(e)}"
    except Exception as e:
        return None, f"Failed to initialize LLM: {str(e)}"


def safe_invoke_context_chain(llm, profile_data: dict, table_name: str) -> tuple[TableContextOutput | None, str | None]:
    """Safely invoke the context generation chain."""
    try:
        # Bind structured output
        structured_llm = llm.with_structured_output(TableContextOutput)
        context_chain = context_prompt_template | structured_llm
        
        # Prepare inputs
        invoke_inputs = {
            "table_name": table_name,
            "schema_ddl": profile_data.get("schema_ddl", "No DDL provided."),
            "profiling_stats": json.dumps(profile_data.get("statistics", {})),
            "masked_sample_data": json.dumps(profile_data.get("sample_data", []))
        }
        
        print(f"    [DEBUG] Sending to LLM - Table: {table_name}")
        print(f"    [DEBUG] Schema DDL length: {len(invoke_inputs['schema_ddl'])}")
        
        # Invoke the chain
        result = context_chain.invoke(invoke_inputs)
        return result, None
        
    except Exception as e:
        return None, f"LLM invocation failed: {str(e)}"


def context_node(state: MigrationState) -> dict:
    """
    LangGraph node that reads the database profile and uses Anthropic 
    to deduce the business context of the table and its columns.
    
    Returns a dict with either context data or error information.
    """
    source_table = state.get("source_table_name", "Unknown")
    print(f"--- [AGENT] Context Agent Booting for table: {source_table} ---")
    
    try:
        # 1. Parse the profile data from the State
        raw_profile = state.get("raw_profile_data", "")
        print(f"    [DEBUG] Raw profile data length: {len(raw_profile)}")
        
        profile_data, parse_error = safe_parse_profile(raw_profile)
        if parse_error:
            return {
                "errors": [f"Context Agent Failed: {parse_error}"],
                "current_status": "context_failed"
            }
        
        # Debug profile contents
        print(f"    [DEBUG] Schema DDL length: {len(profile_data.get('schema_ddl', ''))}")
        print(f"    [DEBUG] Statistics keys: {list(profile_data.get('statistics', {}).keys())}")
        print(f"    [DEBUG] Sample data rows: {len(profile_data.get('sample_data', []))}")
        
        # 2. Initialize the LLM
        llm, llm_error = safe_get_llm()
        if llm_error:
            return {
                "errors": [f"Context Agent Failed: {llm_error}"],
                "current_status": "context_failed"
            }
        
        # 3. Execute the AI call
        print("    Analyzing schema and masked data...")
        result, invoke_error = safe_invoke_context_chain(llm, profile_data, source_table)
        
        if invoke_error:
            return {
                "errors": [f"Context Agent Failed: {invoke_error}"],
                "current_status": "context_failed"
            }
        
        # 4. Validate and serialize result
        print(f"    [DEBUG] Context result - Table: {result.table_name}")
        print(f"    [DEBUG] Context result - Purpose: {result.business_purpose[:80] if result.business_purpose else 'N/A'}...")
        print(f"    [DEBUG] Context result - Columns found: {len(result.columns)}")
        
        for col in result.columns[:3]:
            print(f"             - {col.column_name}: {col.semantic_meaning[:50] if col.semantic_meaning else 'N/A'}...")
        
        try:
            context_output = result.model_dump_json()
        except Exception as e:
            return {
                "errors": [f"Context Agent Failed: Could not serialize result: {str(e)}"],
                "current_status": "context_failed"
            }
        
        print(f"    [DEBUG] Context output JSON length: {len(context_output)}")
        print("    Context generation complete.")
        
        return {
            "semantic_context_data": context_output,
            "current_status": "context_generated"
        }
        
    except Exception as e:
        error_msg = f"Context Agent System Error: {str(e)}"
        print(f"    [ERROR] {error_msg}")
        return {
            "errors": [error_msg],
            "current_status": "context_failed"
        }