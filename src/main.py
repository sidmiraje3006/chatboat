# main.py
import json
import sys
from typing import Optional

# Safe imports
try:
    from sqlalchemy import create_engine, inspect
    SQLALCHEMY_AVAILABLE = True
except ImportError as e:
    print(f"[Main] ERROR: SQLAlchemy not available: {e}")
    SQLALCHEMY_AVAILABLE = False

try:
    from langchain_anthropic import ChatAnthropic
    from langchain_core.prompts import ChatPromptTemplate
    LANGCHAIN_AVAILABLE = True
except ImportError as e:
    print(f"[Main] ERROR: LangChain not available: {e}")
    LANGCHAIN_AVAILABLE = False

try:
    from src.core.graph import app, run_migration
    from src.core.state import MigrationState, create_initial_state
    from src.config.settings import config
    from src.schemas.mapping_schema import DatabaseDiscoveryReport
    CORE_AVAILABLE = True
except ImportError as e:
    print(f"[Main] ERROR: Core modules not available: {e}")
    CORE_AVAILABLE = False


def safe_create_engine(uri: str):
    """Safely create database engine."""
    if not SQLALCHEMY_AVAILABLE:
        return None, "SQLAlchemy not available"
    
    try:
        engine = create_engine(uri)
        return engine, None
    except Exception as e:
        return None, f"Failed to create engine: {str(e)}"


def safe_dispose_engine(engine) -> None:
    """Safely dispose database engine."""
    if engine:
        try:
            engine.dispose()
        except Exception:
            pass


def extract_full_schema(db_uri: str) -> tuple[str, Optional[str]]:
    """
    Connects to a database and extracts ALL tables and columns.
    Returns (schema_text, error).
    """
    engine = None
    try:
        engine, error = safe_create_engine(db_uri)
        if error:
            return "", error
        
        inspector = inspect(engine)
        schema_text = ""
        
        for table_name in inspector.get_table_names():
            schema_text += f"\nTABLE: {table_name}\n"
            try:
                for col in inspector.get_columns(table_name):
                    schema_text += f"  - {col['name']} ({col['type']})\n"
            except Exception as col_error:
                schema_text += f"  - Error reading columns: {col_error}\n"
        
        return schema_text, None
        
    except Exception as e:
        return "", f"Error extracting schema: {str(e)}"
    finally:
        safe_dispose_engine(engine)


def discover_table_mappings(source_uri: str, target_uri: str) -> tuple[list[dict], Optional[str]]:
    """
    Use LLM to discover table mappings between source and target databases.
    Returns (mappings_list, error).
    """
    if not LANGCHAIN_AVAILABLE:
        return [], "LangChain not available"
    
    try:
        # Extract schemas
        print("📡 Extracting Source & Target Schemas...")
        source_schema, source_error = extract_full_schema(source_uri)
        if source_error:
            return [], f"Source schema error: {source_error}"
        
        target_schema, target_error = extract_full_schema(target_uri)
        if target_error:
            return [], f"Target schema error: {target_error}"
        
        if not source_schema:
            return [], "No tables found in source database"
        
        if not target_schema:
            return [], "No tables found in target database"
        
        # Create LLM
        print("🤖 AI is mapping the database architecture...")
        
        llm_kwargs = {
            "api_key": config.ANTHROPIC_API_KEY,
            "model": "claude-opus-4-5",
            "temperature": 0,
            "max_tokens": 8000
        }
        
        if config.ANTHROPIC_API_BASE:
            llm_kwargs["base_url"] = config.ANTHROPIC_API_BASE
        
        llm = ChatAnthropic(**llm_kwargs)
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are a Data Architect. Map the legacy tables to the modern tables. Output only the requested JSON."),
            ("user", "SOURCE SCHEMA:\n{source}\n\nTARGET SCHEMA:\n{target}")
        ])
        
        discovery_chain = prompt | llm.with_structured_output(DatabaseDiscoveryReport)
        discovery_report = discovery_chain.invoke({
            "source": source_schema,
            "target": target_schema
        })
        
        # Convert to list of dicts
        mappings = [
            {
                "source_table": m.source_table,
                "target_table": m.target_table
            }
            for m in discovery_report.table_mappings
        ]
        
        return mappings, None
        
    except Exception as e:
        return [], f"Discovery error: {str(e)}"


def process_table_mapping(
    source_uri: str,
    target_uri: str,
    source_table: str,
    target_table: str
) -> tuple[dict, Optional[str]]:
    """
    Process a single table mapping through the full pipeline.
    Returns (final_state, error).
    """
    if not CORE_AVAILABLE or not app:
        return {}, "Core pipeline not available"
    
    try:
        initial_state: MigrationState = {
            "migration_id": "cli_run",
            "source_uri": source_uri,
            "target_uri": target_uri,
            "source_table_name": source_table,
            "target_table_name": target_table,
            "current_status": "started",
            "raw_profile_data": "",
            "semantic_context_data": "",
            "generated_sql": "",
            "mapping_dictionary": "",
            "errors": []
        }
        
        final_state = app.invoke(initial_state)
        return final_state, None
        
    except Exception as e:
        return {}, f"Pipeline error: {str(e)}"


def print_mapping_report(source_table: str, target_table: str, final_state: dict) -> None:
    """Print formatted mapping report."""
    print("\n" + "=" * 90)
    print("📊 MAPPING REPORT")
    print("=" * 90)
    print(f"{'SOURCE TABLE':<20} | {'TARGET TABLE':<20} | {'STATUS':<20}")
    print("-" * 90)
    print(f"📁 {source_table:<17} | 📁 {target_table:<17} | {final_state.get('current_status', 'unknown'):<20}")
    
    # Print column mappings
    mapping_dict_str = final_state.get("mapping_dictionary", "")
    if mapping_dict_str:
        try:
            mapping_data = json.loads(mapping_dict_str)
            print("\n📋 COLUMN MAPPINGS:")
            print("-" * 90)
            print(f"{'SOURCE COLUMN':<25} | {'TARGET COLUMN':<25} | {'CONFIDENCE':<15}")
            print("-" * 90)
            
            for col in mapping_data.get("column_mappings", []):
                src_col = col.get('source_column', 'N/A')
                tgt_col = col.get('target_column', 'N/A')
                conf = col.get('confidence_score', 'N/A')
                print(f"  {src_col:<23} | {tgt_col:<23} | {conf:<15}")
                
        except json.JSONDecodeError:
            print("  [Error parsing mapping data]")
    
    # Print SQL
    sql = final_state.get("generated_sql", "")
    if sql:
        print("\n📜 GENERATED SQL:")
        print("-" * 90)
        print(sql)
    
    # Print errors
    errors = final_state.get("errors", [])
    if errors:
        print("\n⚠️ ERRORS:")
        print("-" * 90)
        for err in errors:
            print(f"  • {err[:80]}...")
    
    print("=" * 90)


def run_autonomous_migration(source_uri: str, target_uri: str) -> None:
    """Run full autonomous migration discovery and mapping."""
    print("\n" + "=" * 90)
    print("🚀 STARTING AUTONOMOUS MIGRATION ENGINE")
    print("=" * 90)
    print(f"Source: {source_uri}")
    print(f"Target: {target_uri}")
    print("=" * 90)
    
    # Phase 0: Discover table mappings
    mappings, discovery_error = discover_table_mappings(source_uri, target_uri)
    
    if discovery_error:
        print(f"\n❌ Discovery failed: {discovery_error}")
        return
    
    if not mappings:
        print("\n⚠️ No table mappings discovered.")
        return
    
    print(f"\n✅ Discovered {len(mappings)} table mappings!\n")
    
    # Phase 1: Process each mapping
    for idx, mapping in enumerate(mappings, 1):
        source_table = mapping['source_table']
        target_table = mapping['target_table']
        
        print(f"\n[{idx}/{len(mappings)}] Processing: {source_table} ➡️ {target_table}")
        
        final_state, process_error = process_table_mapping(
            source_uri, target_uri, source_table, target_table
        )
        
        if process_error:
            print(f"  ❌ Error: {process_error}")
        else:
            print_mapping_report(source_table, target_table, final_state)
    
    print("\n" + "=" * 90)
    print("✅ MIGRATION ANALYSIS COMPLETE")
    print("=" * 90)


def run_single_table(source_uri: str, target_uri: str, source_table: str, target_table: str) -> None:
    """Run migration for a single table pair."""
    print(f"\n🔧 Processing: {source_table} ➡️ {target_table}")
    
    final_state, error = process_table_mapping(
        source_uri, target_uri, source_table, target_table
    )
    
    if error:
        print(f"❌ Error: {error}")
    else:
        print_mapping_report(source_table, target_table, final_state)


def main():
    """Main entry point with argument parsing."""
    # Check dependencies
    if not SQLALCHEMY_AVAILABLE:
        print("❌ SQLAlchemy is required. Install with: pip install sqlalchemy")
        sys.exit(1)
    
    if not CORE_AVAILABLE:
        print("❌ Core modules not available. Check your installation.")
        sys.exit(1)
    
    # Default URIs (can be overridden with args)
    source_uri = "sqlite:///data/northwind.sqlite"
    target_uri = "sqlite:///data/modern_northwind_dw.sqlite"
    
    # Parse command line arguments
    args = sys.argv[1:]
    
    if len(args) >= 2:
        source_uri = args[0]
        target_uri = args[1]
    
    if len(args) >= 4:
        # Single table mode
        source_table = args[2]
        target_table = args[3]
        run_single_table(source_uri, target_uri, source_table, target_table)
    else:
        # Full autonomous mode
        run_autonomous_migration(source_uri, target_uri)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️ Operation cancelled by user.")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Fatal error: {str(e)}")
        sys.exit(1)