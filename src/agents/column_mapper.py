# # src/agents/column_mapper.py
# import json
# from typing import Any

# from src.core.state import MigrationState
# from src.config.settings import config
# from src.schemas.mapping_schema import TableMappingOutput
# from src.prompts.mapping_prompt import mapping_prompt_template


# def safe_get_llm():
#     """Safely initialize the LLM."""
#     try:
#         from langchain_anthropic import ChatAnthropic
        
#         if not config.ANTHROPIC_API_KEY:
#             return None, "ANTHROPIC_API_KEY not configured"
        
#         llm_kwargs = {
#             "api_key": config.ANTHROPIC_API_KEY,
#             "model": "claude-opus-4-5",
#             "max_tokens": 12000,
#             "temperature": 0
#         }
        
#         if config.ANTHROPIC_API_BASE:
#             llm_kwargs["base_url"] = config.ANTHROPIC_API_BASE
        
#         llm = ChatAnthropic(**llm_kwargs)
#         return llm, None
        
#     except ImportError as e:
#         return None, f"Failed to import ChatAnthropic: {str(e)}"
#     except Exception as e:
#         return None, f"Failed to initialize LLM: {str(e)}"


# def safe_extract_target_schema(target_uri: str, target_table: str) -> tuple[str, str | None]:
#     """Safely extract schema from target database."""
#     if not target_table or target_table == "No Match":
#         return "No target table selected. Cannot generate mapping.", None
    
#     if not target_uri:
#         return "", "No target_uri provided"
    
#     engine = None
#     try:
#         from sqlalchemy import create_engine, inspect
        
#         engine = create_engine(target_uri)
#         inspector = inspect(engine)
#         columns = inspector.get_columns(target_table)
        
#         if not columns:
#             return "", f"Target table '{target_table}' not found or has no columns"
        
#         target_schema = f"TABLE {target_table} COLUMNS:\n"
#         for col in columns:
#             target_schema += f"- {col['name']} ({col['type']})\n"
        
#         return target_schema, None
        
#     except Exception as e:
#         return "", f"Failed to extract target schema: {str(e)}"
#     finally:
#         if engine:
#             try:
#                 engine.dispose()
#             except Exception:
#                 pass


# def safe_invoke_mapping_chain(llm, target_schema: str, semantic_context: str) -> tuple[TableMappingOutput | None, str | None]:
#     """Safely invoke the mapping generation chain."""
#     try:
#         structured_llm = llm.with_structured_output(TableMappingOutput)
#         mapping_chain = mapping_prompt_template | structured_llm
        
#         # Detect dialect from schema or default to SQLite
#         target_dialect = "SQLite"  # TODO: Auto-detect from target_uri
        
#         print(f"    [DEBUG] Target dialect: {target_dialect}")
#         print(f"    [DEBUG] Target schema length: {len(target_schema)}")
#         print(f"    [DEBUG] Semantic context length: {len(semantic_context)}")
        
#         result = mapping_chain.invoke({
#             "target_dialect": target_dialect,
#             "target_schema_ddl": target_schema,
#             "source_semantic_context": semantic_context
#         })
        
#         return result, None
        
#     except Exception as e:
#         return None, f"LLM invocation failed: {str(e)}"


# def mapper_node(state: MigrationState) -> dict:
#     """
#     LangGraph node that takes the semantic context and target schema, 
#     and uses Anthropic to generate the executable SQL transformation script.
    
#     Returns a dict with either mapping data or error information.
#     """
#     target_table = state.get("target_table_name", "Unknown")
#     target_uri = state.get("target_uri", "")
    
#     print(f"--- [AGENT] Mapper Agent Booting for target: {target_table} ---")
    
#     try:
#         # 1. Retrieve and validate inputs
#         semantic_context = state.get("semantic_context_data", "")
        
#         print(f"    [DEBUG] Semantic context length: {len(semantic_context)}")
#         print(f"    [DEBUG] Target table: {target_table}")
#         print(f"    [DEBUG] Target URI: {target_uri[:50] if target_uri else 'NOT PROVIDED'}...")
        
#         # Validate required inputs
#         if not target_uri:
#             return {
#                 "errors": ["Mapper Error: No target_uri provided in state."],
#                 "current_status": "mapping_failed"
#             }
        
#         if not semantic_context or semantic_context == "{}":
#             return {
#                 "errors": ["Mapper Error: No semantic context received from Context Agent."],
#                 "current_status": "mapping_failed"
#             }
        
#         # 2. Extract target schema
#         target_schema, schema_error = safe_extract_target_schema(target_uri, target_table)
        
#         if schema_error:
#             print(f"    [WARNING] {schema_error}")
#             # Continue with empty schema - LLM might still generate something useful
#             target_schema = f"TABLE {target_table} - Schema extraction failed: {schema_error}"
#         else:
#             print(f"    [DEBUG] Target schema extracted successfully")
        
#         # 3. Initialize LLM
#         llm, llm_error = safe_get_llm()
#         if llm_error:
#             return {
#                 "errors": [f"Mapper Error: {llm_error}"],
#                 "current_status": "mapping_failed"
#             }
        
#         # 4. Generate mapping
#         print("    Writing SQL mapping script...")
#         result, invoke_error = safe_invoke_mapping_chain(llm, target_schema, semantic_context)
        
#         if invoke_error:
#             return {
#                 "errors": [f"Mapper Error: {invoke_error}"],
#                 "current_status": "mapping_failed"
#             }
        
#         # 5. Evaluate confidence
#         current_status = "mapping_generated"
#         confidence = getattr(result, 'confidence_score', 0.0)
        
#         if confidence < config.CONFIDENCE_THRESHOLD:
#             print(f"    [WARNING] Low confidence score ({confidence}). Flagging for review.")
#             current_status = "low_confidence"
        
#         # 6. Serialize result
#         try:
#             mapping_dict = result.model_dump_json()
#             generated_sql = result.executable_script if hasattr(result, 'executable_script') else ""
#         except Exception as e:
#             return {
#                 "errors": [f"Mapper Error: Failed to serialize result: {str(e)}"],
#                 "current_status": "mapping_failed"
#             }
        
#         print(f"    [DEBUG] Generated SQL length: {len(generated_sql)}")
#         print(f"    [DEBUG] Confidence score: {confidence}")
#         print("    SQL generation complete.")
        
#         return {
#             "generated_sql": generated_sql,
#             "mapping_dictionary": mapping_dict,
#             "current_status": current_status
#         }
        
#     except Exception as e:
#         error_msg = f"Mapper System Error: {str(e)}"
#         print(f"    [ERROR] {error_msg}")
#         return {
#             "errors": [error_msg],
#             "current_status": "mapping_failed"
#         }



# src/agents/column_mapper.py
"""
Optimized column mapper using vector search for candidate pre-filtering.
Instead of sending all columns to LLM, we:
1. Auto-match exact/near-exact column names
2. Vector search for top 3 candidates per remaining column
3. LLM picks best from candidates only
"""

import json
from typing import Any, Optional

from src.core.state import MigrationState
from src.config.settings import config
from src.core.column_vector_store import find_all_column_matches, ColumnMatchResult
from src.schemas.column_mapping_schema import OptimizedMappingOutput
from src.prompts.column_mapping_prompt import (
    column_mapping_prompt_template,
    format_auto_matched_columns,
    format_columns_with_candidates
)


def safe_get_llm():
    """Safely initialize the LLM."""
    try:
        from langchain_anthropic import ChatAnthropic
        
        if not config.ANTHROPIC_API_KEY:
            return None, "ANTHROPIC_API_KEY not configured"
        
        llm_kwargs = {
            "api_key": config.ANTHROPIC_API_KEY,
            "model": "claude-opus-4-5",
            "max_tokens": 8000,  # Reduced since we send less data
            "temperature": 0
        }
        
        if config.ANTHROPIC_API_BASE:
            llm_kwargs["base_url"] = config.ANTHROPIC_API_BASE
        
        from langchain_anthropic import ChatAnthropic
        llm = ChatAnthropic(**llm_kwargs)
        return llm, None
        
    except Exception as e:
        return None, f"Failed to initialize LLM: {str(e)}"


def safe_get_target_columns(target_uri: str, target_table: str) -> tuple[list[dict], Optional[str]]:
    """Safely extract columns from target table."""
    if not target_table or target_table == "No Match":
        return [], "No target table specified"
    
    if not target_uri:
        return [], "No target_uri provided"
    
    engine = None
    try:
        from sqlalchemy import create_engine, inspect
        
        engine = create_engine(target_uri)
        inspector = inspect(engine)
        columns = inspector.get_columns(target_table)
        
        return columns, None
        
    except Exception as e:
        return [], f"Failed to get target columns: {str(e)}"
    finally:
        if engine:
            try:
                engine.dispose()
            except Exception:
                pass


def parse_source_columns(semantic_context: str) -> tuple[list[dict], Optional[str]]:
    """Parse source columns from semantic context JSON."""
    try:
        context = json.loads(semantic_context)
        columns = context.get("columns", [])
        return columns, None
    except json.JSONDecodeError as e:
        return [], f"Invalid semantic context JSON: {str(e)}"
    except Exception as e:
        return [], f"Error parsing semantic context: {str(e)}"


def build_target_schema_string(target_table: str, target_columns: list[dict]) -> str:
    """Build target schema string for reference."""
    lines = [f"TABLE {target_table}:"]
    for col in target_columns:
        lines.append(f"  - {col.get('name', '?')} ({col.get('type', '?')})")
    return "\n".join(lines)


def prepare_llm_input(
    match_results: list[ColumnMatchResult],
    target_table: str,
    target_columns: list[dict],
    target_dialect: str = "SQLite"
) -> dict:
    """Prepare input for LLM based on vector matching results."""
    
    # Separate auto-matched and needs-decision columns
    auto_matched = []
    needs_decision = []
    
    for result in match_results:
        if result.auto_matched:
            auto_matched.append({
                "source": result.source_column,
                "target": result.auto_match_target
            })
        elif result.candidates:
            needs_decision.append({
                "source_column": result.source_column,
                "source_type": result.source_type,
                "source_meaning": result.source_meaning,
                "candidates": [
                    {
                        "name": c.column_name,
                        "type": c.column_type,
                        "similarity": c.similarity_score
                    }
                    for c in result.candidates[:3]  # Ensure max 3
                ]
            })
        else:
            # No candidates found - still include for LLM to handle
            needs_decision.append({
                "source_column": result.source_column,
                "source_type": result.source_type,
                "source_meaning": result.source_meaning,
                "candidates": [
                    {"name": "NO_MATCH", "type": "N/A", "similarity": 0.0},
                    {"name": "NO_MATCH", "type": "N/A", "similarity": 0.0},
                    {"name": "NO_MATCH", "type": "N/A", "similarity": 0.0}
                ]
            })
    
    return {
        "target_table": target_table,
        "target_dialect": target_dialect,
        "auto_matched_columns": format_auto_matched_columns(auto_matched),
        "columns_with_candidates": format_columns_with_candidates(needs_decision),
        "target_schema": build_target_schema_string(target_table, target_columns)
    }


def build_sql_from_mappings(
    auto_matched: list[dict],
    llm_mappings: list[dict],
    source_table: str,
    target_dialect: str
) -> str:
    """Build executable SQL from combined mappings."""
    select_parts = []
    
    # Add auto-matched columns
    for match in auto_matched:
        select_parts.append(f'    {match["source"]} AS {match["target"]}')
    
    # Add LLM-decided columns
    for mapping in llm_mappings:
        if mapping.get("target_column") and mapping["target_column"] != "NO_MATCH":
            transformation = mapping.get("transformation_sql", "")
            if transformation:
                select_parts.append(f'    {transformation}')
            else:
                select_parts.append(f'    {mapping["source_column"]} AS {mapping["target_column"]}')
    
    if not select_parts:
        return "-- No columns mapped\nSELECT 1"
    
    sql = "SELECT\n"
    sql += ",\n".join(select_parts)
    sql += f"\nFROM {source_table}"
    
    return sql


def mapper_node(state: MigrationState) -> dict:
    """
    Optimized LangGraph node for column mapping.
    Uses vector search to pre-filter candidates before LLM.
    """
    target_table = state.get("target_table_name", "Unknown")
    target_uri = state.get("target_uri", "")
    source_table = state.get("source_table_name", "Unknown")
    
    print(f"--- [AGENT] Optimized Mapper Agent for: {source_table} → {target_table} ---")
    
    try:
        # 1. Validate inputs
        semantic_context = state.get("semantic_context_data", "")
        
        if not target_uri:
            return {
                "errors": ["Mapper Error: No target_uri provided."],
                "current_status": "mapping_failed"
            }
        
        if not semantic_context or semantic_context == "{}":
            return {
                "errors": ["Mapper Error: No semantic context from Context Agent."],
                "current_status": "mapping_failed"
            }
        
        # 2. Parse source columns from context
        source_columns, parse_error = parse_source_columns(semantic_context)
        if parse_error:
            return {
                "errors": [f"Mapper Error: {parse_error}"],
                "current_status": "mapping_failed"
            }
        
        print(f"    [DEBUG] Source columns: {len(source_columns)}")
        
        # 3. Get target columns
        target_columns, target_error = safe_get_target_columns(target_uri, target_table)
        if target_error:
            return {
                "errors": [f"Mapper Error: {target_error}"],
                "current_status": "mapping_failed"
            }
        
        print(f"    [DEBUG] Target columns: {len(target_columns)}")
        
        # 4. Run vector matching (auto-match + top 3 candidates)
        print("    Running column vector matching...")
        match_results, match_error = find_all_column_matches(
            target_table=target_table,
            target_columns=target_columns,
            source_columns=source_columns,
            n_candidates=3
        )
        
        if match_error:
            return {
                "errors": [f"Mapper Error: {match_error}"],
                "current_status": "mapping_failed"
            }
        
        # Count auto-matched vs needs-LLM
        auto_matched = [r for r in match_results if r.auto_matched]
        needs_llm = [r for r in match_results if not r.auto_matched]
        
        print(f"    [DEBUG] Auto-matched: {len(auto_matched)}, Needs LLM: {len(needs_llm)}")
        
        # 5. If all columns auto-matched, skip LLM entirely!
        if not needs_llm:
            print("    [OPTIMIZATION] All columns auto-matched! Skipping LLM.")
            
            auto_match_list = [
                {"source": r.source_column, "target": r.auto_match_target}
                for r in auto_matched
            ]
            
            generated_sql = build_sql_from_mappings(
                auto_matched=auto_match_list,
                llm_mappings=[],
                source_table=source_table,
                target_dialect="SQLite"
            )
            
            mapping_dict = {
                "target_table": target_table,
                "confidence_score": 1.0,
                "ai_reasoning": "All columns were exact matches - no LLM needed.",
                "column_mappings": [
                    {
                        "source_column": m["source"],
                        "target_column": m["target"],
                        "transformation_sql": f'{m["source"]} AS {m["target"]}',
                        "confidence_score": "High",
                        "column_reasoning": "Exact name match"
                    }
                    for m in auto_match_list
                ],
                "executable_script": generated_sql
            }
            
            return {
                "generated_sql": generated_sql,
                "mapping_dictionary": json.dumps(mapping_dict),
                "current_status": "mapping_generated"
            }
        
        # 6. Initialize LLM for remaining columns
        llm, llm_error = safe_get_llm()
        if llm_error:
            return {
                "errors": [f"Mapper Error: {llm_error}"],
                "current_status": "mapping_failed"
            }
        
        # 7. Prepare optimized prompt (only candidates, not all columns)
        llm_input = prepare_llm_input(
            match_results=match_results,
            target_table=target_table,
            target_columns=target_columns,
            target_dialect="SQLite"
        )
        
        print(f"    [DEBUG] LLM input prepared - {len(needs_llm)} columns need decisions")
        
        # 8. Invoke LLM with structured output
        print("    Invoking LLM for column mapping decisions...")
        
        try:
            structured_llm = llm.with_structured_output(OptimizedMappingOutput)
            mapping_chain = column_mapping_prompt_template | structured_llm
            
            result = mapping_chain.invoke(llm_input)
            
        except Exception as e:
            return {
                "errors": [f"Mapper Error: LLM invocation failed: {str(e)}"],
                "current_status": "mapping_failed"
            }
        
        # 9. Combine auto-matched with LLM decisions
        all_mappings = []
        
        # Add auto-matched
        for r in auto_matched:
            all_mappings.append({
                "source_column": r.source_column,
                "target_column": r.auto_match_target,
                "transformation_sql": f'{r.source_column} AS {r.auto_match_target}',
                "confidence_score": "High",
                "column_reasoning": "Exact name match - auto-mapped"
            })
        
        # Add LLM decisions
        for mapping in result.column_mappings:
            all_mappings.append({
                "source_column": mapping.source_column,
                "target_column": mapping.target_column,
                "transformation_sql": mapping.transformation_sql,
                "confidence_score": mapping.confidence,
                "column_reasoning": mapping.reasoning
            })
        
        # 10. Build final output
        mapping_dict = {
            "target_table": target_table,
            "confidence_score": result.overall_confidence,
            "ai_reasoning": f"Auto-matched {len(auto_matched)} columns, LLM decided {len(needs_llm)} columns.",
            "column_mappings": all_mappings,
            "executable_script": result.executable_sql
        }
        
        # 11. Evaluate confidence
        current_status = "mapping_generated"
        if result.overall_confidence < config.CONFIDENCE_THRESHOLD:
            print(f"    [WARNING] Low confidence ({result.overall_confidence}). Flagging for review.")
            current_status = "low_confidence"
        
        print(f"    [DEBUG] Mapping complete. Confidence: {result.overall_confidence}")
        print("    SQL generation complete.")
        
        return {
            "generated_sql": result.executable_sql,
            "mapping_dictionary": json.dumps(mapping_dict),
            "current_status": current_status
        }
        
    except Exception as e:
        error_msg = f"Mapper System Error: {str(e)}"
        print(f"    [ERROR] {error_msg}")
        return {
            "errors": [error_msg],
            "current_status": "mapping_failed"
        }