# app.py
import json
from typing import Optional

import streamlit as st
import pandas as pd

# ⚠️ IMPORTANT: set_page_config() MUST be the first Streamlit command
st.set_page_config(
    page_title="AI Data Migration Tool",
    page_icon="🚀",
    layout="wide"
)

# Import chatbot after set_page_config()
from chatbot import render_chatbot  # Import the chatbot function

# Safe imports
try:
    from sqlalchemy import create_engine, inspect
    SQLALCHEMY_AVAILABLE = True
except ImportError:
    SQLALCHEMY_AVAILABLE = False

try:
    from src.core.vector_store import build_target_vector_catalog, find_best_target_match
    from src.core.graph import app as migration_graph, run_migration
    from src.core.state import MigrationState, create_initial_state
    from src.config.settings import config
    CORE_AVAILABLE = True
except ImportError as e:
    CORE_AVAILABLE = False


# --- HELPER FUNCTIONS ---

@st.cache_data(show_spinner=False)
def safe_extract_schema(db_uri: str) -> tuple[str, Optional[str]]:
    """Safely extract schema from database. Returns (schema_text, error)."""
    if not SQLALCHEMY_AVAILABLE:
        return "", "SQLAlchemy not available"
    
    engine = None
    try:
        engine = create_engine(db_uri)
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
        return "", f"Error connecting to database: {str(e)}"
    finally:
        if engine:
            try:
                engine.dispose()
            except Exception:
                pass


def safe_get_table_names(db_uri: str) -> tuple[list[str], Optional[str]]:
    """Safely get table names from database. Returns (table_list, error)."""
    if not SQLALCHEMY_AVAILABLE:
        return [], "SQLAlchemy not available"
    
    engine = None
    try:
        engine = create_engine(db_uri)
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        return tables, None
        
    except Exception as e:
        return [], f"Error: {str(e)}"
    finally:
        if engine:
            try:
                engine.dispose()
            except Exception:
                pass


def safe_get_columns(db_uri: str, table_name: str) -> tuple[list[dict], Optional[str]]:
    """Safely get column info from a table. Returns (columns, error)."""
    if not SQLALCHEMY_AVAILABLE:
        return [], "SQLAlchemy not available"
    
    engine = None
    try:
        engine = create_engine(db_uri)
        inspector = inspect(engine)
        columns = inspector.get_columns(table_name)
        return columns, None
        
    except Exception as e:
        return [], f"Error: {str(e)}"
    finally:
        if engine:
            try:
                engine.dispose()
            except Exception:
                pass


def safe_build_vector_catalog(target_uri: str) -> tuple[bool, Optional[str]]:
    """Safely build vector catalog. Returns (success, error)."""
    try:
        success, error = build_target_vector_catalog(target_uri)
        return success, error
    except Exception as e:
        return False, f"Error building vector catalog: {str(e)}"


def safe_find_match(source_table: str, col_text: str) -> str:
    """Safely find best target match. Returns table name or 'No Match'."""
    try:
        return find_best_target_match(source_table, col_text)
    except Exception as e:
        print(f"Error finding match for {source_table}: {e}")
        return "No Match"


def safe_run_pipeline(initial_state: MigrationState) -> tuple[dict, Optional[str]]:
    """Safely run the migration pipeline. Returns (final_state, error)."""
    try:
        if migration_graph:
            final_state = migration_graph.invoke(initial_state)
            return final_state, None
        else:
            return {}, "Migration pipeline not available"
    except Exception as e:
        return {}, f"Pipeline error: {str(e)}"


def display_column_mappings(mapping_data: dict) -> None:
    """Display column mappings in a formatted way."""
    try:
        columns_list = mapping_data.get("column_mappings", [])
        
        if not columns_list:
            st.warning("No column mappings found.")
            return
        
        # Create DataFrame for display
        df_mappings = pd.DataFrame(columns_list)
        
        if not df_mappings.empty and all(col in df_mappings.columns for col in ["source_column", "target_column", "confidence_score"]):
            display_df = df_mappings[["source_column", "target_column", "confidence_score"]].rename(columns={
                "source_column": "Source Column",
                "target_column": "Target Column",
                "confidence_score": "Confidence"
            })
            st.dataframe(display_df, use_container_width=True, hide_index=True)
        
        # Show detailed reasoning in expanders
        st.divider()
        st.subheader("📝 Column Details")
        
        for col in columns_list:
            source = col.get('source_column', 'N/A')
            target = col.get('target_column', 'N/A')
            confidence = col.get('confidence_score', 'N/A')
            
            with st.expander(f"{source} ➡️ {target} ({confidence})"):
                reasoning = col.get("column_reasoning", "No reasoning provided.")
                st.info(reasoning)
                
                transformation = col.get("transformation_sql", "")
                if transformation:
                    st.code(transformation, language="sql")
                    
    except Exception as e:
        st.error(f"Error displaying mappings: {str(e)}")


# --- STREAMLIT UI ---

# Initialize Session State
if "table_mappings" not in st.session_state:
    st.session_state.table_mappings = []
if "discovery_complete" not in st.session_state:
    st.session_state.discovery_complete = False
if "source_uri" not in st.session_state:
    st.session_state.source_uri = ""
if "target_uri" not in st.session_state:
    st.session_state.target_uri = ""

# Check if core modules are available early
if not SQLALCHEMY_AVAILABLE:
    st.error("❌ SQLAlchemy not installed. Please run: pip install sqlalchemy")
    st.stop()

if not CORE_AVAILABLE:
    st.error("❌ Core modules not loaded. Please check your installation.")
    st.stop()

# Render chatbot in sidebar
render_chatbot()

# Header
st.title("🚀 AI Migration Agent")
st.markdown("Automated schema discovery, column mapping, and SQL generation.")

# --- PHASE 1: Connection Input ---
st.header("📡 Database Connections")

with st.form("connection_form"):
    col1, col2 = st.columns(2)
    
    with col1:
        source_uri = st.text_input(
            "Legacy Source URI",
            value="sqlite:///data/northwind.sqlite",
            help="Connection string for the source database"
        )
    
    with col2:
        target_uri = st.text_input(
            "Modern Target URI",
            value="sqlite:///data/modern_northwind_dw.sqlite",
            help="Connection string for the target database"
        )
    
    submitted = st.form_submit_button(" Run Vector Discovery Phase", type="primary")

# --- PHASE 2: Discovery Execution ---
if submitted:
    if not source_uri or not target_uri:
        st.error("Please provide both source and target database URIs.")
    else:
        with st.status(" Initiating Enterprise Vector Discovery...", expanded=True) as status:
            try:
                # Step 1: Build vector catalog
                st.write(" Building Vector Database for target schema...")
                success, catalog_error = safe_build_vector_catalog(target_uri)
                
                if not success:
                    st.error(f"Failed to build vector catalog: {catalog_error}")
                    status.update(label="❌ Discovery Failed", state="error")
                else:
                    # Step 2: Scan source database
                    st.write(" Scanning Legacy Source Database...")
                    source_tables, table_error = safe_get_table_names(source_uri)
                    
                    if table_error:
                        st.error(f"Failed to read source tables: {table_error}")
                        status.update(label="❌ Discovery Failed", state="error")
                    elif not source_tables:
                        st.warning("No tables found in source database.")
                        status.update(label="⚠️ No Tables Found", state="complete")
                    else:
                        # Step 3: Match tables
                        st.write(f" Matching {len(source_tables)} tables...")
                        mappings = []
                        progress_bar = st.progress(0)
                        
                        for idx, src_table in enumerate(source_tables):
                            try:
                                cols, _ = safe_get_columns(source_uri, src_table)
                                col_text = ", ".join([f"{c['name']} ({c['type']})" for c in cols])
                                best_target = safe_find_match(src_table, col_text)
                                
                                mappings.append({
                                    "Legacy Source Table": src_table,
                                    "Modern Target Table": best_target
                                })
                            except Exception as e:
                                mappings.append({
                                    "Legacy Source Table": src_table,
                                    "Modern Target Table": f"Error: {str(e)[:30]}"
                                })
                            
                            progress_bar.progress((idx + 1) / len(source_tables))
                        
                        # Save to session state
                        st.session_state.table_mappings = mappings
                        st.session_state.source_uri = source_uri
                        st.session_state.target_uri = target_uri
                        st.session_state.discovery_complete = True
                        
                        status.update(
                            label=f"✅ Discovery Complete: Mapped {len(mappings)} tables!",
                            state="complete",
                            expanded=False
                        )
                        
            except Exception as e:
                st.error(f"Discovery failed: {str(e)}")
                status.update(label="❌ Discovery Failed", state="error")

# --- PHASE 3: Results Display ---
if st.session_state.discovery_complete:
    
    # Table Catalog
    st.header("📚 Enterprise Data Catalog")
    st.caption("Review the table matches generated by Vector AI. Select a pair to generate column mappings.")
    
    try:
        df_catalog = pd.DataFrame(st.session_state.table_mappings)
        st.dataframe(df_catalog, use_container_width=True, hide_index=True, height=300)
    except Exception as e:
        st.error(f"Error displaying catalog: {e}")
    
    st.divider()
    
    # Column Mapping Generator
    st.header("🔧 Column Mapping Generator")
    st.markdown("Select a table pair to generate the validated SQL transformation script.")
    
    # Create dropdown options
    try:
        options = [
            f"{m['Legacy Source Table']} ➡️ {m['Modern Target Table']}"
            for m in st.session_state.table_mappings
            if m['Modern Target Table'] != "No Match" and not m['Modern Target Table'].startswith("Error")
        ]
        
        if not options:
            st.warning("No valid table mappings found. Try different databases.")
        else:
            col_select, col_btn = st.columns([3, 1])
            
            with col_select:
                selected_pair = st.selectbox(
                    "Select Table Pair:",
                    options,
                    label_visibility="collapsed"
                )
            
            with col_btn:
                generate_btn = st.button(
                    "⚡ Generate Mappings",
                    type="primary",
                    use_container_width=True
                )
            
            if generate_btn and selected_pair:
                try:
                    # Parse selection
                    parts = selected_pair.split(" ➡️ ")
                    src_tbl = parts[0].strip()
                    tgt_tbl = parts[1].strip()
                    
                    with st.spinner(f"🤖 AI Agents processing {src_tbl}..."):
                        # Create initial state
                        initial_state: MigrationState = {
                            "migration_id": "streamlit_run",
                            "source_uri": st.session_state.source_uri,
                            "target_uri": st.session_state.target_uri,
                            "source_table_name": src_tbl,
                            "target_table_name": tgt_tbl,
                            "current_status": "started",
                            "raw_profile_data": "",
                            "semantic_context_data": "",
                            "generated_sql": "",
                            "mapping_dictionary": "",
                            "errors": []
                        }
                        
                        # Run pipeline
                        final_state, pipeline_error = safe_run_pipeline(initial_state)
                        
                        if pipeline_error:
                            st.error(f"Pipeline failed: {pipeline_error}")
                        else:
                            # Display results
                            col_map, col_sql = st.columns([1.5, 1])
                            
                            with col_map:
                                st.subheader("🗺️ Column Mappings")
                                
                                mapping_dict_str = final_state.get("mapping_dictionary", "")
                                if mapping_dict_str:
                                    try:
                                        mapping_data = json.loads(mapping_dict_str)
                                        display_column_mappings(mapping_data)
                                    except json.JSONDecodeError:
                                        st.error("Failed to parse mapping data.")
                                else:
                                    st.warning("No column mappings generated.")
                            
                            with col_sql:
                                st.subheader("📜 Generated SQL")
                                
                                sql_script = final_state.get("generated_sql", "")
                                if sql_script:
                                    st.code(sql_script, language="sql")
                                else:
                                    st.warning("No SQL generated.")
                                
                                # Show errors if any
                                errors = final_state.get("errors", [])
                                if errors:
                                    st.warning(f"⚠️ {len(errors)} issue(s) encountered:")
                                    for err in errors[-3:]:  # Show last 3 errors
                                        st.caption(f"• {err[:100]}...")
                                
                                # Show status
                                status = final_state.get("current_status", "unknown")
                                if status == "validation_passed":
                                    st.success("✅ SQL validated successfully!")
                                elif status == "low_confidence":
                                    st.warning("⚠️ Low confidence - review recommended")
                                elif "failed" in status:
                                    st.error(f"❌ Status: {status}")
                                    
                except Exception as e:
                    st.error(f"Error processing table pair: {str(e)}")
                    
    except Exception as e:
        st.error(f"Error setting up column mapping: {e}")

# --- Footer ---
st.divider()
st.caption(" Powered by LangGraph + Anthropic Claude + ChromaDB")